"""Statistics about a list of papers."""

import re
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from research_assistant.models import Paper

YEAR = re.compile(r"\b(1[5-9]|20)\d{2}\b")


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
        by_year=dict(sorted(Counter(_year(p) for p in papers).items(), reverse=True)),
        missing=dict(Counter(name for p in papers for name in p.missing_fields()).most_common()),
    )


def _year(paper: Paper) -> str:
    match = YEAR.search(paper.fields.get("date", ""))
    return match.group() if match else "unknown"
