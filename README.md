# ncc-regulations-rag

A question answering assistant over the public
[METU Northern Cyprus Campus regulations and directives](https://ncc.metu.edu.tr/node/792).
Users will ask in Turkish or English and get answers that cite the article they come from.

**Status:** phase 1. The database schema and the ingestion command work. Retrieval, answers and
the web interface are not built yet. The design is in [docs/architecture.md](docs/architecture.md).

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
`localhost:5433` from Windows while the WSL distribution is running.

## Ingestion

```sh
ncc-ingest                          # fetch, parse, chunk, embed, store
ncc-ingest --dry-run --show-chunks  # print the chunks; needs no database or Ollama
```

Running it again only rebuilds documents whose text has changed. It waits between requests as the
site's robots.txt asks, so a run takes a few minutes. The exit code is 1 if a document failed.

Downloaded documents are processed in memory and are not part of this repository.

## Development

```sh
cd backend
ruff check . && ruff format --check .
pytest                              # set TEST_DATABASE_URL to include the database tests

cd frontend
npm ci && npm run build
```

`docker compose up` also starts the API, which only has `/api/health` for now.
