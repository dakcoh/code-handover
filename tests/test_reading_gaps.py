"""`gaps` shows the deciding code and operations that the author of a handover did not open."""

import json
import unittest

from support import WRITER, WorkspaceTestCase, run_cli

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
        self.assertEqual([row["path"] for row in report["gaps"]["unread"]], ["src/PriceScorer.java"])
        self.assertNotIn("gaps", run_cli(WRITER, *args)[1])


if __name__ == "__main__":
    unittest.main()
