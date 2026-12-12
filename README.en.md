<p align="center"><img src="docs/assets/logo.svg" width="88" alt="Code Handover logo"></p>

<h1 align="center">Code Handover</h1>

<p align="center">
  <b>Turns an unfamiliar codebase into a handover document,<br>and tells you which parts to recheck when the code changes.</b>
</p>

<p align="center">
  <a href="https://github.com/dakcoh/code-handover/actions/workflows/test.yml"><img src="https://github.com/dakcoh/code-handover/actions/workflows/test.yml/badge.svg" alt="tests"></a>
  <a href="https://github.com/dakcoh/code-handover/releases"><img src="https://img.shields.io/github/v/release/dakcoh/code-handover" alt="release"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/dakcoh/code-handover" alt="license"></a>
</p>

<p align="center">For Codex and Claude Code · <a href="README.md">한국어</a></p>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-en-dark.svg">
  <img src="docs/assets/hero-en-light.svg" width="880" alt="A cancellation rule changes in OrderService.java, and the handover sentence that cites that line is marked for another look">
</picture>

## Get started

**1. Install.** Run this in the project you want to hand over.

```sh
npx skills add dakcoh/code-handover --skill code-handover --skill handover-review --skill handover-audit
```

**2. Ask in a new chat.** In Codex, use `$` instead of `/`.

```text
/code-handover Write a handover for this whole project and save it under docs/.
```

Without a scope, it first shows the components and main business functions, then asks how far to go. The helper tools need Python 3.9 or later. To install as a plugin, see the [installation guide](docs/INSTALLATION.md) (Korean).

<details>
<summary><b>Other things to ask</b></summary>

| You want to know | Ask |
|---|---|
| What one action does and how it fails | `/code-handover` Follow the cancel-order button to the stored change and its events. |
| Who owns what | `/code-handover` Explain what the web app, API and batch job are each responsible for. |
| Whether a document still matches the code | `/handover-review` Check this handover against the current code. |
| What a handover is missing | `/handover-audit` Check how ready this project is to hand over. |

</details>

## What you get

Open `index.md` and pick the work you own; it links to the details.

```text
docs/shop_code-handover/shop_20261210090000/
├── index.md               start here: summary, diagram, reading order
└── details/
    ├── architecture.md    execution units and data flow
    ├── order-api.md       what a component owns
    └── flows/
        └── cancel.md      one workflow: conditions, writes, failure and recovery
```

### Example: a shop handover

An imaginary service. Customers order products and cancel orders. The web app calls the order API, and a batch job collects orders every night.

```mermaid
flowchart LR
  customer([Customer]) -->|orders, cancels| web[Shop web]
  web -->|requests| api[Order API]
  api -->|writes| db[(Order DB)]
  batch[Settlement batch] -->|reads nightly| db
```

| Business function | What the user gets | Open first |
|---|---|---|
| Cancel an order | Cancelled at once before shipping, and the refund starts | `flows/cancel.md` |
| Settle sales | Yesterday's sales, ready in the morning | `flows/settlement.md` |

**When a cancellation is refused** · An order that has shipped cannot be cancelled. The customer sees "This order is already on its way." (`OrderService.java:37`)

The fixed headings are Korean; the text follows the language you ask in.

## It tells you when the code changes

Each statement remembers the code lines behind it. When those lines change, the statement is listed for another look. Add it to GitHub Actions to check every pull request.

```yaml
- uses: dakcoh/code-handover@v0.4.0
  with:
    docs: docs/shop_code-handover/shop_20261210090000
```

See [handover-drift.yml](examples/handover-drift.yml) for the whole file.

<details>
<summary><b>Check on your own machine, and what counts as a failure</b></summary>

```sh
python handover.py --output <docs folder> check --root <source folder> --strict
```

| Situation | Result |
|---|---|
| A cited line changed | Fails and lists the statements to recheck |
| Wrong docs or source folder | Fails; it never passes without checking anything |
| The line only moved | Passes with a notice |
| Someone edited the document by hand | The recorded evidence is still checked |
| A line no document cites changed | Not reported |
| A new route no document mentions | Listed when you add `--discover <source folder>` |

</details>

## Does it help?

**Trying 0.4.0.** We wrote a handover for a public project, [Spring PetClinic Microservices](https://github.com/spring-petclinic/spring-petclinic-microservices), as of October 2026, then compared it with the code two months later.

| What we checked | Result |
|---|---|
| Writing the document | 12 notes in 5 min 29 s |
| Statements the code contradicts | 2 of about 230 |
| Statements listed for another look after the code changed | 12 |

One of them said that editing a pet ignores the number in the URL; that bug had indeed been fixed. It missed one statement whose changed line the document did not cite.

**With and without the skill.** Up to 0.3.0 we compared one real service, the same model, one run each. Read it as a trend.

| | Before 0.3.0 | 0.3.0 | No skill |
|---|:---:|:---:|:---:|
| Questions answerable from the document (out of 40) | **27.0** | 25.5 | 24.0 |
| Accurate sentences in a random sample of 30 | 28 | 26 | **30** |
| Time to write | 13.7 min | 15.6 min | **8.4 min** |

**We cannot say the skill writes a better first draft.** It pays off after the code changes: over 155 edits to cited lines, it found every statement that had gone wrong and raised no false alarms. Scores by area, later versions and the limits are in the [results](benchmarks/results.md) (Korean).

## What it supports

It can document any language. For these, the tools follow the code further.

| Stack | Found automatically |
|---|---|
| Java (Spring, JSP, MyBatis, JPA) | From a request to its handler, database and events |
| Nuxt, Vue | Request paths from screen to server |
| React, Express, static HTML | Requests on screens and the server routes |
| Flask, FastAPI, Django, NestJS, Go | Route lists |

## Is it safe?

It **only reads** your code and writes documents to the folder you choose. The tools make no network requests and start no other programs, and a [test](tests/test_security.py) checks that every time. See the [security policy](SECURITY.md).

---

Version **0.4.0** · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [MIT License](LICENSE)
