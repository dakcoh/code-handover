"""The document scorer and the drift mutation test, exercised on a handover built from web-orders."""

import shutil
import subprocess
import sys
import unittest

from support import BENCHMARKS, WRITER, WorkspaceTestCase, run_cli
from build_web_orders_handover import build

FIXTURE = BENCHMARKS / "web-orders"
KEY = BENCHMARKS / "answer-keys/web-orders.json"


class WebOrdersHandover(WorkspaceTestCase):
    def setUp(self):
        super().setUp()
        self.source, self.out = build(self.root / "build")


class DocumentScorerTests(WebOrdersHandover):
    def score(self):
        return run_cli(BENCHMARKS / "score_handover_docs.py", "--docs", str(self.out), "--root", str(self.source),
                       "--key", str(KEY), "--json")

    def test_a_correct_handover_passes_every_check(self):
        code, report, error = self.score()
        self.assertEqual(code, 0, (report, error))
        self.assertEqual(report["summary"]["required_met"], report["summary"]["required_total"])
        self.assertEqual(report["summary"]["citations"], 5 - 1)
        self.assertEqual(report["summary"]["tracked_claims"], 4)

    def test_wrong_citations_and_forbidden_conclusions_fail(self):
        note = self.out / "details/flows/cancel.md"
        text = note.read_text(encoding="utf-8")
        note.write_text(text.replace("mvc/OrderController.java:15", "mvc/OrderController.java:900")
                        + "\n`ui/Missing.jsx:1` 구현은 단일 구현이다.\n", encoding="utf-8")
        code, report, _ = self.score()
        self.assertEqual(code, 1)
        reasons = {item["reason"] for item in report["invalid_citations"]}
        self.assertEqual(reasons, {"line outside 1..25", "file not found"})
        self.assertEqual(report["summary"]["forbidden_violations"], 1)

    def test_a_missing_fact_fails(self):
        note = self.out / "details/flows/cancel.md"
        note.write_text(note.read_text(encoding="utf-8").replace("409", "오류"), encoding="utf-8")
        code, report, _ = self.score()
        self.assertEqual(code, 1)
        self.assertFalse(report["required"]["실패하면 409를 돌려준다"])

    def test_a_mistyped_folder_or_key_is_refused_instead_of_scored(self):
        scorer = BENCHMARKS / "score_handover_docs.py"
        broken_key = self.root / "broken.json"
        broken_key.write_text("[1, 2", encoding="utf-8")
        cases = {
            "no index.md in the handover folder": ("--docs", str(self.out / "typo"), "--root", str(self.source)),
            "--root is not a directory": ("--docs", str(self.out), "--root", str(self.source / "typo")),
            "cannot read the answer key": ("--docs", str(self.out), "--root", str(self.source),
                                           "--key", str(self.root / "missing.json")),
            "cannot read the answer key ": ("--docs", str(self.out), "--root", str(self.source),
                                            "--key", str(broken_key)),
        }
        for message, args in cases.items():
            with self.subTest(message):
                code, report, error = run_cli(scorer, *args)
                self.assertEqual((code, report), (2, None))
                self.assertIn(message.strip(), error)
                self.assertNotIn("Traceback", error)


class DriftMutationTests(WebOrdersHandover):
    def test_every_edit_inside_a_cited_span_is_found_and_nothing_else_is(self):
        code, report, error = run_cli(BENCHMARKS / "drift_mutation.py", "--docs", str(self.out),
                                      "--root", str(self.source))
        self.assertEqual(code, 0, (report, error))
        self.assertEqual((report["missed"], report["false_alarms"], report["outside_flagged"],
                          report["shift_misreported"]), ([], [], [], []))
        self.assertEqual(report["edits"], 7)
        self.assertEqual(report["shifts"], 4)

    def test_refuses_a_folder_outside_the_source_tree(self):
        elsewhere = self.root / "elsewhere"
        shutil.copytree(self.out, elsewhere)
        code, _, error = run_cli(BENCHMARKS / "drift_mutation.py", "--docs", str(elsewhere), "--root", str(self.source))
        self.assertEqual(code, 2)
        self.assertIn("error", error)


