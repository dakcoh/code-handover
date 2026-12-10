"""Probe contract: project survey, source scoping, citation checks, entry inventory and unused-Java hints."""

from pathlib import Path
from tempfile import TemporaryDirectory
import json
import unittest

from types import SimpleNamespace

from support import PROBE, WorkspaceTestCase, make_files, run_cli, run_survey
from source_scope import source_files

from probe import anchor_status, source_path
from source_lex import uncomment_lines
from unused_java import private_method_hints


class SurveyTests(unittest.TestCase):
    def test_non_java_manifests_and_locks_are_version_leads(self):
        files = ("service/go.mod", "desktop/client.csproj", "desktop/global.json", "python/uv.lock",
                 "ruby/Gemfile.lock", "php/composer.lock", "rust/Cargo.toml", "rust/rust-toolchain.toml")
        with TemporaryDirectory() as folder:
            result = run_survey(make_files(folder, files))
            self.assertEqual(set(result["candidates"]["stack_sources"]["paths"]), set(files))
            self.assertEqual(result["coverage"]["bytes_read"], 0)

    def test_survey_includes_html_only_website(self):
        with TemporaryDirectory() as folder:
            result = run_survey(make_files(Path(folder).resolve(), ["index.htm"]), limit=10)
            self.assertEqual(result["project_candidates"], [{"directory": ".", "web_entries": ["index.htm"]}])
            self.assertEqual(result["coverage"]["bytes_read"], 0)

    def test_source_packages_can_share_build_output_names(self):
        authored = ("backend/src/main/java/example/target/Target.java", "web/pages/build/index.vue")
        generated = ("backend/target/generated-sources/Generated.java", "web/build/assets/bundle.js",
                     "web/pages/build/node_modules/runtime.js", "backend/src/main/java/.env.local")
        with TemporaryDirectory() as folder:
            root = make_files(folder, (*authored, *generated))
            self.assertEqual(source_path(root, authored[0]), root / authored[0])
            for name in generated:
                with self.assertRaises(ValueError):
                    source_path(root, name)
            for scope, expected in ((".", authored), ("backend/src/main", authored[:1])):
                self.assertEqual(run_survey(root, [scope])["sample_paths"], list(expected))

    def test_nested_modules_do_not_inherit_an_outer_source_directory(self):
        modules = (
            ("src/api", "pom.xml", "src/main/java/demo/target/TargetController.java",
             "target/generated-sources/demo/GeneratedController.java"),
            ("components/web", "package.json", "pages/dist/index.vue", "dist/pages/generated.vue"),
        )
        with TemporaryDirectory() as folder:
            root = Path(folder)
            expected = set()
            for module, manifest, source, output in modules:
                make_files(root / module, (manifest, source, output))
                expected.update(f"{module}/{name}" for name in (manifest, source))

            for module, manifest, source, output in modules:
                with self.subTest(module=module):
                    self.assertEqual(source_path(root, f"{module}/{source}"), root / module / source)
                    with self.assertRaises(ValueError):
                        source_path(root, f"{module}/{output}")
                    self.assertEqual(set(run_survey(root, [module])["sample_paths"]),
                                     {f"{module}/{manifest}", f"{module}/{source}"})

            self.assertEqual(set(run_survey(root)["sample_paths"]), expected)

    def test_survey_accounts_for_undeclared_siblings_and_points_to_versions(self):
        names = ("ui/package.json", "legacy/home.htm", "api/app.py", "notes/readme.txt",
                 "backend/gradle/wrapper/gradle-wrapper.properties", "backend/build.gradle")
        with TemporaryDirectory() as folder:
            result = run_survey(make_files(folder, names))
            self.assertEqual(set(result["scope_children"]["."]), {"ui", "legacy", "api", "backend", "notes"})
            self.assertEqual({p["directory"] for p in result["project_candidates"]}, {"ui", "legacy", "api", "backend"})
            self.assertIn("backend/gradle/wrapper/gradle-wrapper.properties", result["candidates"]["stack_sources"]["paths"])
            self.assertEqual(result["coverage"]["bytes_read"], 0)

    def test_survey_groups_sibling_projects_before_nested_modules(self):
        names = ("backend/build.gradle", "backend/settings.gradle", "backend/api/build.gradle",
                 "main-web/package.json", "shorts-web/package.json")
        with TemporaryDirectory() as folder:
            result = run_survey(make_files(Path(folder).resolve(), names, b"\x00"), limit=3)
            self.assertEqual(result["project_candidate_count"], 4)
            self.assertEqual(result["project_candidates"], [
                {"directory": "backend", "manifests": ["backend/build.gradle", "backend/settings.gradle"]},
                {"directory": "main-web", "manifests": ["main-web/package.json"]},
                {"directory": "shorts-web", "manifests": ["shorts-web/package.json"]},
            ])
            self.assertEqual(result["coverage"], {"files_read": [], "bytes_read": 0, "paths_listed": 5})


