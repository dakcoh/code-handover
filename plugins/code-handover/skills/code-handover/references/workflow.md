# Markdown layout and update rules

## Choose a document directory

- A new handover goes in `<parent>/<project>_code-handover/<project>_YYYYMMDDHHmmss/`. Use the source directory name as `<project>` and local time for the run timestamp. Suggest `docs/` as the parent when the user has no preferred location.
- If the user names the project handover folder, create the dated directory directly inside it. If the user requests an exact final directory or chooses an earlier run for a refresh, use that directory. Resolve relative paths against the source root unless another base was specified.
- Put `index.md` and `details/` at the root of each run. Keep the same run directory and document names when retrying or updating that run. Store development diagnostics separately.

Run `python handover.py destination --root <source> [--parent <directory>]` to calculate the path before saving. Pass the returned `output` path or the selected exact directory to the writer as `--output` for `inspect`, `save` or `check`.

## Verify whole-project coverage

At depth 2 and above, reconcile each application and job discovered by the first survey. With Python available, run `probe.py --root <repository> feature-inventory <selected-app-or-module-paths>` for conventional entry files. Otherwise list and reconcile those entries with the workspace file tools. Its list uses the explicit scope and exclusions. Account for framework route rules, custom router registrations, template bindings and event schedules by reading the registration sources as well.

- For a web app read the layout, primary and secondary navigation and route registrations. Check pages reachable by a deep link or access guard, aliases and redirects, and server routes. Inspect actions embedded in confirmed screens and the app shell, such as opening a login or account panel, saving an item, exporting results or submitting a form. Follow the binding to establish the result and the permission or state that controls it. When several routes share one workflow, present the workflow once and identify the variants.
- For an API or job, reconcile actual registrations and describe the public, administrator, scheduled or internal work they perform. Group by business outcome. Include a meaningful capability from each group. Document representative end-to-end flows at greater depth, with branch and data evidence.
- For a complete handover, mark every inventory entry after reviewing its role. Pass a temporary JSON object to `feature-inventory --review <file>`. Each key is the reported source-relative path and each value has a `status` (`documented`, `redirect`, `supporting`, `unverified`) and a `description` explaining its actual function, destination, supporting role or missing evidence. Check the result after source selection. Missing or invalid entries require a follow-up read or an explicit reason. Keep the review file outside the delivery folder.

First run `features --draft <draft>` to list what the draft leaves out, and `gaps --root <source> --draft <draft>` to list what its author did not open. `unread` holds files that the cited code calls and no note cites, heaviest calculation first, with the lines to open; `skimmed` holds cited files whose calculations sit far from any cited line; `operations` holds access, limit, deploy, rollback, retention and alert code whose term appears in no note. Rows are candidates found by name and by arithmetic, constants and queries, so read before concluding. Use [feature verification](feature-verification.md) to match individual registrations and source-reviewed behaviors to document sections. Set the expected result from source before reviewing the draft. For chat-only or Python-free output, compare those results with the response or notes before delivery. The conventional file inventory records file review. In the result, report the features checked and the conditions or behaviors still unverified.

## Handover documents

Use the [document standard](document-standard.md) to decide which notes and diagrams the selected scope needs.

- Lead `index.md` with the service's purpose and observable user outcome. Name a particular user role only when the source supports it. If the destination of a screen request depends on deployment, retain that condition in the overview, tables and diagrams as well as the detailed flow. Describe the role of each confirmed execution unit and the main path from input or data production to consumer. When the user selected one workflow, give brief project context from existing verified declarations and link to the detailed workflow. Mark the scope of deeper investigation. Present roles and relationships in a short table or diagram when they make the structure easier to grasp. Put date, source basis, mode, scope, language and destination under coverage. Depth 1 or an architecture overview needs only the index.
- For new output folders, keep `index.md` at the root and place all supporting files below `details/`. Use a stable lowercase kebab-case filename per domain and a heading per feature. At depth 2, give its purpose, entry point and representative evidence. At depth 3, explain the trigger, branches, identifiers and state changes. Use `details/flows/<workflow>.md` for a cross-domain flow and keep calls and events in execution order. When refreshing existing documents, reuse the paths already linked in their index.
- For a workflow, show the essential steps in execution order. Give each cross-component handoff a caller or publisher, receiver or destination, data passed, and source evidence. Label a missing receiver as unverified at that step. Use a numbered list or short table, or a Mermaid diagram when branching makes the text hard to follow.
- Lead a detail note with the business answer and the first symbol to investigate. Follow the fixed section order in the document standard. Cite code as file name and line, with the symbol in the sentence when it is worth searching for. Link only to handover documents or images inside the output folder.
- In a feature entry, cite a registration or binding for the entry point and a call, branch, query or mapping for any claim about its behavior. Use the [evidence rules](evidence.md) to handle conflicting notes and code. Keep unresolved behavior distinct from confirmed registrations.
- Summarize coverage for this run, distinguishing candidate filenames, content searches and opened files. On a partial rerun, keep existing valid links to unselected notes and distinguish those earlier notes from the current analysis.

