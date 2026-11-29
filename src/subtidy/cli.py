"""subtidy — audit, normalise and verify subtitle libraries."""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path

from . import __version__, audit, normalize, verify, service


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="subtidy", description=__doc__)
    ap.add_argument("--version", action="version", version="subtidy " + __version__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("audit", help="classify files by pathology (read-only)")
    a.add_argument("paths", nargs="+")
    a.add_argument("--json", action="store_true")
    a.add_argument("--out")

    n = sub.add_parser("normalize", help="repair files in place (atomic, .orig backup)")
    n.add_argument("paths", nargs="+")
    n.add_argument("--dry-run", action="store_true")

    v = sub.add_parser("verify", help="check a translation against its source")
    v.add_argument("src"); v.add_argument("target")
    v.add_argument("--strict", action="store_true")
    v.add_argument("--json", action="store_true")

    s = sub.add_parser("serve", help="run the HTTP service")
    s.add_argument("--root", action="append", default=[], help="library root (repeatable)")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8765)

    args = ap.parse_args(argv)
    if args.cmd == "audit":
        rep = audit.audit_paths(args.paths)
        if args.out:
            Path(args.out).write_text(json.dumps(rep, indent=1) + "\n")
        if args.json or not sys.stdout.isatty():
            print(json.dumps({k: v for k, v in rep.items() if k != "reports"}, indent=1))
        else:
            print("files: %d, with issues: %d" % (rep["files"], rep["files_with_issues"]))
            for k, v in rep["issue_counts"].items():
                print("  %-18s %d" % (k, v))
        return 0 if rep["files_with_issues"] == 0 else 1
    if args.cmd == "normalize":
        res = normalize.normalize_paths(args.paths, dry_run=args.dry_run)
        print(json.dumps(res, indent=1))
        return 0
    if args.cmd == "verify":
        res = verify.verify(Path(args.src), Path(args.target), strict=args.strict)
        if args.json:
            print(json.dumps(res))
        else:
            print(("ok " if res["ok"] else "PROBLEM ") + res["target"])
            for p in res["structural"] + res["content"]:
                print("  -", p)
        return res["code"]
    if args.cmd == "serve":
        service.serve(args.root, args.host, args.port)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main())
