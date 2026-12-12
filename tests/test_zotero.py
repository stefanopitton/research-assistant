import pytest
from pyzotero.errors import PyZoteroError

from research_assistant.zotero import ZoteroError, ZoteroLibrary, permission_warnings


def item(key, item_type, title="T"):
    return {"key": key, "data": {"key": key, "itemType": item_type, "title": title}}


class FakeClient:
    def __init__(self, names=("Reading list",), items=(), error=None):
        self.names, self.items, self.error = names, list(items), error

    def collections(self):
        return [{"key": f"C{i}", "data": {"name": n}} for i, n in enumerate(self.names)]

    def collection_items_top(self, key):
        if self.error:
            raise self.error
        return self.items

    def everything(self, first_page):
        return first_page


def test_lists_only_papers():
    client = FakeClient(items=[item("A", "journalArticle"), item("B", "note")])
    papers = ZoteroLibrary(client).list_papers("Reading list")
    assert [p.key for p in papers] == ["A"]


@pytest.mark.parametrize("names", [(), ("Reading list", "Reading list")])
def test_missing_or_ambiguous_collection(names):
    with pytest.raises(ZoteroError):
        ZoteroLibrary(FakeClient(names=names)).list_papers("Reading list")


def test_api_errors_do_not_leak_details():
    client = FakeClient(error=PyZoteroError("https://api.zotero.org/keys/SECRET"))
    with pytest.raises(ZoteroError) as caught:
        ZoteroLibrary(client).list_papers("Reading list")
    assert "SECRET" not in str(caught.value)
    assert caught.value.__suppress_context__


def test_read_only_personal_key_is_accepted():
    info = {"userID": 1, "access": {"user": {"library": True}}}
    assert permission_warnings(info, 1) == []


def test_excess_permissions_are_reported():
    info = {
        "userID": 2,
        "access": {"user": {"library": True, "write": True}, "groups": {"all": {}}},
    }
    assert len(permission_warnings(info, 1)) == 3
