# 2. Answers come from Gemini and are only returned with checked citations

Status: accepted. Date: 2026-12-25.

## Context

Retrieval finds the right article among its first five results for most questions, but its
confidence threshold lets some unanswerable questions through ([ADR 1](0001-default-retrieval-variant.md)).
A wrong answer about a regulation is worse than no answer, so the design prefers refusing.

## Decision

```
question -> dense search (top 5) -> threshold gate -> expand hits to full articles
         -> LLM -> citation check -> response
```

**Threshold gate.** When the best cosine similarity is below `DENSE_THRESHOLD`, the question is
refused and nothing is sent to the LLM. The value is the one from ADR 1 and is defined once, in
`app/config.py`. Search uses the same setting.

**Whole articles.** Long articles are stored as several chunks, and the retrieved one may lack the
answer. Every hit is therefore expanded to all chunks of its article, in document order, and an
article that was hit twice is sent once. The rule for "the same article" is a run of neighbouring
chunks with the same article number, title and part. Text without an article number follows the same
rule, so it brings in its own section and nothing else.

**Provider.** `LLMProvider` is an interface with one implementation, Gemini, through the official
`google-genai` SDK and its Interactions API, which Google recommends for new projects. The default
model is `gemini-3.5-flash-lite`: stable, on the free tier, with structured output. `GEMINI_MODEL`
changes it. Requests set `store=false`, so that Google does not keep them for later retrieval, and
`thinking_level=low`, because deciding whether an article answers a question takes some reasoning.
Sampling parameters are not set; this model ignores them. There is no local fallback model.

**Structured output.** The model returns `answerable`, `answer` and `cited_ids`. The IDs are short
labels made up for each request (`A1`, `A2`, ...).

**Untrusted text.** The rules are in the system instruction. The question and the articles are sent
as one JSON object that the rules describe as data, so text inside them cannot pass for a delimiter.
This lowers the risk of prompt injection and does not remove it. The model has no tools, and its
output is only shown, so the worst case is a wrong answer.

**Citation check.** Citations are built from our own database rows, never from model text. The
output is invalid when it cites an ID that was not sent, when an answer has no citation, or when an
answer is empty. Invalid output is never shown.

**Second refusal.** The model sets `answerable` to false when the articles do not contain the
answer, and the question is refused.

**Failure.** Timeouts, connection errors, HTTP 408, 429 and 5xx, and invalid output are tried up to
three times with growing pauses. Other errors, such as a missing or wrong key, are not retried.
After that the response has the status `llm_unavailable`, no answer, and the retrieved articles.
The SDK's own retries are off, so that there is one limit and not two.

**Response.** `status` (`answered`, `refused`, `llm_unavailable`), `answer`, `citations` (document,
article number, title, source URL), `retrieved_articles` (only for `llm_unavailable`) and a
`disclaimer` that the Turkish version of the regulations is binding. The answer and the disclaimer
are in the language of the question, which is detected by code and not left to the model.

## Consequences

- The question and up to five articles leave the machine for Google. On the free tier Google may
  use them to improve its products, and people may read them. The README says so.
- A checked citation proves that the article was sent to the model, not that it supports the answer.
  Users have to be able to open the source, so every citation has its URL.
- Without a key the application still starts and searches; questions that pass the gate return
  `llm_unavailable`.
- The free tier has request limits that Google does not publish per model. The endpoint has no
  limit of its own and must get one before it is exposed to the public.
