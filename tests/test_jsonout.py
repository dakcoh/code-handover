"""Compact JSON output stays valid JSON and keeps large file lists short."""

import json
import sys
import unittest

import support  # noqa: F401  (puts the plugin scripts on sys.path)
from jsonout import dump_json


class DumpTests(unittest.TestCase):
    def test_output_round_trips_and_puts_long_lists_one_item_per_line(self):
        value = {"short": [1, 2], "rows": [{"id": index, "text": "x" * 40} for index in range(5)], "nested": {"a": {"b": "y" * 120}}}
        text = dump_json(value)
        self.assertEqual(json.loads(text), value)
        self.assertGreaterEqual(text.count("\n"), 8)
        self.assertNotIn("  ", text.replace("x" * 40, "").replace("y" * 120, ""))

    def test_a_long_list_of_files_is_reported_by_directory(self):
        files = [f"app/pages/p{index}.vue" for index in range(120)] + ["README.md"]
        result = {"coverage": {"files_read": files, "bytes_read": 5, "skipped": {}}, "other": 1}
        report = json.loads(dump_json(result))["coverage"]
        self.assertNotIn("files_read", report)
        self.assertEqual((report["files_read_total"], report["bytes_read"]), (121, 5))
        self.assertEqual(report["files_read_by_directory"], {".": 1, "app/pages": 120})
        small = {"coverage": {"files_read": files[:20], "skipped": {}}}
        self.assertEqual(json.loads(dump_json(small)), small)


if __name__ == "__main__":
    unittest.main()
