"""subtidy — audit, normalise and verify subtitle libraries."""
from __future__ import annotations
import argparse, json, pathlib, sys
from pathlib import Path

from . import __version__, audit, normalize, split, verify, service
from .run import Lock


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="subtidy", description=__doc__)
    ap.add_argument("--version", action="version", version="subtidy " + __version__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    a = sub.add_parser("audit", help="classify files by pathology (read-only)")
    a.add_argument("paths", nargs="+")
    a.add_argument("--json", action="store_true")
    a.add_argument("--out")
    a.add_argument("--jobs", type=int, default=1, help="parallel readers (network mounts)")
    a.add_argument("--fail-on", type=int, default=0,
                   help="exit 1 only when more than N files have issues")

    n = sub.add_parser("normalize", help="repair files in place (atomic, .orig backup)")
    n.add_argument("paths", nargs="+")
    n.add_argument("--dry-run", action="store_true")
    n.add_argument("--jobs", type=int, default=1, help="parallel workers (network mounts)")
    n.add_argument("--journal", help="resume file: finished paths are skipped on the next run")
    n.add_argument("--lock", help="lock file so two runs cannot walk the same tree")

    v = sub.add_parser("verify", help="check a translation against its source")
    v.add_argument("src"); v.add_argument("target")
    v.add_argument("--strict", action="store_true")
    v.add_argument("--json", action="store_true")
    v.add_argument("--src-lang", default="auto", help="auto (detect) or an ISO code")
    v.add_argument("--tgt-lang", default="auto", help="auto (detect) or an ISO code")

    sp = sub.add_parser("split", help="split oversize files into parts a pipeline accepts")
    sp.add_argument("paths", nargs="+")
    sp.add_argument("--max-cues", type=int, default=2500)
    sp.add_argument("--dry-run", action="store_true")

    s = sub.add_parser("serve", help="run the HTTP service")
    s.add_argument("--root", action="append", default=[], help="library root (repeatable)")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8765)

    args = ap.parse_args(argv)
    if args.cmd == "audit":
        rep = audit.audit_paths(args.paths, jobs=args.jobs)
        if args.out:
            Path(args.out).write_text(json.dumps(rep, indent=1) + "\n")
        if args.json:
            print(json.dumps({k: v for k, v in rep.items() if k != "reports"}, indent=1))
        else:
            print("files: %d, with issues: %d" % (rep["files"], rep["files_with_issues"]))
            for k, v in rep["issue_counts"].items():
                print("  %-18s %d" % (k, v))
        return 0 if rep["files_with_issues"] <= args.fail_on else 1
    if args.cmd == "normalize":
        guard = Lock(pathlib.Path(args.lock)) if args.lock else None
        if guard is not None and not guard.acquire():
            print(json.dumps({"error": "another run holds the lock: %s" % args.lock}))
            return 1
        try:
            res = normalize.normalize_paths(args.paths, dry_run=args.dry_run, jobs=args.jobs,
                                            journal=pathlib.Path(args.journal) if args.journal else None)
        finally:
            if guard is not None:
                guard.release()
        print(json.dumps(res, indent=1))
        return 0
    if args.cmd == "split":
        res = split.split_paths(args.paths, max_cues=args.max_cues, dry_run=args.dry_run)
        print(json.dumps({k: v for k, v in res.items() if k != "results"}, indent=1))
        return 0
    if args.cmd == "verify":
        res = verify.verify(Path(args.src), Path(args.target), strict=args.strict,
                            src_lang=args.src_lang, tgt_lang=args.tgt_lang)
        if args.json:
            print(json.dumps(res))
        else:
            print(("ok " if res["ok"] else "PROBLEM ") + res["target"])
            for p in res["structural"] + res["content"]:
                print("  -", p)
        return res["code"]
    service.serve(args.root, args.host, args.port)
    return 0


if __name__ == "__main__":            # pragma: no cover - measured by test_module_entrypoint
    sys.exit(main())
