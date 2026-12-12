"""Mutation test for stale-document detection.

For every source span a handover folder cites, change the span in a scratch copy of the source and
confirm `check` flags exactly the claims that cite it. Also confirm that edits outside every cited
span are silent and that lines inserted above a span are reported as moved, not changed.

    python benchmarks/drift_mutation.py --docs <run folder inside the source tree> --root <source>

The run folder must live inside the source tree: evidence records store the source root relative to
each note. Nothing is changed in the real source; the copy is deleted afterwards.
"""

import argparse
import json
from pathlib import Path
import shutil
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "plugins/code-handover/skills/code-handover/scripts"))

from handover import check  # noqa: E402

IGNORED = shutil.ignore_patterns(".git", "node_modules", "__pycache__", ".gradle", "build")


def cited_spans(docs):
    """{(note, claim): [(path, first_line, last_line)]} from the evidence records beside each note."""
    claims = {}
    for record in sorted(docs.rglob(".code-handover/*.json")):
        note = record.parent.parent / record.name.removesuffix(".json")
        name = note.relative_to(docs).as_posix()
        for entry in json.loads(record.read_text(encoding="utf-8")).values():
            for claim, spans in (entry or {}).get("claims", {}).items():
                claims[(name, claim)] = [(s["path"], s["line"], s["line"] + s["length"] - 1) for s in spans]
    return claims


def flagged(docs, source):
    result = check(docs, source, [])
    return {(item["note"], item["claim"]): {e["status"] for e in item["evidence"]} for item in result["review"]}


def mutate(path, change):
    original = path.read_bytes()
    try:
        path.write_bytes(change(original.decode("utf-8")).encode("utf-8"))
        yield
    finally:
        path.write_bytes(original)


def run(docs, root, limit=None):
    claims = cited_spans(docs)
    if not claims:
        raise ValueError("No evidence records found. Save the handover with tracked claims first.")
    with tempfile.TemporaryDirectory() as scratch:
        copy = Path(scratch).resolve() / "source"
        shutil.copytree(root, copy, ignore=IGNORED)
        scratch_docs = copy / docs.relative_to(root)
        report = {"edits": 0, "missed": [], "false_alarms": [], "shifts": 0, "shift_misreported": [],
                  "outside": 0, "outside_flagged": []}
        spans = sorted({(p, a, b) for group in claims.values() for p, a, b in group})
        for path, first, last in spans[:limit]:
            for line in sorted({first, last}):
                expected = {key for key, group in claims.items()
                            if any(p == path and a <= line <= b for p, a, b in group)}
                file = copy / path
                lines = file.read_text(encoding="utf-8").split("\n")
                edited = lines[:line - 1] + [lines[line - 1] + " //mutated"] + lines[line:]
                for _ in mutate(file, lambda _text, edited=edited: "\n".join(edited)):
                    found = set(flagged(scratch_docs, copy))
                report["edits"] += 1
                report["missed"] += [f"{path}:{line} -> {key}" for key in sorted(expected - found)]
                report["false_alarms"] += [f"{path}:{line} -> {key}" for key in sorted(found - expected)]
        for path in sorted({p for p, _, _ in spans}):
            file = copy / path
            for _ in mutate(file, lambda text: text.rstrip("\n") + "\n//appended after every cited line\n"):
                found = flagged(scratch_docs, copy)
            report["outside"] += 1
            report["outside_flagged"] += [f"{path} -> {key}" for key in sorted(found)]
            for _ in mutate(file, lambda text: "// inserted above\n" + text):
                found = flagged(scratch_docs, copy)
            report["shifts"] += 1
            for key, statuses in found.items():
                if any(p == path for p, _, _ in claims[key]) and "changed" in statuses:
                    report["shift_misreported"].append(f"{path} -> {key}: {sorted(statuses)}")
    report["passed"] = not (report["missed"] or report["false_alarms"] or report["outside_flagged"]
                            or report["shift_misreported"])
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--docs", required=True, type=Path)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--limit", type=int, help="Mutate only the first N distinct spans")
    args = parser.parse_args()
    root, docs = args.root.resolve(), args.docs.resolve()
    try:
        docs.relative_to(root)
        report = run(docs, root, args.limit)
    except ValueError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(not report["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
