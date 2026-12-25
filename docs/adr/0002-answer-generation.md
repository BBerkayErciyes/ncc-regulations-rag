# 2. Answers come from Gemini and are only returned with checked citations

Status: accepted. Date: 2026-12-25.

## Context

Retrieval finds the right article among its first five results for most questions, but its
confidence threshold lets some unanswerable questions through ([ADR 1](0001-default-retrieval-variant.md)).
A wrong answer about a regulation is worse than no answer, so the design prefers refusing.

## Decision

```
question -> dense search -> threshold gate
         -> Turkish question: translate to English, search again, merge the rankings
         -> top 8 chunks, expanded to full articles -> LLM -> output check -> response
```

**Threshold gate.** When the best cosine similarity is below `DENSE_THRESHOLD`, the question is
refused and nothing is sent to the LLM. Only the search with the original question counts. The value is the one from ADR 1 and is defined once, in
`app/config.py`. Search uses the same setting.

**Translated query.** The regulations are in English. A Turkish question is translated by the same
model, and the rankings of both searches are merged with reciprocal rank fusion. When the
translation fails, the first ranking is used alone.

**Whole articles.** Long articles are stored as several chunks, and the retrieved one may lack the
answer. Every hit is therefore expanded to all chunks of its article, in document order, and an
article that was hit twice is sent once. The rule for "the same article" is a run of neighbouring
chunks with the same article number, title and part. Text without an article number follows the same
rule, so it brings in its own section and nothing else.

**Provider.** `LLMProvider` is an interface with one implementation, Gemini, through the official
`google-genai` SDK and its Interactions API, which Google recommends for new projects. The default
model is `gemini-3.5-flash-lite`: stable, on the free tier, with structured output. `GEMINI_MODEL`
changes it. Requests set `store=false`, so that Google does not keep them for later retrieval, and
`thinking_level=medium` (see the comparison below; translation uses `minimal`).
Sampling parameters are not set; this model ignores them. There is no local fallback model.

**Structured output.** The model returns `answerable`, `answer` (the direct answer in one or two
sentences), `conditions` (what it depends on, one point each) and `cited_ids`. The IDs are short
labels made up for each request (`A1`, `A2`, ...).

**Prompt.** The rules ask for every condition, exception and deadline that can change the answer, and
for the students each rule applies to. Turkish answers also get a glossary with the words of the
official Turkish regulations. The answer text does not name article numbers, because the model
sometimes wrote a wrong one next to a right citation; the numbers in `citations` come from the
database.

**Untrusted text.** The rules are in the system instruction. The question and the articles are sent
as one JSON object that the rules describe as data, so text inside them cannot pass for a delimiter.
This lowers the risk of prompt injection and does not remove it. The model has no tools, and its
output is only shown, so the worst case is a wrong answer.

**Output check.** Citations are built from our own database rows, never from model text. The
output is invalid when it cites an ID that was not sent, when an answer has no citation, when an
answer is empty, or when it has a letter that neither Turkish nor English uses. Checking for the
Latin script was not enough: one answer had `đ` and `ő` for Turkish letters. Invalid output is never shown.

**Second refusal.** The model sets `answerable` to false when the articles do not contain the
answer, and the question is refused.

**Failure.** Timeouts, connection errors, HTTP 408, 429 and 5xx, and invalid output are tried up to
three times with growing pauses, or the pause the provider asks for, but never more than 8 seconds.
Other errors, such as a missing or wrong key, are not retried.
After that the response has the status `llm_unavailable`, no answer, and the retrieved articles.
The SDK's own retries are off, so that there is one limit and not two.

**Response.** `status` (`answered`, `refused`, `llm_unavailable`), `answer`, `conditions`, `citations` (document,
article number, title, source URL), `retrieved_articles` (only for `llm_unavailable`) and a
`disclaimer` that the Turkish version of the regulations is binding. The answer and the disclaimer
are in the language of the question, which is detected by code and not left to the model.

## Comparison of the options

Done on 2026-12-25 on the 25 `tune` questions only (20 answerable, 5 not). The rule was set before
the runs. Thinking level: fewest wrong statements, then fewest missing conditions, when read against
the articles. Search: fewest false refusals; ties go to fewer calls, then to less context. Nothing
that loses a correct refusal is adopted.

**An answer that cites an expected article is not thereby correct.** That count only shows that the
right source was found and used. It is not a measure of answer correctness.

Thinking level, with the new prompt and five chunks:

| | low | **medium** | high |
| --- | --- | --- | --- |
| Correct refusals | 5 of 5 | 5 of 5 | **4 of 5** |
| False refusals | 3 | 3 | 3 |
| Median seconds per question | 1.6 | 5.0 | 6.9 |

