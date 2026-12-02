"""Review changes between two CSV exports."""

import argparse
import csv
import html
import json
import sys
from pathlib import Path

VERSION = "0.1.0"


class InputError(ValueError):
    """The input cannot be interpreted without guessing."""


def read_table(path, keys, delimiter, encoding):
    with path.open(encoding=encoding, newline="") as source:
        reader = csv.reader(source, delimiter=delimiter, strict=True)
        try:
            columns = next(reader, [])
            if not columns or any(not column for column in columns):
                raise InputError(f"{path}: expected a header with named columns")
            if len(set(columns)) != len(columns):
                raise InputError(f"{path}: header contains duplicate column names")
            missing_keys = [key for key in keys if key not in columns]
            if missing_keys:
                raise InputError(f"{path}: key columns missing: {', '.join(missing_keys)}")

            rows = {}
            first_lines = {}
            while True:
                line = reader.line_num + 1
                cells = next(reader, None)
                if cells is None:
                    break
                if len(cells) != len(columns):
                    raise InputError(
                        f"{path}:{line}: expected {len(columns)} fields, got {len(cells)}"
                    )
                row = dict(zip(columns, cells))
                identity = tuple(row[key] for key in keys)
                if any(value == "" for value in identity):
                    raise InputError(f"{path}:{line}: key contains an empty field")
                if identity in rows:
                    raise InputError(
                        f"{path}:{line}: duplicate key (first seen on line {first_lines[identity]})"
                    )
                rows[identity] = row
                first_lines[identity] = line
        except csv.Error as error:
            raise InputError(f"{path}:{reader.line_num}: {error}") from error
    return columns, rows


def compare(before, after, keys, ignored, summary_only):
    old_columns, old_rows = before
    new_columns, new_rows = after
    unknown = sorted(set(ignored) - set(old_columns) - set(new_columns))
    if unknown:
        raise InputError(f"ignored columns not found: {', '.join(unknown)}")
    old_names = set(old_columns) - set(ignored)
    new_names = set(new_columns) - set(ignored)
    common_columns = sorted((old_names & new_names) - set(keys))
    added = sorted(new_rows.keys() - old_rows.keys())
    removed = sorted(old_rows.keys() - new_rows.keys())

    changed = []
    changed_count = 0
    for identity in sorted(old_rows.keys() & new_rows.keys()):
        old_row, new_row = old_rows[identity], new_rows[identity]
        changed_values = {
            name: {"before": old_row[name], "after": new_row[name]}
            for name in common_columns
            if old_row[name] != new_row[name]
        }
        if changed_values:
            changed_count += 1
            if not summary_only:
                changed.append({"key": list(identity), "fields": changed_values})

    report = {
        "report_version": 1,
        "key_columns": keys,
        "columns": {"added": sorted(new_names - old_names), "removed": sorted(old_names - new_names)},
        "rows": {
            "before": len(old_rows),
            "after": len(new_rows),
            "added": len(added),
            "removed": len(removed),
            "changed": changed_count,
            "unchanged": len(old_rows) - len(removed) - changed_count,
        },
    }
    if not summary_only:
        report["details"] = {
            "added": [{"key": list(identity)} for identity in added],
            "removed": [{"key": list(identity)} for identity in removed],
            "changed": changed,
        }
    return report


def markdown_cell(value):
    literal = json.dumps(value, ensure_ascii=True)
    escaped = html.escape(literal).replace("|", "&#124;")
    return f"<code>{escaped}</code>"


def markdown(report):
    rows = report["rows"]
    lines = [
        "# CSV changes",
        "",
        "**Key** " + ", ".join(map(markdown_cell, report["key_columns"])),
        "",
        "| Before | After | Added | Removed | Changed | Unchanged |",
        "| ---: | ---: | ---: | ---: | ---: | ---: |",
        "| " + " | ".join(str(value) for value in rows.values()) + " |",
    ]
    for field, names in report["columns"].items():
        if names:
            lines.extend(["", f"**Columns {field}** " + ", ".join(map(markdown_cell, names))])
    details = report.get("details", {})
    for field in ("added", "removed"):
        if details.get(field):
            lines.extend(["", f"## Rows {field}", ""])
            lines.extend(f"- {markdown_cell(item['key'])}" for item in details[field])
    if details.get("changed"):
        lines.extend(["", "## Cells changed", "", "| Key | Column | Before | After |", "| --- | --- | --- | --- |"])
        for item in details["changed"]:
            for name, values in item["fields"].items():
                cells = (item["key"], name, values["before"], values["after"])
                lines.append("| " + " | ".join(map(markdown_cell, cells)) + " |")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path, help="original CSV export")
    parser.add_argument("after", type=Path, help="new CSV export")
    parser.add_argument("--key", action="append", required=True, help="identity column, repeat for a composite key")
    parser.add_argument("--ignore", action="append", default=[], help="column to omit, repeat as needed")
    parser.add_argument("--delimiter", default=",", help="field separator, use TAB for TSV")
    parser.add_argument("--encoding", default="utf-8-sig", help="encoding for both files (default: utf-8-sig)")
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown")
    parser.add_argument("--summary-only", action="store_true", help="omit identity and cell values from the report")
    parser.add_argument("--fail-on-change", action="store_true", help="exit 1 when the report has changes")
    parser.add_argument("--version", action="version", version=f"table-delta {VERSION}")
    args = parser.parse_args(argv)

    delimiter = "\t" if args.delimiter == "TAB" else args.delimiter
    if len(delimiter) != 1 or delimiter in ("\r", "\n", '"', "\0"):
        parser.error("--delimiter must be a single character other than a quote, newline or NUL")
    if len(set(args.key)) != len(args.key) or any(not key for key in args.key):
        parser.error("--key values must be unique column names")
    if set(args.key) & set(args.ignore):
        parser.error("key columns cannot be ignored")

    try:
        before = read_table(args.before, args.key, delimiter, args.encoding)
        after = read_table(args.after, args.key, delimiter, args.encoding)
        report = compare(before, after, args.key, args.ignore, args.summary_only)
    except (OSError, UnicodeError, LookupError, InputError) as error:
        print(f"table-delta: {error}", file=sys.stderr)
        return 2

    print(json.dumps(report, indent=2) if args.format == "json" else markdown(report))
    if args.fail_on_change:
        has_column_changes = any(report["columns"].values())
        has_row_changes = any(report["rows"][kind] for kind in ("added", "removed", "changed"))
        return int(has_column_changes or has_row_changes)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
