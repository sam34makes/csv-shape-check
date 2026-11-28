# csv-shape-check

Catch a broken CSV export before it reaches your import job. Save the column
names from a known-good export as a JSON contract, then validate future files
against it locally or in CI.

CSV Shape Check detects missing, extra, renamed, or reordered columns, duplicate
and blank headers, rows with the wrong number of fields, and CSV parser errors.
The checker reports file paths, line numbers, and counts without echoing
headers or data cells.

## Quick start

Requires Python 3.10 or newer. Install from the repository in an active virtual environment.

```sh
git clone https://github.com/sam34makes/csv-shape-check.git
cd csv-shape-check
python -m pip install .
csv-shape check examples/orders.contract.json examples/orders.csv
csv-shape check examples/orders.contract.json examples/broken.csv
```

The broken example reports that lines 2 and 3 have the wrong number of fields.
To start using your own CSV export:

```sh
csv-shape snapshot known-good.csv > export.contract.json
csv-shape check export.contract.json monday.csv tuesday.csv --format json
```

Review the generated contract before committing it. It contains ordered header
names and the delimiter. Snapshot uses only the first CSV record to build the
contract. Run `check` on your reference file to verify its data rows too.

## Format and behavior

- UTF-8 supports an optional byte-order mark. Column names match exactly,
  including case, whitespace, and order.
- The delimiter defaults to comma. Use `snapshot --delimiter semicolon`,
  `tab`, or `pipe` for other exports. The checker uses the saved delimiter.
- Quoted separators and multiline quoted fields use Python's standard CSV
  dialect. Diagnostics point to the first physical line of a record. A blank
  line in the data is a zero-field record. A header-only file can pass.
- The checker counts every successfully parsed data record, including records
  with the wrong width. It reports the first 20 findings per file and counts
  the rest. If the CSV parser rejects a record, checking stops for that file.
- Cell types, ranges, uniqueness, and business rules are outside the contract.
  Python's built-in CSV field size limit applies.

Exit codes are **0** for a match, **1** for a mismatch or CSV parse failure, and
**2** for a usage, contract, or input file error. When checking multiple
files, a file error takes precedence over a mismatch.

JSON output uses report version 1. Each entry in `files` has `file`,
`records_checked`, `error_count`, and `findings`. Findings contain `code`,
`message`, and `line` (null when there is no known line). Usage and contract
errors are sent to stderr before any report is produced.

## Contribute

See [CONTRIBUTING.md](CONTRIBUTING.md) for local checks and how to report an
issue with a small synthetic CSV. Released under the [MIT license](LICENSE).
