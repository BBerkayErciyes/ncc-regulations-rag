import argparse
import logging
import sys
from urllib.parse import urlsplit

import psycopg

from app.config import settings
from app.db import connect
from app.ingest import store
from app.ingest.documents import ParseError
from app.ingest.embed import OllamaEmbedder
from app.ingest.fetch import Fetcher, FetchError
from app.ingest.pipeline import DocumentResult, IngestReport, ingest


def print_result(result: DocumentResult) -> None:
    print(f"[{result.status:>9}] {result.title} ({len(result.chunks)} chunks)", flush=True)
    if result.error:
        print(f"            error: {result.error}")
    for warning in result.warnings:
        print(f"            warning: {warning}")


def print_chunks(result: DocumentResult) -> None:
    for chunk in result.chunks:
        label = f"{chunk.ordinal}: article={chunk.article_number} clauses={chunk.clauses}"
        print(f"  --- {label} title={chunk.article_title!r} part={chunk.part!r}")
        print(chunk.content)


def print_summary(report: IngestReport) -> None:
    counts = {
        status: sum(result.status == status for result in report.results)
        for status in ("stored", "unchanged", "parsed", "failed")
    }
    print("\n" + ", ".join(f"{count} {status}" for status, count in counts.items() if count))
    for title in report.unlisted:
        print(f"no longer listed: {title}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest the METU NCC regulations.")
    parser.add_argument(
        "--dry-run", action="store_true", help="fetch, parse and chunk only; no database, no Ollama"
    )
    parser.add_argument("--show-chunks", action="store_true", help="print every chunk")
    args = parser.parse_args()

    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    logging.getLogger("app").setLevel(logging.INFO)
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")

    def on_result(result: DocumentResult) -> None:
        print_result(result)
        if args.show_chunks:
            print_chunks(result)

    host = urlsplit(settings.list_url).hostname
    try:
        with Fetcher(settings.user_agent, settings.min_request_delay, host) as fetcher:
            if args.dry_run:
                report = ingest(settings.list_url, fetcher, None, None, on_result)
                print_summary(report)
            else:
                with (
                    connect() as conn,
                    OllamaEmbedder(settings.ollama_url, settings.embedding_model) as embedder,
                ):
                    report = ingest(settings.list_url, fetcher, conn, embedder, on_result)
                    documents, chunks = store.count_rows(conn)
                print_summary(report)
                print(f"database: {documents} documents, {chunks} chunks")
    except (FetchError, ParseError, psycopg.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 1 if report.failed else 0


if __name__ == "__main__":
    sys.exit(main())
