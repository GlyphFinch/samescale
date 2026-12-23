"""Local inspection without any service, discovery, or database."""

import json
from pathlib import Path

import typer

from .contracts import Invalid, Source, digest
from .evaluate import analyze


def trace(path: Path, approve: str = "") -> None:
    """Preview an explicit Codex JSONL. Repeat with --approve DIGEST to emit safe JSON."""
    try:
        report = analyze(Source(path=str(path.absolute())))
        key = digest(report)
        if approve and approve != key:
            raise Invalid("PREVIEW_CHANGED")
        if not approve:
            report = {
                k: report[k]
                for k in ("version", "format", "bytes", "source", "summary", "gaps", "execution")
            }
        typer.echo(json.dumps({"id": key, "report": report}, sort_keys=True))
    except Invalid as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from None