Write headings, table rows and link labels in terms of tasks, data and outcomes. Explain every connection in the main text before citing it. Use a small set of descriptive links for decisive evidence, with more granular source anchors in the saved claims. Before delivery, read only the headings, summary and table or diagram. They should explain what the service does, which components participate and what result the selected workflow produces. Move technical detail under the relevant step when it helps answer a design, maintenance or troubleshooting question.

For a repository-wide handover, compare the index against the initial component map. Put sibling applications at the same level in the index. Distinguish subprocesses from shared libraries and use one row per responsibility when a single build tree contains several processes. Label the components with representative flows and any remaining coverage gaps.

## Before the first write

With Python available, use the packaged writer for all file output. Draft one Markdown file per note in a temporary folder outside the destination, under the names the notes will have:

```text
draft/
  index.md
  details/<component>.md
  details/flows/<flow>.md
  claims.json          (optional)
```

Each file starts with `# title` and uses the `##` headings of its template in order; `handover.py example` prints them. `claims.json` maps a note to its claims: `{"details/flows/order.md": {"주문 취소 조건": [{"path": "src/Order.java", "line": 12, "text": "<the complete line>"}]}}`. Saving a draft refreshes notes that nobody edited and asks before touching the others. To update an existing note, read its saved version first and carry its tracked claims over.

A JSON plan does the same in one file. Use it when a program builds the notes. First run `python handover.py --output <destination> inspect index.md <selected-notes...>` from the skill's scripts directory. For each existing target copy its raw-file `revision` into the plan as `previous` when you read the version you intend to update. Re-read and merge when the saved revision has changed. Pass a template and every section value, as in this plan for the Korean index template.

Section keys by template, in document order:

| template | sections |
|---|---|
| `index` | `title`, `overview`, `business_map`, `structure`, `stack`, `navigation`, `first_checks`, `coverage` |
| `architecture` | `title`, `boundaries`, `components`, `data_flow`, `storage`, `impact`, `evidence`, `coverage` |
| `component` | `title`, `role`, `responsibilities`, `workflow`, `troubleshooting`, `evidence`, `coverage` |
| `flow` | `title`, `outcome`, `inputs`, `data_flow`, `recovery`, `evidence`, `coverage` |

An unchanged, previously generated index can be replayed with its earlier section set. When revising it, supply `business_map` and `stack` alongside the other index fields.

```json
{
  "documents": {
    "index.md": {
      "template": "index",
      "sections": {
        "title": "상품 프로젝트 인수인계",
        "overview": "상품을 조회하는 API다.",
        "business_map": "상품 조회로 판매 중인 상품 정보를 얻는다. 담당 구성은 상품 API이며 아래 읽기 순서에서 라우트 등록을 확인한다.",
        "structure": "요청은 상품 라우트로 들어간다.",
        "stack": "상품 API는 JavaScript로 작성했다. 런타임 버전을 지정한 선언은 확인 범위에 없다.",
        "navigation": "상품 조회의 진입점은 `routes.js:1`의 `register`다.",
        "first_checks": "요청의 경로와 HTTP 메서드를 확인한다.",
        "coverage": "로컬 라우트 선언을 확인했다."
      },
      "claims": {
        "상품 조회 경로": [
          {"path": "routes.js", "line": 1, "text": "register(\"/items\");"}
        ]
      }
    }
  }
}
```

For each behavior whose change would mislead the next developer, give a stable claim name and the exact complete lines you reviewed, without an extra newline after the last line. Include separate spans for related routing, branches, calls, queries or configuration. Make the block wide enough to capture changes that can alter the claim. The writer stores source locations and fingerprints in a `.code-handover/` folder next to each note. A navigation-only index may omit claims.

Track a policy at its use site and in the files that define it. Before saving, ask which claim would become stale if only a threshold, allowed set, error mapping or query boundary changed. Attach that declaration to every affected claim (including a policy repeated in the index), or keep the policy in one detail note and link to it from the index.

