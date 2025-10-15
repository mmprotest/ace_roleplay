"""Typer based CLI for interacting with the ACE roleplay system."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import typer

from .config import get_settings
from .curator import Curator
from .db import PlaybookStore
from .pipeline import ChatSession
from .reflector import Reflector
from .schema import Delta, Section, TranscriptTurn, GenerationTrace, EvaluatorSignal

app = typer.Typer(help="ACE roleplay management commands")


@app.command()
def seed(path: Path = typer.Argument(Path("ace_roleplay/seeds/example_persona.json"))):
    """Seed the database with the bundled persona."""

    settings = get_settings()
    store = PlaybookStore(settings.db_path)
    data = json.loads(path.read_text())
    inserted = 0
    for section_name, bullets in data.items():
        for entry in bullets:
            section = Section(entry["section"])
            store.add_bullet(section, entry["text"], entry.get("tags", []), entry.get("examples"))
            inserted += 1
    typer.echo(f"Inserted {inserted} bullets into {settings.db_path}")


@app.command()
def chat(model: Optional[str] = typer.Option(None), turns: int = typer.Option(5, help="Max turns")):
    """Run an interactive chat session in the terminal."""

    settings = get_settings()
    session = ChatSession(settings=settings)
    typer.echo("Starting ACE roleplay chat. Type 'exit' to quit.")
    for _ in range(turns):
        user_message = typer.prompt("You")
        if user_message.strip().lower() in {"exit", "quit"}:
            break
        result = session.chat_turn(user_message, model=model)
        typer.echo(f"Aria: {result['assistant']}")
        if result["applied_changes"]:
            summary = ", ".join(f"{change.delta.op.value}:{change.message}" for change in result["applied_changes"])
            typer.echo(f"[reflection] {summary}")


@app.command("add-bullet")
def add_bullet(section: Section, text: str, tags: str = typer.Option("")):
    """Add a bullet to the playbook."""

    settings = get_settings()
    store = PlaybookStore(settings.db_path)
    tag_list = [tag.strip() for tag in tags.split(",") if tag.strip()]
    bullet = store.add_bullet(section, text, tag_list)
    typer.echo(f"Added bullet {bullet.id}")


@app.command()
def search(text: str = typer.Option(""), tags: str = typer.Option(""), section: Optional[Section] = None):
    """Search playbook bullets."""

    settings = get_settings()
    store = PlaybookStore(settings.db_path)
    tag_list = [tag.strip() for tag in tags.split(",") if tag.strip()]
    results = store.search(text if text else None, tag_list, section=section)
    for bullet in results:
        typer.echo(json.dumps(bullet.dict()))


@app.command()
def inspect(bullet_id: str):
    settings = get_settings()
    store = PlaybookStore(settings.db_path)
    try:
        bullet = store.get_bullet(bullet_id)
    except KeyError:
        raise typer.Exit(code=1)
    typer.echo(json.dumps(bullet.dict(), indent=2))


@app.command()
def reflect(transcript_path: Path):
    """Run a reflection pass from a JSON transcript."""

    transcript_data = json.loads(transcript_path.read_text())
    turns = [TranscriptTurn(**turn) for turn in transcript_data.get("transcript", [])]
    trace_data = transcript_data.get("trace", {})
    signals_data = transcript_data.get("signals", [])
    trace = GenerationTrace(**{**{"used_bullet_ids": [], "misled_bullet_ids": []}, **trace_data})
    signals = [EvaluatorSignal(**signal) for signal in signals_data]
    reflector = Reflector()
    deltas = reflector.reflect(turns, trace, signals)
    typer.echo(json.dumps([delta.dict() for delta in deltas], indent=2))


@app.command()
def export(output: Optional[Path] = None):
    settings = get_settings()
    store = PlaybookStore(settings.db_path)
    bullets = store.export_all()
    lines = [json.dumps(bullet.dict()) for bullet in bullets]
    if output:
        output.write_text("\n".join(lines))
    else:
        typer.echo("\n".join(lines))


@app.command()
def stats():
    settings = get_settings()
    store = PlaybookStore(settings.db_path)
    counts = {}
    for section in Section:
        counts[section.value] = len(store.list_bullets(section))
    typer.echo(json.dumps(counts, indent=2))


@app.command()
def curate(delta_json: str):
    settings = get_settings()
    store = PlaybookStore(settings.db_path)
    curator = Curator(store, settings)
    delta = Delta(**json.loads(delta_json))
    result = curator.merge([delta])
    typer.echo(json.dumps([change.dict() for change in result], indent=2))


if __name__ == "__main__":  # pragma: no cover
    app()
