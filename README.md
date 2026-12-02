# Table Delta

Turn two CSV exports into a reviewable Markdown change report. Table Delta matches rows by one or more key columns, then reports inserted rows, removed rows, changed cells, and column drift. It also exports JSON for CI.

Requires Python 3.10 or newer. From the repository directory, run the bundled inventory example.

```sh
python -m table_delta examples/before.csv examples/after.csv --key store --key sku
```

The demo reports one row added, one removed, one changed, one unchanged, and a new `aisle` column. The inventory identifiers include leading zeros.

```sh
python -m pip install .
table-delta before.csv after.csv --key sku --format json --fail-on-change
```

| Option | Use |
| --- | --- |
| `--key NAME` | Match exact cell text in the named column. Repeat for a composite key. |
| `--ignore NAME` | Exclude a column from the comparison. Repeat for timestamp or generated columns. |
| `--delimiter TAB` | Compare TSV files. A different one-character separator is also supported. |
| `--encoding NAME` | Change the encoding for both inputs. The default accepts UTF-8 with or without a BOM. |
| `--summary-only` | Publish overall counts and column names without including keys or cell values. |
| `--format json` | Emit a structured report with `report_version: 1`. |
| `--fail-on-change` | Return exit code `1` for a detected difference. Input errors return `2`. |

Column and row order do not affect the result. `001` differs from `1`, and spaces are preserved. Duplicate or empty keys, duplicate headers, and rows with the wrong number of fields raise an input error. Column additions and removals are listed once. Insertions and removals list keys, and updates include the changed common columns and their values. Both files are loaded into memory.

Review reports before sharing them. Full reports include identity keys and changed cell values. Column names are included in both report modes.

Run the tests with `python -m unittest discover -s tests`.
