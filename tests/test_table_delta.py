import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class TableDeltaTests(unittest.TestCase):
    def run_cli(self, before, after, *args):
        with tempfile.TemporaryDirectory() as directory:
            paths = [Path(directory) / filename for filename in ("before.csv", "after.csv")]
            for path, contents in zip(paths, (before, after)):
                path.write_bytes(contents.encode("utf-8"))
            return subprocess.run(
                [sys.executable, "-m", "table_delta", *map(str, paths), *args],
                capture_output=True,
                text=True,
                check=False,
            )

    def test_composite_keys_reordered_headers_and_string_values(self):
        result = self.run_cli(
            '\ufeffstore,sku,value\nwest,01,"alpha\nbeta"\nwest,1,same\n',
            "sku,store,new,value\n1,west,x,same\n01,west,y,001\n",
            "--key", "store", "--key", "sku", "--format", "json", "--fail-on-change",
        )
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["columns"], {"added": ["new"], "removed": []})
        self.assertEqual(report["rows"]["changed"], 1)
        self.assertEqual(report["details"]["changed"], [
            {"key": ["west", "01"], "fields": {"value": {"before": "alpha\nbeta", "after": "001"}}},
        ])

    def test_summary_counts_exclude_ignored_columns_and_values(self):
        result = self.run_cli(
            "id\tignored\nprivate-old\ta\nkeep\tb\n", "id\tignored\nkeep\tc\nprivate-new\td\n",
            "--key", "id", "--ignore", "ignored", "--delimiter", "TAB", "--summary-only",
            "--format", "json",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("private", result.stdout)
        report = json.loads(result.stdout)
        self.assertNotIn("details", report)
        self.assertEqual(report["rows"], {"before": 2, "after": 2, "added": 1, "removed": 1, "changed": 0, "unchanged": 1})

    def test_duplicate_keys_report_both_physical_lines(self):
        text = 'id,value\na,"two\nlines"\na,repeated\n'
        result = self.run_cli(text, text, "--key", "id")
        self.assertEqual(result.returncode, 2)
        self.assertIn(":4: duplicate key (first seen on line 2)", result.stderr)

    def test_wrong_width_and_missing_keys_are_errors(self):
        for before, message in (("id,value\na\n", "expected 2 fields"), ("x,value\na,b\n", "key columns missing")):
            with self.subTest(before=before):
                result = self.run_cli(before, "id,value\na,b\n", "--key", "id")
                self.assertEqual(result.returncode, 2)
                self.assertIn(message, result.stderr)

    def test_markdown_escapes_values(self):
        result = self.run_cli("id,notes\na,old\n", "id,notes\na,<tag>|cell\n", "--key", "id")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("&lt;tag&gt;&#124;cell", result.stdout)
