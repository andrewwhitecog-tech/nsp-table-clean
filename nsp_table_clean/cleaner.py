"""Pure-stdlib CSV/TSV encoding/delimiter detector, cleaner, schema checker, and exporter."""
from __future__ import annotations

import csv
import html
import io
import json
import re
from pathlib import Path
from typing import Any


def decode_bytes_safely(raw: bytes) -> tuple[str, str]:
    """Decode table bytes handling UTF-8 BOM, UTF-8, UTF-16, and Windows-1252/Latin-1 cleanly."""
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw[3:].decode("utf-8", errors="replace"), "utf-8-sig"
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", errors="replace"), "utf-16"
    try:
        return raw.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return raw.decode("cp1252", errors="replace"), "cp1252"


def detect_delimiter(sample: str) -> str:
    """Detect delimiter among comma, tab, semicolon, and pipe."""
    try:
        dialect = csv.Sniffer().sniff(sample[:4096], delimiters=",\t;|")
        return dialect.delimiter
    except csv.Error:
        first_line = next((ln for ln in sample.splitlines() if ln.strip()), "")
        counts = {d: first_line.count(d) for d in (",", "\t", ";", "|")}
        best = max(counts, key=lambda k: counts[k])
        return best if counts[best] > 0 else ","


def _to_snake(name: str, idx: int) -> str:
    s = re.sub(r"[^A-Za-z0-9]+", "_", name.strip().lower()).strip("_")
    return s or f"col_{idx + 1}"


def clean_table(
    raw: bytes,
    *,
    delimiter: str | None = None,
    snake_headers: bool = False,
    dedupe: bool = True,
    trim_whitespace: bool = True,
    require_cols: list[str] | None = None,
) -> dict[str, Any]:
    """Parse and clean a messy CSV/TSV byte payload into uniform headers + rows + audit stats."""
    text, encoding = decode_bytes_safely(raw)
    delim = delimiter or detect_delimiter(text)
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delim)

    raw_rows = list(reader)
    if not raw_rows:
        return {
            "encoding_detected": encoding,
            "delimiter_detected": delim,
            "headers": [],
            "rows": [],
            "stats": {
                "raw_rows": 0,
                "clean_rows": 0,
                "empty_rows_dropped": 0,
                "duplicates_removed": 0,
                "ragged_rows_repaired": 0,
                "missing_required_cells": 0,
            },
            "errors": ["Input table is empty."],
        }

    # Find first non-empty row as header
    start_idx = 0
    while start_idx < len(raw_rows) and not any(c.strip() for c in raw_rows[start_idx]):
        start_idx += 1
    if start_idx >= len(raw_rows):
        return {
            "encoding_detected": encoding,
            "delimiter_detected": delim,
            "headers": [],
            "rows": [],
            "stats": {"raw_rows": len(raw_rows), "clean_rows": 0, "empty_rows_dropped": len(raw_rows), "duplicates_removed": 0, "ragged_rows_repaired": 0, "missing_required_cells": 0},
            "errors": ["Input table contains only blank rows."],
        }

    raw_headers = raw_rows[start_idx]
    headers: list[str] = []
    seen_h: dict[str, int] = {}
    for idx, h in enumerate(raw_headers):
        h_clean = _to_snake(h, idx) if snake_headers else (h.strip() or f"col_{idx + 1}")
        if h_clean in seen_h:
            seen_h[h_clean] += 1
            h_clean = f"{h_clean}_{seen_h[h_clean]}"
        else:
            seen_h[h_clean] = 1
        headers.append(h_clean)

    col_count = len(headers)
    clean_rows: list[list[str]] = []
    seen_rows: set[tuple[str, ...]] = set()
    empty_dropped = start_idx
    dupes_removed = 0
    ragged_repaired = 0
    missing_req = 0
    errors: list[str] = []

    req_indices: list[tuple[str, int]] = []
    for col in (require_cols or []):
        if col not in headers:
            errors.append(f"Required column {col!r} not found in headers {headers}.")
        else:
            req_indices.append((col, headers.index(col)))

    for row in raw_rows[start_idx + 1 :]:
        cells = [re.sub(r"\s+", " ", c.strip()) if trim_whitespace else c for c in row]
        if not any(c.strip() for c in cells):
            empty_dropped += 1
            continue
        if len(cells) < col_count:
            cells.extend([""] * (col_count - len(cells)))
            ragged_repaired += 1
        elif len(cells) > col_count:
            # Merge overflow safely into final column rather than silently dropping data
            overflow = " | ".join(c for c in cells[col_count - 1 :] if c)
            cells = cells[: col_count - 1] + [overflow]
            ragged_repaired += 1

        tup = tuple(cells)
        if dedupe and tup in seen_rows:
            dupes_removed += 1
            continue
        seen_rows.add(tup)

        for col_name, ci in req_indices:
            if not cells[ci].strip():
                missing_req += 1

        clean_rows.append(cells)

    if missing_req > 0:
        errors.append(f"{missing_req} required cell(s) are empty across required columns.")

    return {
        "encoding_detected": encoding,
        "delimiter_detected": delim,
        "headers": headers,
        "rows": clean_rows,
        "stats": {
            "raw_rows": max(0, len(raw_rows) - start_idx - 1),
            "clean_rows": len(clean_rows),
            "empty_rows_dropped": empty_dropped,
            "duplicates_removed": dupes_removed,
            "ragged_rows_repaired": ragged_repaired,
            "missing_required_cells": missing_req,
        },
        "errors": errors,
    }


def write_clean_csv(path: Path, headers: list[str], rows: list[list[str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(headers)
        w.writerows(rows)


def write_clean_json(path: Path, headers: list[str], rows: list[list[str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    records = [dict(zip(headers, r)) for r in rows]
    path.write_text(json.dumps(records, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def render_accessible_html_table(title: str, headers: list[str], rows: list[list[str]]) -> str:
    ths = "".join(f"<th scope='col'>{html.escape(h)}</th>" for h in headers)
    trs = "".join(
        "<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in r) + "</tr>"
        for r in rows
    )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<style>
  body {{ font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; margin: 2rem auto; max-width: 1080px; padding: 0 1rem; color: #111827; }}
  .wrap {{ overflow-x: auto; border: 1px solid #d1d5db; border-radius: 8px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 0.92rem; }}
  caption {{ text-align: left; font-weight: 700; padding: 0.75rem; background: #f9fafb; border-bottom: 1px solid #e5e7eb; }}
  th, td {{ border-bottom: 1px solid #e5e7eb; padding: 0.5rem 0.65rem; text-align: left; }}
  th {{ background: #f3f4f6; }}
  tbody tr:nth-child(even) {{ background: #fafafa; }}
</style>
</head>
<body>
<div class="wrap">
<table>
  <caption>{html.escape(title)} ({len(rows)} rows)</caption>
  <thead><tr>{ths}</tr></thead>
  <tbody>{trs}</tbody>
</table>
</div>
</body>
</html>
"""