class DeploymentCandidateTests(unittest.TestCase):
    def test_survey_lists_compose_variants_and_gateway_configs(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            names = ["compose.prod.yml", "docker-compose.local.yaml", "gateway.aws.conf", "nginx/site.conf",
                     "app/Dockerfile", "docs/compose-notes.md", "settings.conf"]
            make_files(root, names, b"x")
            code, report, _ = run_cli(PROBE, "--root", str(root), "survey")
            self.assertEqual(code, 0)
            self.assertEqual(set(report["candidates"]["deployment"]["paths"]),
                             {"compose.prod.yml", "docker-compose.local.yaml", "gateway.aws.conf", "nginx/site.conf",
                              "app/Dockerfile"})


class CitationTests(unittest.TestCase):
    def test_final_citations_distinguish_prefixes_moved_and_unreadable_lines(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / ".node-version").write_text("22.10\n")
            (root / "notes.txt").write_text("header\nvalue\nvalue\nlast\n")
            (root / "unreadable").write_bytes(b"\0")

            def run(*args):
                code, report, _ = run_cli(PROBE, "--root", str(root), "verify", *args)
                return code, [anchor["status"] for anchor in report["anchors"]]

            self.assertEqual(run("--at", ".node-version", "1", "22.1"), (0, ["matched"]))
            self.assertEqual(run("--strict", "--at", ".node-version", "1", "22.10"), (0, ["matched"]))
            self.assertEqual(run("--strict", "--at", ".node-version", "1", "22.1",
                                 "--at", "notes.txt", "1", "last", "--at", "notes.txt", "1", "value",
                                 "--at", "missing", "1", "absent", "--at", "unreadable", "1", "data"),
                             (1, ["not_found", "moved", "ambiguous", "missing_file", "unreadable"]))

    def test_ignoring_comments_still_checks_files_without_a_comment_filter_and_says_so(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "app.yml").write_text("# port: 80\nport: 81\n")
            (root / "App.java").write_text("// port 80\nint port = 81;\n")
            code, report, _ = run_cli(PROBE, "--root", str(root), "verify", "--strict", "--ignore-comments",
                                      "--at", "app.yml", "2", "port: 81", "--at", "App.java", "2", "int port = 81;")
            self.assertEqual(code, 0)
            self.assertEqual([(a["status"], a.get("comments")) for a in report["anchors"]],
                             [("matched", "not filtered"), ("matched", None)])
            code, report, _ = run_cli(PROBE, "--root", str(root), "verify", "--strict", "--ignore-comments",
                                      "--at", "App.java", "1", "// port 80", "--at", "app.yml", "9", "port: 82")
            self.assertEqual((code, [a["status"] for a in report["anchors"]]), (1, ["not_found", "not_found"]))

    def test_environment_files_are_refused_with_the_reason(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / ".env.example").write_text("KEY=1\n", encoding="utf-8")
            code, report, _ = run_cli(PROBE, "--root", str(root), "read", ".env.example")
            self.assertEqual(code, 1)
            self.assertIn("by design", report["error"])

    def test_anchors_file_keeps_quotes_that_a_shell_would_strip(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "Orders.java").write_text('@Profile("orm")\nclass Orders {}\n', encoding="utf-8")
            anchors = root / "anchors.json"
            anchors.write_text(json.dumps([["Orders.java", 1, '@Profile("orm")'], ["Orders.java", 2, "class Orders"]]),
                               encoding="utf-8")
            code, report, _ = run_cli(PROBE, "--root", str(root), "verify", "--strict", "--anchors", str(anchors))
            self.assertEqual((code, [a["status"] for a in report["anchors"]]), (1, ["matched", "not_found"]))
            self.assertEqual(report["anchors"][0]["literal"], '@Profile("orm")')
            code, report, _ = run_cli(PROBE, "--root", str(root), "verify", "--anchors", str(anchors))
            self.assertEqual((code, [a["status"] for a in report["anchors"]]), (0, ["matched", "matched"]))
            code, report, _ = run_cli(PROBE, "--root", str(root), "verify")
            self.assertEqual(code, 1)
            self.assertIn("--anchors", report["error"])

    def test_comment_filtered_anchor_keeps_the_original_line(self):
        lines = ['// @GetMapping("/items")', '', '@GetMapping("/items")']
        code = uncomment_lines(Path("Items.java"), lines)
        self.assertEqual(anchor_status(code, 1, '@GetMapping("/items")'), {"status": "moved", "line": 3})


class FeatureInventoryTests(unittest.TestCase):
    def test_annotation_scan_finds_background_classes_the_file_name_hides(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            sources = {
                "api/src/main/java/app/CleanupRunner.java": "class CleanupRunner {\n    @Scheduled(fixedRate = 5000)\n    void run() {}\n}\n",
                "api/src/main/java/app/Inbox.java": 'class Inbox {\n    @KafkaListener(topics = "orders")\n    void on(String m) {}\n}\n',
                "api/src/main/java/app/Commented.java": "class Commented {\n    // @Scheduled(fixedRate = 1)\n    void run() {}\n}\n",
                "api/src/main/java/app/Plain.java": "class Plain { void run() {} }\n",
                "api/src/main/java/app/Reports.java": 'class Reports {\n    @GetMapping("/api/reports")\n    Object list() { return 1; }\n}\n',
                "api/src/main/java/listener/Gateway.java": "interface Gateway {\n    void restore(long id);\n}\n",
                "api/src/main/java/job/JobRun.java": "@Entity\nclass JobRun {\n    long id;\n}\n",
                "api/src/test/java/app/InTest.java": "class InTest {\n    @Scheduled(fixedRate = 1)\n    void run() {}\n}\n",
            }
            for name, body in sources.items():
                make_files(root, [name], body.encode("utf8"))
            code, plain, _ = run_cli(PROBE, "--root", str(root), "feature-inventory", "api", "--names-only")
            # With --names-only only the folder name is used, so the interface is listed and nothing is opened.
            self.assertEqual((code, plain["entry_inventory"], plain["coverage"]["files_read"]),
                             (0, [{"path": "api/src/main/java/job/JobRun.java", "kind": "background_entry"},
                                  {"path": "api/src/main/java/listener/Gateway.java", "kind": "background_entry"}], []))
            code, scanned, _ = run_cli(PROBE, "--root", str(root), "feature-inventory", "api")
            self.assertEqual(code, 0)
            found = {row["path"]: (row["kind"], row.get("signal"), row.get("declaration"))
                     for row in scanned["entry_inventory"]}
            self.assertEqual(found, {
                "api/src/main/java/app/CleanupRunner.java": ("background_entry", "@Scheduled", None),
                "api/src/main/java/app/Inbox.java": ("background_entry", "@KafkaListener", None),
                "api/src/main/java/app/Reports.java": ("server_handler", "@GetMapping", None),
                # The folder name says "listener", but an interface cannot run by itself.
                "api/src/main/java/listener/Gateway.java": ("background_entry", None, "interface"),
                "api/src/main/java/job/JobRun.java": ("background_entry", None, "data_class")})

    def test_full_inventory_and_review_detect_a_new_page(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            pages = [f"main/pages/features/entry-{index}.vue" for index in range(25)]
            entries = pages + ["main/pages/admin/accounts.vue", "main/utils/navigationMenu.js",
                               "main/layouts/default.vue", "main/server/routes/rss.xml.get.ts",
                               "service/controllers/CatalogController.java", "jobs/ReportScheduler.java",
                               "shop/app/(account)/favorites/page.tsx", "shop/app/api/list/route.ts",
                               "legacy/items.jsp"]
            excluded = ["shorts/pages/index.vue", "main/tests/pages/fixture.vue",
                        "main/.nuxt/pages/cache.vue", "main/pages/mock.spec.ts"]
            make_files(root, entries + excluded, b"\x00")

            def run(*options):
                code, report, _ = run_cli(PROBE, "--root", str(root), "feature-inventory",
                                          "main", "service", "jobs", "shop", "legacy", "--names-only", *options)
                return code, report

            code, result = run()
            self.assertEqual(code, 0)
            kinds = {entry["path"]: entry["kind"] for entry in result["entry_inventory"]}
            self.assertEqual(set(kinds), set(entries))
            self.assertEqual(kinds["main/utils/navigationMenu.js"], "web_shell")
            self.assertEqual(kinds["main/server/routes/rss.xml.get.ts"], "web_server_route")
            self.assertEqual(kinds["shop/app/(account)/favorites/page.tsx"], "web_page")
            self.assertEqual(kinds["jobs/ReportScheduler.java"], "background_entry")
            self.assertEqual(result["coverage"]["bytes_read"], 0)
            self.assertEqual(result["coverage"]["files_read"], [])

            review = root / "review.json"
            records = {name: {"status": "documented", "description": "entry reviewed"} for name in entries}
            records[pages[0]]["status"] = "unverified"
            review.write_text(json.dumps(records), encoding="utf8")
            code, result = run("--review", str(review))
            self.assertEqual(code, 0)
            self.assertEqual(result["entry_review"]["unverified"], [pages[0]])

            added = "main/pages/account/export.vue"
            make_files(root, [added])
            records["legacy/items.jsp"]["description"] = " "
            records["removed.vue"] = {"status": "documented", "description": "old entry"}
            review.write_text(json.dumps(records), encoding="utf8")
            code, result = run("--review", str(review))
            self.assertEqual(code, 1)
            self.assertEqual(result["entry_review"]["missing"], [added])
            self.assertEqual(result["entry_review"]["invalid"], ["legacy/items.jsp"])
            self.assertEqual(result["entry_review"]["extra"], ["removed.vue"])


class UnusedJavaTests(unittest.TestCase):
    def scan(self, source):
        return list(private_method_hints(source.splitlines()))

    def test_removed_call_in_comment_does_not_count(self):
        hints = self.scan("""class Service {
            // oldHelper();
            /** See #oldHelper(). */
            private void oldHelper() {}
        }""")
        self.assertEqual(hints, [{
            "symbol": "oldHelper",
            "line": 4,
            "status": "no_in_file_reference",
            "runtime_signals": [],
        }])

    def test_calls_method_references_and_nested_callers_suppress_candidates(self):
        hints = self.scan("""class Service {
            void run() { active(); start(this::callback); }
            private void active() {}
            private void callback() {}
            private void nestedHelper() {}
            class Inner { void run() { Service.this.nestedHelper(); } }
        }""")
        self.assertEqual(hints, [])

    def test_annotations_and_reflection_strings_need_runtime_checks(self):
        hints = self.scan("""class Jobs {
            @Scheduled(cron = "0 0 * * * *")
            private void tick() {}

            @org.example.Dispatch(options = {"a", "b"})
            private void dispatch() {}

            void configure() { access.getDeclaredMethod("reflective"); }
            private void reflective() {}
        }""")
        self.assertEqual([(hint["symbol"], hint["status"]) for hint in hints], [
            ("tick", "needs_runtime_check"),
            ("dispatch", "needs_runtime_check"),
            ("reflective", "needs_runtime_check"),
        ])
        self.assertIn("@org.example.Dispatch", hints[1]["runtime_signals"][0])

    def test_overloaded_name_with_a_caller_is_not_resolved_lexically(self):
        hints = self.scan("""class Service {
            void run() { update(1); }
            private void update(int value) {}
            private void update(String value) {}
        }""")
        self.assertEqual(hints, [])

    def test_constructor_and_native_declaration_are_outside_scope(self):
        hints = self.scan("""class Service {
            private Service() {}
            private native void bridge();
            private static <T> java.util.List<T> collect(T value)
                    throws IllegalStateException { return null; }
        }""")
        self.assertEqual([hint["symbol"] for hint in hints], ["collect"])


class GitignoredDirectoryTests(WorkspaceTestCase):
    def files(self, **flags):
        args = SimpleNamespace(paths=["."], name=[], exclude=[], **flags)
        return sorted(path.as_posix() for path in source_files(self.root, args))

    def test_plain_directory_entries_are_skipped_but_sources_never_are(self):
        make_files(self.root, ["app/Main.java", "output/big/generated.json", "docs/out/x.md",
                               "pkg/cache/y.txt", "src/main.py", "tmp1/z.txt"])
        (self.root / ".gitignore").write_text(
            "# comment\noutput/\n/docs/out/\nsrc/\n*.log\ntmp?/\n!keep/\n", encoding="utf-8")
        self.assertEqual(self.files(), [".gitignore", "app/Main.java", "pkg/cache/y.txt", "src/main.py", "tmp1/z.txt"])

    def test_the_whole_tree_is_walked_on_request_and_an_explicit_scope_is_honored(self):
        make_files(self.root, ["output/a.json", "app/b.py"])
        (self.root / ".gitignore").write_text("output/\n", encoding="utf-8")
        self.assertIn("output/a.json", self.files(no_gitignore=True))
        args = SimpleNamespace(paths=["output"], name=[], exclude=[])
        self.assertEqual([p.as_posix() for p in source_files(self.root, args)], ["output/a.json"])


if __name__ == "__main__":
    unittest.main()