`high` answered a question about tuition fees that the articles do not answer. `low` still named the
wrong kind of course in tr-13 and left out more conditions than `medium`.

Search, with `medium`:

| Chunks, search, threshold | Expected article sent | False refusals | Correct refusals | LLM calls | Median seconds |
| --- | --- | --- | --- | --- | --- |
| 5, original, 0.5094 | 18 of 20 | 3 | 5 of 5 | 21 | 5.0 |
| 8, original, 0.5094 | 19 of 20 | 1 | 5 of 5 | 21 | 3.4 |
| 10, original, 0.5094 | 19 of 20 | 1 | 5 of 5 | 21 | 5.8 |
| 5, merged, 0.5094 | 19 of 20 | 1 | 5 of 5 | 31 | 6.5 |
| **8, merged, 0.5094** | 20 of 20 | 0 | 5 of 5 | 31 | 4.1 |
| 10, merged, 0.5094 | 20 of 20 | 0 | 5 of 5 | 31 | 5.8 |
| 5, original, 0.45 | 18 of 20 | 3 | 5 of 5 | 22 | 4.2 |
| 5, original, none | 18 of 20 | 3 | 5 of 5 | 25 | 4.0 |

Calls and seconds leave out retries. The free tier often returned HTTP 503 during these runs, and
its speed changed so much that differences of a second or two between the rows mean nothing. For
Turkish questions the translation is a second call before the answer. The run with eight merged
chunks lost two questions to 503 and was completed later.

- **The threshold stays.** On this half it stopped no answerable question, so lowering it could only
  add calls. It does stop answerable Turkish questions elsewhere: tr-18 in the other half, and some
  tried outside the set. The model refused every unanswerable question on its own here, but five
  questions are too few to give up the gate.
- **Where the articles were.** Rank of the best expected article for the six false refusals of the
  first version, dense search on the original question, in chunks: tr-07 27, tr-09 4 (the article
  with the limit: 6), tr-11 7, tr-12 17, tr-18 45, en-12 7.

## Results

All 50 questions, asked anew without cached replies, with `ncc-eval answers` and
`gemini-3.5-flash-lite`. **The labels were written and reviewed by an AI; no person has verified
them.** The set was run twice to see how much changes by chance. Run 1 was declared the result
beforehand; it is in `backend/eval/answer_results.json`, without the answers.

| | tune: before | tune: run 1, 2 | report: before | report: run 1, 2 |
| --- | --- | --- | --- | --- |
| Unanswerable questions refused | 5 of 5 | 5, 5 of 5 | 5 of 5 | 5, 5 of 5 |
| Answerable questions refused | 3 of 20 | 0, 0 | 3 of 20 | 2, 1 |
| Answers citing an expected article | 17 of 17 | 20, 20 | 17 of 17 | 18 of 18, 19 of 19 |

Over all questions a run takes 62 calls without retries (42 before) and about 4.7 seconds per
question that reaches the model (1.4 before); 6 to 7 seconds in Turkish, up to 26 with retries.

The `report` half is not fully clean. An AI review of the first answers found problems in both
halves, and it prompted the glossary, the rule about conditions and the letter check. The stricter
letter check also came from an answer in the `report` half. None of them mentions a question.

Reading run 1 against the articles, again by an AI, showed that these problems remain:

- **Wrong or too strong.** tr-07 says that preparatory students get no make-up for any exam; the
  article says so only for the proficiency exam. tr-02 rules out dismissal and leaves out that a
  repeated offence gets the next higher punishment.
- **Missing conditions.** tr-08 leaves out the required referral. tr-13 leaves out articles 4 to 6,
  which were not among the eight chunks. tr-09 leaves out the final dismissal, en-05 the automatic
  FF or U, en-12 that courses can be dropped in the add/drop period.
- **Refused.** tr-18 by the threshold. tr-10 by the model, although it had the article; the first
  version and run 2 answered it.
- **Changes by chance.** tr-02, tr-10 and tr-17 were better in one run than in the other.

## Consequences

- The question and up to eight articles leave the machine for Google. On the free tier Google may
  use them to improve its products, and people may read them. The README says so.
- A checked citation proves that the article was sent to the model, not that it supports the answer.
  Users have to be able to open the source, so every citation has its URL.
- Answers in Turkish need two calls, so the daily quota covers fewer questions and they are slower.
- Without a key the application still starts and searches; questions that pass the gate return
  `llm_unavailable`.
- The free tier has request limits that Google does not publish per model. The endpoint
  limits the questions per client (`ANSWER_RATE_LIMIT`), not those of all clients together.
