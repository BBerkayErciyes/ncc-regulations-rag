"""Turn a regulation page into plain text lines, dropping menus, sidebars and scripts."""

import re

from bs4 import BeautifulSoup, NavigableString, Tag

from app.ingest.documents import ParsedDocument, ParseError

BODY_SELECTOR = "article .field-name-body .field-item"
BLOCK_TAGS = {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol", "blockquote", "section"}
SKIPPED_TAGS = {"script", "style", "noscript", "iframe"}

_SPACES = re.compile(r"[\s\u00a0\u200b\ufeff\u00ad]+")
# Some pages were saved through a filter that broke up SQL keywords: "fr om", "sel ected", "wh ere".
_BROKEN_KEYWORD = re.compile(r"\b(fr(?= om\b)|sel(?= ect)|wh(?= ere)) ", re.IGNORECASE)


def clean(text: str) -> str:
    return _BROKEN_KEYWORD.sub(r"\1", _SPACES.sub(" ", text)).strip()


def page_body(html: bytes) -> Tag:
    body = BeautifulSoup(html, "lxml", from_encoding="utf-8").select_one(BODY_SELECTOR)
    if body is None:
        raise ParseError("page has no article body")
    return body


def parse_html(html: bytes) -> ParsedDocument:
    lines = extract_lines(page_body(html))
    if not lines:
        raise ParseError("article body is empty")
    return ParsedDocument(format="html", lines=lines)


def extract_lines(root: Tag) -> list[str]:
    lines: list[str] = []
    current: list[str] = []

    def flush() -> None:
        if line := clean("".join(current)):
            lines.append(line)
        current.clear()

    def walk(node: Tag) -> None:
        for child in node.children:
            if isinstance(child, NavigableString):
                if type(child) is NavigableString:  # not a comment or CDATA
                    current.append(str(child))
            elif not isinstance(child, Tag) or child.name in SKIPPED_TAGS:
                continue
            elif child.name == "br":
                flush()
            elif child.name == "table":
                flush()
                lines.extend(table_rows(child))
            elif child.name == "li":
                flush()
                current.append(list_marker(child))
                walk(child)
                flush()
            elif child.name in BLOCK_TAGS:
                flush()
                walk(child)
                flush()
            else:
                walk(child)

    walk(root)
    flush()
    return lines


def list_marker(item: Tag) -> str:
    """The number or letter a browser would draw in front of an <li>."""
    parent = item.parent
    if parent is None or parent.name != "ol":
        return "- "
    start = parent.get("start", "1")
    position = int(start) if str(start).isdigit() else 1
    position += len(item.find_previous_siblings("li"))
    style = f"{parent.get('type', '')} {parent.get('style', '')}"
    if ("lower-alpha" in style or style.startswith("a")) and position <= 26:
        return f"{chr(96 + position)}) "
    return f"{position}. "


def table_rows(table: Tag) -> list[str]:
    rows = []
    for row in table.find_all("tr"):
        cells = [clean(cell.get_text(" ")) for cell in row.find_all(["td", "th"])]
        if any(cells):
            rows.append(" | ".join(cells))
    return rows
