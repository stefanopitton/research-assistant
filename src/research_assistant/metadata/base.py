"""What a metadata provider returns, and the safety limits applied to it."""

import re
from dataclasses import dataclass, field
from typing import Protocol

MAX_SHORT = 500
MAX_ABSTRACT = 10_000
DOI = re.compile(r"10\.\d{4,9}/[^\s\"<>]+")


class ProviderError(Exception):
    pass


@dataclass(frozen=True)
class Author:
    first: str
    last: str


@dataclass(frozen=True)
class Record:
    source: str
    title: str
    is_preprint: bool
    authors: tuple[Author, ...] = ()
    # Keys: date, abstract, DOI, venue, volume, issue, pages, url
    fields: dict[str, str] = field(default_factory=dict)


class MetadataProvider(Protocol):
    def lookup(self, identifier: str) -> Record | None: ...

    def search(self, title: str) -> list[Record]: ...


def clean(text: object, limit: int = MAX_SHORT) -> str:
    """Third-party text: single spaces, no control characters, bounded length."""
    words = " ".join(str(text or "").split())
    return "".join(c for c in words if c.isprintable())[:limit]
