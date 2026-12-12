# Research Assistant: project plan

A small Python daemon that works on a Zotero library: lists a collection, reports
stats, fills missing metadata and emails one paper to read with a short summary.

Priorities: **safety first**, then simplicity and maintainability. It is a
personal tool, not a production service.

## 1. Decisions

| Topic | Choice | Reason |
|---|---|---|
| Zotero access | Web API v3 through `pyzotero` | Works on a local or remote machine, with no Zotero app running |
| Process | One CLI with one-shot commands, plus `daemon` to schedule them | Every feature can be run and debugged by hand |
| Scheduling | Plain loop that checks once a minute | No scheduler dependency; `systemd`/`launchd` only keeps it alive |
| State | One JSON file | Only needs last run dates and already-sent items |
| Metadata sources | Crossref (DOI), arXiv (preprints) | Free and need no key |
| Summary | Mistral API, `mistral-small-latest` by default, set in config | Small task; well under 1 cent per paper at about $0.15/$0.60 per million tokens (third-party figures) |
| Email | Standard library `smtplib` over TLS | No extra service |
| Secrets | OS keychain locally, systemd credentials on a server | No plaintext secrets in the project |
| Tooling | Python 3.12+, `uv`, `pytest`, `ruff` | The system Python here is 3.9, so let `uv` manage it |

Dependencies: `pyzotero`, `httpx2`, `mistralai`, `pydantic`, `typer`,
`keyring`, `defusedxml`.

Limit of the Web API: it only sees what Zotero has synced. PDF text also needs
"Sync full-text content" enabled in Zotero.

## 2. Architecture

```
            cli.py / scheduler.py          entry points
                      |
     stats.py    enrich.py    digest.py    use cases (the logic)
                      |
  zotero.py  metadata/  summarize.py  mailer.py   adapters (all network I/O)
                      |
                  models.py                plain dataclasses
```

Rules:

1. Only adapters touch the network or import third-party API clients.
2. Use cases receive adapters as arguments, so tests pass in fakes.
3. Adapters validate external data and return our own models.
4. Only `secrets.py` reads credentials; each adapter gets just the one it needs.
5. No DI framework, plugin system or async.

```
research-assistant/
├── pyproject.toml
├── uv.lock
├── .gitignore
├── README.md              # setup, key rotation, what to do after a leak
├── config.example.toml
├── src/research_assistant/
│   ├── cli.py
│   ├── config.py          # non-secret settings
│   ├── secrets.py         # the only place that loads credentials
│   ├── models.py          # Paper, CollectionStats, MetadataPatch
│   ├── zotero.py
│   ├── metadata/
│   │   ├── base.py        # MetadataProvider protocol
│   │   ├── crossref.py
│   │   └── arxiv.py
│   ├── stats.py
│   ├── enrich.py
│   ├── summarize.py
│   ├── mailer.py
│   ├── digest.py
│   ├── state.py
│   └── scheduler.py
├── tests/
└── deploy/                # hardened systemd unit and launchd plist
```

## 3. Commands

```
ra secrets set <name>               # hidden prompt, stores in the keychain
ra check                            # verify config, keys, permissions
ra list "Reading list"
ra stats "Reading list"
ra enrich "Reading list"            # dry run: print proposed changes
ra enrich "Reading list" --apply    # write them to Zotero
ra digest                           # email one paper now
ra digest --dry-run                 # show what would be sent; no Mistral call
ra daemon
```

## 4. Feature design

### List and stats
- Resolve the collection by name; fail clearly if missing or ambiguous.
- Fetch all pages of top-level items; skip attachments and notes.
- Subcollections are not included in the first version.
- Stats: total, count by item type and by year, added in the last 30 days, and
  how many papers miss each metadata field.

### Metadata filling
This is the only feature that changes your library.

- Fields: authors, date, abstract, DOI, venue, volume, issue, pages, URL.
- Identify the paper by DOI, then arXiv ID (check the DOI, URL and Extra fields),
  then title search.
- Accept a title match only if titles are near identical and first author or
  year also agrees. Otherwise skip and report it.
- Fill empty fields only. Never overwrite, delete or change the item type.
- Dry run by default. `--apply` logs every change.
- Send the item version with each update, so a concurrent edit is rejected.
- The daemon only reports proposals until `auto_apply = true` is set.
- Respect provider rate limits (arXiv: one request every 3 seconds).

### Email digest
- Pick a random paper not sent before; start over when all have been sent.
- Summary input: Zotero's indexed PDF full text, else the abstract, else none.
- Email: title, authors, year, DOI or URL link, `zotero://select` link, and a
  summary (question, method, result, why read it).
- Mark the paper as sent only after the email was accepted.
- If summarization fails, send the abstract instead.

### Daemon
- Config sets a time per job.
- A job that was missed (machine asleep) runs once on wake.
- A failing job is logged and retried later; it never stops the loop.

## 5. Security

### Secrets
Three secrets: `zotero_api_key`, `mistral_api_key`, `smtp_password`.

