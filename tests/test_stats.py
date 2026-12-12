from datetime import UTC, datetime

from research_assistant.models import Paper
from research_assistant.stats import collection_stats
from research_assistant.zotero import _to_paper

NOW = datetime(2026, 12, 12, tzinfo=UTC)


def test_counts():
    papers = [
        Paper(
            "A",
            "journalArticle",
            "T",
            "2026-12-01T10:00:00Z",
            ("Ada L",),
            {"date": "May 2024", "DOI": ""},
        ),
        Paper("B", "preprint", "T", "2025-01-01T10:00:00Z", (), {"date": "", "DOI": ""}),
    ]
    result = collection_stats(papers, now=NOW)
    assert result.total == 2
    assert result.added_recently == 1
    assert result.by_type == {"journalArticle": 1, "preprint": 1}
    assert result.by_year == {"unknown": 1, "2024": 1}
    assert result.missing == {"DOI": 2, "authors": 1, "date": 1}


def test_empty_collection():
    assert collection_stats([], now=NOW).total == 0


def test_only_fields_of_the_item_type_can_be_missing():
    paper = _to_paper(
        {
            "key": "A",
            "itemType": "preprint",
            "DOI": "",
            "creators": [
                {"creatorType": "editor", "name": "Ed"},
                {"creatorType": "author", "firstName": "Ada", "lastName": "Lovelace"},
            ],
        }
    )
    assert paper.authors == ("Ada Lovelace",)
    assert paper.missing_fields() == ["DOI"]
