"""Command line interface for MirrorMarshal."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from .core import compare_manifest, create_manifest, load_manifest, write_manifest


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mirrormarshal", description="Prove a restored directory matches a trusted SHA-256 snapshot.")
    commands = parser.add_subparsers(dest="command", required=True)
    snapshot = commands.add_parser("snapshot", help="create a portable manifest from a directory")
    snapshot.add_argument("root", type=Path)
    snapshot.add_argument("--output", "-o", type=Path, required=True)
    compare = commands.add_parser("compare", help="compare a directory against a saved manifest")
    compare.add_argument("manifest", type=Path)
    compare.add_argument("target", type=Path)
    compare.add_argument("--json", action="store_true", dest="json_output", help="emit the full JSON report")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "snapshot":
            manifest = create_manifest(args.root)
            write_manifest(manifest, args.output)
            print(f"Snapshot: {args.output}\nFiles and filesystem entries: {len(manifest['entries'])}\nRoot SHA-256: {manifest['root_hash']}")
            return 0
        report = compare_manifest(load_manifest(args.manifest), args.target)
    except (OSError, ValueError) as exc:
        print(f"mirrormarshal: {exc}", file=sys.stderr)
        return 2
    if args.json_output:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        summary = report["summary"]
        print(f"{'MATCH' if report['ok'] else 'MISMATCH'}: {summary['matched']} matched; {summary['missing']} missing; {summary['extra']} extra; {summary['changed']} changed")
        for item in report["differences"]:
            print(f"{item['status']:7} {item['path']}")
        print(f"Actual root SHA-256: {report['actual_root_hash']}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
