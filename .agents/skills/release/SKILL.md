---
name: release
description: Cut a release — version, changelog, tag, publish workflow.
---

# Release

## 1. Preconditions

- `main` is green: tests + coverage gate pass locally and in CI.
- `README.md`, `AGENTS.md` and `.agents/` describe the code you are about to ship.
- Public-surface changes are listed (new flags, new patterns, changed exit codes).

## 2. Version

Bump in two places (they must match):

```bash
# pyproject.toml
version = "X.Y.Z"
# src/subtidy/__init__.py
__version__ = "X.Y.Z"
```

Semver: new command/pattern = minor; behaviour fix = patch; renamed/removed pattern or exit code =
major.

## 3. Verify locally

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
PYTHONPATH=src python3 -m coverage run -m unittest discover -s tests && python3 -m coverage report
PYTHONPATH=src python3 -m subtidy.cli --version
```

## 4. Commit, tag, push

```bash
git add -A && git commit -m "release: X.Y.Z — <one line>"
git tag -a vX.Y.Z -m "subtidy X.Y.Z"
git push origin main --tags
```

## 5. Publish

`.github/workflows/publish.yml` runs on a published release using PyPI trusted publishing
(environment `pypi`, no token in the repo). Create the GitHub release from the tag; the workflow builds
`sdist` + `wheel` and uploads.

## 6. After

- Confirm the CI run on the tag is green.
- Optionally install the new version in the homelab (`/opt/subtidy/lib`) — see the homelab runbook.
