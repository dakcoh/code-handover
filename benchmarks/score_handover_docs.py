"""Score a finished handover folder against its source, with no model involved.

Checks, in order: the delivery validates; every `path:line` citation points at a real file and line
(a short file name is looked up in the list that ends the note);
every required fact appears; no forbidden conclusion appears. Works on any run's output, so the same
key can compare a run with the skill against a run without it.

    python benchmarks/score_handover_docs.py --docs <run folder> --root <source> [--key answer-key.json]
    python benchmarks/score_handover_docs.py ... --json
"""

import argparse
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "plugins/code-handover/skills/code-handover/scripts"))

from citations import ends_with, listed_files  # noqa: E402
from markdown_links import validate_delivery  # noqa: E402

CITATION = re.compile(r"`([\w./-]+\.[A-Za-z0-9]+):(\d+(?:[-–,]\d+)*)")
LINES = re.compile(r"(\d+)(?:[-–](\d+))?")


def read_notes(docs):
    return {path.relative_to(docs).as_posix(): path.read_text(encoding="utf-8-sig")
            for path in sorted(docs.rglob("*.md")) if ".code-handover" not in path.parts}


def check_citations(notes, root):
    total, invalid = 0, []
    lines_of = {}
    for name, text in notes.items():
        listed = listed_files(text)
        for match in CITATION.finditer(text):
            path = match[1]
            head, _, tail = path.rpartition("/…/")
            named = [full for full in listed if ends_with(full, tail) and full.startswith(head)]
            if len(named) == 1:
                path = named[0]
            target = (root / path)
            if path not in lines_of:
                lines_of[path] = (len(target.read_text(encoding="utf-8", errors="replace").splitlines())
                                  if target.is_file() and target.resolve().is_relative_to(root) else None)
            count = lines_of[path]
            for first, last in LINES.findall(match[2]):
                total += 1
                if count is None:
                    invalid.append({"note": name, "citation": f"{match[1]}:{first}", "reason": "file not found"})
                elif not 1 <= int(first) <= int(last or first) <= count:
                    invalid.append({"note": name, "citation": f"{match[1]}:{first}",
                                    "reason": f"line outside 1..{count}"})
    return {"total": total, "valid": total - len(invalid), "invalid": invalid}


def tracked_claims(docs):
    count = 0
    for record in docs.rglob(".code-handover/*.json"):
        for entry in json.loads(record.read_text(encoding="utf-8")).values():
            count += len((entry or {}).get("claims", {}))
    return count


def score(docs, root, key):
    notes = read_notes(docs)
    text = "\n".join(notes.values())
    delivery = validate_delivery(docs).get("delivery_issues", [])
    citations = check_citations(notes, root)
    required = {item["id"]: all(re.search(pattern, text) for pattern in item["all"]) for item in key.get("required", [])}
    forbidden = {item["id"]: bool(re.search(item["pattern"], text)) for item in key.get("forbidden", [])}
    summary = {
        "notes": len(notes), "delivery_issues": len(delivery),
        "citations": citations["total"], "citations_invalid": len(citations["invalid"]),
        "required_met": sum(required.values()), "required_total": len(required),
        "forbidden_violations": sum(forbidden.values()), "tracked_claims": tracked_claims(docs),
    }
    passed = (not delivery and not citations["invalid"] and summary["required_met"] == summary["required_total"]
              and not summary["forbidden_violations"])
    return {"passed": passed, "summary": summary, "required": required, "forbidden": forbidden,
            "invalid_citations": citations["invalid"], "delivery_issues": delivery}


def checked_inputs(parser, root, key, *runs):
    """Refuse a mistyped folder or key up front, so a typo cannot be scored as a weak handover."""
    if not root.is_dir():
        parser.error(f"--root is not a directory: {root}")
    for run in runs:
        if not (run / "index.md").is_file():
            parser.error(f"no index.md in the handover folder: {run}")
    try:
        data = json.loads(key.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        parser.error(f"cannot read the answer key {key}: {error}")
    if not isinstance(data, dict):
        parser.error(f"the answer key must be a JSON object: {key}")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--docs", required=True, type=Path)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--key", type=Path, default=HERE / "answer-keys/web-orders.json")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    key = checked_inputs(parser, args.root.resolve(), args.key, args.docs.resolve())
    result = score(args.docs.resolve(), args.root.resolve(), key)
    sys.stdout.reconfigure(encoding="utf-8")
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        for label, ok in result["required"].items():
            print(f"{'PASS' if ok else 'FAIL'}  required   {label}")
        for label, bad in result["forbidden"].items():
            print(f"{'FAIL' if bad else 'PASS'}  forbidden  {label}")
        for item in result["invalid_citations"]:
            print(f"FAIL  citation   {item['note']}: {item['citation']} ({item['reason']})")
        for issue in result["delivery_issues"]:
            print(f"FAIL  delivery   {issue}")
        s = result["summary"]
        print(f"\ncitations {s['citations'] - s['citations_invalid']}/{s['citations']} valid, "
              f"required {s['required_met']}/{s['required_total']}, forbidden {s['forbidden_violations']}, "
              f"tracked claims {s['tracked_claims']}")
    return int(not result["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
