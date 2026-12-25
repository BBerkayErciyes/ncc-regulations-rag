import argparse
import json
import logging
import sys
from collections import Counter
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

import psycopg

from app.answer.gemini import TRANSLATION_INSTRUCTIONS
from app.answer.prompt import GLOSSARY, INSTRUCTIONS
from app.answer.service import AnswerOptions, AnswerService
from app.config import settings
from app.db import connect
from app.embed import EmbeddingError
from app.evaluation.answers import (
    answers_markdown,
    latest,
    load_records,
    run_answers,
    summarise_answers,
    verdict,
)
from app.evaluation.meter import MeteredProvider
from app.evaluation.questions import Question, load_questions
from app.evaluation.review import expected_chunks, review_markdown
from app.evaluation.run import Outcome, run_variant, summarise
from app.factory import build_provider, build_retriever
from app.retrieval.rerank import MODEL_FILE, REPOSITORY, RerankerUnavailable
from app.retrieval.service import VARIANTS, Retriever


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


def _warm_up(retriever: Retriever) -> None:
    """Load the embedding model, so that the first question is not slower than the others."""
    with connect() as conn:
        retriever.search(conn, "warm-up", VARIANTS["dense"], 1)


def answers_command(retriever: Retriever, questions: list[Question], args) -> int:
    options = AnswerOptions(args.hits, args.threshold, args.translate, args.thinking)
    if args.split:
        questions = [q for q in questions if q.split == args.split]
    # Everything that shapes an answer. Results of another setup are not reused.
    prompts = INSTRUCTIONS + GLOSSARY + TRANSLATION_INSTRUCTIONS
    setup = "|".join(
        [settings.gemini_model, settings.embedding_model, repr(options), prompts, args.sample]
    )
    cache = None if args.sample else args.records.with_name("answers_cache.jsonl")
    meter = MeteredProvider(build_provider(options), cache, args.rpm)
    _warm_up(retriever)
    service = AnswerService(retriever, meter, connect, options)
    finished = run_answers(service, questions, setup, args.records, meter)
    records = latest(load_records(args.records), questions, setup)
    args.review.write_text(answers_markdown(questions, records), encoding="utf-8", newline="\n")

    groups = {"all": questions}
    if not args.split:
        for split in ("tune", "report"):
            groups[split] = [q for q in questions if q.split == split]
    for language in ("tr", "en"):
        groups[language] = [q for q in questions if q.language == language]
    summary = {name: summarise_answers(group, records) for name, group in groups.items()}
    print(f"\n{label_note(questions)}\nModel: {settings.gemini_model}, {options}\n")
    print("| | " + " | ".join(summary) + " |\n| --- |" + " --- |" * len(summary))
    for measure in summary["all"]:
        counts = " | ".join(str(counts[measure]) for counts in summary.values())
        print(f"| {measure.replace('_', ' ')} | {counts} |")
    print(f"\nanswers to read: {args.review.resolve()}")
    if args.output:
        # Without the answers, which repeat text of the regulations.
        record = {
            "labels": label_note(questions),
            "model": settings.gemini_model,
            "options": asdict(options),
            "summary": summary,
            "questions": [
                {
                    "id": question.id,
                    "verdict": verdict(question, records[question.id]),
                    "confidence": records[question.id].confidence,
                    "cited": [str(place) for place in records[question.id].citations],
                    "seconds": records[question.id].seconds,
                    "llm_calls": records[question.id].llm_calls,
                }
                for question in questions
                if question.id in records
            ],
        }
        text = json.dumps(record, ensure_ascii=False, indent=1) + "\n"
        args.output.write_text(text, encoding="utf-8", newline="\n")
    if not finished:
        print("error: the model keeps failing. Run the command again later.", file=sys.stderr)
    return 0 if finished else 1


def label_note(questions: list[Question]) -> str:
    statuses = Counter(question.status for question in questions)
    labels = ", ".join(f"{count} {status}" for status, count in statuses.items())
    return f'Labels: {labels}. Only "verified" ones were checked by a person.'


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
    answers = commands.add_parser("answers", help="answer every question with the real model")
    answers.add_argument("--rpm", type=float, default=8, help="requests per minute (default 8)")
    answers.add_argument(
        "--records",
        type=Path,
        default=Path("eval/answers.jsonl"),
        help="results so far; delete the file to start again",
    )
    defaults = AnswerOptions()
    answers.add_argument("--split", choices=["tune", "report"], help="only this half")
    answers.add_argument("--hits", type=int, default=defaults.hits)
    answers.add_argument("--threshold", type=float, default=defaults.threshold)
    answers.add_argument(
        "--translate", action=argparse.BooleanOptionalAction, default=defaults.translate
    )
    answers.add_argument(
        "--thinking",
        choices=["minimal", "low", "medium", "high"],
        default=defaults.thinking_level,
    )
    answers.add_argument(
        "--sample",
        default="",
        help="any name: asks the model again instead of reusing earlier replies",
    )
    answers.add_argument("--review", type=Path, default=Path("eval/answers.md"))
    answers.add_argument("--output", type=Path, help="write the outcome without the answers")
    args = parser.parse_args()

    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    sys.stdout.reconfigure(encoding="utf-8")
    questions = load_questions(args.questions)
    retriever = build_retriever()
    try:
        if args.command == "answers":
            return answers_command(retriever, questions, args)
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
    print(f"{label_note(questions)}\n")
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
            "labels": label_note(questions),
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
