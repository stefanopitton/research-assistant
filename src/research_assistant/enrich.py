"""Propose values for missing metadata. Never touches fields that already have one."""

import re
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from research_assistant.metadata.arxiv import ARXIV_ID
from research_assistant.metadata.base import DOI, Author, MetadataProvider, ProviderError, Record
from research_assistant.models import Paper, year_of

SAME_TITLE = 0.95
# Below this, a record found by identifier is taken to be a different paper.
RELATED_TITLE = 0.6
ARXIV_IN_TEXT = re.compile(
    rf"(?:arxiv\.org/(?:abs|pdf)/|10\.48550/arxiv\.|arxiv:\s*)({ARXIV_ID})", re.IGNORECASE
)
VENUE_FIELDS = ("publicationTitle", "proceedingsTitle", "bookTitle")
# Safe to copy even when the record is another version (preprint or published).
VERSION_INDEPENDENT = {"abstractNote"}
# Item types where "author" is a valid creator type.
TAKES_AUTHORS = {
    "book",
    "bookSection",
    "conferencePaper",
    "document",
    "journalArticle",
    "magazineArticle",
    "manuscript",
    "newspaperArticle",
    "preprint",
    "report",
    "thesis",
    "webpage",
}


@dataclass(frozen=True)
class Proposal:
    paper: Paper
    changes: dict[str, str] = field(default_factory=dict)
    authors: tuple[Author, ...] = ()
    source: str = ""
    skipped: str = ""  # why nothing is proposed


def propose(
    papers: list[Paper], crossref: MetadataProvider, arxiv: MetadataProvider
) -> list[Proposal]:
    """One proposal for every paper with something missing."""
    return [_propose_one(p, crossref, arxiv) for p in papers if p.missing_fields()]


def _propose_one(paper: Paper, crossref: MetadataProvider, arxiv: MetadataProvider) -> Proposal:
    try:
        record = _find(paper, crossref, arxiv)
    except ProviderError as error:
        return Proposal(paper, skipped=f"lookup failed: {error}")
    if record is None:
        return Proposal(paper, skipped="no confident match")

    same_version = record.is_preprint == (paper.item_type == "preprint")
    values = dict(record.fields)
    values["abstractNote"] = values.pop("abstract", "")
    venue = values.pop("venue", "")
    values.update({name: venue for name in VENUE_FIELDS})
    changes = {
        name: values[name]
        for name, current in paper.fields.items()
        if not current and values.get(name) and (same_version or name in VERSION_INDEPENDENT)
    }
    takes_authors = paper.item_type in TAKES_AUTHORS and not paper.authors
    authors = record.authors if takes_authors else ()
    if not changes and not authors:
        return Proposal(paper, source=record.source, skipped="source has nothing new")
    return Proposal(paper, changes, authors, record.source)


def _find(paper: Paper, crossref: MetadataProvider, arxiv: MetadataProvider) -> Record | None:
    """By DOI, then arXiv ID, then a strict title search."""
    text = " ".join([paper.fields.get("DOI", ""), paper.fields.get("url", ""), paper.identifiers])
    lookups = []
    for doi in DOI.findall(text):
        if not doi.lower().startswith("10.48550/"):
            lookups.append((crossref, doi.rstrip(".,;)")))
            break
    if match := ARXIV_IN_TEXT.search(text):
        lookups.append((arxiv, match.group(1)))

    for provider, identifier in lookups:
        record = provider.lookup(identifier)
        if record and (not paper.title or _similarity(paper.title, record.title) >= RELATED_TITLE):
            return record

    if not paper.title:
        return None
    providers = [arxiv, crossref] if paper.item_type == "preprint" else [crossref, arxiv]
    for provider in providers:
        for record in provider.search(paper.title):
            if _confident_match(paper, record):
                return record
    return None


def _confident_match(paper: Paper, record: Record) -> bool:
    """Near identical title, and the first author or the year agrees."""
    if _similarity(paper.title, record.title) < SAME_TITLE:
        return False
    same_author = bool(
        paper.authors
        and record.authors
        and f" {_normalize(record.authors[0].last)} " in f" {_normalize(paper.authors[0])} "
    )
    year = year_of(paper.fields.get("date", ""))
    return same_author or bool(year and year == year_of(record.fields.get("date", "")))


def _normalize(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).casefold()
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    return " ".join(re.findall(r"\w+", plain))


def _similarity(a: str, b: str) -> float:
    return SequenceMatcher(None, _normalize(a), _normalize(b)).ratio()
