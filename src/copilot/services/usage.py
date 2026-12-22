"""Usage and estimated cost of the answers, from what the answer log holds."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from copilot.repositories.usage import UsageRepository


def estimate_cost(
    tokens_in: int, tokens_out: int, input_price_per_million: float, output_price_per_million: float
) -> float:
    """Cost in US dollars. Prices are per million tokens."""
    cost = (tokens_in * input_price_per_million + tokens_out * output_price_per_million) / 1_000_000
    return round(cost, 6)


@dataclass(frozen=True)
class UsageSummary:
    days: int
    since: datetime
    answers: int
    answered: int
    answered_verified: int
    answered_unverified: int
    abstained_weak_evidence: int
    abstained_model: int
    tokens_in: int
    tokens_out: int
    estimated_cost_usd: float
    average_latency_ms: float | None
    feedback_useful: int
    feedback_not_useful: int
    input_price_per_million: float
    output_price_per_million: float


def summarize_usage(
    repository: UsageRepository,
    days: int,
    input_price_per_million: float,
    output_price_per_million: float,
    now: datetime,
) -> UsageSummary:
    since = now - timedelta(days=days)
    counts = repository.counts(since)
    latency = counts.average_latency_ms
    return UsageSummary(
        days=days,
        since=since,
        answers=counts.answers,
        answered=counts.answered,
        answered_verified=counts.answered_verified,
        answered_unverified=counts.answered - counts.answered_verified,
        abstained_weak_evidence=counts.abstained_weak_evidence,
        abstained_model=counts.abstained_model,
        tokens_in=counts.tokens_in,
        tokens_out=counts.tokens_out,
        estimated_cost_usd=estimate_cost(
            counts.tokens_in, counts.tokens_out, input_price_per_million, output_price_per_million
        ),
        average_latency_ms=None if latency is None else round(latency, 1),
        feedback_useful=counts.feedback_useful,
        feedback_not_useful=counts.feedback_not_useful,
        input_price_per_million=input_price_per_million,
        output_price_per_million=output_price_per_million,
    )