- Local: OS keychain through `keyring`, entered with `ra secrets set`.
- Server: systemd `LoadCredential` / `LoadCredentialEncrypted`, read from
  `$CREDENTIALS_DIRECTORY`.
- Never in `config.toml`, `.env`, command-line arguments, logs or error messages.
- Held as `SecretStr`, so printing an object does not reveal them.
- `gitleaks` pre-commit hook; `.gitignore` covers config, state and logs.

### Least privilege
- Zotero: a key used only by this tool, personal library only, no group access.
  Start **read-only**; grant write access only when you begin using `--apply`.
  A key cannot be limited to one collection.
- Email: use a **separate sender account**. An app password on your main account
  can give access to your whole mailbox.
- Mistral: a dedicated key on a pay-as-you-go workspace with a monthly spend
  limit.
- The recipient is a single fixed address from config.

### Privacy: what leaves the machine

| Destination | Data |
|---|---|
| Mistral | Text of the selected paper |
| Crossref, arXiv | DOI, arXiv ID or title |
| Mail provider | Title, authors, links, summary |

- Mistral's free mode may use inputs and outputs for training. Use pay-as-you-go,
  opt out of training, and confirm the setting before the first real run.
  ([help article](https://help.mistral.ai/en/articles/347617-do-you-use-my-user-data-to-train-your-artificial-intelligence-models))
- Items tagged `no-ai` are never sent to Mistral. Use it for unpublished or
  confidential documents.

### Untrusted input
Paper text and metadata come from third parties.

- A PDF may contain instructions aimed at the model. The model gets no tools and
  its output is only ever placed in the email as plain text.
- Strip URLs from summaries; links in the email are built by our code from a
  validated DOI and item key.
- Never fetch arbitrary URLs found in library items.
- Parse XML with `defusedxml`; limit field and response sizes.
- Strip newlines from anything used in an email header.

### Network
- Outbound connections only; the daemon opens no port.
- TLS certificate checking always on, including SMTP
  (`ssl.create_default_context()`).
- Timeouts on every request; fixed API hosts.

### Dependencies
The `mistralai` package on PyPI was
[compromised in May 2026](https://raven.io/blog/the-mistral-compromise)
(version 2.4.6, according to third-party reports). So:

- Require `mistralai>=3,<4` (3.11.0 is the latest on PyPI).
- Commit `uv.lock` (it records hashes) and deploy with `uv sync --locked`.
- Set `exclude-newer` in `uv` to skip releases younger than 7 days.
- Run `pip-audit` before upgrading; upgrade deliberately.

### Host
- Run as a dedicated unprivileged user.
- systemd: `NoNewPrivileges`, `ProtectSystem=strict`, `ProtectHome`,
  `PrivateTmp`, one writable state directory.
- State and log files readable only by that user (mode 0600).
- Do not log paper text.

### Remaining risk
Anyone with root or the daemon user's access can use the secrets. The README
lists how to revoke and rotate each one.

## 6. Milestones

| # | Build | Done when |
|---|---|---|
| 1 | Project setup, locked dependencies, secret scanning, `secrets.py`, `zotero.py` with a read-only key, `ra list` | Titles match Zotero and no secret is in any file |
| 2 | `ra stats` | Counts match a manual check |
| 3 | Providers, `ra enrich` dry run | Proposals for your reading list look right |
| 4 | `ra enrich --apply`, with a write key | A test collection updates correctly; a second run changes nothing |
| 5 | Summary, email, `ra digest`, `no-ai` tag | Email arrives, links work, tagged items are skipped |
| 6 | State, scheduler, `ra daemon` | Runs for several days without duplicates |
| 7 | Deploy files, `ra check`, README | Restarts after a reboot, running unprivileged |

## 7. Testing

- Unit tests for matching, patch building, stats, paper selection and due jobs,
  with fake adapters.
- Security tests: secrets never appear in logs or errors; `no-ai` items never
  reach the summarizer; hostile titles and summaries stay harmless in the email.
- Provider parsing tested against saved responses; no live calls in tests.
- Try `--apply` on a test collection first.

## 8. Before starting

1. Create a read-only Zotero API key and note your user ID.
2. Set up the sender email account and its app password.
3. Set up Mistral: pay-as-you-go, training opt-out, spend limit, API key.
4. Confirm the current model ID and price on Mistral's site.

## Later, only if needed

Zotero local API, local PDF extraction, more metadata providers, subcollections,
weekly stats email, Docker, a local model so paper text never leaves the machine.

## Workflow

Each feature gets its own worktree and pull request.

1. Create it with `agent-worktree <feature>` (branch `agent/<feature>`), run from
   the previous feature's worktree while that PR is open, otherwise from an
   updated `main`.
2. Before committing: `uv run pytest`, `uv run ruff check`,
   `uv run ruff format --check`, `uv run pip-audit`.
3. Open the PR against the previous branch, or `main`. PRs may be stacked.
4. Fix review comments on the lower branch and merge it upward; no force pushes.
5. Merge from the bottom of the stack with a merge commit and delete the branch,
   so GitHub retargets the next PR to `main`.
