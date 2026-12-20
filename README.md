# nsp-table-clean

**100% offline messy CSV/TSV cleaner, encoding/BOM/delimiter fixer, ragged-row repairer, deduplicator, and WCAG accessible HTML/JSON table exporter (MIT License, Python 3.10+ stdlib only).**

Built for nonprofits, food banks, journalists, teachers, students, and researchers who constantly wrestle with broken Excel/CSV exports (UTF-8 BOMs, Windows-1252 quotes, semicolons/tabs, blank lines, duplicate rows, and ragged columns) and want clean data without uploading private spreadsheets to online converters.

## Quick Start

```powershell
scoop bucket add northstarprime https://github.com/andrewwhitecog-tech/scoop-northstarprime
scoop install northstarprime/nsp-table-clean
```

```bash
table-clean ./messy_export.csv --snake-headers --csv-out clean.csv --json-out clean.json --html-out clean.html --require-cols name email --fail-on-error
```

## License

MIT — free to use, modify, share, and bundle everywhere.
