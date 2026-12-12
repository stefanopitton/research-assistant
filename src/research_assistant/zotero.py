"""Zotero Web API adapter. Errors raised here never contain the API key."""

from typing import Any

import httpx2
from pydantic import SecretStr
from pyzotero import zotero
from pyzotero.errors import PreConditionFailedError, PyZoteroError

from research_assistant.models import Paper

API = "https://api.zotero.org"
NOT_PAPERS = {"attachment", "note", "annotation"}
METADATA_FIELDS = (
    "date",
    "abstractNote",
    "DOI",
    "publicationTitle",
    "proceedingsTitle",
    "bookTitle",
    "volume",
    "issue",
    "pages",
    "url",
)


class ZoteroError(Exception):
    pass


class ZoteroLibrary:
    """A personal library. `client` is a pyzotero Zotero object."""

    def __init__(self, client: Any) -> None:
        self._client = client

    @classmethod
    def connect(cls, library_id: int, api_key: SecretStr) -> "ZoteroLibrary":
        return cls(zotero.Zotero(library_id, "user", api_key.get_secret_value()))

    def list_papers(self, collection_name: str) -> list[Paper]:
        """Top-level papers of a collection, without subcollections."""
        key = self._collection_key(collection_name)
        items = self._fetch_all(lambda: self._client.collection_items_top(key))
        return [
            _to_paper(item["data"]) for item in items if item["data"]["itemType"] not in NOT_PAPERS
        ]

    def update(self, paper: Paper, changes: dict[str, str], authors: list[tuple[str, str]]) -> None:
        """Patch one item. Rejected if it was edited since it was read."""
        payload: dict[str, Any] = {"key": paper.key, "version": paper.version, **changes}
        if authors:
            # The creators list is replaced as a whole, so send the existing ones too.
            payload["creators"] = [*paper.creators] + [
                {"creatorType": "author", "firstName": first, "lastName": last}
                for first, last in authors
            ]
        try:
            self._client.update_item(payload)
        except PreConditionFailedError:
            raise ZoteroError("changed in Zotero since it was read; run again") from None
        except (PyZoteroError, httpx2.HTTPError) as error:
            raise ZoteroError(f"Zotero rejected the update: {type(error).__name__}") from None

    def _collection_key(self, name: str) -> str:
        collections = self._fetch_all(lambda: self._client.collections())
        matches = [c["key"] for c in collections if c["data"]["name"] == name]
        if not matches:
            raise ZoteroError(f"No collection named '{name}'.")
        if len(matches) > 1:
            raise ZoteroError(f"{len(matches)} collections are named '{name}'. Rename one.")
        return matches[0]

    def _fetch_all(self, first_page: Any) -> list[dict]:
        try:
            return self._client.everything(first_page())
        except (PyZoteroError, httpx2.HTTPError) as error:
            # The original message holds URLs and response bodies; keep only the type.
            raise ZoteroError(f"Zotero request failed: {type(error).__name__}") from None


def _to_paper(data: dict) -> Paper:
    authors = tuple(
        creator.get("name")
        or f"{creator.get('firstName', '')} {creator.get('lastName', '')}".strip()
        for creator in data.get("creators", [])
        if creator.get("creatorType") == "author"
    )
    return Paper(
        key=data["key"],
        item_type=data["itemType"],
        title=data.get("title", ""),
        date_added=data.get("dateAdded", ""),
        authors=authors,
        # Zotero sends every field valid for the item type, empty or not.
        fields={name: str(data[name]).strip() for name in METADATA_FIELDS if name in data},
        identifiers=f"{data.get('extra', '')} {data.get('archiveID', '')}".strip(),
        version=data.get("version", 0),
        creators=tuple(data.get("creators", [])),
    )


def key_permissions(api_key: SecretStr) -> dict:
    """What the key may do. The key is sent in a header, never in the URL."""
    try:
        response = httpx2.get(
            f"{API}/keys/current",
            headers={"Zotero-API-Key": api_key.get_secret_value(), "Zotero-API-Version": "3"},
            timeout=30,
        )
    except httpx2.HTTPError as error:
        raise ZoteroError(f"Zotero request failed: {type(error).__name__}") from None
    if response.status_code != 200:
        raise ZoteroError(f"Zotero rejected the key (HTTP {response.status_code}).")
    info = response.json()
    info.pop("key", None)  # the response echoes the key back
    return info


def permission_warnings(info: dict, library_id: int) -> list[str]:
    """Explain where a key differs from least privilege."""
    access = info.get("access", {})
    user = access.get("user", {})
    warnings = []
    if info.get("userID") != library_id:
        warnings.append(f"library_id in the config should be {info.get('userID')}.")
    if not user.get("library"):
        warnings.append("The key cannot read your library.")
    if access.get("groups"):
        warnings.append("The key can access group libraries. Remove that access.")
    return warnings
