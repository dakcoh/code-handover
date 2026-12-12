"""probe.py code: many files as one compact, numbered, page-sized text."""

import subprocess
import sys
import unittest

from support import PROBE, WorkspaceTestCase

JAVA = '''package shop;

import java.util.List;

/** Keeps orders. */
@Getter
class Order {
    // three days
    private static final int DAYS = 3;

    @Transactional
    void cancel() {
        repository.delete("http://a//b");
    }
}
'''
VUE = '''<template>
  <!-- old -->
  <button class="big red" @click="cancel"><i class="icon"></i>주문 취소</button>
</template>
<script setup>
// helper
const cancel = () => $fetch('/api/cancel')
</script>
<style scoped>
.red { color: red }
</style>
'''


class CodeViewTest(WorkspaceTestCase):
    def setUp(self):
        super().setUp()
        for name, text in (("src/Order.java", JAVA), ("web/cancel.vue", VUE), ("web/package-lock.json", "{\"a\": 1}\n"),
                           ("src/test/java/OrderTest.java", "class OrderTest {}\n"),
                           ("app/job.py", "# note\nMAX = 3\nif MAX:\n    run()\n")):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")

    def code(self, *args):
        found = subprocess.run([sys.executable, str(PROBE), "--root", str(self.root), "code", *args],
                               capture_output=True, encoding="utf-8")
        return found.returncode, found.stdout.splitlines()

    def test_only_lines_that_carry_behaviour_are_shown_with_their_numbers(self):
        code, lines = self.code("src/Order.java", "web/cancel.vue", "app")
        self.assertEqual(code, 0, lines)
        self.assertEqual(lines[1:], [
            "## src/Order.java (15 lines)", "7 class Order {", "9  private static final int DAYS = 3;", "11  @Transactional",
            "12  void cancel() {", '13   repository.delete("http://a//b");',
            "## web/cancel.vue (11 lines)", "1 <template>", '3  <button @click="cancel">주문 취소</button>', "4 </template>",
            "5 <script setup>", "7 const cancel = () => $fetch('/api/cancel')", "8 </script>",
            "## app/job.py (4 lines)", "2 MAX = 3", "3 if MAX:", "4  run()"])

    def test_comments_can_be_kept_and_a_range_read(self):
        _, lines = self.code("src/Order.java:3-9", "--comments")
        self.assertEqual([line.split()[0] for line in lines[2:]], ["3", "5", "6", "7", "8", "9"])

    def test_folders_and_globs_leave_out_tests_and_assets_and_say_so(self):
        _, lines = self.code(".")
        self.assertIn("1 test files left out", lines[0])
        self.assertIn("web/package-lock.json", lines[0])
        self.assertFalse([line for line in lines if line.startswith("## src/test")])
        self.assertIn("## src/test/java/OrderTest.java (1 lines)", self.code(".", "--tests")[1])
        _, named = self.code("src/test/java/OrderTest.java")
        self.assertIn("1 class OrderTest {}", named)
        _, globbed = self.code("**/*.vue", "no/*.vue")
        self.assertIn("no match: no/*.vue", globbed[0])
        self.assertIn("## web/cancel.vue (11 lines)", globbed)

    def test_long_output_is_paged_without_losing_a_line(self):
        _, whole = self.code("src", "app")
        seen, page, total = [], 1, None
        while total is None or page <= total:
            code, lines = self.code("src", "app", "--chars", "90", "--page", str(page))
            self.assertEqual(code, 0)
            total = int(lines[0].split("/")[1].split(",")[0])
            self.assertLessEqual(sum(len(line) + 1 for line in lines[1:]), 90)
            seen += [line for line in lines[1:] if not line.endswith("(continued)")]
            page += 1
        self.assertGreater(total, 1)
        self.assertEqual(seen, whole[1:])
        self.assertEqual(self.code("src", "--page", "99")[0], 1)

    def test_paths_outside_the_root_are_refused(self):
        self.assertEqual(self.code("../elsewhere.py")[0], 1)
        secret = self.root / ".env"
        secret.write_text("TOKEN=abc\n", encoding="utf-8")
        for name in ("../*.py", ".env", ".e*", "."):
            self.assertNotIn("TOKEN", "\n".join(self.code(name)[1]), name)

    def test_a_very_long_line_says_it_was_cut(self):
        (self.root / "app/wide.py").write_text("VALUE = '" + "a" * 400 + "'\n", encoding="utf-8")
        self.assertIn("…(+", "\n".join(self.code("app/wide.py")[1]))


if __name__ == "__main__":
    unittest.main()