class DiscoverTests(WebOrdersHandover):
    def check(self, *flags):
        return run_cli(WRITER, "--output", str(self.out), "check", "--root", str(self.source), *flags)

    def test_a_new_route_is_listed_and_documented_ones_are_not(self):
        (self.source / "api").mkdir()
        (self.source / "api/refunds.py").write_text(
            '@app.post("/api/orders/{order_id}/refund")\ndef refund(order_id): ...\n'
            '@app.post("/api/orders/{id}/cancel")\ndef cancel(id): ...\n', encoding="utf-8")
        code, report, error = self.check("--discover", ".", "--strict")
        self.assertEqual(code, 0, error)
        entries = [item["entry"] for item in report["undocumented_routes"]["listed"]]
        self.assertIn("POST /api/orders/{order_id}/refund", entries)
        self.assertNotIn("POST /api/orders/{id}/cancel", entries)
        self.assertNotIn("POST /web/orders/:id/cancel", entries)

    def test_a_shorter_route_is_not_hidden_by_a_longer_documented_one(self):
        (self.source / "api").mkdir()
        (self.source / "api/orders.py").write_text(
            '@app.get("/api/orders")\ndef list_orders(): ...\n'
            '@app.get("/api/ord")\ndef typo(): ...\n', encoding="utf-8")
        _, report, error = self.check("--discover", "api")
        entries = [item["entry"] for item in report["undocumented_routes"]["listed"]]
        self.assertEqual(entries, ["GET /api/orders", "GET /api/ord"], error)

    def test_a_base_path_and_sub_paths_in_separate_cells_count_as_documented(self):
        (self.source / "api").mkdir()
        (self.source / "api/stock.py").write_text(
            '@app.get("/api/stock/{id}/lots")\ndef lots(id): ...\n'
            '@app.post("/api/stock/move")\ndef move(): ...\n'
            '@app.post("/api/stock/audit")\ndef audit(): ...\n', encoding="utf-8")
        note = self.out / "index.md"
        note.write_text(note.read_text(encoding="utf-8") + "\n| Stock | `/api/stock` | `/{id}/lots`, `POST /move` |\n"
                        "\n`/audit` is elsewhere.\n", encoding="utf-8")
        _, report, error = self.check("--discover", "api")
        entries = [item["entry"] for item in report["undocumented_routes"]["listed"]]
        self.assertEqual(entries, ["POST /api/stock/audit"], error)

    def test_github_notices_point_at_the_file_in_the_repository_not_below_the_source_root(self):
        repo = self.source.parent
        (self.source / "api").mkdir()
        (self.source / "api/refunds.py").write_text('@app.post("/api/refunds")\ndef refund(): ...\n',
                                                     encoding="utf-8")
        done = subprocess.run([sys.executable, "-B", str(WRITER), "--output", str(self.out), "check", "--root",
                               str(self.source), "--format", "github", "--discover", "api"],
                              capture_output=True, cwd=repo)
        notices = [line for line in done.stdout.decode("utf-8").splitlines() if line.startswith("::notice")]
        expected = (self.source / "api/refunds.py").relative_to(repo).as_posix().replace(":", "%3A")
        self.assertEqual(notices, [f"::notice file={expected},line=1::Registered POST /api/refunds is not "
                                   "mentioned in the checked handover notes"])

    def test_discovery_is_off_by_default(self):
        self.assertNotIn("undocumented_routes", self.check()[1])


class CompareTests(WebOrdersHandover):
    def test_a_good_run_and_a_degraded_copy_are_told_apart(self):
        worse = self.root / "worse"
        shutil.copytree(self.out, worse)
        note = worse / "details/flows/cancel.md"
        note.write_text(note.read_text(encoding="utf-8").replace("mvc/OrderController.java:15",
                                                                 "mvc/Nope.java:15").replace("409", "오류"),
                        encoding="utf-8")
        code, report, error = run_cli(BENCHMARKS / "ab_compare.py", "--root", str(self.source), "--with", str(self.out),
                                      "--without", str(worse), "--json")
        self.assertEqual(code, 0, error)
        self.assertTrue(report["with"]["passed"])
        self.assertFalse(report["without"]["passed"])
        self.assertEqual(report["without"]["summary"]["citations_invalid"], 1)
        table = subprocess.run([sys.executable, "-B", str(BENCHMARKS / "ab_compare.py"), "--root", str(self.source),
                                "--with", str(self.out), "--without", str(worse)], capture_output=True)
        self.assertEqual(table.returncode, 0)
        text = table.stdout.decode("utf-8")
        self.assertIn("with skill", text)
        self.assertIn("missing (without)", text)

    def test_a_mistyped_run_folder_is_refused_instead_of_compared(self):
        code, report, error = run_cli(BENCHMARKS / "ab_compare.py", "--root", str(self.source), "--with",
                                      str(self.out), "--without", str(self.root / "typo"))
        self.assertEqual((code, report), (2, None))
        self.assertIn("no index.md in the handover folder", error)


if __name__ == "__main__":
    unittest.main()
