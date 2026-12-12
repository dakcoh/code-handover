"""Writer contract: saving and refreshing documents, run destinations, claim change detection and feature coverage."""

from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import unittest

from support import WRITER, WorkspaceTestCase, run_cli

import handover
from handover import SaveError, check, destination_paths, digest, save, snapshot, validate_delivery


class SaveTests(WorkspaceTestCase):
    def setUp(self):
        super().setUp()
        self.source = self.root
        self.out = self.source / "docs"
        self.docs = {"index.md": {"body": "[A](flows/a.md)\n[B](b.md)"},
                     "flows/a.md": {"body": "one\n"}, "b.md": {"body": "two"}}

    def write(self, *replace):
        return save(self.out, self.source, {"documents": self.docs}, replace)

    def test_collision_prevents_all_writes(self):
        self.out.mkdir()
        (self.out / "index.md").write_bytes(b"manual")
        with self.assertRaises(SaveError) as ctx:
            self.write()
        self.assertEqual(ctx.exception.report["written"], [])
        self.assertEqual(list(self.out.iterdir()), [self.out / "index.md"])
        self.assertEqual((self.out / "index.md").read_bytes(), b"manual")

    def test_partial_refresh_and_idempotency(self):
        self.assertEqual(self.write()["written"][-1], "index.md")
        self.assertFalse(self.write()["written"])
        old = (self.out / "b.md").stat().st_mtime_ns
        del self.docs["b.md"]
        note = self.docs["flows/a.md"]
        note.update(previous=snapshot(self.out / "flows/a.md")[0]["revision"], body="changed")
        self.assertEqual(self.write()["written"], ["flows/a.md"])
        self.assertEqual((self.out / "b.md").stat().st_mtime_ns, old)
        note["body"] = "stale revision"
        with self.assertRaises(SaveError):
            self.write()

    def test_manual_edit_requires_named_consent_and_revision(self):
        self.write()
        path = self.out / "b.md"
        path.write_bytes(path.read_bytes() + b"\r\nedit")
        state, _, _ = snapshot(path)
        self.assertEqual(state["state"], "edited")
        with self.assertRaises(SaveError):
            self.write("b.md")
        self.docs["b.md"]["previous"] = state["revision"]
        with self.assertRaises(SaveError):
            self.write()
        self.assertEqual(self.write("b.md")["written"], ["b.md"])

    def test_missing_or_lost_link_before_writes(self):
        self.docs["index.md"]["body"] += "\n[missing](missing.md)"
        with self.assertRaisesRegex(ValueError, "Broken"):
            self.write()
        self.assertFalse(self.out.exists())
        self.docs["index.md"]["body"] = "[A](flows/a.md) [B](b.md)"
        self.write()
        del self.docs["b.md"]
        self.docs["index.md"] = {"body": "[A](flows/a.md)",
                                 "previous": snapshot(self.out / "index.md")[0]["revision"]}
        with self.assertRaisesRegex(ValueError, "retain"):
            self.write()

    def test_interrupted_publication_retries_before_index(self):
        publish = handover.publish_new

        def fail_second(src, dst):
            if dst.name == "a.md":
                raise OSError("injected failure")
            publish(src, dst)

        with patch.object(handover, "publish_new", fail_second):
            with self.assertRaises(SaveError) as ctx:
                self.write()
        self.assertEqual(ctx.exception.report["written"], ["b.md"])
        self.assertFalse((self.out / "index.md").exists())
        self.assertEqual(self.write()["written"], ["flows/a.md", "index.md"])

    def test_reference_links_require_live_usage_and_nested_paths_resolve(self):
        assets = self.out / "assets"
        assets.mkdir(parents=True)
        (assets / "file(test).svg").touch()
        self.docs["index.md"]["body"] = "[Alpha][a] [Bravo][b]\n\n[a]: flows/a.md\n[b]: b.md"
        self.docs["b.md"]["body"] = "![Diagram](assets/file(test).svg)"
        self.write()
        del self.docs["b.md"]
        self.docs["index.md"]["body"] = "[Alpha][a]\n\n[a]: flows/a.md\n[b]: b.md"
        self.docs["index.md"]["previous"] = snapshot(self.out / "index.md")[0]["revision"]
        with self.assertRaisesRegex(ValueError, "retain"):
            self.write()

    def test_rejects_clickable_source_paths_before_writing(self):
        (self.source / "source.js").touch()
        for body in ("[source](../source.js#L2)", "https://example.com/source.js",
                     "[source](file:///C:/source.js)", '<a href="../source.js">source</a>'):
            with self.subTest(body=body):
                self.docs["b.md"]["body"] = body
                with self.assertRaises(ValueError):
                    self.write()
                self.assertFalse(self.out.exists())
        self.docs["b.md"]["body"] = "Source `elsewhere/other.js:2`."
        self.assertIn("b.md", self.write()["written"])

    def test_structured_sections_render_in_template_order(self):
        sections = {"coverage": "scope", "title": "Handover", "overview": "purpose",
                    "business_map": "Buyers browse the catalog", "stack": "Java 17 (image tag)",
                    "structure": "architecture", "navigation": "[A](flows/a.md) [B](b.md)",
                    "first_checks": "checks"}
        self.docs["index.md"] = {"template": "index", "sections": sections}
        removed = sections.pop("coverage")
        with self.assertRaisesRegex(ValueError, "Expected these sections"):
            self.write()
        sections["coverage"] = removed
        self.write()
        rendered = (self.out / "index.md").read_text(encoding="utf-8")
        self.assertEqual([line for line in rendered.splitlines() if line.startswith("#")],
                         ["# Handover", "## 프로젝트 개요", "## 주요 업무와 사용자 결과", "## 전체 구성", "## 기술 구성과 버전",
                          "## 구성 요소별 읽기 순서", "## 첫 확인 항목", "## 확인 범위"])

    def test_standard_flow_rejects_file_only_and_publishes_return_link(self):
        fields = dict.fromkeys(("title", "outcome", "inputs", "data_flow", "recovery", "evidence", "coverage"),
                               "The reader sees the published catalog.")
        self.docs["flows/a.md"] = {"template": "flow", "sections": fields}
        fields["outcome"] = "- `api/app.py`\n- ui/page.htm"
        with self.assertRaisesRegex(ValueError, "Explain the behavior"):
            self.write()
        fields["outcome"] = "The reader sees the published catalog."
        self.docs["b.md"]["body"] = "[Up](index.md)"
        self.docs["index.md"]["body"] = "[A](flows/a.md#업무-결과) [B](b.md)"
        self.write()
        self.assertFalse(validate_delivery(self.out)["delivery_issues"])
        self.assertFalse(self.write()["written"])
        self.docs["index.md"].update(previous=snapshot(self.out / "index.md")[0]["revision"],
                                     body="[A](flows/a.md#absent) [B](b.md)")
        with self.assertRaisesRegex(ValueError, "Unknown heading"):
            self.write()

    def test_old_index_plan_can_be_replayed_but_new_work_needs_current_sections(self):
        labels = {"overview": "프로젝트 개요", "structure": "전체 구성", "navigation": "구성 요소별 읽기 순서",
                  "first_checks": "첫 확인 항목", "coverage": "확인 범위"}
        prior = {key: key for key in labels}
        text = "# Old\n" + "".join(f"\n## {label}\n\n{prior[key]}\n" for key, label in labels.items())
        self.docs = {"index.md": {"body": text}}
        self.write()
        self.docs["index.md"] = {"template": "index", "sections": {**prior, "title": "Old"}}
        self.assertFalse(self.write()["written"])
        self.docs["index.md"]["sections"]["overview"] = "New service"
        with self.assertRaisesRegex(ValueError, "business_map"):
            self.write()

    def test_index_requires_the_index_template(self):
        self.docs["index.md"] = {"template": "flow", "sections": {}}
        with self.assertRaisesRegex(ValueError, "index template"):
            self.write()

    def test_details_layout_opens_images_and_returns_to_root_index(self):
        sections = dict.fromkeys(("title", "outcome", "inputs", "data_flow", "recovery",
                                 "evidence", "coverage"), "A reader can browse the catalog.")
        asset = self.out / "details/assets/context.svg"
        asset.parent.mkdir(parents=True)
        asset.write_text('<svg xmlns="http://www.w3.org/2000/svg"/>', encoding="utf-8")
        self.docs = {
            "index.md": {"body": "[Flow](details/flows/catalog.md) [Architecture](details/architecture.md)"},
            "details/architecture.md": {
                "template": "architecture",
                "sections": dict.fromkeys(("title", "boundaries", "components", "storage",
                                           "impact", "evidence", "coverage"), "The catalog reads item data.")
                            | {"data_flow": "![Context](assets/context.svg)"},
            },
            "details/flows/catalog.md": {"template": "flow", "sections": sections},
        }
        self.write()
        self.assertEqual([p.name for p in self.out.glob("*.md")], ["index.md"])
        detail = (self.out / "details/flows/catalog.md").read_text(encoding="utf-8")
        self.assertIn("(../../index.md)", detail)
        self.assertEqual(validate_delivery(self.out)["delivery_issues"], {})
        self.assertEqual(validate_delivery(self.out)["images_checked"], 1)
        self.assertFalse(self.write()["written"])

    def test_delivery_check_operates_on_copied_files_without_source_or_state(self):
        assets = self.out / "assets"
        assets.mkdir(parents=True)
        (assets / "map.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"/>', encoding="utf-8")
        self.docs["flows/a.md"]["body"] = "![map](../assets/map.svg) [index](../index.md)"
        self.docs["b.md"]["body"] = "[index](index.md)"
        self.write()
        copy = self.source / "copy"
        shutil.copytree(self.out, copy)
        self.assertEqual(validate_delivery(copy)["delivery_issues"], {})
        (copy / "assets/map.svg").unlink()
        (copy / "b.md").write_text("No navigation")
        issues = validate_delivery(copy)["delivery_issues"]
        self.assertIn("Broken file link", issues["flows/a.md"])
        self.assertIn("Missing return link", issues["b.md"])

    def test_legacy_crlf_marker_passes_and_traversal_never_creates_output(self):
        self.docs["../outside.md"] = {"body": "bad"}
        with self.assertRaisesRegex(ValueError, "Invalid note name"):
            self.write()
        self.assertFalse(self.out.exists())
        del self.docs["../outside.md"]
        self.write()
        target = self.out / "flows/a.md"
        target.write_bytes(target.read_bytes().replace(b"\n", b"\r\n"))
        self.assertEqual(self.write()["written"], [])

    def test_legacy_note_is_cleaned_and_recognized_without_header(self):
        self.out.mkdir()
        body = b"# Legacy\n"
        file = self.out / "index.md"
        file.write_bytes(f"<!-- code-handover generated sha256:{digest(body)} -->\n".encode() + body)
        self.docs = {"index.md": {"body": body.decode(), "previous": snapshot(file)[0]["revision"]}}
        self.assertEqual(self.write()["written"], ["index.md"])
        self.assertEqual(file.read_bytes(), body)
        self.assertEqual(snapshot(file)[0]["state"], "generated")
        self.assertEqual([item for item in self.out.iterdir() if item.name != ".code-handover"], [file])

    def test_reverting_to_an_old_body_is_detected_as_a_manual_edit(self):
        self.write()
        path = self.out / "b.md"
        old_body = path.read_bytes()
        self.docs["b.md"].update(previous=snapshot(path)[0]["revision"], body="updated")
        self.write()
        path.write_bytes(old_body)
        self.assertEqual(snapshot(path)[0]["state"], "edited")


class DestinationTests(unittest.TestCase):
    def test_new_runs_use_the_project_folder_and_distinct_timestamps(self):
        with TemporaryDirectory() as temp:
            source = Path(temp).resolve() / "sample%app"
            parent = Path(temp).resolve() / "output"
            scheduled = datetime(2026, 11, 26, 8, 9, 7).astimezone()
            stable = parent / "sample%app_code-handover"
            resolved = destination_paths(source, parent, now=scheduled)
            run = stable / "sample%app_20261126080907"
            self.assertEqual(resolved["output"], str(run))
            self.assertEqual(resolved["run_dir"], str(run))
            self.assertEqual(resolved["started_at"], scheduled.isoformat(timespec="seconds"))
            self.assertEqual(destination_paths(source, stable, now=scheduled), resolved)
            self.assertFalse(parent.exists())
            run.mkdir(parents=True)
            with self.assertRaisesRegex(ValueError, "already exists"):
                destination_paths(source, parent, now=scheduled)
            following = scheduled.replace(second=8)
            self.assertEqual(destination_paths(source, parent, now=following)["output"],
                             str(stable / "sample%app_20261126080908"))

    def test_repository_default_uses_project_directory_with_legacy_present(self):
        with TemporaryDirectory() as temp:
            source = Path(temp).resolve() / "project"
            legacy = source / "docs/code-handover"
            legacy.mkdir(parents=True)
            (legacy / "index.md").touch()
            named = source / "docs/project_code-handover"
            scheduled = datetime(2026, 11, 26, 8, 9, 7).astimezone()
            expected = str(named / "project_20261126080907")
            self.assertEqual(destination_paths(source, now=scheduled)["output"], expected)
            self.assertFalse(named.exists())
            named.mkdir()
            (named / "index.md").touch()
            self.assertEqual(destination_paths(source, now=scheduled)["output"], expected)
            self.assertEqual(destination_paths(source, source / "docs", now=scheduled)["output"], expected)


class ClaimChangeTests(WorkspaceTestCase):
    """Source-claim rechecks: which stored explanations need another read after a change."""

    def setUp(self):
        super().setUp()
        self.out = self.root / "docs"
        self.file = self.root / "Handle.java"
        self.body = 'void handle() {\n  if (allowed) save();\n}\n'
        self.file.write_text(self.body)
        self.docs = {"index.md": {"body": "[Flow](flows/change.md)"},
                     "flows/change.md": {"body": "Handle saves permitted requests.",
                                         "claims": {"saves": [{"path": "Handle.java", "line": 1,
                                                               "text": self.body.rstrip("\n")}],
                                                    "entry": [{"path": "Handle.java", "line": 1,
                                                               "text": "void handle() {"}]}}}
        self.save()

    def save(self):
        return save(self.out, self.root, {"documents": self.docs})

    def test_one_file_read_for_both_claims_and_legacy_visible(self):
        self.assertEqual((self.out / "flows/change.md").read_text(), "Handle saves permitted requests.")
        result = check(self.out, self.root, [])
        self.assertEqual(result["unchanged_claims"], 2)
        self.assertEqual(result["note_issues"], {"index.md": "untracked"})
        self.assertEqual(result["coverage"]["files_read"], ["Handle.java"])
        self.assertFalse(self.save()["written"])

    def test_body_change_preserving_entry_only_flags_affected_claim(self):
        self.file.write_text(self.body.replace("allowed", "!allowed"))
        result = check(self.out, self.root, ["flows/change.md"])
        change, = result["review"]
        self.assertEqual((change["claim"], change["evidence"][0]["status"]), ("saves", "changed"))
        self.assertEqual(result["unchanged_claims"], 1)
        with self.assertRaisesRegex(ValueError, "excerpt does not match"):
            self.save()

    def test_moved_ambiguous_missing_and_edited(self):
        self.file.write_text("\n" + self.body)
        result = check(self.out, self.root, ["flows/change.md"])
        self.assertEqual((result["review"], result["unchanged_claims"]), ([], 0))
        self.assertEqual({item["claim"]: item["evidence"][0]["current_line"] for item in result["moved"]},
                         {"saves": 2, "entry": 2})
        self.file.write_text("\n" + self.body * 2)
        self.assertEqual(check(self.out, self.root, ["flows/change.md"])["review"][0]["evidence"][0]["status"],
                         "ambiguous")
        self.file.unlink()
        self.assertEqual(check(self.out, self.root, ["flows/change.md"])["review"][0]["evidence"][0]["status"],
                         "unavailable")
        with (self.out / "flows/change.md").open("ab") as dst:
            dst.write(b"user edit")
        self.assertEqual(check(self.out, self.root, ["flows/change.md"])["note_issues"], {"flows/change.md": "edited"})

    def cite(self, body, *spans):
        """Save one claim per (line, text) over a fresh file, and return a function that checks an edited file."""
        root = self.root / "cite"
        root.mkdir()
        (root / "a.py").write_text(body)
        claims = {f"c{line}": [{"path": "a.py", "line": line, "text": text}] for line, text in spans}
        out = root / "docs"
        save(out, root, {"documents": {"index.md": {"body": "x", "claims": claims}}})

        def recheck(edited):
            (root / "a.py").write_text(edited)
            result = check(out, root, [])
            return {item["claim"]: item["evidence"][0] for item in result["review"] + result["moved"]}, result

        return recheck

    def test_a_repeated_line_is_moved_when_its_neighbors_shifted_to_that_copy(self):
        body = "a\nsame\nb\nsame\nc\n"
        recheck = self.cite(body, (1, "a"), (2, "same"), (3, "b"), (4, "same"))
        found, result = recheck("new\n" + body)
        self.assertEqual({claim: item["current_line"] for claim, item in found.items()},
                         {"c1": 2, "c2": 3, "c3": 4, "c4": 5})
        self.assertFalse(result["review"])
        # The neighbors disagree about the shift, so nothing says which copy is the cited one.
        found, result = recheck("new\na\nx\nsame\nx\nb\nsame\nc\n")
        self.assertEqual(found["c2"]["status"], "ambiguous")
        self.assertIn("c2", [item["claim"] for item in result["review"]])
        self.assertNotIn("candidates", found["c2"])

    def test_editing_one_of_two_identical_lines_is_not_taken_for_a_move(self):
        body = "lock()\nread()\nlock()\nwrite()\n"
        recheck = self.cite(body, (3, "lock()"))
        found, result = recheck("lock()\nread()\nunlock()\nwrite()\n")
        self.assertEqual((found["c3"]["status"], result["moved"]), ("ambiguous", []))
        self.assertEqual([item["claim"] for item in result["review"]], ["c3"])

    def test_a_record_without_the_uniqueness_flag_needs_a_neighbor_to_count_as_moved(self):
        recheck = self.cite("a\nb\n", (1, "a"))
        path = self.root / "cite/docs/.code-handover/index.md.json"
        records = json.loads(path.read_text())
        for record in records.values():
            del record["claims"]["c1"][0]["unique"]
        path.write_text(json.dumps(records))
        found, result = recheck("new\na\nb\n")
        self.assertEqual((found["c1"]["status"], len(result["review"])), ("ambiguous", 1))

    def test_cited_lines_that_changed_order_still_need_another_read(self):
        recheck = self.cite("check()\nsave()\n", (1, "check()"), (2, "save()"))
        found, result = recheck("save()\ncheck()\n")
        self.assertEqual({claim: item["status"] for claim, item in found.items()},
                         {"c1": "reordered", "c2": "reordered"})
        self.assertFalse(result["moved"])
        found, result = recheck("\ncheck()\n\nsave()\n")
        self.assertEqual(({item["status"] for item in found.values()}, result["review"]), ({"moved"}, []))

    def test_rebind_after_review_and_no_silent_baseline_drop(self):
        self.file.write_text(self.body.replace("allowed", "!allowed"))
        doc = self.docs["flows/change.md"]
        doc["previous"] = snapshot(self.out / "flows/change.md")[0]["revision"]
        claims = doc.pop("claims")
        doc["body"] = "Updated after inspection"
        with self.assertRaisesRegex(ValueError, "reviewed claims"):
            self.save()
        claims["saves"][0]["text"] = self.file.read_text().rstrip("\n")
        doc["claims"] = claims
        self.assertEqual(self.save()["written"], ["flows/change.md"])
        self.assertEqual(check(self.out, self.root, ["flows/change.md"])["review"], [])

    def test_different_source_does_not_read_other_tree(self):
        result = check(self.out, self.out, ["flows/change.md"])
        self.assertEqual(result["note_issues"], {"flows/change.md": "different_source_root"})
        self.assertFalse(result["coverage"]["files_read"])

    def test_evidence_travels_with_the_repository(self):
        sidecar = self.out / "flows/.code-handover/change.md.json"
        self.assertTrue(sidecar.is_file())
        self.assertNotIn(str(self.root), sidecar.read_text(encoding="utf-8"))
        moved = self.root.parent / (self.root.name + "-clone")
        self.addCleanup(shutil.rmtree, moved, ignore_errors=True)
        shutil.copytree(self.root, moved, ignore=shutil.ignore_patterns("state"))
        with patch.dict("os.environ", {"CODE_HANDOVER_STATE_DIR": str(moved / "elsewhere")}):
            clean = check(moved / "docs", moved, ["flows/change.md"])
            self.assertEqual((clean["review"], clean["note_issues"], clean["unchanged_claims"]), ([], {}, 2))
            (moved / "Handle.java").write_text(self.body.replace("allowed", "!allowed"))
            change, = check(moved / "docs", moved, ["flows/change.md"])["review"]
            self.assertEqual(change["claim"], "saves")

    def test_strict_check_fails_only_for_stale_claims_and_annotates_them(self):
        args = ["--output", str(self.out), "check", "--root", str(self.root), "--strict", "--format", "github",
                "flows/change.md"]
        done = subprocess.run([sys.executable, "-B", str(WRITER), *args], capture_output=True,
                              env={**os.environ, "CODE_HANDOVER_STATE_DIR": str(self.root / "state")})
        self.assertEqual(done.returncode, 0)
        self.file.write_text(self.body.replace("allowed", "!allowed"))
        done = subprocess.run([sys.executable, "-B", str(WRITER), *args], capture_output=True,
                              env={**os.environ, "CODE_HANDOVER_STATE_DIR": str(self.root / "state")})
        self.assertEqual(done.returncode, 1)
        first = done.stdout.decode("utf-8").splitlines()[0]
        self.assertTrue(first.startswith("::warning file="))
        self.assertIn("Stale handover claim 'saves'", first)

    def test_per_user_state_from_0_2_0_is_still_read(self):
        from note_state import sidecar_file, state_file
        note = self.out / "flows/change.md"
        legacy = state_file(note)
        legacy.parent.mkdir(parents=True)
        shutil.move(sidecar_file(note), legacy)
        record = json.loads(legacy.read_text(encoding="utf-8"))
        for entry in record.values():
            entry.pop("source_rel", None)
            entry["source"] = str(self.root)
        legacy.write_text(json.dumps(record), encoding="utf-8")
        self.assertEqual(check(self.out, self.root, ["flows/change.md"])["unchanged_claims"], 2)

    def test_cross_file_policy_change_with_unchanged_caller(self):
        rule = self.root / "Limits.java"
        before = "static final int FREE_DAYS = 3;"
        rule.write_text(before)
        self.file.write_text("check(days > Limits.FREE_DAYS);")
        doc = self.docs["flows/change.md"]
        doc["previous"] = snapshot(self.out / "flows/change.md")[0]["revision"]
        caller = {"path": "Handle.java", "line": 1, "text": self.file.read_text()}
        doc["claims"] = {"public period": [caller, {"path": rule.name, "line": 1, "text": before}],
                         "access check is invoked": [caller]}
        self.save()
        rule.write_text(before.replace("3", "7"))
        result = check(self.out, self.root, ["flows/change.md"])
        review, = result["review"]
        self.assertEqual(review["claim"], "public period")
        self.assertEqual(review["evidence"], [{"path": "Limits.java", "line": 1, "length": 1, "status": "changed"}])
        self.assertEqual(result["unchanged_claims"], 1)


OLD = "    '/old-catalog': { redirect: { to: '/catalog', statusCode: 301 } },"
NEW = "    '/offers': { redirect: { to: '/catalog', statusCode: 301 } },"
ACTIONS = '''<template>
  <button :disabled="!canCompare" @click="select('new')">신규</button>
  <button :disabled="!canCompare" @click="select('rising')">상승폭</button>
</template>
<script setup>
const canCompare = hasPreviousSnapshot === true
function select(view) { if (canCompare) current.value = view }
</script>
'''
NEW_STATEMENT = "직전 집계가 확인되면 신규 진입을 볼 수 있다."
RISING_STATEMENT = "직전 집계가 확인되면 순위가 오른 항목을 볼 수 있다."


class FeatureCoverageTests(WorkspaceTestCase):
    """Registrations and source-reviewed statements in a handover."""

    def setUp(self):
        super().setUp()
        self.base = self.root
        self.source = self.base / "source"
        self.output = self.base / "output"
        self.review = self.base / "review.json"
        self.plan = self.base / "plan.json"

    def put(self, path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def config(self, *rules):
        return self.put(self.source / "web/nuxt.config.ts",
                        "export default defineNuxtConfig({\n  routeRules: {\n" + "\n".join(rules) + "\n  }\n})\n")

    def run_features(self, *paths, checks=False, draft=False, code=0):
        args = []
        if checks:
            args.extend(["--output", str(self.output)])
        args.extend(["features", "--root", str(self.source), *paths])
        if checks:
            args.extend(["--review", str(self.review)])
        if draft:
            args.extend(["--plan", str(self.plan)])
        exit_code, report, error = run_cli(WRITER, *args)
        self.assertEqual(exit_code, code, (report, error))
        return report

    def draft(self, text):
        return self.put(self.plan, json.dumps({"documents": {
            "index.md": {"body": "# Catalog\n\n[Catalog](details/catalog.md)\n"},
            "details/catalog.md": {"body": "# Catalog work\n\n## 담당 기능\n\n" + text + "\n"},
        }}, ensure_ascii=False))

    def expectation(self, statement=None, evidence=None, **overrides):
        result = {"status": "documented", "note": "details/catalog.md", "section": "담당 기능"}
        if statement is not None:
            result["statement"] = statement
        if evidence is not None:
            result["evidence"] = evidence
        return result | overrides

    def test_handlers_forms_and_jsx_actions_are_found_whatever_the_file_is_named(self):
        self.put(self.source / "api/Reports.java",
                 'package p;\n@RestController\nclass Reports {\n  @GetMapping("/api/reports")\n  Object list() { return 1; }\n}\n')
        self.put(self.source / "ui/cancel.jsp",
                 '<form method="post" action="/api/orders/${order.id}/cancel"><button>x</button></form>\n')
        self.put(self.source / "ui/Cancel.jsx",
                 'export const Cancel = () => <button onClick={() => { go("/a") }}>x</button>;\n'
                 '// <button onClick={ignored}>y</button>\n'
                 'const text = "<b onClick={nope}>";\n')
        report = self.run_features("api", "ui")
        self.assertEqual(report["summary"]["by_kind"], {"action": 1, "form": 1, "route": 1})
        self.assertEqual(sum(report["summary"]["busiest_files"].values()), 3)
        found = {(item["kind"], item["path"], item["entry"]) for item in report["features"]}
        self.assertEqual(found, {("route", "api/Reports.java", "GET /api/reports"),
                                 ("form", "ui/cancel.jsp", "POST /api/orders/${order.id}/cancel"),
                                 ("action", "ui/Cancel.jsx", 'onClick () => { go("/a") }')})

    def test_new_registration_in_an_existing_file_fails_and_redirect_must_match_source(self):
        path = self.config(OLD)
        relative = path.relative_to(self.source).as_posix()
        one, = self.run_features(relative)["features"]
        self.assertEqual((one["entry"], one["destination"], one["status_code"], one["line"]),
                         ("/old-catalog", "/catalog", 301, 3))
        self.put(self.review, json.dumps({one["id"]: self.expectation()}))
        self.draft(one["expected_row"])
        report = self.run_features(relative, checks=True, draft=True)
        self.assertTrue(report["feature_review"]["complete"])
        self.assertFalse(self.output.exists())
        self.draft(one["expected_row"].replace("301", "302"))
        report = self.run_features(relative, checks=True, draft=True, code=1)
        self.assertIn(one["id"], report["feature_review"]["invalid"])
        self.draft(one["expected_row"] + "\n" + one["expected_row"].replace("301", "302"))
        report = self.run_features(relative, checks=True, draft=True, code=1)
        self.assertIn("Conflicting redirect", report["feature_review"]["invalid"][one["id"]])
        self.draft(one["expected_row"])
        self.config(OLD, NEW)
        report = self.run_features(relative, checks=True, draft=True, code=1)
        added = next(entry for entry in report["features"] if entry["entry"] == "/offers")
        self.assertEqual(report["feature_review"]["missing"], [added["id"]])

    def test_dynamic_redirect_is_never_treated_as_a_fixed_default(self):
        path = self.config("    '/legacy': { redirect: { to: '/base', statusCode: 301, ...overrides } },")
        relative = path.relative_to(self.source).as_posix()
        feature, = self.run_features(relative)["features"]
        self.assertEqual(feature["kind"], "redirect")
        self.assertNotIn("expected_row", feature)
        self.put(self.review, json.dumps({feature["id"]: self.expectation()}))
        self.draft("The runtime settings supply the destination.")
        checked = self.run_features(relative, checks=True, draft=True, code=1)
        self.assertIn(feature["id"], checked["feature_review"]["invalid"])

    def test_manual_feature_and_supporting_action_use_current_evidence(self):
        relative = "web/pages/catalog.vue"
        self.put(self.source / relative, ACTIONS)
        first, second = self.run_features(relative)["features"]
        evidence = [{"path": relative, "line": first["line"], "text": ACTIONS.splitlines()[first["line"] - 1]}]
        note = self.expectation(NEW_STATEMENT, evidence)
        checks = {
            first["id"]: note,
            second["id"]: {"status": "supporting", "reason": "A secondary control shares this condition."},
            "manual:comparison-precondition": note,
        }
        self.put(self.review, json.dumps(checks, ensure_ascii=False))
        self.draft(NEW_STATEMENT)
        checked = self.run_features(relative, checks=True, draft=True, code=1)
        self.assertEqual(list(checked["feature_review"]["invalid"]), [second["id"]])
        second_line = second["line"]
        checks[second["id"]]["evidence"] = [{"path": relative, "line": second_line,
                                           "text": ACTIONS.splitlines()[second_line - 1]}]
        self.put(self.review, json.dumps(checks, ensure_ascii=False))
        self.assertTrue(self.run_features(relative, checks=True, draft=True)["feature_review"]["complete"])

    def test_pattern_sets_only_an_honest_gap_and_explicit_ids_win(self):
        relative = "web/pages/catalog.vue"
        self.put(self.source / relative, ACTIONS)
        first, second = self.run_features(relative)["features"]
        gap = {"status": "unverified", "reason": "Page behavior was not reviewed."}
        self.put(self.review, json.dumps({"web/pages/*#action:*": gap, "web/nothing/*": gap,
                                          first["id"]: {"status": "unverified", "reason": "Read separately."}}))
        self.draft("Catalog.")
        checked = self.run_features(relative, checks=True, draft=True, code=1)["feature_review"]
        self.assertEqual((checked["missing"], checked["complete"]), ([], False))
        self.assertEqual(checked["unverified"], {first["id"]: "Read separately.", second["id"]: gap["reason"]})
        self.assertEqual(list(checked["invalid"]), ["web/nothing/*"])
        self.put(self.review, json.dumps({"web/pages/*#action:*": {"status": "documented", "note": "x", "section": "y"}}))
        invalid = self.run_features(relative, checks=True, draft=True, code=1)["feature_review"]["invalid"]
        self.assertIn("only set the unverified status", invalid["web/pages/*#action:*"])

    def test_large_reviews_report_totals_and_reasons_instead_of_every_id(self):
        relative = "web/pages/many.vue"
        buttons = "\n".join(f"  <button @click=\"go{number}()\">b</button>" for number in range(40))
        self.put(self.source / relative, f"<template>\n{buttons}\n</template>\n")
        self.put(self.review, json.dumps({"web/pages/*": {"status": "unverified", "reason": "Not reviewed."}}))
        self.draft("Many.")
        checked = self.run_features(relative, checks=True, draft=True, code=1)["feature_review"]
        self.assertEqual((checked["unverified_total"], len(checked["unverified"])), (40, 25))
        self.assertEqual(checked["unverified_by_reason"], {"Not reviewed.": 40})
        self.assertEqual(checked["missing"], [])

    def gaps(self, *flags):
        exit_code, report, error = run_cli(WRITER, *flags[:-1], "features", "--root", str(self.source), ".", *flags[-1])
        self.assertEqual(exit_code, 0, (report, error))
        self.assertNotIn("features", report)
        return report["draft_gaps"]

    def sample_app(self):
        self.put(self.source / "api/orders.py", '@app.get("/api/orders")\ndef a(): ...\n'
                                                '@app.post("/api/orders/{id}/cancel")\ndef b(id): ...\n')
        for page in ("cart", "stock"):
            self.put(self.source / f"web/pages/{page}.vue", '<template><button @click="go()">x</button>'
                                                            '<a href="/help?from=x">h</a></template>\n')

    def test_a_draft_without_a_review_file_lists_what_it_leaves_out_grouped(self):
        self.sample_app()
        self.draft("`GET /api/orders` fills the cart screen.")
        gaps = self.gaps(["--plan", str(self.plan)])
        self.assertEqual(gaps["registrations"], {"api/orders.py": ["POST /api/orders/{id}/cancel"]})
        self.assertEqual(gaps["links"], {"/help": "web/pages/cart.vue"})
        self.assertEqual(gaps["screens_with_actions"], {"web/pages/stock.vue": 1})
        self.assertEqual(gaps["total"], {"registrations": 1, "links": 1, "screens_with_actions": 1})
        self.assertEqual(set(self.gaps(["--plan", str(self.plan), "--kind", "route"])["total"].items()),
                         {("registrations", 1), ("links", 0), ("screens_with_actions", 0)})

    def test_published_notes_are_compared_and_the_draft_replaces_the_note_it_rewrites(self):
        self.sample_app()
        self.put(self.output / "index.md", "# App\n\n`/help`, `POST /api/orders/{orderId}/cancel`\n")
        self.put(self.output / "details/catalog.md", "# Old\n\n`/api/orders` in `web/pages/stock.vue` and cart\n")
        self.assertEqual(self.gaps("--output", str(self.output), [])["total"],
                         {"registrations": 0, "links": 0, "screens_with_actions": 0})
        self.draft("Nothing.")
        gaps = self.gaps("--output", str(self.output), ["--plan", str(self.plan)])
        self.assertEqual(gaps["total"], {"registrations": 2, "links": 1, "screens_with_actions": 2})

    def test_long_gap_lists_are_cut_but_counted_and_an_empty_comparison_is_refused(self):
        for number in range(30):
            self.put(self.source / f"api/r{number}.py", f'@app.get("/r{number}")\ndef a(): ...\n')
        self.draft("Nothing.")
        gaps = self.gaps(["--plan", str(self.plan)])
        self.assertEqual((len(gaps["registrations"]), gaps["registrations_shown"], gaps["total"]["registrations"]),
                         (25, 25, 30))
        exit_code, report, _ = run_cli(WRITER, "--output", str(self.base / "none"), "features", "--root",
                                       str(self.source), ".")
        self.assertEqual(exit_code, 1)
        self.assertIn("No notes to compare", report["error"])

    def test_the_printed_plan_format_is_accepted_by_save(self):
        _, example, _ = run_cli(WRITER, "example")
        self.put(self.source / "src/App.java", "class App {}\n")
        documents = {name.replace("<component>", "app").replace("<flow>", "start"): doc
                     for name, doc in example["documents"].items()}
        for doc in documents.values():
            doc["claims"] = {"app": [{"path": "src/App.java", "line": 1, "text": "class App {}"}]}
        documents["index.md"]["sections"]["navigation"] = " ".join(
            f"[n]({name})" for name in documents if name != "index.md")
        self.put(self.plan, json.dumps({"documents": documents}))
        exit_code, report, error = run_cli(WRITER, "--output", str(self.output), "save", "--root", str(self.source),
                                           "--plan", str(self.plan))
        self.assertEqual((exit_code, len((report or {}).get("written", []))), (0, 4), (report, error))

    def test_kind_filter_trims_the_listing_but_not_the_review(self):
        relative = "web/pages/catalog.vue"
        self.put(self.source / relative, ACTIONS + '<a href="/offers">offers</a>\n')
        report = self.run_features(relative)
        kinds = {feature["kind"] for feature in report["features"]}
        self.assertGreater(len(kinds), 1)
        exit_code, filtered, _ = run_cli(WRITER, "features", "--root", str(self.source), relative, "--kind", "navigation")
        self.assertEqual(exit_code, 0)
        self.assertEqual({feature["kind"] for feature in filtered["features"]}, {"navigation"})
        self.assertEqual(filtered["summary"]["omitted_by_kind_filter"],
                         len(report["features"]) - len(filtered["features"]))
        self.assertEqual(filtered["summary"]["by_kind"], report["summary"]["by_kind"])

    def test_missing_and_opposite_action_prose_fail_with_exact_source_evidence(self):
        relative = "web/pages/catalog.vue"
        self.put(self.source / relative, ACTIONS)
        rows = self.run_features("web")["features"]
        self.assertEqual([row["binding"] for row in rows], ["select('new')", "select('rising')"])

        def assess(row, statement):
            return self.expectation(statement, [
                {"path": relative, "line": row["line"], "text": ACTIONS.splitlines()[row["line"] - 1]},
                {"path": relative, "line": 6, "text": ACTIONS.splitlines()[5]},
            ])

        records = {row["id"]: assess(row, statement)
                   for row, statement in zip(rows, (NEW_STATEMENT, RISING_STATEMENT))}
        self.put(self.review, json.dumps(records, ensure_ascii=False))
        self.draft(NEW_STATEMENT + "\n\n" + RISING_STATEMENT)
        report = self.run_features("web", checks=True, draft=True)
        self.assertTrue(report["feature_review"]["complete"])
        self.assertEqual(rows[0]["conditions"], {":disabled": "!canCompare"})

        self.draft(NEW_STATEMENT)
        report = self.run_features("web", checks=True, draft=True, code=1)
        self.assertEqual(list(report["feature_review"]["invalid"]), [rows[1]["id"]])

        self.draft(NEW_STATEMENT + "\n\n직전 집계가 없어도 순위가 오른 항목을 볼 수 있다.")
        report = self.run_features("web", checks=True, draft=True, code=1)
        self.assertEqual(list(report["feature_review"]["invalid"]), [rows[1]["id"]])

        fence = chr(96) * 3
        self.draft(NEW_STATEMENT + "\n\n" + fence + "\n" + RISING_STATEMENT + "\n" + fence
                   + "\n<!-- " + RISING_STATEMENT + " -->")
        report = self.run_features("web", checks=True, draft=True, code=1)
        self.assertIn(rows[1]["id"], report["feature_review"]["invalid"])

        self.draft(fence + "\n<!-- literal comment example\n" + fence + "\n\n"
                   + NEW_STATEMENT + "\n\n" + RISING_STATEMENT)
        self.assertTrue(self.run_features("web", checks=True, draft=True)["feature_review"]["complete"])

        self.draft(NEW_STATEMENT + "\n\n" + RISING_STATEMENT)
        self.put(self.source / relative, ACTIONS.replace("hasPreviousSnapshot === true", "hasPreviousSnapshot === false"))
        report = self.run_features("web", checks=True, draft=True, code=1)
        self.assertEqual(set(report["feature_review"]["invalid"]), records.keys())

    def test_published_note_must_be_reachable_and_unverified_is_incomplete(self):
        path = self.config(OLD)
        relative = path.relative_to(self.source).as_posix()
        entry, = self.run_features("web")["features"]
        self.put(self.review, json.dumps({entry["id"]: self.expectation()}))
        self.put(self.output / "index.md", "# Index with no link")
        self.put(self.output / "details/catalog.md", "# Catalog\n\n## 담당 기능\n\n" + entry["expected_row"])
        checked = self.run_features("web", checks=True, code=1)
        self.assertIn(entry["id"], checked["feature_review"]["invalid"])
        self.put(self.output / "index.md", "# Index\n\n[Catalog](details/catalog.md)")
        self.assertTrue(self.run_features(relative, checks=True)["feature_review"]["complete"])

        self.put(self.review, json.dumps({entry["id"]: {"status": "unverified", "reason": "check active config"}}))
        checked = self.run_features("web", checks=True, code=1)
        self.assertEqual(checked["feature_review"]["unverified"], {entry["id"]: "check active config"})

    def test_relevant_registrations_across_web_stacks(self):
        self.config("    // '/ignored': { redirect: { to: '/catalog', statusCode: 301 } },", OLD)
        self.put(self.source / "web/pages/catalog.vue", '''<template>
<!-- <button @click="ignoreComment()">X</button> -->
<NuxtLink to="/catalog">Catalog</NuxtLink>
<button @click.prevent="openCatalog()">Catalog</button>
</template>
<script setup>
const example = '<button @click="ignoreScript()">X</button>'
</script>
''')
        self.put(self.source / "web/src/App.tsx", '''import { Route } from 'react-router-dom'
export function App() {
  return <Route path="/saved" element={<Saved />} />
}
const staticRoute = <Route data-path="/fallback" path={'/catalog'} element={<Catalog />} />
const runtimeRoute = <Route path={'/dynamic' + suffix} element={<ComputedPage />} />
''')
        self.put(self.source / "web/server.js", "app.get('/items', listItems)")
        self.put(self.source / "server/ItemController.java", '''package demo;
@RestController
@RequestMapping("/catalog")
public class ItemController {
    @GetMapping("/items")
    public String items() { return "items"; }
}
''')
        self.put(self.source / "legacy/catalog.htm", '''<form action="/catalog" method="post">
    <button onclick="checkForm()">Search</button>
</form>
''')
        actual = self.run_features("web", "legacy", "server")["features"]
        pairs = {(record["kind"], record["entry"]) for record in actual}
        self.assertIn(("redirect", "/old-catalog"), pairs)
        self.assertIn(("navigation", "/catalog"), pairs)
        self.assertEqual({entry for kind, entry in pairs if kind == "route"},
                         {"/saved", "/catalog", "GET /items", "GET /catalog/items"})
        self.assertIn(("form", "POST /catalog"), pairs)
        self.assertEqual({row["binding"] for row in actual if row["kind"] == "action"}, {"openCatalog()", "checkForm()"})


class WorkflowCommandTests(unittest.TestCase):
    def test_a_path_the_system_cannot_resolve_is_still_annotated(self):
        with patch.object(Path, "resolve", side_effect=OSError(123, "syntax is incorrect")):
            self.assertEqual(handover.repository_path(Path("docs/a.md")), Path("docs/a.md"))

    def test_pull_request_controlled_text_cannot_inject_commands(self):
        result = {"review": [{"note": "n,ote::x.md", "claim": "50%\n::error::pwned",
                              "evidence": [{"path": "a:b.py", "line": 3, "status": "changed"}]}],
                  "undocumented_routes": {"listed": [{"path": "w,e::ird.py", "line": 4, "entry": "GET /x\r\n::error::y"}]},
                  "moved": [{"note": "m,v::x.md", "claim": "c", "evidence": [
                      {"path": "p\n::error::q", "line": 1, "status": "moved", "current_line": 2}]}],
                  "note_issues": {"b,a::d.md": "invalid_record"}, "unchanged_claims": 0,
                  "record_errors": {"b,a::d.md": "bad\n::error::z"}}
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            handover.annotations(result, Path("docs"), Path("."))
        lines = out.getvalue().splitlines()
        self.assertEqual(len(lines), 4)
        moved = lines.pop(2)
        self.assertEqual(moved, "::notice file=docs/m%2Cv%3A%3Ax.md::Cited lines moved but did not change: "
                                "p%0A::error::q:1 is now line 2")
        self.assertTrue(all(line.startswith(("::warning file=", "::notice file=")) for line in lines))
        # Data after the closing `::` stays on one line, so `::error::` inside it is not a command.
        issue, warning, notice = (line.split("::")[1] for line in lines)
        self.assertEqual((issue.count(","), issue.count(":")), (0, 0))
        self.assertIn("bad%0A::error::z", lines[0])
        self.assertEqual((warning.count(","), warning.count(":")), (0, 0))
        self.assertEqual(notice.count(","), 1)
        self.assertEqual(notice.count(":"), 0)
        self.assertIn("50%25%0A::error::pwned", lines[1])
        self.assertNotIn("n,ote", lines[1])


class SaveSafetyTests(WorkspaceTestCase):
    """Characterization of what `save` does when the folder changes under it. Pins behavior before refactoring."""

    def setUp(self):
        super().setUp()
        self.out = self.root / "docs"
        (self.root / "Rule.java").write_text("limit = 3;\n", encoding="utf-8")
        self.docs = {"index.md": {"body": "[A](a.md)\n[B](b.md)"},
                     "a.md": {"body": "one"}, "b.md": {"body": "two"}}

    def write(self, *replace):
        return save(self.out, self.root, {"documents": self.docs}, replace)

    def claims(self, text="limit = 3;"):
        return {"limit": [{"path": "Rule.java", "line": 1, "text": text}]}

    def test_a_body_that_carries_a_state_marker_is_refused(self):
        self.docs["a.md"]["body"] = f"<!-- code-handover generated sha256:{'0' * 64} -->\ntext"
        with self.assertRaisesRegex(ValueError, "Pass only the Markdown body for a.md"):
            self.write()
        self.assertFalse(self.out.exists())

    def test_a_tracked_note_from_another_source_root_needs_explicit_replacement(self):
        self.docs["a.md"]["claims"] = self.claims()
        self.write()
        elsewhere = self.root / "other"
        elsewhere.mkdir()
        (elsewhere / "Rule.java").write_text("limit = 3;\n", encoding="utf-8")
        with self.assertRaises(SaveError) as ctx:
            save(self.out, elsewhere, {"documents": self.docs}, ())
        self.assertEqual(ctx.exception.report["conflicts"]["a.md"]["reason"], "different_source_root")
        self.assertEqual(ctx.exception.report["written"], [])

    def test_an_unchanged_tracked_note_keeps_its_baseline_without_new_claims(self):
        self.docs["a.md"]["claims"] = self.claims()
        self.write()
        del self.docs["a.md"]["claims"]
        self.assertEqual(self.write()["written"], [])
        (self.root / "Rule.java").write_text("limit = 9;\n", encoding="utf-8")
        change, = check(self.out, self.root, ["a.md"])["review"]
        self.assertEqual(change["claim"], "limit")

    def test_a_file_created_while_preparing_stops_the_save_before_any_write(self):
        real = handover.verified_links

        def intrude(*args, **kwargs):
            self.out.mkdir(exist_ok=True)
            (self.out / "b.md").write_bytes(b"someone else")
            return real(*args, **kwargs)

        with patch.object(handover, "verified_links", intrude), self.assertRaises(SaveError) as ctx:
            self.write()
        self.assertIn("Changed during preparation", ctx.exception.report["error"])
        self.assertEqual(ctx.exception.report["written"], [])
        self.assertEqual((self.out / "b.md").read_bytes(), b"someone else")
        self.assertFalse((self.out / "index.md").exists())

    def test_a_change_between_two_publications_stops_at_the_index_after_the_notes_are_written(self):
        real = handover.save_record
        calls = []

        def intrude(path, records):
            calls.append(path.name)
            if len(calls) == 1:
                (self.out / "index.md").write_bytes(b"someone else")
            return real(path, records)

        self.out.mkdir()
        with patch.object(handover, "save_record", intrude), self.assertRaises(SaveError) as ctx:
            self.write()
        report = ctx.exception.report
        self.assertIn("Changed before publication: index.md", report["error"])
        self.assertEqual(report["written"], ["a.md", "b.md"])
        self.assertEqual(report["pending"], ["index.md"])
        self.assertEqual((self.out / "index.md").read_bytes(), b"someone else")

    def test_a_rewrite_racing_the_replace_leaves_the_users_version_and_restores_state(self):
        self.write()
        self.docs["a.md"].update(body="newer", previous=snapshot(self.out / "a.md")[0]["revision"])
        target = self.out / "a.md"
        real = handover.save_record
        done = []

        def intrude(path, records):
            if path == target and not done:
                done.append(1)
                real(path, records)
                target.write_bytes(b"user typed this")
                return None
            return real(path, records)

        with patch.object(handover, "save_record", intrude), self.assertRaises(SaveError) as ctx:
            self.write()
        self.assertIn("Changed before publication: a.md", ctx.exception.report["error"])
        self.assertEqual(target.read_bytes(), b"user typed this")
        self.assertEqual(snapshot(target)[0]["state"], "edited")


if __name__ == "__main__":
    unittest.main()