1. Work out the complete set of paths in memory, including `index.md` and every selected detail note. Consult the existing index for the same domain or flow so a rerun reuses its path. A path already assigned to another scope needs a distinct filename. Preserve unselected notes.
2. Inspect every intended target. A new path can be created. An existing file can be refreshed automatically when its contents match the recorded revision or a valid legacy marker. Edited or manual files require a user choice.
3. If any target needs that choice, list the affected paths in chat and ask for another destination or permission to replace the named files. **End the turn before creating directories, detail files or an index.** After the reply, resolve the complete set again. A confirmed destination alone authorizes no replacement of manually written or edited files.

## Save and resume

Write only the readable Markdown. The Python writer keeps fingerprints and evidence metadata in `.code-handover/` beside each note, with the source root stored relative to the note, so the folder keeps working when committed, cloned or copied together with the source. Records written by 0.2.0 in per-user state are still read and move into the folder on the next save. Existing notes with valid embedded metadata switch to clean Markdown on their next save. A note copied without its `.code-handover/` folder is treated as manual. In the Python-free fallback, document updates require confirmation when ownership cannot be verified.

`python handover.py example` prints the draft headings and the plan format; use it instead of reading the scripts. Run `python handover.py --output <destination> save --root <source> --draft <folder>` (or `--plan <plan.json>`, or the JSON through UTF-8 stdin). `--output` is a global option: it goes before the subcommand for `save`, `validate`, `check` and `inspect`. `save` writes only Markdown. Write any SVG or PNG yourself under `<destination>/details/assets/` before `validate`, which checks that each image exists and is linked. Link each selected note from the merged index and retain links to earlier notes. Cite source in inline code as `OrderService.java:37`, with folders in front when several files share the name; a full path works too. `save` rewrites every citation to the shortest name that is unique in the note, moves citations scattered through a paragraph or table cell to its end, and lists the full paths under `## 인용한 파일`. It refuses a name that fits several files and a line past the end of the file. Citations in code blocks stay as written. Use relative Markdown links for notes and SVG or PNG images. The writer checks links before publication and rejects links that leave the output folder. Check section anchors when adding them. Older plans can still provide `body`; remove outgoing links from old notes when refreshing them.

The writer validates the full plan before publishing, skips identical documents and publishes the index last. A conflict reports the affected names and current revisions. Only after explicit approval to replace a specific manual file, pass its revision and `--replace <name>`. On interruption use `written` and `pending`, then inspect the current revisions and retry. Each file is published individually. If Python is unavailable, follow the same inspection, collision and index-last rules manually and record that fingerprint checks were unavailable.

## Refresh changed evidence

Before handing over files, run `python handover.py --output <destination> validate`. This checks the published index and linked notes, local file links, Markdown heading anchors, return links, unclosed code blocks, unquoted parentheses in flowchart labels and basic image format. `hard_to_read` lists long or citation-heavy lines to split; it does not fail the check. It needs only the document folder and exits nonzero for a delivery issue. Use links to plain Markdown headings for portable section navigation. Compare the arrows and labels of each diagram with the source; `validate` does not check the rest of the Mermaid syntax. The source-based `check` below answers a separate question about recorded evidence.

Run `python handover.py --output <destination> check --root <source> [notes...]`. `review` lists claims to read again. `moved` lists claims whose lines are identical but sit elsewhere in the file; correct those line numbers the next time you save the note. A cited line that moved past another cited line is `reordered`, and one with identical copies in the file can be `ambiguous`; both stay in `review`. Add `--strict` to exit 1 when a claim needs review, when a note is `missing`, has an `invalid_record` (see `record_errors`) or a `different_source_root`, or when no tracked claim was checked at all (usually a wrong `--output` or `--root`); `strict_failures` lists the reasons. Add `--format github` to print workflow annotations (the repository's `action.yml` wraps both for CI). Add `--discover <source paths>` to also list registered routes and forms under those paths that no checked note mentions (candidates; new features are otherwise invisible to `check`). An explicit note list checks just those notes. The default reads the index and the notes it links. Read `note_issues` as well as `review`. Older notes without fingerprints are `untracked`; establish their first baseline by reading the supporting code. A hand-edited note is reported as `edited` and its recorded claims are still checked, because fingerprints describe the source rather than the note text; re-save it to record claims for the new wording.

Reopen the changed or reordered span, or relocate an ambiguous span, then follow the affected call, condition or query far enough to verify its meaning. Update the statement and its reviewed excerpts in the same save. When submitting a tracked note, supply the full set of its claims. You may reuse its identical visible body without resubmitting claims to preserve the previous baseline. The check reads each referenced source file once per run. It detects changes to recorded spans; code inserted around a moved span, new callers, new features and configuration outside those spans require discovery.
