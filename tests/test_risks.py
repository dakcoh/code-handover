"""probe.py risks: candidate failure and operations traps, found without reading a real service."""

import unittest

from support import PROBE, WorkspaceTestCase, make_files, run_cli

PUBLISHER = '''package shop;

class Publisher {
    void save(Order order) {
        try {
            repository.save(order);
        } catch (Exception e) {
            log.error("save failed", e);
        }
    }

    void rethrown(Order order) {
        try {
            repository.save(order);
        } catch (Exception e) {
            log.error("save failed", e);
            throw new IllegalStateException(e);
        }
    }

    int parse(String text) {
        try {
            return Integer.parseInt(text);
        } catch (NumberFormatException e) {
            return null;
        }
    }

    void collected(List<String> errors) {
        try {
            repository.flush();
        } catch (Exception e) {
            errors.add(e.getMessage());
        }
    }

    // catch (Exception e) { log.error("not code"); }
    String text = "catch (Exception e) { log.warn(); }";
}
'''
ADMIN = '''package shop;

@RestController
@RequestMapping("/admin")
class AdminController {
    @DeleteMapping("/orders/{id}")
    void purge(long id) { orders.deleteById(id); }

    @PostMapping("/creators/{id}/reject")
    void rejectCreator(long id) { creators.delete(id); }

    @PostMapping("/orders")
    void create() { orders.save(); }

    @GetMapping("/orders/{id}")
    Order find(long id) { return orders.find(id); }
}
'''
SETTINGS = '''shop:
  checkout:
    retry-limit: 3
    legacy-window-hours: 24
  cache:
    ranking-ttl: 2h
spring:
  datasource:
    url: jdbc:h2:mem:test
'''
READER = '''package shop;

class Checkout {
    @Value("${shop.checkout.retry-limit}")
    int retryLimit;

    private static final Duration CACHE_TTL = Duration.ofMinutes(5); // ttl of the product cache

    // The legacy sync is no longer used since 2025.
    @Deprecated
    void sync() { log.info("no longer used message"); }
}
'''
SERVICE_PY = '''import logging

def load(path):
    try:
        return open(path).read()
    except OSError:
        logging.warning("missing")

def strict(path):
    try:
        return open(path).read()
    except OSError as error:
        logging.warning("missing")
        raise RuntimeError(path) from error
'''
CLIENT_JS = '''export async function sync() {
  try {
    await send();
  } catch (error) {
    console.error(error);
  }
  await refresh().catch(() => {});
}
router.delete('/carts/:id', handler);
'''


