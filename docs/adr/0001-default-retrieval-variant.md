# 1. Dense search is the default retrieval variant

Status: accepted, to be revisited once people have verified the labels. Date: 2026-12-25.

> **The numbers below rest on labels that no person has verified.** The 50 questions and their
> expected articles were written by an AI and reviewed by an AI.
>
> **The accepted articles were widened after the first evaluation run.** The review added articles to
> six questions, so the two runs are not directly comparable. See "First run" below.

## Context

The regulations are stored in English, the questions come in Turkish and English. Four ways to find
the right article were compared with `ncc-eval` on 50 questions: 25 Turkish and 25 English, 40 with
an answer in the documents and 10 without. The questions were committed before any retrieval was run
and their wording has not been changed since; only the accepted articles were widened.

- **dense**: bge-m3 vectors, cosine similarity.
- **hybrid**: dense and PostgreSQL full-text search, merged with reciprocal rank fusion (k = 60).
- **hybrid-translate**: hybrid, with Turkish questions first translated to English by
  translategemma:4b in Ollama.
- **dense-rerank**: the best of those three, with its 20 best chunks reordered by
  bge-reranker-v2-m3 on the CPU (int8 ONNX export).

Chunks that hold only a title are never searched. The best of the first three was picked on the
"tune" half of the questions, and thresholds were tuned on that half too.

## Results

Ranking, over the 40 answerable questions. Latency is over all 50, with models already loaded, on
the development machine (4 GB VRAM, 16 GB RAM).

| Variant | Language | recall@1 | recall@5 | MRR | median ms | p95 ms |
| --- | --- | --- | --- | --- | --- | --- |
| **dense** | all | 0.550 | 0.875 | 0.700 | 22 | 69 |
| | tr | 0.450 | 0.800 | 0.593 | 22 | 69 |
| | en | 0.650 | 0.950 | 0.807 | 22 | 62 |
| hybrid | all | 0.450 | 0.850 | 0.613 | 22 | 25 |
| | tr | 0.400 | 0.750 | 0.545 | 22 | 24 |
| | en | 0.500 | 0.950 | 0.681 | 23 | 26 |
| hybrid-translate | all | 0.450 | 0.800 | 0.605 | 1097 | 2877 |
| | tr | 0.400 | 0.650 | 0.528 | 2494 | 3032 |
| | en | 0.500 | 0.950 | 0.681 | 32 | 47 |
| dense-rerank | all | 0.525 | 0.850 | 0.660 | 6086 | 7936 |
| | tr | 0.350 | 0.700 | 0.492 | 6367 | 10164 |
| | en | 0.700 | 1.000 | 0.829 | 5707 | 7621 |

By half, 20 answerable questions each:

| Variant | tune recall@5 | tune MRR | report recall@5 | report MRR |
| --- | --- | --- | --- | --- |
| dense | 0.900 | 0.749 | 0.850 | 0.652 |
| hybrid | 0.800 | 0.688 | 0.900 | 0.538 |
| hybrid-translate | 0.850 | 0.748 | 0.750 | 0.462 |
| dense-rerank | 0.800 | 0.698 | 0.900 | 0.622 |

Refusal: a question is refused when the confidence of its best match is below the threshold. The
confidence is the best cosine similarity, or the best reranker score. The threshold maximises
balanced accuracy on the tune half. AUC is over all 50 questions (0.5 is chance, 1 is perfect).

| Variant | Threshold | Report half: unanswerable refused | Report half: answerable refused | Balanced accuracy, tune | Balanced accuracy, report | AUC |
| --- | --- | --- | --- | --- | --- | --- |
| dense, hybrid | 0.5094 | 3 of 5 | 1 of 20 | 0.900 | 0.775 | 0.917 |
| hybrid-translate | 0.5693 | 4 of 5 | 2 of 20 | 0.850 | 0.850 | 0.922 |
| dense-rerank | 0.0005 | 2 of 5 | 3 of 20 | 0.900 | 0.625 | 0.828 |

### First run

The first run accepted fewer articles for tr-07, tr-13, en-04, en-11, en-12 and en-14. The searches
return the same results in both runs. The scores rose only because articles found for en-04 and
en-14 now count as correct. Thresholds and refusal numbers did not change.

| Variant, all questions | recall@1, first -> now | recall@5, first -> now | MRR, first -> now |
| --- | --- | --- | --- |
| dense | 0.525 -> 0.550 | 0.875 -> 0.875 | 0.684 -> 0.700 |
| hybrid | 0.450 -> 0.450 | 0.800 -> 0.850 | 0.603 -> 0.613 |
| hybrid-translate | 0.450 -> 0.450 | 0.750 -> 0.800 | 0.594 -> 0.605 |
| dense-rerank | 0.500 -> 0.525 | 0.850 -> 0.850 | 0.640 -> 0.660 |

## Decision

`dense` is the default, with a confidence threshold of 0.5094. The other variants stay available
through the `variant` parameter of `/api/search`.

- On the tune half dense and hybrid-translate tie on MRR. Dense has the better recall@5 and needs no
  second model.
- Full-text search hurts here. Turkish questions share almost no words with English articles, and
  students use other words than the regulations do.
- Translation costs about two seconds per Turkish question and loses campus terms: "yan dal" (minor
  program) became "side branch" and "bütünleme" (resit exam) became "admission".
- The reranker helps English questions and hurts Turkish ones, and adds about six seconds.

## Consequences

- Retrieval needs only bge-m3 and PostgreSQL.
- The threshold is not a reliable refusal on its own: on the report half it let 2 of 5 unanswerable
  questions through. Answer generation must also be able to say that the articles do not answer
  the question.
- Turkish questions are clearly weaker than English ones. That is the first thing to improve.

## Limits

- The sample is small. One question is 2.5 points of recall overall and 5 points per language, so
  most differences between variants are within noise. The five unanswerable questions per half say
  little about the threshold.
- A long article is stored as several chunks, and any of them counts as a hit, even when the
  retrieved part does not contain the answer. The scores can therefore be too high.
- The reranker result is for the int8 export, not for the original weights, which were not tested
  because of their size. A reranker on top of hybrid search was not measured.
- The word list that decides whether a question is Turkish was written with the questions known. It
  classifies all 50 correctly, which says little about new ones.

Results per question are in `backend/eval/results.json`. To repeat them, run `ncc-eval run`.
