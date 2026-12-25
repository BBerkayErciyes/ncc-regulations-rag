import argparse
import json
import logging
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import psycopg

from app.config import settings
from app.db import connect
from app.embed import EmbeddingError, OllamaEmbedder
from app.evaluation.questions import load_questions
from app.evaluation.review import expected_chunks, review_markdown
from app.evaluation.run import Outcome, run_variant, summarise
from app.retrieval.rerank import MODEL_FILE, REPOSITORY, Reranker, RerankerUnavailable
from app.retrieval.service import VARIANTS, Retriever
from app.retrieval.translate import OllamaTranslator


def ranking_table(summaries: dict[str, dict]) -> str:
    lines = [
        "| Variant | Questions | recall@1 | recall@5 | MRR | median ms | p95 ms |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name, summary in summaries.items():
        for group, row in summary["ranking"].items():
            lines.append(
                f"| {name} | {group} ({row['questions']}) | {row['recall@1']:.3f} "
                f"| {row['recall@5']:.3f} | {row['mrr']:.3f} "
                f"| {row['median_ms']} | {row['p95_ms']} |"
            )
    return "\n".join(lines)


def refusal_table(summaries: dict[str, dict]) -> str:
    lines = [
        "| Variant | Threshold | Half | Unanswerable refused | Answerable refused "
        "| Balanced accuracy | AUC, all |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name, summary in summaries.items():
        refusal = summary["refusal"]
        for half in ("tune", "report"):
            row = refusal[half]
            lines.append(
                f"| {name} | {refusal['threshold']:.4f} | {half} "
                f"| {row['refused_unanswerable']}/{row['unanswerable']} "
                f"| {row['refused_answerable']}/{row['answerable']} "
                f"| {row['balanced_accuracy']:.3f} | {refusal['auc_all']:.3f} |"
            )
    return "\n".join(lines)


def outcome_record(outcome: Outcome) -> dict:
    return {
        "id": outcome.question.id,
        "rank": outcome.rank,
        "confidence": round(outcome.confidence, 4),
        "latency_ms": round(outcome.latency_ms),
        "timings_ms": {stage: round(ms) for stage, ms in outcome.timings_ms.items()},
        "searched_text": outcome.searched_text,
        "top": outcome.top,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate retrieval on the question set.")
    parser.add_argument("--questions", type=Path, default=Path("eval/questions.json"))
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="measure retrieval variants")
    run.add_argument("--variants", nargs="+", choices=VARIANTS, default=list(VARIANTS))
    run.add_argument(
        "--output",
        type=Path,
        help="write details per question as JSON; other variants already in the file are kept",
    )
    review = commands.add_parser("review", help="export the questions for checking by hand")
    review.add_argument("--output", type=Path, default=Path("eval/review.md"))
    args = parser.parse_args()

    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    sys.stdout.reconfigure(encoding="utf-8")
    questions = load_questions(args.questions)
    retriever = Retriever(
        OllamaEmbedder(settings.ollama_url, settings.embedding_model),
        OllamaTranslator(settings.ollama_url, settings.translation_model),
        Reranker(),
    )
    try:
        with connect() as conn:
            for question in questions:
                expected_chunks(conn, question)  # fails on labels that point nowhere
            if args.command == "review":
                text = review_markdown(conn, retriever, questions)
                args.output.write_text(text, encoding="utf-8", newline="\n")
                print(f"wrote {args.output.resolve()}")
                return 0
            results = {
                name: run_variant(conn, retriever, name, questions) for name in args.variants
            }
    except (psycopg.Error, EmbeddingError, RerankerUnavailable, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    summaries = {name: summarise(outcomes) for name, outcomes in results.items()}
    statuses = Counter(question.status for question in questions)
    labels = ", ".join(f"{count} {status}" for status, count in statuses.items())
    print(f'Labels: {labels}. Only "verified" ones were checked by a person.\n')
    print(ranking_table(summaries))
    print("\nThresholds are tuned on one half of the questions and applied to the other.\n")
    print(refusal_table(summaries))
    if args.output:
        # Running variants one at a time keeps only one large model in memory.
        kept = {}
        if args.output.exists():
            kept = json.loads(args.output.read_text(encoding="utf-8"))["variants"]
        measured_at = datetime.now(UTC).isoformat(timespec="seconds")
        record = {
            "labels": labels,
            "models": {
                "embedding": settings.embedding_model,
                "translation": settings.translation_model,
                "reranker": f"{REPOSITORY}/{MODEL_FILE}",
            },
            "variants": kept
            | {
                name: {
                    "measured_at": measured_at,
                    "summary": summaries[name],
                    "questions": [outcome_record(outcome) for outcome in outcomes],
                }
                for name, outcomes in results.items()
            },
        }
        text = json.dumps(record, ensure_ascii=False, indent=1) + "\n"
        args.output.write_text(text, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
