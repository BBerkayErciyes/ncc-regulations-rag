import argparse
import logging
import sys

import psycopg

from app.embed import EmbeddingError
from app.factory import build_answer_service, build_retriever


def main() -> int:
    parser = argparse.ArgumentParser(description="Ask a question about the regulations.")
    parser.add_argument("question")
    args = parser.parse_args()

    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        result = build_answer_service(build_retriever()).ask(args.question)
    except (psycopg.Error, EmbeddingError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(f"status: {result.status}")
    if result.answer:
        print(f"\n{result.answer}")
        for condition in result.conditions:
            print(f"- {condition}")
    listed = result.citations
    if result.status == "llm_unavailable":
        listed = result.articles
        print("\nNo answer could be generated. These articles were found:")
    for article in listed:
        place = f"Article {article.number}" if article.number else None
        reference = ", ".join(x for x in (article.document_title, place, article.title) if x)
        print(f"\n- {reference}\n  {article.source_url}")
    print(f"\n{result.disclaimer}")
    return 1 if result.status == "llm_unavailable" else 0


if __name__ == "__main__":
    sys.exit(main())
