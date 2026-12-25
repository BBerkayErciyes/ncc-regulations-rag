# ncc-regulations-rag

A question answering assistant over the public
[METU Northern Cyprus Campus regulations and directives](https://ncc.metu.edu.tr/node/792).
Ask in Turkish or English and get an answer that cites the articles it comes from, or a refusal.

**Status:** phase 4. Ingestion, retrieval, answers with citations and the web interface work; the
answers are measured on a question set. Nothing is deployed. The design is in
[docs/architecture.md](docs/architecture.md) and [docs/ui.md](docs/ui.md).

This is an unofficial project. The university's own pages are the authoritative text, and several
of them state that the Turkish version prevails.

## Setup

Needs Docker, Python 3.12+, Node.js 24 and [Ollama](https://ollama.com).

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

## Web interface

With the database and Ollama running and the documents ingested:

```sh
cd backend && uvicorn app.main:app --port 8001    # first terminal
cd frontend && npm ci && npm run dev              # second terminal, http://localhost:5173
```

`npm run dev:mock` needs no backend and no key: it shows made-up answers, and
[docs/ui.md](docs/ui.md#development-without-the-model) says how to see every state. `API_URL` points
the dev server at another address, such as `http://127.0.0.1:8000` for the API in Docker.

## Answers

Set `GEMINI_API_KEY` in `.env` ([get a key](https://aistudio.google.com/apikey)). `GEMINI_MODEL`
changes the model, `gemini-3.5-flash-lite` by default.

```sh
ncc-ask "Can the dorm staff enter my room?"

uvicorn app.main:app --port 8001
curl http://127.0.0.1:8001/api/answer -H "Content-Type: application/json" \
  -d '{"question": "Can the dorm staff enter my room?"}'
```

| Field | Meaning |
| --- | --- |
| `status` | `answered`, `refused` (the regulations do not seem to answer it) or `llm_unavailable` |
| `answer` | The direct answer, in the language of the question; `null` unless `answered` |
| `conditions` | What the answer depends on: conditions, exceptions, deadlines, rules for other groups |
| `citations` | Document, article number, title, source URL and full text of every article the answer relies on, best match of the search first |
| `retrieved_articles` | For `llm_unavailable` only: the articles that were found, in the same form |
| `disclaimer` | A reminder that the Turkish version of the regulations is binding |

One client may ask `ANSWER_RATE_LIMIT` questions in any 60 seconds, 5 by default; after that the
reply is HTTP 429 with `Retry-After`. The counts are in the memory of one process and go by IP
address. Everyone behind a proxy counts as one client until the server is told to trust that proxy.

A citation is checked against the articles that were sent to the model. That does not prove that the
answer reads them correctly, so open the source before relying on it. Without a key the application
still starts; answers then have the status `llm_unavailable`.
[ADR 2](docs/adr/0002-answer-generation.md) explains the design.

### What is sent to Google

When a question passes the relevance check, **the question itself and up to eight articles of the
public regulations** are sent to the Gemini API, with fixed instructions. A Turkish question is sent
twice, first to be translated for the search. Nothing else is sent. Embeddings and search run locally, and a question that fails the check is not sent at all.

What the [Gemini API terms](https://ai.google.dev/gemini-api/terms) (effective March 23, 2026, read
on December 25, 2026) say about the free tier:

- Google uses the content and the responses to provide, improve and develop its products and machine
  learning technologies. Human reviewers may read them, after they are disconnected from the
  account and key.
- "Do not submit sensitive, confidential, or personal information to the Unpaid Services." **So do
  not put names, student numbers or health details in a question.**
- Applications made available to users in the European Economic Area, Switzerland or the United
  Kingdom may only use the paid tier. The API may not be used in applications directed towards, or
  likely to be used by, people under 18.

Requests set `store=false`, so they are not kept as retrievable interactions. That does not change
the points above. With billing enabled, Google does not use prompts to improve its products.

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
ncc-eval answers                    # answers every question with the real model
```

`ncc-eval answers` needs the Gemini key. It paces itself to about `--rpm` requests per minute (8 by
default), saves each result at once and continues where it stopped when it is run again. The answers go to
`eval/answers.md` for reading, which is not committed either. `--split`, `--hits`, `--threshold`,
`--translate` and `--thinking` compare other setups. Replies are cached, so that the same request is
not paid for twice; `--sample NAME` asks anew. The table counts answers that cite an expected article,
which is not a measure of correct answers.

The 50 questions are in `backend/eval/questions.json`. Their labels are
`ai-reviewed`: **written by an AI and reviewed by an AI, not verified by a person**. The review file
quotes the regulations, so it stays out of the repository.

## Development

```sh
cd backend
ruff check . && ruff format --check .
pytest                              # set TEST_DATABASE_URL to include the database tests

cd frontend
npm ci
npm run lint && npm run typecheck && npm test && npm run build
```

Point `TEST_DATABASE_URL` at a separate, migrated database. The tests roll back everything they
write, but their locks would block an ingestion running at the same time.

`docker compose up` also starts the API on port 8000.
