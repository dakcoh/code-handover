"""Find what a handover's author probably did not read: the code that decides the results, and operations.

A note that says "the score is calculated in X" looks complete while nobody opened X. The cited files show where the
author went, so the files they call that no note cites, and the calculations far from any cited line, show where the
author stopped. Every row is a place to read, not a conclusion.
"""

from collections import defaultdict
import re

from citations import CITATION, Citations, listed_files
from path_roles import is_test_path
from risk_hints import BRACE_SUFFIXES, CODE_SUFFIXES, views
from source_lex import MARKUP_COMMENT, blank, uncomment_lines


READ_SUFFIXES = CODE_SUFFIXES | {".xml"}
OPERATIONS_SUFFIXES = READ_SUFFIXES | {".yml", ".yaml", ".sh", ".ps1", ".sql", ".properties", ".toml"}
NEAR = 8
GROUP_GAP = 6
UNREAD_WEIGHT = 6
SKIMMED_WEIGHT = 12
SHARED_STEM = 3
OPERATIONS_LIMIT = 5

ARITHMETIC = re.compile(r"[\w)\]]\s*[*/%]\s*[\w(]|[\w)\]]\s[+-]\s[\w(]|\bMath\.\w+\(")
CONSTANT = re.compile(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\s*=\s*-?\d|(?<![\w.])\d*\.\d+[dfDF]?\b(?!\.)")
QUERY = re.compile(
    r"\b(?:SUM|AVG|COUNT|ROW_NUMBER|RANK|PERCENT_RANK|GREATEST|LEAST|LOG|LN|POW(?:ER)?|SQRT)\s*\(|"
    r"\b(?:ORDER BY|GROUP BY|HAVING|CASE WHEN|PARTITION BY|INTERVAL)\b")
IMPORT_LINE = re.compile(r"^\s*(?:import|package|from|using|require)\b")
IDENTIFIER = re.compile(r"[A-Za-z_$][\w$]{2,}")
IMPORTED = re.compile(r"[/'\"]([\w-]+)(?:\.\w+)?['\"]|\b(?:from|import)[ \t]+([\w.]+)")
DISTINCT_NAME = re.compile(r"^[A-Z]|[a-z0-9][A-Z]|_")

# What a successor asks first after taking over, in the order of the checklist in document-standard.md.
OPERATIONS = {
    "access": re.compile(
        r"(?i)token_?version|revoke\w*|invalidate\w*(?:token|session)\w*|\blogout\w*|"
        r"SecurityFilterChain|@PreAuthorize|\bhas(?:Role|Authority)\b|require_?(?:admin|login|auth)\w*|login_required"),
    "limits": re.compile(
        r"(?i)members?_?only|premium_?only|rate_?limit\w*|bucket4j|throttl\w+|\w*quota\w*|max_?attempts"),
    "deploy": re.compile(r"\bworkflow_dispatch\b|^concurrency:|^\s{4}environment:|\bflock\b|"
                         r"\bkubectl (?:apply|set)\b|\bdocker compose\b.*\bup\b|\bhelm upgrade\b"),
    "rollback": re.compile(r"(?i)\broll_?back(?![A-Za-z]|\w*For\b|\w*Only\b)\w*|previous_?(?:image|version|tag|release)|롤백|되돌리"),
    "retention": re.compile(r"(?i)(?<!@)\bretention(?!Policy)\w*|\w+_retention\w*|\bpurge\w*|clean_?up\w*|\bDELETE\s+FROM\b"),
    "alerts": re.compile(r"(?i)\w*webhook\w*|\bslack\w*|\bdiscord\w*|\btelegram\w*|\bJavaMailSender\b|\bsentry\w*"),
}
WORKFLOWS = (".github/", ".gitlab-ci")
API_DESCRIPTION = re.compile(r"(?i)(?:swagger|openapi)[^/]*$")
OPERATIONS_PLACES = {
    "deploy": (".sh", ".ps1"),
    "rollback": (".yml", ".yaml", ".sh", ".ps1", ".sql"),
}


def cited_lines(texts, citations):
    """Every source file the notes cite, with the cited lines."""
    found = defaultdict(set)
    for text in texts:
        hints = listed_files(text)
        for match in CITATION.finditer(text):
            path, _ = citations.resolve(match[1], hints)
            if path is not None:
                for part in match[2].split(","):
                    ends = [int(number) for number in re.findall(r"\d+", part)]
                    found[path].update((ends[0], ends[-1]))
    return found


def code_views(path, lines):
    """Comment-free lines, with and without the contents of strings."""
    suffix = path.suffix.lower()
    if suffix in BRACE_SUFFIXES:
        return [view.split("\n") for view in views(path, lines)]
    if suffix == ".xml":
        lines = MARKUP_COMMENT.sub(lambda match: blank(match[0]), "\n".join(lines)).split("\n")
    elif suffix == ".sql":
        lines = uncomment_lines(path, lines)
    elif suffix in {".py", ".yml", ".yaml", ".sh", ".rb", ".ps1", ".toml", ".properties"}:
        lines = [re.sub(r"(?:^|\s)#.*$", "", line) for line in lines]
    return lines, lines


def deciding_lines(name, source, structure):
    """Line numbers that calculate or select something, with a weight."""
    markup = name.endswith(".xml")
    found = {}
    for number, (line, code) in enumerate(zip(source, structure), 1):
        if IMPORT_LINE.match(line):
            continue
        weight = int(bool(QUERY.search(line)))
        if not markup:
            weight += bool(ARITHMETIC.search(code)) + 2 * bool(CONSTANT.search(code))
        if weight:
            found[number] = weight
    return found


def ranges(deciding, limit=2):
    """The heaviest groups of neighbouring lines, as text a reader can open."""
    groups = []
    for number in sorted(deciding):
        if groups and number - groups[-1][1] <= GROUP_GAP:
            groups[-1][1] = number
            groups[-1][2] += deciding[number]
        else:
            groups.append([number, number, deciding[number]])
    groups.sort(key=lambda group: -group[2])
    return [f"{first}-{last}" if last > first else str(first) for first, last, _ in groups[:limit]]


def names_used(source):
    """Identifiers and imported module names in one file."""
    text = "\n".join(source)
    names = set(IDENTIFIER.findall(text))
    imported = set()
    for quoted, dotted in IMPORTED.findall(text):
        imported.add(quoted or dotted.split(".")[-1])
    return names, imported


def reading_gaps(texts, citations, sources, limit):
    """``texts`` are rendered notes. Returns rows worth opening before the notes are delivered."""
    cited = cited_lines(texts, citations)
    if not cited:
        raise ValueError("No source citations in the notes; cite the code they describe first")
    code, operations = {}, []
    for name in citations.files():
        path = citations.root.joinpath(name)
        if path.suffix.lower() not in OPERATIONS_SUFFIXES or is_test_path(path.relative_to(citations.root)):
            continue
        lines = sources.read(name)
        if lines is None:
            continue
        try:
            source, structure = code_views(path, lines)
        except ValueError as error:
            sources.coverage["skipped"][name] = str(error)
            continue
        if not API_DESCRIPTION.search(name):
            operations.append((name, source))
        if path.suffix.lower() in READ_SUFFIXES:
            code[name] = source, structure
    written = "\n".join(texts)
    return {"cited_files": len(cited), **code_gaps(cited, code, written, limit),
            "operations": operation_gaps(cited, operations, written)}


def code_gaps(cited, code, written, limit):
    stems = defaultdict(list)
    for name in code:
        stems[name.rsplit("/", 1)[-1].split(".")[0]].append(name)
    users = defaultdict(list)
    for name in sorted(cited.keys() & code.keys()):
        names, imported = names_used(code[name][0])
        wanted = {word for word in names if DISTINCT_NAME.search(word)} | imported
        for stem in wanted & stems.keys():
            if len(stems[stem]) <= SHARED_STEM:
                for target in stems[stem]:
                    if target not in cited:
                        users[target].append(name)
    unread, skimmed = [], []
    for name, used_by in users.items():
        deciding = deciding_lines(name, *code[name])
        weight = sum(deciding.values())
        if weight >= UNREAD_WEIGHT:
            stem = name.rsplit("/", 1)[-1].split(".")[0]
            # Naming the file without citing it is how a note hides that nobody opened it.
            named = re.search(rf"(?<!\w){re.escape(stem)}(?!\w)", written) is not None
            unread.append({"path": name, "weight": weight, "lines": ranges(deciding), "used_by": used_by[0],
                           **({"named_in_notes": True} if named else {})})
    for name in cited.keys() & code.keys():
        far = {number: weight for number, weight in deciding_lines(name, *code[name]).items()
               if all(abs(number - line) > NEAR for line in cited[name])}
        weight = sum(far.values())
        if weight >= SKIMMED_WEIGHT:
            skimmed.append({"path": name, "weight": weight, "lines": ranges(far)})
    result = {}
    for key, rows in (("unread", unread), ("skimmed", skimmed)):
        rows.sort(key=lambda row: (-row["weight"], row["path"]))
        result[key] = rows[:limit]
        result[f"{key}_total"] = len(rows)
    return result


def operation_gaps(cited, files, text):
    """Operations candidates whose term appears in no note and whose line no note cites."""
    written = text.casefold()
    result = {}
    for topic, pattern in OPERATIONS.items():
        rows, terms = [], set()
        places = OPERATIONS_PLACES.get(topic)
        for name, source in files:
            if places and not name.lower().endswith(places) and not name.startswith(WORKFLOWS):
                continue
            for number, line in enumerate(source, 1):
                match = pattern.search(line)
                if not match or IMPORT_LINE.match(line):
                    continue
                term = match[0].strip().casefold()
                if term in terms or term.strip("@:") in written \
                        or any(abs(number - cited_line) <= NEAR for cited_line in cited.get(name, ())):
                    continue
                terms.add(term)
                rows.append({"path": name, "line": number, "text": line.strip()[:120]})
                break  # one row is enough to open the file
        if rows:
            result[topic] = rows[:OPERATIONS_LIMIT]
            if len(rows) > OPERATIONS_LIMIT:
                result[f"{topic}_total"] = len(rows)
    return result
