from dataclasses import dataclass
from statistics import mean, median


def recall_at(ranks: list[int | None], k: int) -> float:
    """Share of questions with a correct article among the first k results."""
    return mean(rank is not None and rank <= k for rank in ranks)


def mean_reciprocal_rank(ranks: list[int | None]) -> float:
    return mean(1 / rank if rank else 0.0 for rank in ranks)


def latency_summary(milliseconds: list[float]) -> dict[str, float]:
    ordered = sorted(milliseconds)
    p95 = ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))]
    return {"median_ms": round(median(ordered)), "p95_ms": round(p95)}


def separation(answerable: list[float], unanswerable: list[float]) -> float:
    """Chance that an answerable question scores above an unanswerable one (ROC AUC)."""
    return mean((a > u) + 0.5 * (a == u) for a in answerable for u in unanswerable)


@dataclass(frozen=True)
class Refusal:
    threshold: float
    refused_unanswerable: int
    unanswerable: int
    refused_answerable: int
    answerable: int

    @property
    def balanced_accuracy(self) -> float:
        kept = 1 - self.refused_answerable / self.answerable
        return (kept + self.refused_unanswerable / self.unanswerable) / 2


def apply_threshold(
    threshold: float, answerable: list[float], unanswerable: list[float]
) -> Refusal:
    return Refusal(
        threshold=threshold,
        refused_unanswerable=sum(score < threshold for score in unanswerable),
        unanswerable=len(unanswerable),
        refused_answerable=sum(score < threshold for score in answerable),
        answerable=len(answerable),
    )


def tune_threshold(answerable: list[float], unanswerable: list[float]) -> float:
    """The cut with the best balanced accuracy; among equals, the one in the widest gap."""
    scores = sorted({*answerable, *unanswerable})
    if len(scores) < 2:
        raise ValueError("need at least two different scores")
    gaps = list(zip(scores, scores[1:], strict=False))
    low, high = max(
        gaps,
        key=lambda gap: (
            apply_threshold(sum(gap) / 2, answerable, unanswerable).balanced_accuracy,
            gap[1] - gap[0],
        ),
    )
    return (low + high) / 2
