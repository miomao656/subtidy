#!/usr/bin/env bash
# subtidy installer — no package index, no account.
#
#   ./install.sh                 install the latest GitHub release wheel (uv → pipx → pip --user)
#   ./install.sh v1.1.1          install a pinned release
#   ./install.sh --from-git      install the git tag matching --version (default latest)
#   ./install.sh --systemd ROOT  also install a systemd --user unit serving ROOT over HTTP
#   ./install.sh --uninstall     remove the CLI and the unit
#
# Environment:
#   SUBTIDY_VERSION  release tag to use when none is given      [latest release via gh, else v1.1.1]
#   SUBTIDY_PORT     HTTP port for --systemd                    [8765]
#
# Every release ships a wheel, an sdist and SHA256SUMS.txt. When `gh` is available the installer
# downloads through the API and verifies the checksum before installing.
set -euo pipefail

REPO="miomao656/subtidy"
DEFAULT_VERSION="v1.1.2"
PORT="${SUBTIDY_PORT:-8765}"
UNIT="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/subtidy.service"
say() { printf '\033[1m== %s\033[0m\n' "$*"; }

latest_version() {
  if command -v gh >/dev/null 2>&1; then
    gh release view --repo "$REPO" --json tagName --jq .tagName 2>/dev/null || true
  fi
}

install_wheel() {
  local version="${1:-${SUBTIDY_VERSION:-$(latest_version)}}"
  version="${version:-$DEFAULT_VERSION}"
  local num="${version#v}"
  local wheel="subtidy-${num}-py3-none-any.whl"
  local url="https://github.com/${REPO}/releases/download/${version}/${wheel}"

  if command -v gh >/dev/null 2>&1; then
    say "verifying ${version} checksum via the GitHub API"
    local tmp; tmp="$(mktemp -d)"
    gh release download "$version" --repo "$REPO" --pattern "$wheel" --pattern SHA256SUMS.txt --dir "$tmp" --clobber >/dev/null 2>&1 || true
    if [ -f "$tmp/$wheel" ] && [ -f "$tmp/SHA256SUMS.txt" ]; then
      (cd "$tmp" && grep " ${wheel}\$" SHA256SUMS.txt | sha256sum -c - >/dev/null) \
        || { echo "checksum mismatch for $wheel" >&2; rm -rf "$tmp"; exit 1; }
      say "installing verified $wheel"
      install_target="$tmp/$wheel"
    fi
  fi
  : "${install_target:=}"   # empty when gh was unavailable
  install_target="${install_target:-$url}"

  say "installing subtidy ${version}"
  if command -v uv >/dev/null 2>&1; then
    uv tool install --force "$install_target"
  elif command -v pipx >/dev/null 2>&1; then
    pipx install --force "$install_target"
  else
    python3 -m pip install --user --upgrade "$install_target"
  fi
  command -v subtidy >/dev/null 2>&1 || { echo "subtidy is not on PATH; add ~/.local/bin" >&2; exit 1; }
  say "installed: $(command -v subtidy) ($(subtidy --version))"
  cat <<NEXT

Next:
  subtidy doctor            # is this installation able to work?
  subtidy audit ~/media     # read-only inventory of what is wrong
  subtidy normalize ~/media --dry-run
NEXT
}

install_from_git() {
  local version="${SUBTIDY_VERSION:-$DEFAULT_VERSION}"
  local url="git+https://github.com/${REPO}.git@${version}"
  say "installing from git tag ${version}"
  if command -v uv >/dev/null 2>&1; then uv tool install --force "$url"
  elif command -v pipx >/dev/null 2>&1; then pipx install --force "$url"
  else python3 -m pip install --user --upgrade "$url"; fi
  say "installed: $(command -v subtidy) ($(subtidy --version))"
}

install_unit() {
  local root="${1:?usage: ./install.sh --systemd <library-root>}"
  command -v systemctl >/dev/null 2>&1 || { echo "systemctl not found; skipping the unit" >&2; return; }
  mkdir -p "$(dirname "$UNIT")"
  cat > "$UNIT" <<UNIT_EOF
[Unit]
Description=subtidy HTTP service (audit/normalize/verify over HTTP)
After=network-online.target

[Service]
Type=simple
ExecStart=$(command -v subtidy) serve --root $root --host 127.0.0.1 --port $PORT
Restart=on-failure
RestartSec=3

[Install]
WantedBy=default.target
UNIT_EOF
  systemctl --user daemon-reload
  systemctl --user enable --now subtidy.service
  say "service on http://127.0.0.1:$PORT  root=$root"
  echo "note: enable lingering so it survives logout: sudo loginctl enable-linger $(id -un)"
}

uninstall() {
  say "removing subtidy"
  systemctl --user disable --now subtidy.service 2>/dev/null || true
  rm -f "$UNIT"
  if command -v uv >/dev/null 2>&1; then uv tool uninstall subtidy 2>/dev/null || true
  elif command -v pipx >/dev/null 2>&1; then pipx uninstall subtidy 2>/dev/null || true
  else python3 -m pip uninstall -y subtidy 2>/dev/null || true; fi
}

case "${1:-}" in
  --uninstall) uninstall ;;
  --from-git)  install_from_git ;;
  --systemd)   install_wheel; shift || true; install_unit "${1:-}" ;;
  -h|--help)   sed -n '2,18p' "$0" | sed 's/^# \{0,1\}//' ;;
  "")          install_wheel ;;
  v*)          install_wheel "$1" ;;
  *)           sed -n '2,18p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac
