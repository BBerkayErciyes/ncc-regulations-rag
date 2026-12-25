# Architecture

A question answering assistant over the public METU Northern Cyprus Campus regulations and
directives ([list](https://ncc.metu.edu.tr/node/792)). Users ask in Turkish or English and get
answers that cite the article they come from.

Status: phases 1 (scaffold, schema, ingestion), 2 (retrieval and its evaluation), 3 (answers with
citations) and 4 (web interface, described in [ui.md](ui.md)) are implemented.

## Stack

| Concern | Choice |
| --- | --- |
| Backend | Python, FastAPI |
| Storage and search | PostgreSQL + pgvector |
| Frontend | React, TypeScript, Vite |
| Embeddings | bge-m3 through a local Ollama |
| Answer generation | `LLMProvider` interface with one implementation: Gemini, a free-tier Flash-Lite model |
| Packaging | Docker Compose |

There is no LangChain and no message queue: the pipeline is a few plain functions, and
ingestion is a command that is run by hand or on a schedule.

The target machine has 4 GB of VRAM and 16 GB of RAM. bge-m3 is multilingual, so a Turkish
question can match an English article, and it fits on that card.

## Ingestion

```
list page -> fetch -> parse -> hash -> unchanged? skip
                                    -> chunk -> embed -> store (one transaction per document)
```

1. **Discover.** Read the list page and take the links in its body, with the heading above them
   (Regulations, Directives) as the category. Relative links are resolved against the page's
   canonical URL, because the list writes them relative to `/ro/`, not to `/node/792`.
2. **Fetch.** One request at a time, to the listed host only. robots.txt is obeyed, including
   its crawl delay (currently 10 seconds). Temporary errors are retried a few times.
3. **Parse.** HTML pages are reduced to the article body, PDFs to their text layer. Both become a
   list of text lines, so the later steps do not care about the source format. Words that the site
   itself broke up ("fr om", "sel ected") are repaired here.
4. **Skip.** The hash covers the extracted text, not the raw page: the site's pages contain
   menus and announcements that change on their own. A document is skipped when both the hash and
   the pipeline version (parser, chunker and embedding model) match what is stored.
5. **Chunk.** See below.
6. **Embed and store.** The chunks of a document are replaced in one transaction, after all of its
   embeddings are ready. A failure leaves the previous version in place and does not stop the
   other documents.

A document that disappears from the list is kept and marked `is_listed = false`.

### Chunking

- One chunk per article. The article number, its title and the part it belongs to are stored in
  their own columns.
- An article that is too long is split between clauses, `(1)`, `(2)`, and so on. Every piece keeps
  the article number, and `clauses` records which ones it holds. A single clause that is still too
  long is split between its sub-items, then between sentences. An introduction such as "Students are
  dismissed if:" is repeated at the start of each piece.
- A document without articles is split at its headings, and its chunks have no article number.
- The document title and article heading are added to the text that is embedded, but not to the
  stored content, so quotes stay exact.

### Odd documents

Parsing problems that do not stop ingestion (no article numbers, gaps or repeats in the numbering,
and similar) are stored in `documents.parse_warnings` and printed by the CLI.

## Schema

Migrations are managed with Alembic and written in SQL.

- `documents`: source URL (unique), title, category, format, language, content hash, pipeline
  version, warnings, `fetched_at` (last successful fetch), `updated_at` (last rebuild).
- `chunks`: article number and title, part, clauses, content, content hash, `vector(1024)`
  embedding (HNSW, cosine), `title_only` flag and a generated `tsvector`
  (GIN) in the document's language.

Source URL, title and `fetched_at` live only on `documents`; a chunk reaches them by its foreign key.

## Retrieval

`GET /api/search?q=...` returns the best chunks with document, article (or section heading), source
URL and text. It takes one of four variants, all built from the same steps:

```
question -> translate to English? -> embed -> vector search -> fuse with full-text? -> rerank?
```

- Each search contributes 20 chunks. Title-only chunks and unlisted documents are left out.
- Fusion is reciprocal rank fusion, which needs no tuning of score scales.
- If translation fails, the original question is searched.
- The response has a `confidence` (best cosine similarity, or best reranker score) and `relevant`,
  which is false when the confidence is below the threshold of that variant.

The default is plain vector search. [ADR 1](adr/0001-default-retrieval-variant.md) has the
measurements behind it, which rest on labels that are not verified yet.

The regulations are published in English, so the stored text is English. Full-text search has
little to offer Turkish questions; those rely on the multilingual vectors.

### Evaluation

`backend/eval/questions.json` holds questions with the document and article that answers them.
`ncc-eval run` measures recall@1, recall@5, MRR and latency per variant and language, and tunes the
refusal threshold on one half of the questions to report it on the other. `ncc-eval review` exports
a checklist for verifying the labels by hand.

## Answers

`POST /api/answer` and the `ncc-ask` command answer a question from the regulations, or refuse.

```
question -> dense search -> threshold gate
         -> Turkish question: translate to English, search again, merge the rankings
         -> top 8 chunks, expanded to full articles -> LLM -> output check -> response
```

- **Two refusals.** Below the similarity threshold the LLM is not called at all. Above it, the model
  can still say that the articles do not contain the answer.
- **Translated query.** The regulations are in English, so a Turkish question that passes the gate is
  also searched in English. That costs a second call to the model.
- **Whole articles.** Each hit is expanded to every chunk of its article. Text without an article
  number is expanded only to its own section.
- **Checked output.** The model may only cite articles that were sent for that question. An answer
  without a valid citation is never returned. Titles and URLs come from the
  database. Text with letters of another language is rejected too.
- **Failure.** After a few attempts the response is `llm_unavailable`, with the retrieved articles and
  no generated answer.
- **Provider.** `LLMProvider` hides which model writes the answer. Gemini is the only implementation;
  there is no local fallback.

[ADR 2](adr/0002-answer-generation.md) has the reasons and the details.

`ncc-eval answers` runs the question set through the whole pipeline with the real model. It counts
refusals and citations; whether an answer is correct has to be read.
