"""Data passed between the ingestion steps."""

from dataclasses import dataclass, field


class ParseError(Exception):
    pass


@dataclass(frozen=True)
class ListedDocument:
    url: str
    title: str
    category: str


@dataclass(frozen=True)
class ParsedDocument:
    format: str  # "html" or "pdf"
    lines: list[str]
    warnings: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join(self.lines)


@dataclass(frozen=True)
class Chunk:
    ordinal: int
    content: str
    part: str | None = None
    article_number: str | None = None
    article_title: str | None = None
    clauses: str | None = None  # "3" or "2-5"; None when the article is a single chunk
    title_only: bool = False
