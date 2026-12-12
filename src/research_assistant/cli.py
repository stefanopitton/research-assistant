"""Command line entry points."""

from pathlib import Path
from typing import NoReturn

import typer

from research_assistant import secrets
from research_assistant.apply import apply
from research_assistant.config import Config, ConfigError, load_config
from research_assistant.enrich import propose
from research_assistant.metadata.arxiv import Arxiv
from research_assistant.metadata.crossref import Crossref
from research_assistant.models import Paper
from research_assistant.stats import collection_stats
from research_assistant.zotero import (
    ZoteroError,
    ZoteroLibrary,
    key_permissions,
    permission_warnings,
)

# Tracebacks with local variables could print secrets.
app = typer.Typer(no_args_is_help=True, pretty_exceptions_show_locals=False)
secrets_app = typer.Typer(no_args_is_help=True, help="Manage credentials.")
app.add_typer(secrets_app, name="secrets")

ConfigOption = typer.Option(Path("config.toml"), "--config", envvar="RA_CONFIG")


def _fail(error: Exception) -> NoReturn:
    typer.echo(f"Error: {error}", err=True)
    raise typer.Exit(1)


def _config(path: Path) -> Config:
    try:
        return load_config(path)
    except ConfigError as error:
        _fail(error)


@secrets_app.command("set")
def set_secret(name: str) -> None:
    """Store a secret in the OS keychain, typed at a hidden prompt."""
    value = typer.prompt(name, hide_input=True)
    try:
        secrets.store(name, value)
    except secrets.SecretError as error:
        _fail(error)
    typer.echo(f"Stored {name}.")


@app.command()
def check(config_path: Path = ConfigOption) -> None:
    """Verify the config and the Zotero key permissions."""
    config = _config(config_path)
    try:
        info = key_permissions(secrets.load("zotero_api_key"))
    except (secrets.SecretError, ZoteroError) as error:
        _fail(error)
    warnings = permission_warnings(info, config.zotero.library_id)
    for warning in warnings:
        typer.echo(f"Warning: {warning}")
    if warnings:
        raise typer.Exit(1)
    if info.get("access", {}).get("user", {}).get("write"):
        typer.echo("OK: personal library only, with write access (needed for enrich --apply).")
    else:
        typer.echo("OK: personal library only, read-only.")


def _clean(text: str) -> str:
    """External data: drop terminal control characters."""
    return "".join(c for c in text if c.isprintable())


def _library(config_path: Path) -> ZoteroLibrary:
    config = _config(config_path)
    try:
        return ZoteroLibrary.connect(config.zotero.library_id, secrets.load("zotero_api_key"))
    except secrets.SecretError as error:
        _fail(error)


def _papers(
    collection: str, config_path: Path, library: ZoteroLibrary | None = None
) -> list[Paper]:
    try:
        return (library or _library(config_path)).list_papers(collection)
    except ZoteroError as error:
        _fail(error)


@app.command("list")
def list_papers(collection: str, config_path: Path = ConfigOption) -> None:
    """List the papers in a collection."""
    papers = _papers(collection, config_path)
    for paper in papers:
        typer.echo(f"{paper.key}  {paper.item_type:<18} {_clean(paper.title)}")
    typer.echo(f"\n{len(papers)} papers")


@app.command()
def stats(collection: str, config_path: Path = ConfigOption) -> None:
    """Show statistics about a collection."""
    result = collection_stats(_papers(collection, config_path))
    typer.echo(f"Papers: {result.total}")
    typer.echo(f"Added in the last 30 days: {result.added_recently}")
    for heading, counts in (
        ("By type", result.by_type),
        ("By year", result.by_year),
        ("Missing metadata", result.missing),
    ):
        typer.echo(f"\n{heading}:")
        for name, count in counts.items():
            typer.echo(f"  {name:<20} {count}")


@app.command()
def enrich(
    collection: str,
    config_path: Path = ConfigOption,
    write: bool = typer.Option(False, "--apply", help="Write the proposals to Zotero."),
) -> None:
    """Fill missing metadata. Without --apply, only show the proposals."""
    library = _library(config_path)
    papers = _papers(collection, config_path, library)
    proposals = propose(papers, Crossref(), Arxiv())
    for proposal in proposals:
        typer.echo(f"\n{proposal.paper.key}  {_clean(proposal.paper.title)}")
        if proposal.skipped:
            typer.echo(f"  skipped: {proposal.skipped}")
            continue
        typer.echo(f"  source: {proposal.source}")
        if proposal.authors:
            names = "; ".join(f"{a.first} {a.last}".strip() for a in proposal.authors)
            typer.echo(f"  authors: {_clean(names)}")
        for name, value in proposal.changes.items():
            shown = value if len(value) <= 100 else value[:97] + "..."
            typer.echo(f"  {name}: {_clean(shown)}")
    found = sum(1 for p in proposals if not p.skipped)
    typer.echo(f"\n{found} of {len(proposals)} incomplete papers have proposals.")
    if not write:
        typer.echo("Nothing written. Use --apply to write them.")
        return
    log_path = config_path.parent / "enrich-changes.log"
    try:
        results = apply(proposals, library, log_path)
    except OSError as error:
        _fail(error)
    failed = [(p, message) for p, message in results if message]
    for proposal, message in failed:
        typer.echo(f"{proposal.paper.key}: {message}", err=True)
    typer.echo(f"Updated {len(results) - len(failed)} items. Changes logged in {log_path}.")
    if failed:
        raise typer.Exit(1)
