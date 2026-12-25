"""Split a regulation into one chunk per article, and long articles between clauses."""

import re
from dataclasses import dataclass, field

from app.ingest.documents import Chunk

MAX_CHARS = 1800
MAX_TITLE_CHARS = 250
MAX_HEADING_CHARS = 60

# "ARTICLE 5 – (1) ...", "Article 5", "TRANSITORY ARTICLE 1- ...", "MADDE 5 - ..."
# A sentence that merely starts with a reference ("Article 5 of the Law") must not match,
# so the number has to be followed by punctuation, a clause or the end of the line.
_ARTICLE = re.compile(
    r"^(?P<kind>(?:transitory|temporary|provisional|additional|supplementary|geçici|ek)\s+)?"
    r"(?:article|madde)\s*(?P<number>\d+(?:/[A-Z])?)\s*"
    r"(?:[-–—.:]+\s*(?P<after_dash>.*)|(?P<clause>\(.*)|$)",
    re.IGNORECASE,
)
_PART = re.compile(
    r"^(?:part|chapter|section)\s+(?:\d+|[IVX]+|one|two|three|four|five|six|seven)\b"
    r"|^\w+\s+bölüm\b",
    re.IGNORECASE,
)
_BARE_PART = re.compile(r"^(?:part|chapter|section)\s+\w+$|^\w+\s+bölüm$", re.IGNORECASE)
# "(2) ...", or the dormitory regulation's "B – Reprimand:"
_CLAUSE = re.compile(r"^(?:\((\d+)\)|([A-Z])\s[–-]\s)")
_SUBITEM = re.compile(r"^(?:\(?[a-zçğıöşü]{1,2}\)|\(?[ivx]+\)|-\s|•)", re.IGNORECASE)
_SENTENCE_END = re.compile(r"(?<=[.;:])\s+")


@dataclass
class Article:
    part: str | None = None
    number: str | None = None
    title: str | None = None
    lines: list[str] = field(default_factory=list)


def chunk_document(lines: list[str]) -> list[Chunk]:
    chunks: list[Chunk] = []
    for index, article in enumerate(split_articles(lines)):
        title_only = index == 0 and is_title_block(article)
        for clauses, content in split_article(article.lines):
            chunks.append(
                Chunk(
                    ordinal=len(chunks),
                    content=content,
                    part=article.part,
                    article_number=article.number,
                    article_title=article.title,
                    clauses=clauses,
                    title_only=title_only,
                )
            )
    return chunks


def split_articles(lines: list[str]) -> list[Article]:
    """Text before the first article is returned as an article without a number."""
    numbered = any(_ARTICLE.match(line) for line in lines)
    articles = [Article()]
    part: str | None = None
    for index, line in enumerate(lines):
        if _PART.match(line) and len(line) <= MAX_TITLE_CHARS:
            part = line
            articles.append(Article(part))
        elif is_part_name(lines, index):
            part = f"{part}: {line}"
            articles[-1].part = part
        elif match := _ARTICLE.match(line):
            title = take_title(articles[-1].lines)
            kind = (match["kind"] or "").strip().capitalize()
            number = f"{kind} {match['number']}".strip()
            text = match["after_dash"] or match["clause"] or ""
            articles.append(Article(part, number, title, [text] if text else []))
        elif not numbered and is_section_heading(line):
            articles.append(Article(part, title=line.rstrip(":")))
        else:
            articles[-1].lines.append(line)
    return [article for article in articles if article.lines]


def is_part_name(lines: list[str], index: int) -> bool:
    """True for "Grades" in "PART II / Grades / Letter grades / ARTICLE 3".

    Without the third line, "Grades" would be the title of the article, not of the part.
    """
    return (
        index > 0
        and _BARE_PART.match(lines[index - 1]) is not None
        and is_title(lines[index])
        and not _ARTICLE.match(lines[index])
        and not (index + 1 < len(lines) and _ARTICLE.match(lines[index + 1]))
    )


def is_section_heading(line: str) -> bool:
    """A heading such as "Practical Courses:" in a document that has no articles."""
    return line.endswith(":") and len(line) <= MAX_HEADING_CHARS and is_title(line)


def is_title_block(article: Article) -> bool:
    """True for the lines above the first article when none of them is a sentence."""
    return (
        article.number is None
        and article.title is None
        and all(is_title(line) for line in article.lines)
    )


