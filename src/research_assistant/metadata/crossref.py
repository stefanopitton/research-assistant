import html
import json
import re
from urllib.parse import quote

from research_assistant.metadata.base import (
    DOI,
    MAX_ABSTRACT,
    Author,
    ProviderError,
    Record,
    clean,
)
from research_assistant.metadata.http import Http

TAGS = re.compile(r"<[^>]+>")


class Crossref:
    def __init__(self, http: Http | None = None) -> None:
        self._http = http or Http("https://api.crossref.org", min_interval=0.2)

    def lookup(self, identifier: str) -> Record | None:
        if not DOI.fullmatch(identifier):
            return None
        message = self._message(f"/works/{quote(identifier, safe='')}")
        return _record(message) if message else None

    def search(self, title: str) -> list[Record]:
        message = self._message("/works", {"query.bibliographic": title, "rows": 5})
        return [_record(item) for item in (message or {}).get("items", [])]

    def _message(self, path: str, params: dict | None = None) -> dict | None:
        body = self._http.get(path, params)
        if body is None:
            return None
        try:
            return json.loads(body)["message"]
        except (ValueError, KeyError, TypeError):
            raise ProviderError("unreadable response") from None


def _text(value: object, limit: int = 500) -> str:
    """Crossref strings may hold HTML or JATS markup."""
    if isinstance(value, list):
        value = value[0] if value else ""
    return clean(html.unescape(TAGS.sub(" ", str(value or ""))), limit)


def _date(item: dict) -> str:
    parts = (item.get("issued") or {}).get("date-parts") or [[]]
    numbers = [n for n in parts[0] if isinstance(n, int)]
    return "-".join(f"{n:02d}" for n in numbers)


def _record(item: dict) -> Record:
    authors = tuple(
        Author(_text(a.get("given")), _text(a.get("family") or a.get("name")))
        for a in item.get("author", [])
        if a.get("family") or a.get("name")
    )
    fields = {
        "date": _date(item),
        "abstract": _text(item.get("abstract"), MAX_ABSTRACT),
        "DOI": _text(item.get("DOI")),
        "venue": _text(item.get("container-title")),
        "volume": _text(item.get("volume")),
        "issue": _text(item.get("issue")),
        "pages": _text(item.get("page")),
        "url": _text(item.get("URL")),
    }
    return Record(
        source="Crossref",
        title=_text(item.get("title")),
        is_preprint=item.get("type") == "posted-content",
        authors=authors,
        fields={k: v for k, v in fields.items() if v},
    )
