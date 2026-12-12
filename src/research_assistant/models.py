import re
from dataclasses import dataclass, field

YEAR = re.compile(r"\b(?:1[5-9]|20)\d{2}\b")


def year_of(date: str) -> str:
    """The year in a free-form date, or ""."""
    match = YEAR.search(date)
    return match.group() if match else ""


@dataclass(frozen=True)
class Paper:
    key: str
    item_type: str
    title: str
    date_added: str = ""  # ISO 8601, as sent by Zotero
    authors: tuple[str, ...] = ()
    # Only the metadata fields that exist for this item type; "" means missing.
    fields: dict[str, str] = field(default_factory=dict)
    identifiers: str = ""  # free text that may hold a DOI or arXiv ID
    version: int = 0  # Zotero item version, to detect concurrent edits
    creators: tuple[dict, ...] = ()  # as stored, kept when authors are added

    def missing_fields(self) -> list[str]:
        missing = [name for name, value in self.fields.items() if not value]
        return missing if self.authors else ["authors", *missing]
