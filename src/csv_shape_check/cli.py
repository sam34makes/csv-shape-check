"""Command-line entry point for csv-shape."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

from csv_shape_check.core import ContractError, Report, check, read_contract, snapshot

_DELIMITERS = {"comma": ",", "semicolon": ";", "tab": "\t", "pipe": "|"}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="csv-shape", description="Validate the columns and record widths of CSV exports."
    )
    subcommands = parser.add_subparsers(dest="command", required=True)
    capture = subcommands.add_parser("snapshot", help="write a JSON column contract to stdout")
    capture.add_argument("csv", type=Path, metavar="CSV")
    capture.add_argument("--delimiter", choices=_DELIMITERS, help="default: comma")
    audit = subcommands.add_parser("check", help="check CSV files against a saved contract")
    audit.add_argument("contract", type=Path, metavar="CONTRACT")
    audit.add_argument("files", type=Path, nargs="+", metavar="CSV")
    audit.add_argument("--format", choices=("text", "json"), default="text")
    return parser


def _input_error(message: str) -> int:
    print(f"csv-shape: {message}", file=sys.stderr)
    return 2


def _capture(path: Path, delimiter: str | None) -> int:
    try:
        with path.open(encoding="utf-8-sig", newline="") as source:
            contract = snapshot(source, delimiter)
    except ContractError as exc:
        return _input_error(str(exc))
    except (OSError, UnicodeError):
        return _input_error("Could not read the reference CSV as UTF-8.")
    print(json.dumps(contract.to_dict(), indent=2))
    return 0


def _show_text(label: str, report: Report) -> None:
    status = "FAIL" if report.error_count else "PASS"
    print(f"{label}: {status} ({report.records_checked} rows checked)")
    for finding in report.findings:
        location = f"line {finding.line}: " if finding.line is not None else ""
        print(f"  {location}{finding.code}: {finding.message}")
    omitted = report.error_count - len(report.findings)
    if omitted:
        print(f"  {omitted} additional findings omitted.")


def _audit(contract_path: Path, files: list[Path], output_format: str) -> int:
    try:
        contract = read_contract(contract_path)
    except ContractError as exc:
        return _input_error(str(exc))
    except (OSError, UnicodeError):
        return _input_error("Could not read the contract as UTF-8.")

    results = []
    exit_code = 0
    for path in files:
        try:
            with path.open(encoding="utf-8-sig", newline="") as source:
                report = check(source, contract)
        except (OSError, UnicodeError):
            report = Report()
            report.add("input-error", "Could not read this CSV as UTF-8.")
            exit_code = 2
        if report.error_count:
            exit_code = max(exit_code, 1)
        label = str(path)
        if output_format == "json":
            results.append({"file": label, **asdict(report)})
        else:
            # Escape untrusted terminal characters in file names.
            _show_text(ascii(label), report)
    if output_format == "json":
        print(json.dumps({"version": 1, "ok": exit_code == 0, "files": results}, indent=2))
    return exit_code


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "snapshot":
        return _capture(args.csv, _DELIMITERS.get(args.delimiter))
    return _audit(args.contract, args.files, args.format)
