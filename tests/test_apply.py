import json
import stat

from pyzotero.errors import PreConditionFailedError

from research_assistant.apply import apply
from research_assistant.enrich import Proposal, propose
from research_assistant.metadata.base import Author
from research_assistant.zotero import ZoteroLibrary, _to_paper

EDITOR = {"creatorType": "editor", "name": "Ed"}
PAPER = _to_paper(
    {"key": "K", "version": 7, "itemType": "journalArticle", "DOI": "", "creators": [EDITOR]}
)


class FakeClient:
    def __init__(self, error=None):
        self.error, self.sent = error, []

    def update_item(self, payload):
        if self.error:
            raise self.error
        self.sent.append(payload)


def test_patch_keeps_creators_sends_version_and_logs(tmp_path):
    client = FakeClient()
    proposal = Proposal(PAPER, {"DOI": "10.1234/x"}, (Author("Ada", "Lovelace"),), "Crossref")
    log = tmp_path / "changes.log"
    [(_, error)] = apply([proposal, Proposal(PAPER, skipped="no")], ZoteroLibrary(client), log)
    assert error == ""
    [payload] = client.sent
    assert payload["version"] == 7
    assert payload["DOI"] == "10.1234/x"
    assert payload["creators"][0] == EDITOR
    assert payload["creators"][1]["lastName"] == "Lovelace"
    assert json.loads(log.read_text())["added"] == {"DOI": "10.1234/x"}
    assert stat.S_IMODE(log.stat().st_mode) == 0o600


def test_concurrent_edit_is_reported_and_not_logged(tmp_path):
    client = FakeClient(PreConditionFailedError("details"))
    log = tmp_path / "changes.log"
    [(_, error)] = apply([Proposal(PAPER, {"DOI": "x"})], ZoteroLibrary(client), log)
    assert "changed in Zotero" in error
    assert log.read_text() == ""


def test_filled_item_has_nothing_to_propose():
    paper = _to_paper(
        {
            "key": "K",
            "itemType": "journalArticle",
            "DOI": "10.1234/x",
            "creators": [{"creatorType": "author", "name": "Ada"}],
        }
    )
    assert propose([paper], None, None) == []
