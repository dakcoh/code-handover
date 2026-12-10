"""Render a document plan into Markdown with the fixed templates."""

from pathlib import Path
import re
from string import Template

from markdown_links import CODE


TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "references" / "templates"
TEMPLATE_NAMES = {"index", "architecture", "component", "flow"}
NARRATIVE = {"overview", "role", "outcome", "workflow", "boundaries", "data_flow", "business_map",
             "structure", "responsibilities", "first_checks", "recovery"}
FILE_TOKEN = re.compile(r"(?:[\w.-]+/)*[\w-]+\.[\w.-]+(?::\d+(?:[-–]\d+)?)?")


def plan_example():
    """The shape `save --plan` expects, so nobody has to reconstruct it from this code."""
    names = {"index": "index.md", "architecture": "details/architecture.md",
             "component": "details/<component>.md", "flow": "details/flows/<flow>.md"}
    documents = {}
    for kind, name in names.items():
        template = Template((TEMPLATE_DIR / f"{kind}.md").read_text(encoding="utf-8"))
        sections = [match["named"] for match in template.pattern.finditer(template.template)]
        documents[name] = {"template": kind, "sections": dict.fromkeys(sections, "..."),
                           "claims": {"<claim>": [{"path": "src/App.java", "line": 1, "text": "<the complete lines>"}]}}
    return {"documents": documents, "rules": [
        "Fill every section. Use ### for headings inside one.",
        "claims is optional. text holds one or more complete source lines without a final newline.",
        "Link every note from index.md. Cite source in the text as `path/from/root.ext:line`.",
        "To update a note, add \"previous\": the revision that `inspect` reports."]}


def render_document(doc, previous_body=None):
    if "template" not in doc:
        return doc["body"]
    name = doc["template"]
    if name not in TEMPLATE_NAMES or "body" in doc:
        raise ValueError("Choose a known document template and supply sections instead of body")
    template = Template((TEMPLATE_DIR / f"{name}.md").read_text(encoding="utf-8"))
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
