import typer

from alte_cli.client import AlteClient

app = typer.Typer(help="Alte CLI")
ingest_app = typer.Typer(help="Ingest sources")
app.add_typer(ingest_app, name="ingest")


@ingest_app.command("file")
def ingest_file(path: str, title: str = typer.Option(None, "--title")):
    """Upload a file to the brain."""
    result = AlteClient().ingest_file(path, title)
    typer.echo(f"{result['source_id']}  {result['status']}")


@app.command("sources")
def sources():
    """List sources and their status."""
    rows = AlteClient().list_sources()
    if not rows:
        typer.echo("(no sources)")
        return
    for r in rows:
        typer.echo(
            f"{r['id']}  {r['status']:<10} {r['type']:<5} "
            f"chunks={r['chunk_count']:<4} {r['title'] or r['original_filename'] or ''}"
        )


if __name__ == "__main__":
    app()
