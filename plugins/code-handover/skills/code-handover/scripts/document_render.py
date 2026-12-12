"""Render a document plan into Markdown with the fixed templates."""

from pathlib import Path
import re
from string import Template

from citations import CITATION, LIST
from markdown_links import CODE


TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "references" / "templates"
TEMPLATE_NAMES = {"index", "architecture", "component", "flow"}
NARRATIVE = {"overview", "role", "outcome", "workflow", "boundaries", "data_flow", "business_map",
             "structure", "responsibilities", "first_checks", "recovery"}
FILE_TOKEN = re.compile(r"(?:[\w.-]+/)*[\w-]+\.[\w.-]+(?::\d+(?:[-–]\d+)?)?")
SECTION = re.compile(r"^## ([^\n]+)\n+\$(\w+)", re.M)
RETURN_LINK = re.compile(r"^\s*(?:[←<-]+\s*)?\[[^\]\n]+\]\((?:\.\./)*index\.md\)\s*$", re.M)
LONG_LINE = 350
MANY_CITATIONS = 3
LISTED_LINES = 10


def dense_lines(body):
    """Lines a person would struggle to read: too much text, or too many citations in one go."""
    text = CODE.sub(lambda m: "\n" * m[0].count("\n") if m["fence"] else m[0], LIST.sub("", body))
    found = []
    for number, line in enumerate(text.split("\n"), 1):
        cited = len(CITATION.findall(line))
        length = len(CITATION.sub("", line).strip())
        if length > LONG_LINE or cited > MANY_CITATIONS:
            found.append(f"line {number}: {length} characters, {cited} citations")
    more = len(found) - LISTED_LINES
    return found[:LISTED_LINES] + ([f"and {more} more"] if more > 0 else [])


def template_text(kind):
    return (TEMPLATE_DIR / f"{kind}.md").read_text(encoding="utf-8")


def draft_sections(kind, text, name):
    """Split a Markdown draft into the sections of its template."""
    wanted = {heading: key for heading, key in SECTION.findall(template_text(kind))}
    text = LIST.sub("\n\n", text)
    title = re.match(r"\s*# ([^\n]+)\n", text)
    if not title:
        raise ValueError(f"{name}: start with one `# title` line")
    body = text[title.end():]
    visible = CODE.sub(lambda m: re.sub(r"[^\n]", " ", m[0]) if m["fence"] else m[0], body)
    marks = list(re.finditer(r"^## +([^\n]+?)[ \t]*$", visible, re.M))
    headings = [mark[1] for mark in marks]
    if headings != list(wanted):
        raise ValueError(f"{name}: use these ## headings in this order: {' / '.join(wanted)}; "
                         f"the draft has: {' / '.join(headings) or 'none'}")
    ends = [mark.start() for mark in marks[1:]] + [len(body)]
    sections = {wanted[mark[1]]: body[mark.end():end].strip() for mark, end in zip(marks, ends)}
    # `save` adds the way back to the index at the end; a draft may have it at the top.
    lead = RETURN_LINK.sub("", body[:marks[0].start()]).strip()
    if lead:
        first = wanted[headings[0]]
        sections[first] = f"{lead}\n\n{sections[first]}"
    return {"title": title[1].strip(), **sections}


def plan_example():
    """The drafts `save` expects, so nobody has to reconstruct them from this code."""
    names = {"index": "index.md", "architecture": "details/architecture.md",
             "component": "details/<component>.md", "flow": "details/flows/<flow>.md"}
    documents, drafts = {}, {}
    for kind, name in names.items():
        template = Template(template_text(kind))
        drafts[name] = ["# <title>", *(f"## {heading}" for heading, _ in SECTION.findall(template.template))]
        sections = [match["named"] for match in template.pattern.finditer(template.template)]
        documents[name] = {"template": kind, "sections": dict.fromkeys(sections, "..."),
                           "claims": {"<claim>": [{"path": "src/App.java", "line": 1, "text": "<the complete lines>"}]}}
    return {"draft": drafts, "claims.json": {name: doc["claims"] for name, doc in list(documents.items())[-1:]},
            "rules": [
        "Write each note as a Markdown file in a draft folder under these names and ## headings, then run "
        "`save --draft <folder>`. Fill every section. Use ### for headings inside one.",
        "Write for a person: one fact per sentence, short paragraphs, and at most one or two citations at the end of a "
        "paragraph or table row. Cite only the line that decides the answer.",
        "Cite source as `File.ext:line`. If several files share the name, add folders until it is unique. `save` lists "
        "the full paths at the end of the note.",
        "`save --draft` tracks every cited line. claims.json is optional, for deciding lines that the text does not "
        "cite or a wider block. text holds one or more complete source lines without a final newline.",
        "Link every note from index.md.",
        "documents below is the same thing as one JSON file for `save --plan`. To update a note that way, add "
        "\"previous\": the revision that `inspect` reports."], "documents": documents}


def render_document(doc, previous_body=None):
    if "template" not in doc:
        return doc["body"]
    name = doc["template"]
    if name not in TEMPLATE_NAMES or "body" in doc:
        raise ValueError("Choose a known document template and supply sections instead of body")
    template = Template(template_text(name))
    sections = doc["sections"]
    required = {match["named"] for match in template.pattern.finditer(template.template)}
    if (previous_body is not None and name == "index"
            and sections.keys() == required - {"business_map", "stack"}):
        # An unmodified older plan can be replayed. A revised index needs the new fields.
        earlier = re.sub(r"^## [^\n]+\n\n\$(business_map|stack)\n\n", "", template.template, flags=re.M)
        if Template(earlier).substitute({k: v.strip() for k, v in sections.items()}) == previous_body:
            return previous_body
    if sections.keys() != required:
        raise ValueError(f"Expected these sections for {name}: {', '.join(sorted(required))}")
    for key, value in sections.items():
        if (not isinstance(value, str) or not value.strip()
                or (key == "title" and "\n" in value)
                or re.search(r"^\s*#{1,2}\s+", CODE.sub("", value), re.M)):
            raise ValueError(f"Provide nonempty {key} without additional level-one or level-two headings")
        if key in NARRATIVE:
            words = re.split(r"[\s*,|\x60]+", value.strip())
            tokens = [word for word in words if word and word != "-"]
            if tokens and all(FILE_TOKEN.fullmatch(word) for word in tokens):
                raise ValueError(f"Explain the behavior in {key} before citing files")
    return template.substitute({key: value.strip() for key, value in sections.items()})
