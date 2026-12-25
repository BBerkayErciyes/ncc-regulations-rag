"""Read the regulations list page."""

from urllib.parse import urldefrag, urljoin, urlsplit

from bs4 import BeautifulSoup

from app.ingest.documents import ListedDocument, ParseError
from app.ingest.parse_html import BODY_SELECTOR, clean


def discover(html: bytes, page_url: str) -> list[ListedDocument]:
    soup = BeautifulSoup(html, "lxml", from_encoding="utf-8")
    body = soup.select_one(BODY_SELECTOR)
    if body is None:
        raise ParseError("list page has no article body")

    # The links are relative to the page's alias (/ro/...), not to /node/792.
    canonical = soup.select_one('link[rel="canonical"]')
    base_url = urljoin(page_url, canonical["href"]) if canonical else page_url
    host = urlsplit(base_url).hostname

    documents: dict[str, ListedDocument] = {}
    category = "Uncategorized"
    for element in body.find_all(["p", "h2", "h3", "h4", "a"]):
        text = clean(element.get_text())
        if element.name != "a":
            if text and element.find("a") is None:
                category = text
            continue
        url = urldefrag(urljoin(base_url, element.get("href", ""))).url
        if text and url != base_url and urlsplit(url).hostname == host:
            url = url.replace("http://", "https://", 1)
            documents.setdefault(url, ListedDocument(url, text, category))
    if not documents:
        raise ParseError("no documents found on the list page")
    return list(documents.values())
