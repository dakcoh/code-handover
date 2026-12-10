<h1 align="center">
  <img src="docs/assets/code-handover-mark.svg" width="368" alt="Code Handover">
</h1>

<p align="center">Reads a codebase and writes an evidence-backed handover: what the service does, who owns which business work, and how a chosen workflow runs from entry point to data change.</p>

<p align="center">English · <a href="README.md">한국어</a></p>

<p align="center">
  <a href="https://github.com/dakcoh/code-handover/actions/workflows/test.yml"><img src="https://github.com/dakcoh/code-handover/actions/workflows/test.yml/badge.svg" alt="tests"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/dakcoh/code-handover" alt="license"></a>
</p>

Works with Codex and Claude Code. Output is Markdown in a folder you choose (or chat). Every claim about behavior cites a source path, line and symbol, and the cited lines are fingerprinted so the documents can tell you when they go stale.

## When the code changes, the document tells you

A handover starts going stale the day it is written. Each claim stores a fingerprint of the source lines it cites, and `check` compares them again later. In CI, a pull request that edits a cited line gets a warning naming the claim.

```text
::warning file=details/flows/cancel.md::Stale handover claim '실패하면 409': mvc/OrderController.java:15 changed
```

- Read-only on your code: no network, no subprocesses, no code execution, enforced by tests ([SECURITY.md](SECURITY.md)).
- Writes only to the output folder you choose. Fingerprints sit beside the notes in `.code-handover/` with no source text and no absolute paths, so the folder can be committed and checked in CI.

GitHub Actions:

```yaml
- uses: dakcoh/code-handover@main
  with:
    docs: docs/shop_code-handover/shop_20261210090000
```

Locally: `python scripts/handover.py --output <docs folder> check --root <source> --strict`. `--strict` also fails when nothing was checked (a wrong docs folder or root) or an evidence record is unreadable; hand-edited notes keep their recorded claims checked. Add `--discover <source paths>` to also list registered routes no note mentions (candidates only). Cited lines that only moved are listed and do not fail.

Full example: [examples/handover-drift.yml](examples/handover-drift.yml).

## Install

```sh
npx skills add dakcoh/code-handover --skill code-handover --skill handover-review --skill handover-audit
```

For the session-start hook as well, clone the repository and run `claude plugin marketplace add .` then `claude plugin install code-handover@code-handover` (Claude Code), or `codex plugin marketplace add .` (Codex). Python 3.9+ powers the helper tools; the hook needs Node.js. Details: [docs/INSTALLATION.md](docs/INSTALLATION.md).

## First request

> Write a handover for this whole project. Put the main business functions, technologies and versions on the first page and save it under `docs/`.

Invoke `/code-handover` (Claude Code) or `$code-handover` (Codex), or just ask. For an open-ended request the skill first shows a component map and business candidates, then waits for you to choose the depth. Skills: `code-handover` (write), `handover-review` (check a document or change against current code), `handover-audit` (readiness gaps and unused-code candidates).

## What is supported

| Level | Stack | What you get |
|---|---|---|
| Dedicated tracing | Java Spring MVC / Servlet / JSP, MyBatis, JPA | Request to handler, storage and event publication; unused private-method candidates |
| Dedicated tracing | Nuxt / Vue | Caller to server handler, browser and SSR separately, Compose/Nginx path candidates |
| Partial | React, Express, static HTML, JSP forms | Route and request matching, screen entry points and event handlers |
| Route list | Flask, FastAPI, Django, NestJS, Go | `METHOD /path` registrations with line numbers, to find features missing from the document |
| Encoding | UTF-8; Korean legacy CP949 (EUC-KR) | CP949 sources are read when Hangul is present, and the files are named in `coverage.encodings`. UTF-16 and Western legacy encodings are skipped and reported |
| Generic | Anything else | Build-file version clues, search, excerpts and evidence verification; follow calls by reading |

## Verification

- **Unit tests** (`python -m unittest discover -s tests`): Ubuntu and Windows, Python 3.9 and 3.13 in CI.
- **Tool benchmark** (`benchmarks/score_web_orders.py`): 8 required connections found and 4 wrong conclusions avoided on a synthetic order-cancellation service.
- **Document scoring** (`benchmarks/score_handover_docs.py`): scores any run's output with no model: delivery validation, whether each cited `path:line` exists, required facts and forbidden conclusions from an answer key. Use it to compare runs with and without the skill.
- **Drift mutation test** (`benchmarks/drift_mutation.py`): edits each cited span in a scratch copy and checks that exactly the claims citing it are flagged, edits elsewhere stay silent, and inserted lines are reported as `moved`.

### With and without the skill

One run each on a real Spring Boot and Nuxt service, same model:

| | With skill | Without |
|---|---:|---:|
| Claims tracked against source changes | **97** | 0 |
| Stale-claim detection over 155 edits to cited lines | **0 missed, 0 false alarms** | not available |
| Handover questions answerable from the documents (out of 40) | 27.0 | 24.0 |
| Of those, the core computation flow (out of 8) | 4.0 | **7.5** |
| Accurate statements in a random sample of 30 | 28 | **30** |
| Time / tool calls | 13.7 min / 142 | **8.4 min / 86** |

**The skill did not win on first-draft accuracy or cost.** Its benefit is finding the claims to fix after the source changes. The weaknesses this comparison exposed have been addressed but not yet re-measured. Treat one or two runs per side as a trend; see the [full results and caveats](benchmarks/results.md) (Korean).

## Security

Python helpers use only the standard library, make no network requests and start no other programs. They read the source root you give and write the output folder you give. `tests/test_security.py` enforces this. See [SECURITY.md](SECURITY.md).

[Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [MIT License](LICENSE)
