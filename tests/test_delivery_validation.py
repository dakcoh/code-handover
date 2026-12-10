"""`handover.py validate` checks a published folder using only the folder."""

import unittest

from support import WorkspaceTestCase
from handover import save, validate_delivery

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 16
SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"/>'


class ValidateDeliveryTests(WorkspaceTestCase):
    def folder(self, **files):
        for name, content in files.items():
            path = self.root / name.replace("__", "/")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
        return self.root

    def issues(self, **files):
        return validate_delivery(self.folder(**files))["delivery_issues"]

    def test_a_complete_delivery_has_no_issues(self):
        report = validate_delivery(self.folder(
            **{"index.md": "# 첫 장\n[흐름](details/flow.md#주문-취소)\n![그림](details/assets/a.svg)\n![표](details/assets/b.png)",
               "details__flow.md": "# 주문 취소\n[첫 장](../index.md)",
               "details__assets__a.svg": SVG, "details__assets__b.png": PNG}))
        self.assertEqual(report["delivery_issues"], {})
        self.assertEqual(report["notes_checked"], ["index.md", "details/flow.md"])
        self.assertEqual(report["images_checked"], 2)

    def test_broken_links_unknown_headings_and_missing_return_links_are_named(self):
        found = self.issues(**{"index.md": "[없음](details/missing.md)\n[절](details/flow.md#nope)",
                               "details__flow.md": "# 흐름\n"})
        text = found["index.md"].replace("\\", "/")
        self.assertIn("Broken file link in index.md: details/missing.md", text)
        self.assertIn("Unknown heading in index.md: details/flow.md#nope", text)
        self.assertEqual(found["details/flow.md"], "Missing return link to index.md")

    def test_bad_images_are_reported_by_their_own_path(self):
        found = self.issues(**{"index.md": "![a](assets/a.png) ![b](assets/b.svg) ![c](assets/c.svg)",
                               "assets__a.png": b"not a png at all", "assets__b.svg": "<html/>",
                               "assets__c.svg": "<svg"})
        self.assertEqual(found["assets/a.png"], "Invalid PNG signature")
        self.assertEqual(found["assets/b.svg"], "Expected an SVG root element")
        self.assertIn("assets/c.svg", found)

    def test_a_code_block_that_never_closes_is_reported_and_not_saved(self):
        body = "# 첫 장\n\n```sh\nrun\n\n나머지 설명\n"
        self.assertEqual(self.issues(**{"index.md": body}),
                         {"index.md": "Code block is never closed in index.md:3"})
        with self.assertRaisesRegex(ValueError, "never closed"):
            save(self.root / "out", self.root, {"documents": {"index.md": {"body": body}}})
        for closed in ("```\na\n```", "~~~\n```\n~~~", "````\n```\n````", "```a```", "``` js\nx\n  ```  "):
            with self.subTest(closed):
                self.assertEqual(self.issues(**{"index.md": closed}), {})

    def test_mermaid_labels_with_bare_parentheses_are_reported(self):
        def chart(line, kind="flowchart LR", language="mermaid"):
            return self.issues(**{"index.md": f"```{language}\n{kind}\n  {line}\n```\n"})

        for broken in ("A[API (Spring)] --> B", "A{allowed (yes)?}", "A -->|call (POST)| B", "A[[job (daily)]]"):
            with self.subTest(broken):
                self.assertIn("index.md:3", chart(broken)["index.md"])
        for drawn in ('A["API (Spring)"] --> B', "A[(database)]", "A([start]) --> B(next)", "A --> B %% note [x (y)]",
                      "A -->|x| B(y) -->|z| C", 'A -->|"call (POST)"| B'):
            with self.subTest(drawn):
                self.assertEqual(chart(drawn), {})
        self.assertEqual(chart("A->>B: [x (y)]", "sequenceDiagram"), {})
        self.assertEqual(chart("list[f(x)]", "flowchart", "text"), {})

    def test_a_missing_index_is_reported_instead_of_crashing(self):
        found = validate_delivery(self.root)["delivery_issues"]
        self.assertIn("index.md", found)

    def test_links_that_leave_the_folder_are_not_followed(self):
        outside = self.root / "outside.md"
        outside.write_text("# secret\n", encoding="utf-8")
        folder = self.root / "run"
        folder.mkdir()
        (folder / "index.md").write_text("[밖](../outside.md)", encoding="utf-8")
        found = validate_delivery(folder)
        self.assertEqual(found["notes_checked"], ["index.md"])
        self.assertTrue(found["delivery_issues"])


if __name__ == "__main__":
    unittest.main()
