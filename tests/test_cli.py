import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class CommandTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.contract = self.write(
            "contract.json", '{"version":1,"delimiter":",","columns":["id","note"]}'
        )

    def write(self, name, contents):
        path = self.root / name
        path.write_bytes(contents.encode("utf-8"))
        return path

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "csv_shape_check", *map(str, args)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )

    def audit(self, *paths):
        result = self.cli("check", self.contract, *paths, "--format", "json")
        return result, json.loads(result.stdout)

    def test_snapshot_round_trip_with_bom_tab_and_quoted_column(self):
        path = self.write("reference.csv", '\ufeff"id"\t"note, internal"\r\n1\tprivate-cell\r\n')
        result = self.cli("snapshot", path, "--delimiter", "tab")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            json.loads(result.stdout),
            {
                "version": 1,
                "delimiter": "\t",
                "columns": ["id", "note, internal"],
            },
        )
        self.assertNotIn("private-cell", result.stdout)
        self.contract = self.write("contract.json", result.stdout)
        result, report = self.audit(path)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(report["files"][0]["records_checked"], 1)

    def test_snapshot_rejects_duplicate_blank_and_missing_headers(self):
        for contents in ("col,col\n", "col,   \n", "", "\n", '"unterminated'):
            with self.subTest(contents=contents):
                path = self.write("reference.csv", contents)
                result = self.cli("snapshot", path)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertTrue(result.stderr)

    def test_quoted_multiline_record_and_two_bad_widths(self):
        path = self.write("incoming.csv", 'id,note\r\n1,"one,\r\ntwo"\r\n2\r\n3,x,y\r\n')
        result, report = self.audit(path)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(report["version"], 1)
        self.assertFalse(report["ok"])
        entry = report["files"][0]
        self.assertEqual(entry["records_checked"], 3)
        self.assertEqual(entry["error_count"], 2)
        self.assertEqual(
            [(item["code"], item["line"]) for item in entry["findings"]],
            [("record-width", 4), ("record-width", 5)],
        )

    def test_detects_reordered_renamed_and_missing_columns(self):
        for header, code in [
            ("note,id", "header-mismatch"),
            ("id,internal_name", "header-mismatch"),
            ("id", "header-width"),
        ]:
            with self.subTest(header=header):
                result, report = self.audit(self.write("incoming.csv", header + "\n"))
                self.assertEqual(result.returncode, 1)
                self.assertEqual(report["files"][0]["findings"][0]["code"], code)
                self.assertNotIn("internal_name", result.stdout)

    def test_parse_error_has_start_line_and_omits_cell_values(self):
        path = self.write("incoming.csv", 'id,note\n1,ok\n2,"PRIVATE_CONTENT\na\n')
        result, report = self.audit(path)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(report["files"][0]["records_checked"], 1)
        self.assertEqual(report["files"][0]["findings"][0]["line"], 3)
        self.assertEqual(report["files"][0]["findings"][0]["code"], "csv-parse-error")
        plain = self.cli("check", self.contract, path)
        self.assertIn("line 3: csv-parse-error", plain.stdout)
        for process in (result, plain):
            self.assertNotIn("PRIVATE_CONTENT", process.stdout + process.stderr)

    def test_limits_findings_but_counts_all_errors(self):
        path = self.write("incoming.csv", "id,note\n" + "PRIVATE_CONTENT\n" * 30)
        result, report = self.audit(path)
        self.assertEqual(result.returncode, 1)
        entry = report["files"][0]
        self.assertEqual(entry["error_count"], 30)
        self.assertEqual(entry["records_checked"], 30)
        self.assertEqual(len(entry["findings"]), 20)
        self.assertNotIn("PRIVATE_CONTENT", result.stdout)

    def test_checks_all_files_and_file_errors_take_precedence(self):
        good = self.write("good.csv", "id,note\n")
        bad = self.write("bad.csv", "id,note\n0\n")
        invalid = self.root / "invalid.csv"
        invalid.write_bytes(b"id,note\n\xff")
        result, report = self.audit(bad, invalid, self.root / "missing.csv", good)
        self.assertEqual(result.returncode, 2)
        self.assertEqual([entry["error_count"] for entry in report["files"]], [1, 1, 1, 0])
        self.assertEqual(report["files"][1]["findings"][0]["code"], "input-error")

    def test_invalid_contracts_use_stderr_and_exit_two(self):
        path = self.write("incoming.csv", "id,note\n")
        for invalid in [
            "secret text",
            '{"version":true,"delimiter":",","columns":["id"]}',
            '{"version":2,"delimiter":",","columns":["id"]}',
            '{"version":1,"delimiter":false,"columns":["id"]}',
            '{"version":1,"delimiter":",","columns":["id","id"]}',
            '{"version":1,"delimiter":",","columns":[null]}',
        ]:
            with self.subTest(invalid=invalid):
                self.contract = self.write("contract.json", invalid)
                result = self.cli("check", self.contract, path, "--format", "json")
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
                self.assertNotIn(invalid, result.stderr)
                self.assertIn("csv-shape:", result.stderr)


if __name__ == "__main__":
    unittest.main()
