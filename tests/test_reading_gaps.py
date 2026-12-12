"""`gaps` shows the deciding code and operations that the author of a handover did not open."""

import json
import unittest

from support import WRITER, WorkspaceTestCase, run_cli
from document_render import plan_example

SERVICE = '''package shop;

class RecommendService {
    private final PriceScorer scorer;

    List<Item> recommend() {
        return scorer.rank(items);
    }
}
'''
SCORER = '''package shop;

class PriceScorer {
    // weight * 0.9 in a comment decides nothing
    private static final double PRICE_WEIGHT = 0.35;
    private static final double SALES_WEIGHT = 0.65;
    private static final int MAX_ITEMS = 30;

    double score(Item item) {
        double price = item.price() / item.average();
        double sales = Math.log(item.sales() + 1);
        return price * PRICE_WEIGHT + sales * SALES_WEIGHT;
    }
}
'''
PLAIN = '''package shop;

class PriceLabel {
    String text = "a - b * c 0.5";
    String show() { return text; }
}
'''


class ReadingGapTests(WorkspaceTestCase):
    def setUp(self):
        super().setUp()
        self.source, self.out = self.root / "project", self.root / "out"
        self.put("src/RecommendService.java", SERVICE)
        self.put("src/PriceScorer.java", SCORER)

    def put(self, name, text):
        path = self.source / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def gaps(self, text, *args):
        (self.out / "details").mkdir(parents=True, exist_ok=True)
        (self.out / "details/shop.md").write_text(text, encoding="utf-8")
        code, report, error = run_cli(WRITER, "--output", str(self.out), "gaps", "--root", str(self.source), *args)
        self.assertEqual(code, 0, (report, error))
        return report

    def test_the_calculation_behind_the_cited_code_is_listed_until_it_is_cited(self):
        report = self.gaps("점수로 정렬합니다. (`RecommendService.java:7`)")
        self.assertEqual([(row["path"], row["used_by"]) for row in report["unread"]],
                         [("src/PriceScorer.java", "src/RecommendService.java")])
        self.assertEqual(report["unread"][0]["lines"], ["5-12"])
        self.assertNotIn("named_in_notes", report["unread"][0])
        read = self.gaps("점수로 정렬합니다. (`RecommendService.java:7`) 식은 이렇습니다. (`PriceScorer.java:5-12`)")
        self.assertEqual((read["unread"], read["skimmed"]), ([], []))

    def test_a_file_the_note_only_names_is_marked(self):
        report = self.gaps("점수는 `PriceScorer`가 계산합니다. (`RecommendService.java:7`)")
        self.assertTrue(report["unread"][0]["named_in_notes"])

    def test_calculations_far_from_the_cited_lines_are_listed(self):
        self.put("src/PriceScorer.java", SCORER + "\n" * 20 + "".join(
            f"// {n}\nclass Extra{n} {{ double f(double v) {{ return v * 0.{n}5 + 1.5; }} }}\n" for n in range(1, 6)))
        report = self.gaps("`PriceScorer.java:5-12` `RecommendService.java:7`")
        self.assertEqual([row["path"] for row in report["skimmed"]], ["src/PriceScorer.java"])

    def test_strings_imports_and_tests_do_not_count_as_calculations(self):
        self.put("src/PriceLabel.java", PLAIN)
        self.put("src/PriceScorer.java", "import a.b.PRICE_WEIGHT;\nclass PriceScorer {}\n")
        self.put("src/test/java/PriceScorerTest.java", SCORER)
        self.put("src/RecommendService.java", SERVICE + "// PriceLabel\nclass Use { PriceLabel l; PriceScorerTest t; }\n")
        self.assertEqual(self.gaps("`RecommendService.java:7`")["unread"], [])

    def test_imported_modules_with_plain_names_are_followed(self):
        self.put("web/cart.js", "import { total } from './discount'\nexport const pay = () => total()\n")
        self.put("web/discount.js", "const RATE_BASE = 0.1\nconst RATE_EXTRA = 0.2\nconst RATE_MAX = 0.3\n"
                                    "export const total = (n) => n * RATE_BASE\n")
        self.put("web/other.js", "// discount\n")
        self.assertEqual([row["path"] for row in self.gaps("`cart.js:2`")["unread"]], ["web/discount.js"])
        self.assertEqual(self.gaps("`other.js:1`")["unread"], [])

    def test_queries_in_mapper_files_count_and_markup_numbers_do_not(self):
        self.put("src/ItemMapper.java", "interface ItemMapper {}\n")
        self.put("src/RecommendService.java", "class RecommendService { ItemMapper m; siteMap s; }\n")
        self.put("db/ItemMapper.xml", "<select>\n" + "SELECT SUM(price)\nORDER BY SUM(price)\nGROUP BY item\n" * 2
                 + "<!-- ORDER BY nothing -->\n</select>\n")
        self.put("web/siteMap.xml", "<priority>0.8</priority>\n" * 10)
        self.assertEqual([row["path"] for row in self.gaps("`RecommendService.java:1`")["unread"]], ["db/ItemMapper.xml"])

    def test_operations_are_listed_unless_a_note_mentions_or_cites_them(self):
        self.put("src/Account.java", "class Account {\n  long tokenVersion;\n}\n")
        self.put("src/Job.java", "class Job {\n  void purgeOrders() {}\n}\n")
        self.put("db/schema.sql", "-- retention is only a comment here\nCREATE TABLE a (b INT);\n")
        self.put(".github/workflows/deploy.yml", "on:\n  workflow_dispatch:\n# kubectl apply\n")
        self.put("openapi.yml", "description: token_version\n")
        operations = self.gaps("`RecommendService.java:7`")["operations"]
        self.assertEqual({topic: [row["path"] for row in rows] for topic, rows in operations.items()},
                         {"access": ["src/Account.java"], "deploy": [".github/workflows/deploy.yml"],
                          "retention": ["src/Job.java"]})
        covered = self.gaps("`RecommendService.java:7` `Account.java:1` `workflow_dispatch`로 배포하고 purgeOrders로 지웁니다.")
        self.assertEqual(covered["operations"], {})

    def test_lists_are_cut_but_counted(self):
        for number in range(8):
            self.put(f"src/Scorer{number}.java", SCORER.replace("PriceScorer", f"Scorer{number}"))
            self.put(f"src/Account{number}.java", f"class Account{number} {{ void revoke{number}() {{}} }}\n")
        self.put("src/RecommendService.java", "class A { " + " ".join(f"Scorer{n} s{n};" for n in range(8)) + " }\n")
        report = self.gaps("`RecommendService.java:1`", "--limit", "3")
        self.assertEqual((len(report["unread"]), report["unread_total"]), (3, 8))
        self.assertEqual((len(report["operations"]["access"]), report["operations"]["access_total"]), (5, 8))

    POLICY = """package shop;

class ExplorePolicy {
    // MAX_DAYS = 99 in a comment decides nothing
    private static final int MAX_DAYS = 3;
    private static final int MAX_RETRIES = 7;

    List<Item> find() {
        List<Item> items = load("SELECT /*+ MAX_EXECUTION_TIME(5000) */ * FROM item LIMIT 40");
        if (items.size() < 12) {
            items = findBestEffort();
        }
        return items;
    }
}
"""

    def test_limits_and_fallbacks_in_files_no_note_reaches_are_listed(self):
        self.put("src/service/ExplorePolicy.java", self.POLICY)
        self.put("src/test/java/ExplorePolicyTest.java", self.POLICY)
        self.put("db/migration/V1.sql", "CREATE TABLE a (b INT);\nDELETE FROM a WHERE b > 100 LIMIT 50;\n")
        rows = {row["path"]: row["rules"] for row in self.gaps("`RecommendService.java:7`")["rules"]}
        self.assertIn("src/service/ExplorePolicy.java", rows)
        self.assertFalse([path for path in rows if "test" in path or "migration" in path])
        listed = [int(rule.split(":")[0]) for rule in rows["src/service/ExplorePolicy.java"]]
        self.assertEqual(listed, [5, 9, 11])  # neighbouring lines are one rule
        cited = self.gaps("`RecommendService.java:7` `ExplorePolicy.java:5` `ExplorePolicy.java:9-11`")["rules"]
        self.assertNotIn("src/service/ExplorePolicy.java", [row["path"] for row in cited])

    def test_the_reading_list_needs_no_notes_and_an_unfinished_draft_is_accepted(self):
        self.put("src/service/ExplorePolicy.java", self.POLICY)
        code, report, error = run_cli(WRITER, "gaps", "--root", str(self.source))
        self.assertEqual(code, 0, error)
        self.assertIn("src/service/ExplorePolicy.java", [row["path"] for row in report["rules"]])
        draft = self.root / "draft"
        draft.mkdir()
        (draft / "index.md").write_text("`ExplorePolicy.java:5-11` `RecommendService.java:7-999`", encoding="utf-8")
        (draft / "gaps.json").write_text('{"src/PriceScorer.java": "점수 계산은 다루지 않기로 함"}', encoding="utf-8")
        code, report, error = run_cli(WRITER, "gaps", "--root", str(self.source), "--draft", str(draft))
        self.assertEqual((code, report["rules"], report["unread"]), (0, [], []), error)
        self.assertIn("past the end", report["broken_citations"][0])

    def test_numbers_the_cited_files_do_not_contain_are_listed(self):
        self.put("src/service/ExplorePolicy.java", self.POLICY + "// Duration.ofSeconds(7 * 24 * 3600)\n")
        good = ("3일, 40개까지 5초 안에 찾습니다. 7일 보관하며 12시 30분에 돕니다. 실패하면 503입니다. (`ExplorePolicy.java:5`)\n\n"
                "40건과 12건을 더한 52건입니다. (`ExplorePolicy.java:5`)\n\n인용이 없는 문장은 88개입니다.\n")
        self.assertEqual(self.gaps(good)["numbers"], [])
        rows = self.gaps("최대 400개를 보여 줍니다. (`ExplorePolicy.java:9`)")["numbers"]
        self.assertEqual([(row["numbers"], row["cited"]) for row in rows], [(["400개"], ["src/service/ExplorePolicy.java"])])

    def test_settings_nobody_reads_are_listed_and_marked_when_a_note_trusts_them(self):
        self.put("api/build.gradle", "dependencies { implementation project(':common') }\n")
        self.put("common/build.gradle", "\n")
        self.put("api/src/main/resources/application.yml", "shop:\n  size: 3\n")
        self.put("common/src/main/resources/application.yml", "shop:\n  days: 9\n")
        path = "common/src/main/resources/application.yml"
        rows = self.gaps("`RecommendService.java:7`")["settings"]
        self.assertEqual([(row["path"], "notes_cite_it" in row) for row in rows], [(path, False)])
        rows = self.gaps(f"`RecommendService.java:7` `{path}:2`")["settings"]
        self.assertEqual([(row["path"], row["notes_cite_it"]) for row in rows], [(path, True)])

    def test_python_docstrings_are_not_code_and_a_flat_project_is_not_cut_short(self):
        for number in range(6):
            self.put(f"app/job{number}.py", '"""Keeps MAX_DAYS = 99 rows, LIMIT 80."""\n'
                     'MAX_DAYS = 14  # RETRY_DAYS = 88\n\n\ndef run(db):\n    """LIMIT 70"""\n    text = f"AGE_LIMIT = 9 {db}"\n'
                     '    return db.query("SELECT a FROM b WHERE c > 20 LIMIT 50")\n')
        rows = self.gaps("`RecommendService.java:7`")["rules"]
        self.assertEqual(sorted(row["path"] for row in rows), [f"app/job{n}.py" for n in range(6)] + ["src/PriceScorer.java"])
        first = next(row for row in rows if row["path"] == "app/job0.py")
        self.assertEqual([rule.split(":")[0] for rule in first["rules"]], ["2", "8"])

    def test_unbacked_claims_about_failure_and_recovery_are_listed(self):
        text = ("# 상점\n\n점수를 만듭니다. (`RecommendService.java:7`)\n\n"
                "| 증상 | 실패하면 할 일 |\n|---|---|\n| 저장 실패 | 화면만 느려짐 |\n\n"
                "거절한 상품은 다시 승인할 수 있습니다.\n\n초기 계정은 없습니다. SQL은 빈 표만 만듭니다.\n\n"
                "The job cannot be undone by hand.\n\n"
                "실패하면 다시 시도합니다. (`RecommendService.java:7`)\n\n실패하면 [복구](recover.md)를 봅니다.\n\n"
                "복구할 수 있는지는 미확인입니다.\n\n되돌리려면 다음 순서로 합니다:\n")
        rows = self.gaps(text)["unbacked"]
        self.assertEqual([row["claims"] for row in rows], [["failure"], ["undo"], ["absence"], ["undo"]])
        self.assertEqual({row["path"] for row in rows}, {"상점"})

    def test_a_time_of_day_the_cited_files_do_not_set_is_listed(self):
        self.put("src/Job.java", 'class Job {\n  @Scheduled(cron = "0 30 4 * * *")\n  void run() {}\n}\n')
        self.assertEqual(self.gaps("매일 04:30에 실행합니다. (`Job.java:2`)")["numbers"], [])
        rows = self.gaps("매일 04:30에 실행합니다. (`Job.java:2`)\n\n04:30 작업이 만듭니다. (`PriceScorer.java:5`)")["numbers"]
        self.assertEqual([row["numbers"] for row in rows], [["04:30"]])

    def draft(self, text, reasons=None):
        folder = self.root / "draft"
        for name, key in (("index.md", "index.md"), ("details/shop.md", "details/<component>.md")):
            path = folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            lines = plan_example()["draft"][key]
            body = ["# 제목"] + [f"{heading}\n\n{text if n else '설명입니다.'}" for n, heading in enumerate(lines[1:])]
            path.write_text("\n\n".join(body) + ("\n\n[상점](details/shop.md)\n" if name == "index.md" else "\n"), encoding="utf-8")
        if reasons is not None:
            (folder / "gaps.json").write_text(json.dumps(reasons), encoding="utf-8")
        return run_cli(WRITER, "--output", str(self.out), "save", "--root", str(self.source), "--draft", str(folder))

    def test_a_first_delivery_waits_until_every_row_is_cited_or_explained(self):
        text = "정렬합니다. (`RecommendService.java:7`)"
        code, report, _ = self.draft(text)
        self.assertEqual((code, report["written"], [row["path"] for row in report["open_gaps"]][0]),
                         (1, [], "src/PriceScorer.java"))
        self.assertFalse(self.out.joinpath("index.md").exists())
        self.assertIn("why these are left out", self.draft(text, {"src/PriceScorer.java": "no"})[1]["error"])
        self.assertIn("maps a source path", self.draft(text, ["src/"])[1]["error"])
        code, report, error = self.draft(text, {"src/": "주문 흐름만 요청받아 점수 계산은 다루지 않음"})
        self.assertEqual(code, 0, (report, error))
        self.assertGreater(report["explained_gaps"], 0)
        # Refreshing a saved handover reports the list without stopping.
        (self.root / "draft/gaps.json").unlink()
        code, report, error = self.draft(text + " 고침")
        self.assertEqual(code, 0, (report, error))
        self.assertGreater(report["gaps"]["unread"], 0)

    def test_notes_without_citations_are_refused(self):
        self.out.mkdir()
        (self.out / "index.md").write_text("인용이 없습니다.\n", encoding="utf-8")
        code, report, _ = run_cli(WRITER, "--output", str(self.out), "gaps", "--root", str(self.source))
        self.assertEqual(code, 1)
        self.assertIn("No source citations", report["error"])

    def test_saving_a_note_shows_the_gaps(self):
        plan = self.root / "plan.json"
        plan.write_text(json.dumps({"documents": {
            "index.md": {"body": "[추천](details/shop.md)\n"},
            "details/shop.md": {"body": "정렬합니다. (`RecommendService.java:7`)\n\n[처음](../index.md)\n"}}}), encoding="utf-8")
        args = ("--output", str(self.out), "save", "--root", str(self.source), "--plan", str(plan))
        code, report, error = run_cli(WRITER, *args)
        self.assertEqual(code, 0, error)
        self.assertEqual(report["gaps"]["unread"], 1)
        self.assertNotIn("gaps", run_cli(WRITER, *args)[1])


if __name__ == "__main__":
    unittest.main()
