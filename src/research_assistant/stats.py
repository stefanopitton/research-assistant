"""Statistics about a list of papers."""

from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from research_assistant.models import Paper, year_of


@dataclass(frozen=True)
class CollectionStats:
    total: int
    added_recently: int
    by_type: dict[str, int]
    by_year: dict[str, int]
    missing: dict[str, int]


def collection_stats(
    papers: list[Paper], now: datetime | None = None, recent_days: int = 30
) -> CollectionStats:
    since = (now or datetime.now(UTC)) - timedelta(days=recent_days)
    return CollectionStats(
        total=len(papers),
        added_recently=sum(
            1 for p in papers if p.date_added and datetime.fromisoformat(p.date_added) >= since
        ),
        by_type=dict(Counter(p.item_type for p in papers).most_common()),
        by_year=dict(
            sorted(
                Counter(year_of(p.fields.get("date", "")) or "unknown" for p in papers).items(),
                reverse=True,
            )
        ),
        missing=dict(Counter(name for p in papers for name in p.missing_fields()).most_common()),
    )
