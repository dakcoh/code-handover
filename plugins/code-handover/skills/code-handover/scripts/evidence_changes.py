"""Fingerprint reviewed source spans and locate claims that need another read."""

import base64
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import re

from probe import read_text


PREFIX = "<!-- code-handover evidence-v1:"
HEADER = re.compile(re.escape(PREFIX) + r"([A-Za-z0-9+/=]+) -->\n")


def fingerprint(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def unpack(body):
    if not body.startswith(PREFIX):
        return None, body
    match = HEADER.match(body)
    if not match:
        raise ValueError("Malformed evidence header")
    data = json.loads(base64.b64decode(match[1], validate=True).decode())
    if not isinstance(data, dict) or not isinstance(data.get("claims"), dict) or not data.get("source"):
        raise ValueError("Invalid evidence record")
    return data, body[match.end():]


class SourceBlocks:
    def __init__(self, root):
        self.root = root
        self.files = {}
        self.starts = {}
        self.coverage = {"files_read": [], "bytes_read": 0, "skipped": {}}

    def read(self, name):
        if not isinstance(name, str) or not name or "\\" in name or Path(name).as_posix() != name:
            raise ValueError(f"Expected a source-relative POSIX path: {name}")
        if name not in self.files:
            try:
                lines = read_text(self.root, Path(name), self.coverage)
            except (ValueError, OSError) as exc:
                self.coverage["skipped"][name] = str(exc)
                lines = None
            self.files[name] = lines
        return self.files[name]

    def capture(self, item):
        path, line, text = item["path"], item["line"], item["text"]
        if type(line) is not int or line < 1 or not isinstance(text, str) or not text.strip():
            raise ValueError("Each source span needs a positive line and its exact reviewed text")
        block = text.replace("\r\n", "\n").split("\n")
        lines = self.read(path)
        if lines is None:
            raise ValueError(f"Cannot read {path}: {self.coverage['skipped'].get(path, 'unreadable')}")
        if lines[line - 1:line - 1 + len(block)] != block:
            found = lines[line - 1] if line <= len(lines) else f"(the file has only {len(lines)} lines)"
            raise ValueError(f"Reviewed excerpt does not match {path}:{line}; the file has {found[:80]!r} there")
        span = {"path": path, "line": line, "length": len(block), "first": fingerprint(block[0]),
                "sha256": fingerprint("\n".join(block))}
        return {**span, "unique": len(self.positions(span, lines)) == 1}

    @staticmethod
    def same(span, lines, offset):
        block = lines[offset:offset + span["length"]]
        return len(block) == span["length"] and fingerprint("\n".join(block)) == span["sha256"]

    def positions(self, span, lines):
        """Every line where the block occurs."""
        path = span["path"]
        if path not in self.starts:
            offsets = defaultdict(list)
            for n, value in enumerate(lines):
                offsets[fingerprint(value)].append(n)
            self.starts[path] = offsets
        return [n + 1 for n in self.starts[path].get(span["first"], ()) if self.same(span, lines, n)]

    def compare(self, span):
        lines = self.read(span["path"])
        if lines is None:
            return {"status": "unavailable"}
        if self.same(span, lines, span["line"] - 1):
            return {"status": "unchanged"}
        positions = self.positions(span, lines)
        # With copies in the file when it was cited, one left over may be another copy while the cited one was edited.
        if len(positions) == 1 and span.get("unique"):
            return {"status": "moved", "current_line": positions[0]}
        return {"status": "ambiguous", "candidates": positions} if positions else {"status": "changed"}


def source_ref(root, note):
    """Describe the source root relative to a note so a committed record is portable."""
    try:
        return {"source_rel": Path(os.path.relpath(root, note.parent)).as_posix()}
    except ValueError:  # another drive on Windows
        return {"source": str(root)}


def record_root(record, note):
    if "source_rel" in record:
        return (note.parent / record["source_rel"]).resolve()
    return Path(record["source"])


def capture_claims(claims, sources, note=None):
    if not isinstance(claims, dict) or not claims:
        raise ValueError("claims must map business statements to nonempty lists of source spans")
    captured = {}
    for claim, spans in claims.items():
        if not claim.strip() or not isinstance(spans, list) or not spans:
            raise ValueError("Each tracked claim needs a name and at least one source span")
        captured[claim] = [sources.capture(item) for item in spans]
    source = source_ref(sources.root, note) if note is not None else {"source": str(sources.root)}
    return {**source, "claims": captured}


def valid_record(record):
    """A committed record is untrusted input: reject anything that is not the shape `save` writes."""
    if not isinstance(record, dict) or not isinstance(record.get("claims"), dict):
        return False
    if not isinstance(record.get("source_rel", record.get("source")), str):
        return False
    for spans in record["claims"].values():
        if not isinstance(spans, list):
            return False
        for span in spans:
            if not (isinstance(span, dict) and isinstance(span.get("path"), str)
                    and all(type(span.get(key)) is int and span[key] > 0 for key in ("line", "length"))
                    and all(isinstance(span.get(key), str) for key in ("sha256", "first"))
                    and type(span.get("unique", False)) is bool):
                return False
    return True


def span_key(span):
    return span["path"], span["line"], span["length"], span["sha256"]


def observe(record, sources):
    """Compare every span of a note, using the spans around it in the same file to tell a shift from a change."""
    observations = {}
    by_file = defaultdict(list)
    for spans in record["claims"].values():
        for span in spans:
            key = span_key(span)
            if key not in observations:
                observations[key] = sources.compare(span)
                by_file[span["path"]].append(key)
    for keys in by_file.values():
        keys.sort(key=lambda key: key[1])
        settle_repeated_blocks(keys, observations)
        flag_reordered_blocks(keys, observations)
    for observation in observations.values():
        observation.pop("candidates", None)
    return observations


def shift(key, observation):
    if observation["status"] == "unchanged":
        return 0
    return observation["current_line"] - key[1] if observation["status"] == "moved" else None


def settle_repeated_blocks(keys, observations):
    """A block that was not unique is only moved when the nearest settled spans shifted to one of its copies."""
    shifts = [shift(key, observations[key]) for key in keys]
    following = None
    after = [None] * len(keys)
    for index in range(len(keys) - 1, -1, -1):
        after[index] = following
        following = shifts[index] if shifts[index] is not None else following
    before = None
    for index, key in enumerate(keys):
        if observations[key]["status"] == "ambiguous":
            nearest = {value for value in (before, after[index]) if value is not None}
            if len(nearest) == 1:
                line = key[1] + nearest.pop()
                if line in observations[key]["candidates"]:
                    observations[key] = {"status": "moved", "current_line": line}
        elif shifts[index] is not None:
            before = shifts[index]


def flag_reordered_blocks(keys, observations):
    """Identical lines in a different order can behave differently, so they need another read."""
    settled = [(key, key[1] + shift(key, observations[key])) for key in keys
               if shift(key, observations[key]) is not None]
    settled.sort(key=lambda item: (item[0][1], item[1]))
    reordered = set()
    highest = 0
    for key, line in settled:
        if line < highest:
            reordered.add(key)
        highest = max(highest, line)
    lowest = None
    for key, line in reversed(settled):
        if lowest is not None and line > lowest:
            reordered.add(key)
        lowest = line if lowest is None else min(lowest, line)
    for key in reordered:
        if observations[key]["status"] == "moved":
            observations[key]["status"] = "reordered"


def check_note(name, record, sources, result, note):
    if record is None:
        result["note_issues"][name] = "untracked"
        return
    if not valid_record(record):
        raise ValueError(f"Invalid evidence record for {name}")
    if record_root(record, note) != sources.root:
        result["note_issues"][name] = "different_source_root"
        return
    observations = observe(record, sources)
    for claim, spans in record["claims"].items():
        changes = []
        for span in spans:
            observation = observations[span_key(span)]
            if observation["status"] != "unchanged":
                changes.append({"path": span["path"], "line": span["line"], "length": span["length"], **observation})
        if not changes:
            result["unchanged_claims"] += 1
            continue
        # Lines that only shifted still say what the claim says. The citation is off, the claim is not.
        shifted = all(change["status"] == "moved" for change in changes)
        result["moved" if shifted else "review"].append({"note": name, "claim": claim, "evidence": changes})
