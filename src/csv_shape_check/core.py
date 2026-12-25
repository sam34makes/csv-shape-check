"""Read a contract and validate CSV records without retaining cell values."""

from __future__ import annotations

import csv
import json
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import TextIO

CONTRACT_VERSION = 1
DELIMITERS = (",", ";", "\t", "|")
FINDING_LIMIT = 20


class ContractError(ValueError):
    """A contract cannot be created or used."""


@dataclass(frozen=True)
class Contract:
    columns: tuple[str, ...]
    delimiter: str

    def to_dict(self) -> dict[str, object]:
        return {
            "version": CONTRACT_VERSION,
            "delimiter": self.delimiter,
            "columns": list(self.columns),
        }


def _header_problem(columns: Sequence[str]) -> str | None:
    if not columns:
        return "Expected a header in the first CSV record."
    positions: dict[str, int] = {}
    for index, name in enumerate(columns, start=1):
        if not name.strip():
            return f"Column {index} has an empty header."
        if name in positions:
            return f"Columns {positions[name]} and {index} have duplicate headers."
        positions[name] = index
    return None


def _unique_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ContractError("The contract contains a duplicate key.")
    return result


def _reject_nul(source: Iterable[str]) -> Iterator[str]:
    """Fail on NUL characters, which Python 3.11+ accepts and Python 3.10 rejects."""
    for line in source:
        if "\0" in line:
            raise csv.Error("line contains NUL")
        yield line


def read_contract(path: Path) -> Contract:
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique_keys)
    except (json.JSONDecodeError, RecursionError) as exc:
        raise ContractError("Expected a JSON object with version, delimiter, and columns.") from exc
    if not isinstance(data, dict) or data.keys() != {"version", "columns", "delimiter"}:
        raise ContractError("Expected a JSON object with version, delimiter, and columns.")
    if type(data["version"]) is not int or data["version"] != CONTRACT_VERSION:
        raise ContractError("Expected contract version 1.")
    delimiter = data["delimiter"]
    if not isinstance(delimiter, str) or delimiter not in DELIMITERS:
        raise ContractError("Expected a comma, semicolon, tab, or pipe delimiter.")
    columns = data["columns"]
    if not isinstance(columns, list) or not all(isinstance(name, str) for name in columns):
        raise ContractError("Expected columns to be a list of strings.")
    problem = _header_problem(columns)
    if problem:
        raise ContractError(problem)
    return Contract(tuple(columns), delimiter)


def snapshot(source: TextIO, delimiter: str | None = None) -> Contract:
    """Capture the first record as the schema. Leave subsequent records unread.

    Without a delimiter, use a comma unless another one would split the header further.
    """
    guessing = delimiter is None
    delimiter = delimiter or ","
    try:
        columns = next(csv.reader(_reject_nul(source), delimiter=delimiter, strict=True), [])
    except csv.Error as exc:
        raise ContractError("Could not parse the CSV header.") from exc
    problem = _header_problem(columns)
    if problem:
        raise ContractError(problem)
    if guessing and any(
        sum(name.count(other) for name in columns) >= len(columns) for other in DELIMITERS[1:]
    ):
        raise ContractError(
            "The header may use a semicolon, tab, or pipe delimiter. "
            "Pass --delimiter to choose one, or --delimiter comma to keep this header."
        )
    return Contract(tuple(columns), delimiter)


@dataclass(frozen=True)
class Finding:
    code: str
    message: str
    line: int | None = None


@dataclass
class Report:
    records_checked: int = 0
    error_count: int = 0
    findings: list[Finding] = field(default_factory=list)

    def add(self, code: str, message: str, line: int | None = None) -> None:
        self.error_count += 1
        if len(self.findings) < FINDING_LIMIT:
            self.findings.append(Finding(code, message, line))


def check(source: TextIO, contract: Contract) -> Report:
    """Check the header and count record widths, keeping at most 20 findings."""
    report = Report()
    reader = csv.reader(_reject_nul(source), delimiter=contract.delimiter, strict=True)
    start = 1
    try:
        header = next(reader, [])
        problem = _header_problem(header)
        width = len(contract.columns)
        if problem:
            report.add("invalid-header", problem, start)
        elif len(header) != width:
            report.add("header-width", f"Expected {width} columns but found {len(header)}.", start)
        elif tuple(header) != contract.columns:
            first_difference = next(
                i
                for i, (actual, expected) in enumerate(
                    zip(header, contract.columns, strict=True), 1
                )
                if actual != expected
            )
            report.add(
                "header-mismatch",
                f"Header differs from the contract starting at column {first_difference}.",
                start,
            )

        start = reader.line_num + 1
        for row in reader:
            report.records_checked += 1
            if len(row) != width:
                report.add(
                    "record-width",
                    f"Expected {width} fields but found {len(row)}.",
                    start,
                )
            start = reader.line_num + 1
    except csv.Error:
        report.add("csv-parse-error", "Could not parse this CSV record.", start)
    return report