class RiskTests(WorkspaceTestCase):
    def setUp(self):
        super().setUp()
        files = {
            "src/main/java/shop/Publisher.java": PUBLISHER, "src/main/java/shop/AdminController.java": ADMIN,
            "src/main/java/shop/Checkout.java": READER, "src/main/resources/application.yml": SETTINGS,
            "tools/service.py": SERVICE_PY, "web/client.js": CLIENT_JS,
        }
        for name, text in files.items():
            make_files(self.root, [name], text.encode())

    def risks(self, *args):
        code, report, _ = run_cli(PROBE, "--root", str(self.root), "risks", ".", *args)
        self.assertEqual(code, 0, report)
        return report

    def rows(self, kind, **options):
        return [row for row in self.risks("--kind", kind, "--limit", "50")["risks"] if row["kind"] == kind]

    def test_catch_blocks_that_only_log_or_return_a_default_are_listed(self):
        rows = {(row["path"].rsplit("/", 1)[-1], row["line"]): row["detail"] for row in self.rows("swallowed_exception")}
        self.assertEqual(rows[("Publisher.java", 7)], "logs only")
        self.assertEqual(rows[("Publisher.java", 24)], "returns a default")
        self.assertEqual(rows[("service.py", 6)], "logs only")
        self.assertEqual(rows[("client.js", 4)], "logs only")
        self.assertEqual(rows[("client.js", 7)], "promise rejection ignored")

    def test_catch_blocks_that_rethrow_or_record_the_error_and_text_in_comments_or_strings_are_not_listed(self):
        lines = {(row["path"].rsplit("/", 1)[-1], row["line"]) for row in self.rows("swallowed_exception")}
        for rethrown in (("Publisher.java", 15), ("Publisher.java", 32), ("Publisher.java", 37), ("Publisher.java", 38),
                         ("service.py", 12)):
            self.assertNotIn(rethrown, lines)
        self.assertEqual(len(lines), 5)

    def test_destructive_handlers_are_found_by_verb_name_and_body(self):
        rows = {row["method"]: row for row in self.rows("destructive_endpoint")}
        self.assertEqual(set(rows) - {""}, {"purge", "rejectCreator"})
        self.assertIn("DELETE mapping", rows["purge"]["detail"])
        self.assertIn("body calls a delete method", rows["purge"]["detail"])
        self.assertEqual(rows["rejectCreator"]["route"], "/creators/{id}/reject")
        self.assertIn("handler name rejectCreator", rows["rejectCreator"]["detail"])
        self.assertTrue(any(row["route"] == "/carts/:id" for row in rows.values()))

    def test_settings_no_code_mentions_are_listed_and_framework_keys_are_not(self):
        keys = {row["key"] for row in self.rows("unread_setting")}
        self.assertEqual(keys, {"shop.checkout.legacy-window-hours", "shop.cache.ranking-ttl"})

    def test_a_setting_written_under_another_prefix_than_the_code_reads_is_listed(self):
        make_files(self.root, ["src/main/resources/application.yml"], (
            "shop:\n  checkout:\n    retry-limit: 3\nold:\n  checkout:\n    retryLimit: 9\n").encode())
        row, = self.rows("unread_setting")
        self.assertEqual((row["key"], row["line"]), ("old.checkout.retryLimit", 6))
        self.assertIn("code reads shop.checkout.retry-limit", row["detail"])

    def module(self, name, build):
        make_files(self.root, [f"{name}/src/main/resources/application.yml"],
                   b"shop:\n  checkout:\n    retry-limit: 3\n")
        make_files(self.root, [f"{name}/build.gradle"], build.encode())

    def shadowed(self):
        return [row for row in self.rows("unread_setting") if row["detail"].startswith("whole file")]

    def test_a_library_config_hidden_by_the_application_is_listed(self):
        self.module("common", "")
        self.module("api", "implementation project(':common')")
        row, = self.shadowed()
        self.assertEqual(row["path"], "common/src/main/resources/application.yml")
        self.assertIn("api depend on this module", row["detail"])
        self.assertIn("whole file is ignored", row["text"])
        self.assertEqual(self.rows("unread_setting")[0], row)

    def test_separate_applications_and_imported_configs_are_not_listed_as_hidden(self):
        self.module("common", "")
        self.module("api", "")
        self.assertEqual(self.shadowed(), [])
        self.module("api", "implementation project(':common')")
        make_files(self.root, ["api/src/main/resources/application-extra.yml"],
                   b"spring:\n  config:\n    import: classpath:shared.yml\n")
        self.assertEqual(self.shadowed(), [])

    def test_cache_lifetimes_and_retirement_notes(self):
        cache = {(row["path"].rsplit("/", 1)[-1], row["line"]) for row in self.rows("cache_lifetime")}
        self.assertEqual(cache, {("application.yml", 6), ("Checkout.java", 7)})
        retired = {row["line"] for row in self.rows("retired_marker")}
        self.assertEqual(retired, {9, 10})

    def test_summary_counts_and_the_limit_hide_nothing_silently(self):
        report = self.risks("--limit", "1")
        self.assertEqual(report["summary"]["swallowed_exception"], {"found": 5, "listed": 1})
        self.assertEqual(report["summary"]["unread_setting"]["found"], 2)
        self.assertIn("Candidates only", report["note"])

    def test_unread_settings_need_code_to_compare_against(self):
        code, report, _ = run_cli(PROBE, "--root", str(self.root), "risks", "src/main/resources", "--kind", "unread_setting")
        self.assertEqual(code, 1)
        self.assertIn("needs the code", report["error"])

    def test_tests_are_not_scanned_for_code_candidates(self):
        make_files(self.root, ["src/test/java/shop/PublisherTest.java"], PUBLISHER.encode())
        before = {row["path"] for row in self.rows("swallowed_exception")}
        self.assertNotIn("src/test/java/shop/PublisherTest.java", before)


if __name__ == "__main__":
    unittest.main()
