"""`save` refuses a `path:line` citation that a reader could not follow from the source root."""

import unittest

from support import WorkspaceTestCase, make_files
from handover import save


class CitationTests(WorkspaceTestCase):
    def setUp(self):
        super().setUp()
        make_files(self.root, ["api/src/OrderService.java", "web/pages/[id].vue", "web/pages/index.vue",
                               "shop/pages/index.vue"], b"one\ntwo\nthree\n")
        self.out = self.root / "docs/run"

    def save(self, body, **doc):
        return save(self.out, self.root, {"documents": {"index.md": {"body": body, **doc}}})

    def refused(self, body):
        with self.assertRaises(ValueError) as caught:
            self.save(body)
        return str(caught.exception)

    def test_full_paths_are_accepted(self):
        for body in ("`api/src/OrderService.java:2`", "`web/pages/[id].vue:1-3,2`", "`api/src/OrderService.java:3 save`"):
            with self.subTest(body):
                doc = {} if not self.out.exists() else {"previous": self.revision()}
                self.assertEqual(self.save(body, **doc)["written"], ["index.md"])

    def revision(self):
        from handover import snapshot
        return snapshot(self.out / "index.md")[0]["revision"]

    def test_a_shortened_path_is_refused_with_the_full_one(self):
        full = "api/src/OrderService.java"
        for cited in ("OrderService.java", "src/OrderService.java", "api/.../OrderService.java", "./" + full,
                      "api/…/OrderService.java"):
            with self.subTest(cited):
                self.assertEqual(self.refused(f"`{cited}:2`"),
                                 f"index.md: {cited} is not a path from the source root; use {full}")
        self.assertFalse(self.out.exists())

    def test_an_ambiguous_name_says_there_are_others(self):
        self.assertIn("use shop/pages/index.vue (or 1 other)", self.refused("`pages/index.vue:1`"))

    def test_a_line_past_the_end_is_refused(self):
        self.assertIn("api/src/OrderService.java:90 is past the end of the file",
                      self.refused("`api/src/OrderService.java:2,90-95`").replace(":95", ":90"))

    def test_text_that_is_not_a_source_citation_is_left_alone(self):
        self.save("`other-repo/Payment.java:10` `example.com:443` `mysql:8.0.42` `localhost:8080`\n"
                  "```text\n`OrderService.java:900`\n```\nOrderService.java:900\n")

    def test_earlier_handovers_are_not_suggested_and_unchanged_notes_are_not_rechecked(self):
        self.save("`api/src/OrderService.java:3`")
        (self.root / "api/src/OrderService.java").write_text("one\n")
        self.assertEqual(self.save("`api/src/OrderService.java:3`")["written"], [])
        self.save("`index.md:1` first", previous=self.revision())

    def test_many_problems_are_summarized(self):
        make_files(self.root, [f"lib/F{n}.java" for n in range(25)], b"x\n")
        message = self.refused(" ".join(f"`F{n}.java:1`" for n in range(25)))
        self.assertEqual(len(message.splitlines()), 21)
        self.assertTrue(message.endswith("and 5 more"))


if __name__ == "__main__":
    unittest.main()
