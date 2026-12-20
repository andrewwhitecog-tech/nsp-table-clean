"""Unit & end-to-end tests for nsp-table-clean."""
from __future__ import annotations

import json
from pathlib import Path

from nsp_table_clean.cleaner import clean_table
from nsp_table_clean.cli import main


def test_bom_semicolon_ragged_dedupe_and_exports(tmp_path: Path):
    # UTF-8 BOM + semicolon delimiter + whitespace + empty row + duplicate + ragged row
    messy = (
        b"\xef\xbb\xbf"
        b"First Name ; City ; Notes\r\n"
        b"  Alice  ; Portland ; Volunteer\r\n"
        b"  ;  ;  \r\n"
        b"Alice;Portland;Volunteer\r\n"
        b"Bob;Salem\r\n"
        b"Cara;Eugene;Lead;Extra Info\r\n"
    )
    src = tmp_path / "messy.csv"
    src.write_bytes(messy)

    csv_out = tmp_path / "clean.csv"
    json_out = tmp_path / "clean.json"
    html_out = tmp_path / "clean.html"

    rc = main([
        str(src),
        "--snake-headers",
        "--csv-out", str(csv_out),
        "--json-out", str(json_out),
        "--html-out", str(html_out),
        "--require-cols", "first_name", "city",
        "--fail-on-error",
    ])
    assert rc == 0
    recs = json.loads(json_out.read_text(encoding="utf-8"))
    assert len(recs) == 3
    assert recs[0] == {"first_name": "Alice", "city": "Portland", "notes": "Volunteer"}
    assert recs[1] == {"first_name": "Bob", "city": "Salem", "notes": ""}
    assert recs[2]["notes"] == "Lead | Extra Info"
    assert "<th scope='col'>first_name</th>" in html_out.read_text(encoding="utf-8")


def test_missing_required_cell_fails_closed():
    res = clean_table(b"name,email\nAlice,a@example.com\nBob,\n", require_cols=["name", "email"])
    assert res["stats"]["missing_required_cells"] == 1
    assert res["errors"]
