"""Command-line interface for nsp-table-clean."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .cleaner import clean_table, render_accessible_html_table, write_clean_csv, write_clean_json


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nsp-table-clean",
        description=(
            "100% offline messy CSV/TSV cleaner, encoding/BOM/delimiter fixer, ragged-row repairer, "
            "deduplicator, and WCAG accessible HTML/JSON table exporter."
        ),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("input", type=Path, help="Input CSV/TSV file.")
    parser.add_argument("--csv-out", type=Path, default=None, help="Write clean UTF-8 CSV output.")
    parser.add_argument("--json-out", type=Path, default=None, help="Write clean JSON records output.")
    parser.add_argument("--html-out", type=Path, default=None, help="Write WCAG accessible HTML table.")
    parser.add_argument("--delimiter", default=None, help="Override detected delimiter (e.g. ',' or ';').")
    parser.add_argument("--snake-headers", action="store_true", help="Normalize column headers to snake_case.")
    parser.add_argument("--keep-duplicates", action="store_true", help="Keep duplicate rows instead of deduplicating.")
    parser.add_argument("--require-cols", nargs="*", default=None, help="Require named columns to exist and be non-empty.")
    parser.add_argument("--fail-on-error", action="store_true", help="Exit with code 2 on schema/required-column errors.")
    parser.add_argument("--json", action="store_true", help="Print JSON summary to stdout.")
    return parser


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    args = _build_parser().parse_args(argv)
    if not args.input.is_file():
        print(f"Error: input file not found: {args.input}", file=sys.stderr)
        return 1

    res = clean_table(
        args.input.read_bytes(),
        delimiter=args.delimiter,
        snake_headers=args.snake_headers,
        dedupe=not args.keep_duplicates,
        require_cols=args.require_cols,
    )
    if args.csv_out and res["headers"]:
        write_clean_csv(args.csv_out, res["headers"], res["rows"])
    if args.json_out and res["headers"]:
        write_clean_json(args.json_out, res["headers"], res["rows"])
    if args.html_out and res["headers"]:
        args.html_out.parent.mkdir(parents=True, exist_ok=True)
        args.html_out.write_text(
            render_accessible_html_table(args.input.stem, res["headers"], res["rows"]),
            encoding="utf-8",
        )

    summary = {
        "file": args.input.name,
        "encoding_detected": res["encoding_detected"],
        "delimiter_detected": res["delimiter_detected"],
        "headers": res["headers"],
        "stats": res["stats"],
        "errors": res["errors"],
    }
    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        st = res["stats"]
        print(
            f"Table Clean: {args.input.name} ({res['encoding_detected']}, delim={res['delimiter_detected']!r}) | "
            f"rows {st['raw_rows']} -> {st['clean_rows']} (empty={st['empty_rows_dropped']}, "
            f"dupes={st['duplicates_removed']}, ragged_repaired={st['ragged_rows_repaired']})"
        )
        for err in res["errors"]:
            print(f"  [ERROR] {err}", file=sys.stderr)

    if args.fail_on_error and res["errors"]:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
