"""Check that the `path:line` citations in a note can be followed from the source root."""

from pathlib import Path
import re
from types import SimpleNamespace

from markdown_links import CODE
from source_scope import source_files


CITATION = re.compile(r"\x60([^\x60\s:*<>|\"\\]+\.[A-Za-z]\w{0,9}):(\d+(?:[-–,]\d+)*)(?=[\x60\s])")
SHORTENED = re.compile(r"\.{3}|…")
LISTED_ERRORS = 20


class Citations:
    def __init__(self, root, output, sources):
        self.root, self.output, self.sources = root, output, sources
        self.listed = None

    def files(self):
        """Source paths, listed only once a citation does not resolve. This handover is not source."""
        if self.listed is None:
            everything = SimpleNamespace(paths=["."], exclude=[], name=[])
            self.listed = [path.as_posix() for path in source_files(self.root, everything)
                           if not (self.root / path).is_relative_to(self.output)]
        return self.listed

    def error(self, path, numbers):
        plain = not path.startswith("/") and ".." not in path.split("/") and Path(path).as_posix() == path
        if plain and (self.root / path).is_file():
            lines = self.sources.read(path)
            if lines is not None and max(numbers) > len(lines):
                return f"{path}:{max(numbers)} is past the end of the file ({len(lines)} lines)"
            return None
        tail = SHORTENED.split(path)[-1].removeprefix("./").lstrip("/")
        found = [name for name in self.files() if name == tail or name.endswith("/" + tail)] if tail else []
        if not found:
            return None  # another repository, or a file that is not part of the source
        more = f" (or {len(found) - 1} other)" if len(found) > 1 else ""
        return f"{path} is not a path from the source root; use {found[0]}{more}"

    def errors(self, name, body):
        text = CODE.sub(lambda match: "" if match["fence"] else match[0], body)
        found = {}
        for match in CITATION.finditer(text):
            found.setdefault(match[1], set()).update(int(n) for n in re.findall(r"\d+", match[2]))
        for path, numbers in found.items():
            problem = self.error(path, numbers)
            if problem:
                yield f"{name}: {problem}"


def require_citations(bodies, root, output, sources):
    """Refuse notes whose reader could not find the cited line. ``bodies`` maps note names to Markdown."""
    citations = Citations(root, output, sources)
    errors = [error for name, body in bodies.items() for error in citations.errors(name, body)]
    if errors:
        hidden = len(errors) - LISTED_ERRORS
        raise ValueError("\n".join(errors[:LISTED_ERRORS] + ([f"and {hidden} more"] if hidden > 0 else [])))
