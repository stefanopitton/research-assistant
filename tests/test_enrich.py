from research_assistant.enrich import propose
from research_assistant.metadata.base import Author, ProviderError, Record
from research_assistant.models import Paper

TITLE = "A Study of Things"


class Fake:
    def __init__(self, record=None, results=(), error=None):
        self.record, self.results, self.error = record, list(results), error
        self.looked_up = []

    def lookup(self, identifier):
        if self.error:
            raise self.error
        self.looked_up.append(identifier)
        return self.record

    def search(self, title):
        return self.results


def paper(item_type="journalArticle", authors=("Ada Lovelace",), identifiers="", **fields):
    defaults = {"DOI": "", "date": "", "publicationTitle": "", "abstractNote": ""}
    return Paper("K", item_type, TITLE, "", authors, defaults | fields, identifiers)


def record(title=TITLE, is_preprint=False, last="Lovelace", **fields):
    values = {"DOI": "10.1234/x", "date": "2020", "venue": "Journal", "abstract": "Text"}
    return Record("Fake", title, is_preprint, (Author("Ada", last),), values | fields)


def test_only_empty_fields_are_proposed():
    [result] = propose([paper(date="2019", DOI="10.1234/x")], Fake(record()), Fake())
    assert result.changes == {"publicationTitle": "Journal", "abstractNote": "Text"}
    assert result.authors == ()


def test_doi_in_extra_is_used():
    crossref = Fake(record())
    propose([paper(identifiers="DOI: 10.1234/abc.")], crossref, Fake())
    assert crossref.looked_up == ["10.1234/abc"]


def test_arxiv_id_in_url_is_used():
    arxiv = Fake(record(is_preprint=True))
    propose([paper("preprint", url="https://arxiv.org/abs/2401.01234v2")], Fake(), arxiv)
    assert arxiv.looked_up == ["2401.01234"]


def test_identifier_pointing_to_another_paper_is_ignored():
    crossref = Fake(record(title="Completely unrelated work on birds"))
    [result] = propose([paper(DOI="10.1234/x")], crossref, Fake())
    assert result.skipped == "no confident match"


def test_title_match_needs_author_or_year():
    crossref = Fake(results=[record(last="Somebody")])
    [result] = propose([paper()], crossref, Fake())
    assert result.skipped == "no confident match"
    [result] = propose([paper(date="2020")], crossref, Fake())
    assert result.changes["DOI"] == "10.1234/x"


def test_other_version_only_gives_the_abstract():
    [result] = propose([paper("preprint")], Fake(results=[record()]), Fake())
    assert result.changes == {"abstractNote": "Text"}


def test_provider_failure_is_reported():
    [result] = propose([paper(DOI="10.1234/x")], Fake(error=ProviderError("HTTP 429")), Fake())
    assert result.skipped == "lookup failed: HTTP 429"
