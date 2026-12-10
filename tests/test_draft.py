"""`save --draft` publishes a folder of Markdown notes, and `validate` points at lines that are hard to read."""

import json
import unittest

from support import WRITER, WorkspaceTestCase, make_files, run_cli
from document_render import dense_lines

FLOW = "details/flows/cancel.md"
HEADINGS = {
    "index.md": ["프로젝트 개요", "주요 업무와 사용자 결과", "전체 구성", "기술 구성과 버전",
                 "구성 요소별 읽기 순서", "첫 확인 항목", "확인 범위"],
    FLOW: ["업무 결과", "입력과 조건", "요청과 데이터 흐름", "실패와 복구", "코드 근거", "확인 범위"],
}


class DraftTests(WorkspaceTestCase):
    def setUp(self):
        super().setUp()
        self.source = self.root / "project"
        make_files(self.source, ["api/src/OrderService.java"], b"class OrderService {\n  cancel();\n}\n")
        self.draft, self.out = self.root / "draft", self.root / "out"
        self.write("index.md")
        self.write(FLOW)
        self.claim("  cancel();")

    def write(self, name, headings=None, text="주문을 취소합니다."):
        path = self.draft / name
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = ["# 주문 인수인계"]
        for heading in headings or HEADINGS[name]:
            body = f"[취소]({FLOW})" if heading == "구성 요소별 읽기 순서" else text
            lines += ["", f"## {heading}", "", body]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    def claim(self, line):
        (self.draft / "claims.json").write_text(json.dumps({FLOW: {"취소": [
            {"path": "api/src/OrderService.java", "line": 2, "text": line}]}}, ensure_ascii=False), encoding="utf-8")

    def save(self, *args):
        return run_cli(WRITER, "--output", str(self.out), "save", "--root", str(self.source),
                       "--draft", str(self.draft), *args)

    def test_a_folder_of_notes_is_published_with_its_claims(self):
        self.write(FLOW, text="취소합니다 (`api/src/OrderService.java:2`).")
        code, report, error = self.save()
        self.assertEqual((code, report and report["written"]), (0, [FLOW, "index.md"]), error)
        note = (self.out / FLOW).read_text(encoding="utf-8")
        self.assertIn("취소합니다 (`OrderService.java:2`).", note)
        self.assertIn("- `api/src/OrderService.java`", note)
        self.assertIn("[인수인계 첫 장으로](../../index.md)", note)
        self.assertEqual(run_cli(WRITER, "--output", str(self.out), "check", "--root", str(self.source), "--strict")[0], 0)
        self.assertEqual(self.save()[1]["written"], [])

    def test_an_untouched_note_is_refreshed_and_an_edited_one_is_not(self):
        self.save()
        self.write(FLOW, text="주문과 결제를 취소합니다.")
        self.assertEqual(self.save()[1]["written"], [FLOW])
        (self.out / FLOW).write_text("손으로 고침\n", encoding="utf-8")
        code, report, _ = self.save()
        self.assertEqual((code, list(report["conflicts"])), (1, [FLOW]))
        self.assertEqual((self.out / FLOW).read_text(encoding="utf-8"), "손으로 고침\n")
        self.assertEqual(self.save("--replace", FLOW)[1]["written"], [FLOW])

    def test_a_published_note_works_as_the_next_draft(self):
        self.write(FLOW, text="취소합니다 (`OrderService.java:2`).")
        self.save()
        published = (self.out / FLOW).read_bytes()
        (self.draft / FLOW).write_bytes(published)
        self.assertEqual(self.save()[1]["written"], [])
        (self.draft / FLOW).write_bytes(published.replace("취소합니다".encode(), "되돌립니다".encode()))
        self.assertEqual(self.save()[1]["written"], [FLOW])
        self.assertEqual((self.out / FLOW).read_bytes(), published.replace("취소합니다".encode(), "되돌립니다".encode()))

    def test_text_before_the_first_heading_and_headings_in_code_are_kept(self):
        path = self.draft / FLOW
        path.write_text(path.read_text(encoding="utf-8").replace(
            "# 주문 인수인계\n", "# 주문 인수인계\n\n먼저 읽을 요약입니다.\n\n```text\n## 로그\n```\n", 1), encoding="utf-8")
        self.assertEqual(self.save()[0], 0)
        self.assertIn("## 업무 결과\n\n먼저 읽을 요약입니다.\n\n```text\n## 로그\n```\n\n주문을 취소합니다.",
                      (self.out / FLOW).read_text(encoding="utf-8"))

    def test_mistakes_are_explained_before_anything_is_written(self):
        def wrong_headings():
            self.write(FLOW, headings=HEADINGS[FLOW][:-1])

        def no_title():
            (self.draft / FLOW).write_text("## 업무 결과\n\n본문\n", encoding="utf-8")

        def unknown_note():
            (self.draft / "claims.json").write_text('{"details/other.md": {}}', encoding="utf-8")

        def bad_name():
            (self.draft / "My notes.md").write_text("# x\n", encoding="utf-8")

        def empty():
            for path in self.draft.rglob("*.md"):
                path.unlink()

        for change, message in ((wrong_headings, "use these ## headings in this order: 업무 결과 / 입력과 조건"),
                                (no_title, "start with one `# title` line"),
                                (unknown_note, "notes that are not in the draft: details/other.md"),
                                (bad_name, "Invalid note name: My notes.md"), (empty, "No Markdown notes")):
            with self.subTest(message):
                self.setUp()
                change()
                code, report, _ = self.save()
                self.assertEqual(code, 1)
                self.assertIn(message, report["error"])
                self.assertFalse(self.out.exists())

    def test_the_draft_stays_out_of_the_delivery_folder(self):
        self.out = self.root
        self.assertIn("outside the output folder", self.save()[1]["error"])

    def test_features_reads_the_draft(self):
        make_files(self.source, ["api/app.py"], b'@app.get("/refunds")\ndef refunds(): ...\n')
        args = ("features", "--root", str(self.source), "--draft", str(self.draft), "api")
        self.assertEqual(run_cli(WRITER, *args)[1]["draft_gaps"]["total"]["registrations"], 1)
        self.write(FLOW, text="`/refunds`로 환불합니다.")
        self.assertEqual(run_cli(WRITER, *args)[1]["draft_gaps"]["total"]["registrations"], 0)

    def test_a_reviewed_statement_still_matches_after_its_citations_moved(self):
        make_files(self.source, ["api/app.py"], b'@app.get("/refunds")\ndef refunds(): ...\n')
        statement = "환불하고 (`api/app.py:1`), 알립니다 (`api/app.py:2`)."
        self.write(FLOW, text=statement)
        self.assertEqual(self.save()[0], 0)
        self.assertIn("환불하고, 알립니다. (`app.py:1,2`)", (self.out / FLOW).read_text(encoding="utf-8"))
        review = self.root / "review.json"

        def invalid(text):
            review.write_text(json.dumps({"api/app.py#route:GET /refunds": {
                "status": "documented", "note": FLOW, "section": "업무 결과", "statement": text,
                "evidence": [{"path": "api/app.py", "line": 1, "text": '@app.get("/refunds")'}]}}), encoding="utf-8")
            return run_cli(WRITER, "--output", str(self.out), "features", "--root", str(self.source), "api",
                           "--review", str(review))[1]["feature_review"]["invalid"]

        self.assertEqual(invalid(statement), {})
        self.assertIn("Expected statement is missing", str(invalid("`api/app.py:1`")))

    def test_validate_lists_lines_that_are_hard_to_read_without_failing(self):
        self.write(FLOW, text="길게 " * 130)
        self.save()
        code, report, error = run_cli(WRITER, "--output", str(self.out), "validate")
        self.assertEqual(code, 0, error)
        self.assertEqual(list(report["hard_to_read"]), [FLOW])

    def test_only_prose_counts_as_hard_to_read(self):
        cited = " ".join(f"`F{n}.java:1`" for n in range(4))
        self.assertEqual(dense_lines(f"짧은 문장 {cited}"), ["line 1: 5 characters, 4 citations"])
        self.assertEqual(dense_lines("```text\n" + "x" * 400 + "\n```\n"), [])
        self.assertEqual(dense_lines("글\n\n## 인용한 파일\n\n" + cited), [])
        self.assertEqual(dense_lines("\n".join(["x" * 400] * 12))[-1], "and 2 more")


if __name__ == "__main__":
    unittest.main()
