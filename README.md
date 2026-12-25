# ncc-regulations-rag

A question answering assistant over the public
[METU Northern Cyprus Campus regulations and directives](https://ncc.metu.edu.tr/node/792).
Users will ask in Turkish or English and get answers that cite the article they come from.

**Status:** phase 2. Ingestion and retrieval work, and retrieval is measured on a question set.
Answers and the web interface are not built yet. The design is in
[docs/architecture.md](docs/architecture.md).

This is an unofficial project. The university's own pages are the authoritative text, and several
of them state that the Turkish version prevails.

## Setup

Needs Docker, Python 3.12+ and [Ollama](https://ollama.com).

```sh
cp .env.example .env          # set a password, in both places
docker compose up -d db
ollama pull bge-m3

cd backend
python -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
alembic upgrade head
```

If Docker runs inside WSL, run the compose command there; the database is still reachable on
`127.0.0.1:5433` from Windows while the WSL distribution is running.

## Ingestion

```sh
ncc-ingest                          # fetch, parse, chunk, embed, store
ncc-ingest --dry-run --show-chunks  # print the chunks; needs no database or Ollama
```

Running it again only rebuilds documents whose text has changed. It waits between requests as the
site's robots.txt asks, so a run takes a few minutes. The exit code is 1 if a document failed.

Downloaded documents are processed in memory and are not part of this repository.

## Search

```sh
uvicorn app.main:app --port 8001
curl "http://127.0.0.1:8001/api/search?q=Yurttan+aldigim+cezaya+itiraz+edebilir+miyim&limit=3"
```

Each result has the document, the article number (or the section heading when the document has no
numbers), the text and the source URL. `relevant` is false when even the best match looks too weak
to answer from. `variant` selects another retrieval method; the default and the reasons for it are
in [the decision record](docs/adr/0001-default-retrieval-variant.md).

Two variants need more: `ollama pull translategemma:4b` for the `translate` ones, and
`pip install -e ".[rerank]"` for the `rerank` ones, which download a 570 MB model on first use.

The API container reaches Ollama at `API_OLLAMA_URL`. When Docker runs in WSL and Ollama on Windows,
Ollama only listens on Windows' own loopback by default, so run the API on Windows as shown above.

## Evaluation

```sh
ncc-eval run                        # recall, MRR, latency and refusal, per variant and language
ncc-eval run --variants dense hybrid --output eval/results.json
ncc-eval review                     # writes eval/review.md, a checklist with the article texts
```

The 50 questions are in `backend/eval/questions.json`. Their labels are
`ai-reviewed`: **written by an AI and reviewed by an AI, not verified by a person**. The review file
quotes the regulations, so it stays out of the repository.

## Development

```sh
cd backend
ruff check . && ruff format --check .
pytest                              # set TEST_DATABASE_URL to include the database tests

cd frontend
npm ci && npm run build
```

Point `TEST_DATABASE_URL` at a separate, migrated database. The tests roll back everything they
write, but their locks would block an ingestion running at the same time.

`docker compose up` also starts the API on port 8000.
