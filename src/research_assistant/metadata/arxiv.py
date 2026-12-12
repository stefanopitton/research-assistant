import re
from xml.etree.ElementTree import ParseError

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

from research_assistant.metadata.base import MAX_ABSTRACT, Author, ProviderError, Record, clean
from research_assistant.metadata.http import Http

ARXIV_ID = r"(?:\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?/\d{7})"
ATOM = "{http://www.w3.org/2005/Atom}"
ARXIV = "{http://arxiv.org/schemas/atom}"


class Arxiv:
    def __init__(self, http: Http | None = None) -> None:
        # arXiv asks for at most one request every three seconds.
        self._http = http or Http("https://export.arxiv.org", min_interval=3.0)

    def lookup(self, identifier: str) -> Record | None:
        if not re.fullmatch(ARXIV_ID, identifier):
            return None
        records = self._query({"id_list": identifier})
        return records[0] if records else None

    def search(self, title: str) -> list[Record]:
        # Quotes and backslashes would break out of the quoted query.
        words = re.sub(r'["\\]', " ", title)
        return self._query({"search_query": f'ti:"{words}"', "max_results": 5})

    def _query(self, params: dict) -> list[Record]:
        body = self._http.get("/api/query", params)
        if body is None:
            return []
        try:
            feed = ElementTree.fromstring(body)
        except (ParseError, DefusedXmlException):
            raise ProviderError("unreadable response") from None
        # Errors come back as an entry without an /abs/ identifier.
        return [
            _record(entry)
            for entry in feed.findall(f"{ATOM}entry")
            if "/abs/" in entry.findtext(f"{ATOM}id", "")
        ]


def _record(entry) -> Record:
    arxiv_id = re.sub(r"v\d+$", "", entry.findtext(f"{ATOM}id", "").split("/abs/")[1])
    authors = []
    for node in entry.findall(f"{ATOM}author"):
        first, _, last = clean(node.findtext(f"{ATOM}name")).rpartition(" ")
        if last:
            authors.append(Author(first, last))
    fields = {
        "date": entry.findtext(f"{ATOM}published", "")[:10],
        "abstract": clean(entry.findtext(f"{ATOM}summary"), MAX_ABSTRACT),
        "DOI": clean(entry.findtext(f"{ARXIV}doi")) or f"10.48550/arXiv.{arxiv_id}",
        "url": f"https://arxiv.org/abs/{arxiv_id}",
    }
    return Record(
        source="arXiv",
        title=clean(entry.findtext(f"{ATOM}title")),
        is_preprint=True,
        authors=tuple(authors),
        fields={k: v for k, v in fields.items() if v},
    )
