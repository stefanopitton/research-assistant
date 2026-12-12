# Research Assistant

Small assistant for a Zotero library.

## Setup

1. Create a Zotero key at <https://www.zotero.org/settings/keys>: allow library
   access only. Leave write access and group access off.
1. `uv sync`
1. `cp config.example.toml config.toml` and set `library_id`.
1. `uv run ra secrets set zotero_api_key` (hidden prompt, stored in the keychain).
1. `uv run ra check`, then `uv run ra list "Reading list"` or `ra stats "Reading list"`.
1. `uv run ra enrich "Reading list"` shows missing metadata it could fill. It writes
   nothing. DOIs, arXiv IDs and titles are sent to Crossref and arXiv.

## If a secret leaks

Revoke it first, then store the new one with `ra secrets set`.

- Zotero: delete the key at <https://www.zotero.org/settings/keys>.

## Development

`uv run pytest`, `uv run ruff check`, `uv run pip-audit`.
`uv run pre-commit install` enables the secret scan (needs `gitleaks`).
