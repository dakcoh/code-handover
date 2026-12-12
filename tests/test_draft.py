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


class DraftWorkspace(WorkspaceTestCase):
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


class DraftTests(DraftWorkspace):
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

    def test_a_published_note_keeps_its_short_names_in_another_folder(self):
        make_files(self.source, ["web/src/OrderService.java"], b"one\n")
        self.write(FLOW, text="취소합니다 (`api/src/OrderService.java:2`).")
        self.save()
        published = (self.out / FLOW).read_bytes()
        (self.draft / FLOW).write_bytes(published)
        self.out = self.root / "second"
        code, _, error = self.save()
        self.assertEqual(code, 0, error)
        self.assertEqual((self.out / FLOW).read_bytes(), published)

    def test_text_before_the_first_heading_and_headings_in_code_are_kept(self):
        path = self.draft / FLOW
        path.write_text(path.read_text(encoding="utf-8").replace(
            "# 주문 인수인계\n", "# 주문 인수인계\n\n먼저 읽을 요약입니다.\n\n```text\n## 로그\n```\n", 1), encoding="utf-8")
        self.assertEqual(self.save()[0], 0)
        self.assertIn("## 업무 결과\n\n먼저 읽을 요약입니다.\n\n```text\n## 로그\n```\n\n주문을 취소합니다.",
                      (self.out / FLOW).read_text(encoding="utf-8"))

    def test_a_way_back_above_the_first_heading_is_left_to_the_writer(self):
        path = self.draft / FLOW
        path.write_text(path.read_text(encoding="utf-8").replace(
            "## 업무 결과", "[← 처음으로](../../index.md)\n\n머리말입니다.\n\n## 업무 결과"), encoding="utf-8")
        self.assertEqual(self.save()[0], 0)
        note = (self.out / FLOW).read_text(encoding="utf-8")
        self.assertIn("## 업무 결과\n\n머리말입니다.", note)
        self.assertEqual(note.count("index.md"), 1)

    def test_routes_in_a_cited_file_are_only_counted(self):
        make_files(self.source, ["api/src/OrderController.java"],
                   b'@RestController\nclass OrderController {\n  @GetMapping("/orders/open")\n  void open() {}\n}\n')
        args = ("--output", str(self.out), "features", "--root", str(self.source), "api", "--draft", str(self.draft))
        self.assertIn("api/src/OrderController.java", run_cli(WRITER, *args)[1]["draft_gaps"]["registrations"])
        self.write(FLOW, text="열린 주문을 봅니다. (`OrderController.java:4`)")
        gaps = run_cli(WRITER, *args)[1]["draft_gaps"]
        self.assertEqual((gaps["registrations"], gaps["unnamed_in_cited_files"]), ({}, {"api/src/OrderController.java": 1}))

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


class CitationTrackingTests(DraftWorkspace):
    """A cited line is tracked without claims.json, and saving again does not hide a change."""

    def setUp(self):
        super().setUp()
        (self.draft / "claims.json").unlink()
        self.java = self.source / "api/src/OrderService.java"
        self.write(FLOW, text="취소합니다 (`api/src/OrderService.java:2`).")

    def check(self):
        return run_cli(WRITER, "--output", str(self.out), "check", "--root", str(self.source))[1]

    def change_source(self):
        self.java.write_bytes(b"class OrderService {\n  refund();\n}\n")

    def test_a_cited_line_is_tracked_and_reported_when_it_changes(self):
        code, report, error = self.save()
        self.assertEqual((code, report["tracked"]), (0, {FLOW: 1, "index.md": 0}), error)
        self.assertEqual(self.save()[1]["written"], [])
        self.change_source()
        change, = self.check()["review"]
        self.assertEqual((change["claim"], change["evidence"][0]["line"]), ("취소합니다.", 2))

    def test_saving_again_keeps_the_warning_until_the_statement_or_reviewer_says_otherwise(self):
        self.save()
        self.change_source()
        self.save()
        self.assertEqual(len(self.check()["review"]), 1)
        text = (self.draft / FLOW).read_text(encoding="utf-8").replace("## 확인 범위\n\n취소합니다", "## 확인 범위\n\n환불합니다")
        (self.draft / FLOW).write_text(text, encoding="utf-8")
        saved = self.save()[1]
        self.assertEqual((saved["written"], "cleared_warnings" in saved), ([FLOW], False))
        report = self.check()
        self.assertEqual(([item["claim"] for item in report["review"]], report["unchanged_claims"]), (["취소합니다."], 1))
        self.assertEqual(self.save("--reviewed", FLOW)[0], 0)
        self.assertEqual(self.check()["review"], [])

    def test_rewording_a_stale_statement_is_reported_once(self):
        self.save()
        self.change_source()
        self.write(FLOW, text="취소를 합니다 (`OrderService.java:2`).")
        row, = self.save()[1]["cleared_warnings"][FLOW]
        self.assertEqual((row["claim"], row["line"], row["status"]), ("취소합니다.", 2, "changed"))
        self.write(FLOW, text="주문을 취소합니다 (`OrderService.java:2`).")
        self.assertNotIn("cleared_warnings", self.save()[1])

    def test_a_line_of_only_citations_is_named_after_its_section(self):
        self.write(FLOW, headings=HEADINGS[FLOW], text="근거: `OrderService.java:1`, `OrderService.java:2`.")
        self.save()
        self.change_source()
        self.assertEqual({row["claim"] for row in self.check()["review"]}, set(HEADINGS[FLOW]))

    def test_a_hand_edited_note_keeps_the_warning_when_replaced(self):
        self.save()
        self.change_source()
        note = self.out / FLOW
        note.write_text(note.read_text(encoding="utf-8") + "\n메모\n", encoding="utf-8")
        self.assertEqual(self.save("--replace", FLOW)[0], 0)
        self.assertEqual(len(self.check()["review"]), 1)

    def test_a_removed_file_is_still_reported_after_saving_again(self):
        self.save()
        self.java.unlink()
        self.save()
        self.assertEqual(self.check()["review"][0]["evidence"][0]["status"], "unavailable")

    def test_ranges_lists_and_blank_lines(self):
        self.java.write_bytes(b"a();\n\nb();\nc();\n")
        self.write(FLOW, text="| 동작 (`OrderService.java:1,3-4`) | 값 `OrderService.java:2` |")
        self.assertEqual(self.save()[1]["tracked"][FLOW], 1)
        record, = json.loads((self.out / "details/flows/.code-handover/cancel.md.json").read_text(encoding="utf-8")).values()
        spans, = record["claims"].values()
        self.assertEqual([(span["line"], span["length"]) for span in spans], [(1, 1), (3, 2)])

    def test_code_blocks_are_not_tracked_and_reviewed_claims_are_not_doubled(self):
        self.write(FLOW, text="```text\n`OrderService.java:1`\n```")
        self.assertEqual(self.save()[1]["tracked"][FLOW], 0)
        self.write(FLOW, text="취소합니다 (`OrderService.java:2`).")
        self.claim("  cancel();")
        self.assertEqual(self.save()[1]["tracked"][FLOW], 1)
        (self.draft / "claims.json").unlink()
        self.write(FLOW, text="다르게 취소합니다 (`OrderService.java:2`).")
        self.assertIn("Supply reviewed claims", self.save()[1]["error"])

    def test_reviewed_names_a_draft_note(self):
        self.assertIn("details/other.md", self.save("--reviewed", "details/other.md")[1]["error"])

if __name__ == "__main__":
    unittest.main()
