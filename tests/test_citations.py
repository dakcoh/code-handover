"""`save` shortens citations in the text, lists their full paths, and refuses those nobody could follow."""

import unittest

from support import WorkspaceTestCase, make_files
from citations import Citations, listed_files
from evidence_changes import SourceBlocks
from handover import save, snapshot

ORDER = "api/src/OrderService.java"
BACK = "[인수인계 첫 장으로](../index.md)\n"


def listing(*paths):
    return "\n\n## 인용한 파일\n\n본문에 파일명으로 적은 소스의 위치입니다.\n\n" + "".join(f"- `{p}`\n" for p in paths)


class CitationTests(WorkspaceTestCase):
    def setUp(self):
        super().setUp()
        make_files(self.root, [ORDER, "web/pages/[id].vue", "web/pages/index.vue", "shop/pages/index.vue",
                               "run.sh", "ops/run.sh"], b"one\ntwo\nthree\n")
        self.out = self.root / "docs/run"

    def save(self, body, **doc):
        return save(self.out, self.root, {"documents": {"index.md": {"body": body, **doc}}})

    def published(self, body):
        doc = {"previous": self.revision()} if self.out.exists() else {}
        self.save(body, **doc)
        return (self.out / "index.md").read_text(encoding="utf-8")

    def revision(self):
        return snapshot(self.out / "index.md")[0]["revision"]

    def refused(self, body):
        with self.assertRaises(ValueError) as caught:
            self.save(body)
        return str(caught.exception)

    def test_a_citation_is_published_as_a_file_name_with_its_path_at_the_end(self):
        self.assertEqual(self.published(f"취소합니다 (`{ORDER}:2`)."), "취소합니다 (`OrderService.java:2`)." + listing(ORDER))
        self.assertEqual(listed_files(self.published(f"`{ORDER}:3 cancel`, `{ORDER}:1-2`")), [ORDER])

    def test_any_form_that_fits_one_file_is_accepted(self):
        for cited in ("OrderService.java", "src/OrderService.java", "./" + ORDER, "api/.../OrderService.java",
                      "api/…/OrderService.java", ORDER):
            with self.subTest(cited):
                self.assertEqual(self.published(f"{cited.count('/')} `{cited}:2`").split(" ", 1)[1],
                                 "`OrderService.java:2`" + listing(ORDER))

    def test_citations_of_one_file_in_a_row_become_one(self):
        text = self.published(f"`{ORDER}:1`, `{ORDER}:2-3`, `{ORDER}:1` 그리고 `{ORDER}:2`")
        self.assertTrue(text.startswith("`OrderService.java:1,2-3` 그리고 `OrderService.java:2`"), text)

    def test_scattered_citations_move_to_the_end_of_the_paragraph_or_cell(self):
        text = self.published(f"- 취소하고 (`{ORDER}:1`), 알립니다 (`ops/run.sh:2`). 끝냅니다 (`{ORDER}:3`, `ops/run.sh:2`).\n\n"
                              f"| 취소 (`{ORDER}:1`) 뒤 알림 (`{ORDER}:2`) | 하나 (`{ORDER}:3`) |\n|---|---|\n")
        self.assertTrue(text.startswith(
            "- 취소하고, 알립니다. 끝냅니다. (`OrderService.java:1,3`, `ops/run.sh:2`)\n\n"
            "| 취소 뒤 알림 (`OrderService.java:1,2`) | 하나 (`OrderService.java:3`) |\n"), text)
        self.assertEqual(self.published(text), text)

    def test_names_keep_the_folder_when_the_file_name_alone_is_unclear(self):
        text = self.published("`web/pages/index.vue:1` `shop/pages/index.vue:1` `web/pages/[id].vue:1` `ops/run.sh:1`")
        self.assertTrue(text.startswith(
            "`web/pages/index.vue:1` `shop/pages/index.vue:1` `pages/[id].vue:1` `ops/run.sh:1`"), text)
        self.assertEqual(listed_files(text), ["web/pages/[id].vue"])

    def test_a_name_that_fits_several_files_is_refused_with_the_choices(self):
        self.assertEqual(self.refused("`pages/index.vue:1`"),
                         "index.md: pages/index.vue fits 2 files; write one of shop/pages/index.vue, web/pages/index.vue")
        self.assertFalse(self.out.exists())
        self.assertTrue(self.published("`web/.../index.vue:1`").startswith("`web/pages/index.vue:1`"))

    def test_a_file_every_module_has_is_named_with_its_module(self):
        paths = [f"{module}/src/main/resources/application.yml" for module in ("api", "batch")]
        make_files(self.root, paths, b"one\ntwo\n")
        text = self.published(f"`{paths[0]}:1`, `{paths[1]}:2`")
        self.assertTrue(text.startswith("`api/…/application.yml:1`, `batch/…/application.yml:2`"), text)
        self.assertEqual(listed_files(text), paths)
        self.assertEqual(self.published(text), text)

    def test_a_wrong_folder_is_refused_and_an_unknown_file_is_reported(self):
        self.assertEqual(self.refused("`service/src/OrderService.java:1`"),
                         f"index.md: service/src/OrderService.java is not in the source; the file of that name is {ORDER}")
        found = Citations(self.root, self.out, SourceBlocks(self.root)).unmatched(
            "`other/Elsewhere.java:3` `OrderService.java:1` `localhost:8080`")
        self.assertEqual(found, ["other/Elsewhere.java"])

    def test_files_without_an_extension_are_citations(self):
        make_files(self.root, ["docker/Dockerfile"], b"FROM a\nRUN b\n")
        self.assertIn("past the end", self.refused("`docker/Dockerfile:9`"))
        self.assertEqual(self.published("`docker/Dockerfile:2`"), "`Dockerfile:2`" + listing("docker/Dockerfile"))

    def test_a_line_past_the_end_is_refused(self):
        self.assertEqual(self.refused(f"`{ORDER}:2,90-95`"),
                         f"index.md: {ORDER}:95 is past the end of the file (3 lines)")
        self.assertIn("is past the end", self.refused("`OrderService.java:90`"))

    def test_text_that_is_not_a_source_citation_is_left_alone(self):
        body = ("`other-repo/Payment.java:10` `example.com:443` `mysql:8.0.42` `localhost:8080`\n"
                f"```text\n`OrderService.java:900` `{ORDER}:1`\n```\nOrderService.java:900\n")
        self.assertEqual(self.published(body), body)

    def test_a_published_note_can_be_saved_again_unchanged(self):
        text = self.published(f"`web/pages/index.vue:1` `{ORDER}:1,2`\n\n[인수인계 첫 장으로](index.md)\n")
        self.assertTrue(text.endswith("\n\n[인수인계 첫 장으로](index.md)\n"))
        self.assertEqual(text.count("인용한 파일"), 1)
        self.assertEqual(self.save(text)["written"], [])
        edited = self.published(text.replace("`pages", "고침 `pages"))
        self.assertEqual(edited, text.replace("`pages", "고침 `pages"))

    def test_a_note_whose_source_moved_stays_unchanged(self):
        self.save(f"`{ORDER}:3`")
        (self.root / ORDER).write_text("one\n")
        self.assertEqual(self.save(f"`{ORDER}:3`")["written"], [])
        (self.root / ORDER).unlink()
        self.assertEqual(self.save(f"`{ORDER}:3`")["written"], [])

    def test_notes_of_this_handover_are_not_source(self):
        self.save("`index.md:1` first")
        self.assertEqual(self.published("`index.md:1` second"), "`index.md:1` second")

    def test_many_problems_are_summarized(self):
        make_files(self.root, [f"{app}/F{n}.java" for n in range(25) for app in ("a", "b")], b"x\n")
        message = self.refused(" ".join(f"`F{n}.java:1`" for n in range(25)))
        self.assertEqual(len(message.splitlines()), 21)
        self.assertTrue(message.endswith("and 5 more"))

    def test_the_list_goes_before_the_return_link_and_after_the_text(self):
        body, problems = Citations(self.root, self.out, SourceBlocks(self.root)).readable(f"`{ORDER}:1`\n\n{BACK}")
        self.assertEqual((body, problems), ("`OrderService.java:1`" + listing(ORDER) + "\n" + BACK, []))


if __name__ == "__main__":
    unittest.main()
