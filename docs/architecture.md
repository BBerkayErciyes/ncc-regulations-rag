# Architecture

A question answering assistant over the public METU Northern Cyprus Campus regulations and
directives ([list](https://ncc.metu.edu.tr/node/792)). Users ask in Turkish or English and get
answers that cite the article they come from.

Status: phase 1 (scaffold, schema, ingestion) is implemented. Sections marked *planned* are
agreed but not built yet.

## Stack

| Concern | Choice |
| --- | --- |
| Backend | Python, FastAPI |
| Storage and search | PostgreSQL + pgvector |
| Frontend | React, TypeScript, Vite |
| Embeddings | bge-m3 through a local Ollama |
| Answer generation (*planned*) | `LLMProvider` interface: Gemini free tier (Flash-Lite) or Ollama |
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
  embedding (HNSW, cosine) and a generated `tsvector` (GIN) in the document's language.

Source URL, title and `fetched_at` live only on `documents`; a chunk reaches them by its foreign key.

## Retrieval and answers (*planned*)

- **Hybrid retrieval.** Vector search and full-text search, merged into one ranking.
- **Refusal.** When nothing relevant is found, the assistant says so instead of answering.
- **Checked citations.** Every citation in an answer must refer to a chunk that was retrieved for
  that question. Others are rejected.
- **Providers.** `LLMProvider` hides whether Gemini or a local Ollama model writes the answer.
- **Evaluation.** A set of questions with expected articles comes later.

The regulations are published in English, so the stored text is English. Full-text search
therefore helps mostly with English questions; Turkish ones rely on the multilingual vectors.
