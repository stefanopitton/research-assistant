"""Write proposals to Zotero and keep a record of every change."""

import json
import os
from datetime import UTC, datetime
from pathlib import Path

from research_assistant.enrich import Proposal
from research_assistant.zotero import ZoteroError, ZoteroLibrary


def apply(
    proposals: list[Proposal], library: ZoteroLibrary, log_path: Path
) -> list[tuple[Proposal, str]]:
    """Apply each proposal. Returns (proposal, error) pairs; "" means written."""
    results = []
    # Opened before any write, so nothing changes if it cannot be recorded.
    descriptor = os.open(log_path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
    with os.fdopen(descriptor, "a", encoding="utf-8") as log:
        for proposal in proposals:
            if proposal.skipped:
                continue
            authors = [(a.first, a.last) for a in proposal.authors]
            try:
                library.update(proposal.paper, proposal.changes, authors)
            except ZoteroError as error:
                results.append((proposal, str(error)))
                continue
            entry = {
                "time": datetime.now(UTC).isoformat(timespec="seconds"),
                "key": proposal.paper.key,
                "source": proposal.source,
                "added": proposal.changes,
                "added_authors": authors,
            }
            log.write(json.dumps(entry) + "\n")
            log.flush()
            results.append((proposal, ""))
    return results
