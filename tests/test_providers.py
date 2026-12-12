import json

import httpx2
import pytest

from research_assistant.metadata.arxiv import Arxiv
from research_assistant.metadata.base import ProviderError
from research_assistant.metadata.crossref import Crossref
from research_assistant.metadata.http import Http


def http(status, body):
    transport = httpx2.MockTransport(lambda request: httpx2.Response(status, content=body))
    return Http("https://api.example", 0, httpx2.Client(transport=transport))


def test_crossref_record():
    message = {
        "title": ["A &amp; B"],
        "type": "journal-article",
        "author": [{"given": "Ada", "family": "Lovelace"}],
        "issued": {"date-parts": [[2020, 3]]},
        "abstract": "<jats:p>Some text</jats:p>",
        "DOI": "10.1234/x",
    }
    found = Crossref(http(200, json.dumps({"message": message}))).lookup("10.1234/x")
    assert found.title == "A & B"
    assert found.fields == {"date": "2020-03", "abstract": "Some text", "DOI": "10.1234/x"}


ATOM = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry>
<id>http://arxiv.org/abs/2401.01234v3</id><title>A
  title</title><published>2024-01-02T00:00:00Z</published>
<summary>Text</summary><author><name>Ada Lovelace</name></author></entry></feed>"""


def test_arxiv_record():
    found = Arxiv(http(200, ATOM)).lookup("2401.01234")
    assert found.title == "A title"
    assert found.fields["DOI"] == "10.48550/arXiv.2401.01234"
    assert found.authors[0].last == "Lovelace"


def test_xml_entity_attack_is_rejected():
    bomb = b'<!DOCTYPE a [<!ENTITY x "xx">]><feed>&x;</feed>'
    with pytest.raises(ProviderError):
        Arxiv(http(200, bomb)).lookup("2401.01234")


def test_not_found_and_errors():
    assert Crossref(http(404, b"")).lookup("10.1234/x") is None
    with pytest.raises(ProviderError):
        Crossref(http(429, b"")).lookup("10.1234/x")
    with pytest.raises(ProviderError):
        Crossref(http(200, b"x" * 6_000_000)).lookup("10.1234/x")