def take_title(previous: list[str]) -> str | None:
    """An article's title is the line above it; remove it from the text it was read into."""
    if previous and is_title(previous[-1]):
        return previous.pop().rstrip(":")
    return None


def is_title(line: str) -> bool:
    return (
        len(line) <= MAX_TITLE_CHARS
        and not line.endswith((".", ";", ","))
        and not _CLAUSE.match(line)
        and not _SUBITEM.match(line)
        and " | " not in line
    )


def split_article(lines: list[str]) -> list[tuple[str | None, str]]:
    """Return (clauses, content) pieces no longer than MAX_CHARS."""
    whole = "\n".join(lines)
    if len(whole) <= MAX_CHARS:
        return [(None, whole)]

    pieces: list[tuple[str | None, str]] = []
    group: list[tuple[str | None, str]] = []

    def flush() -> None:
        if group:
            pieces.append((clause_range(group), "\n".join(text for _, text in group)))
            group.clear()

    for number, text in group_clauses(lines):
        if len(text) > MAX_CHARS:
            flush()
            pieces += [(number, part) for part in split_clause(text)]
            continue
        if sum(len(t) + 1 for _, t in group) + len(text) > MAX_CHARS:
            flush()
        group.append((number, text))
    flush()
    return pieces


def group_clauses(lines: list[str]) -> list[tuple[str | None, str]]:
    clauses: list[tuple[str | None, list[str]]] = []
    for line in lines:
        match = _CLAUSE.match(line)
        if match or not clauses:
            clauses.append(((match[1] or match[2]) if match else None, [line]))
        else:
            clauses[-1][1].append(line)
    return [(number, "\n".join(text)) for number, text in clauses]


def clause_range(group: list[tuple[str | None, str]]) -> str | None:
    numbers = [number for number, _ in group if number]
    if not numbers:
        return None
    # Numbering can restart within an article, so the last clause is not always the highest.
    if all(number.isdigit() for number in numbers):
        numbers.sort(key=int)
    return numbers[0] if numbers[0] == numbers[-1] else f"{numbers[0]}-{numbers[-1]}"


def split_clause(text: str) -> list[str]:
    """Split one long clause between its lines, and a long line between sentences."""
    units: list[tuple[str, str]] = []  # (separator before the unit, unit)
    for line in text.split("\n"):
        if len(line) <= MAX_CHARS:
            units.append(("\n", line))
            continue
        for index, sentence in enumerate(_SENTENCE_END.split(line)):
            for start in range(0, len(sentence), MAX_CHARS):
                separator = "\n" if index == 0 and start == 0 else " " if start == 0 else ""
                units.append((separator, sentence[start : start + MAX_CHARS]))

    # Repeat "Students are dismissed if:" in every piece, or its sub-items lose their meaning.
    first_line = text.split("\n", 1)[0]
    intro = f"{first_line}\n" if first_line.endswith(":") and len(first_line) <= 400 else ""

    pieces: list[str] = []
    for separator, unit in units:
        if pieces and len(pieces[-1]) + len(separator) + len(unit) <= MAX_CHARS:
            pieces[-1] += separator + unit
        elif separator == "\n" and pieces and len(intro) + 1 + len(unit) <= MAX_CHARS:
            pieces.append(intro + unit)
        else:
            pieces.append(unit)
    return pieces


def numbering_warnings(lines: list[str]) -> list[str]:
    """Describe numbering that suggests the source or the parser is wrong."""
    articles = [article for article in split_articles(lines) if article.number]
    if not articles:
        return ["no article numbers found"]

    warnings = []
    numbers = [int(article.number) for article in articles if article.number.isdigit()]
    repeated = sorted({number for number in numbers if numbers.count(number) > 1})
    if repeated:
        warnings.append(f"repeated article numbers: {', '.join(map(str, repeated))}")
    missing = sorted(set(range(1, max(numbers, default=0) + 1)) - set(numbers))
    if missing:
        warnings.append(f"missing article numbers: {', '.join(map(str, missing))}")

    for article in articles:
        matches = [_CLAUSE.match(line) for line in article.lines]
        clauses = [int(match[1]) for match in matches if match and match[1]]
        if clauses and clauses != list(range(1, len(clauses) + 1)):
            found = ", ".join(map(str, clauses))
            warnings.append(f"clauses of article {article.number} are not in sequence: {found}")
    return warnings
