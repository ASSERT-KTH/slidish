"""Command-line interface: ``slidish detect``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from ._config import ConfigError, load_config
from ._targets import expand_targets
from .detector import KNOWN, Finding, detect

__all__ = ["main", "build_parser"]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="slidish",
        description="Detect the design tells of Claude-made HTML slide decks.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    d = sub.add_parser("detect", help="report Claude-deck tells (exit 1 if any)")
    d.add_argument("path", help="HTML file, directory, or '-' for stdin")
    d.add_argument(
        "--config", default=".slidish.toml", help="per-rule config (default: ./.slidish.toml)"
    )
    d.add_argument("--human", dest="json", action="store_false", help="compiler-style output")
    d.add_argument("--json", dest="json", action="store_true", help="JSON output (default)")
    sub.add_parser("rules", help="list the rules with their defaults, as JSON")
    return parser


def _payload(f: Finding, path: str) -> dict[str, object]:
    return {
        "path": path,
        "line": f.line,
        "category": f.category,
        "rule": f.rule,
        "match": f.match,
        "message": f.message,
    }


def cmd_detect(args: argparse.Namespace) -> int:
    try:
        config = load_config(args.config, KNOWN)
    except ConfigError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    results: list[tuple[str, list[Finding]]] = []
    for target in expand_targets(args.path, config.exclude):
        try:
            html = sys.stdin.read() if target == "-" else Path(target).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as e:
            print(f"error: {target}: {e}", file=sys.stderr)
            return 2
        results.append((target, detect(html, config)))
    total = sum(len(f) for _, f in results)
    if total == 0:
        return 0
    if args.json:
        print(json.dumps([_payload(f, p) for p, fs in results for f in fs], indent=2))
    else:
        for p, fs in results:
            explained: set[str] = set()
            for f in fs:
                print(f"{p}:{f.line}: [{f.category}/{f.rule}] {f.match}")
                if f.rule not in explained:  # the advice once per rule and file
                    explained.add(f.rule)
                    print(f"    {f.message}")
        files = sum(1 for _, fs in results if fs)
        print(f"\n{total} finding(s) in {files} file(s)")
    return 1


def cmd_rules() -> int:
    from ._rules import RULES

    print(
        json.dumps(
            [
                {"rule": r.id, "category": r.category, "message": r.message, "params": r.defaults}
                for r in RULES
            ],
            indent=2,
        )
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "rules":
        return cmd_rules()
    return cmd_detect(args)


if __name__ == "__main__":
    raise SystemExit(main())
