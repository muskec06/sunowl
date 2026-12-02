"""`sunowl` command line entry point."""

from __future__ import annotations

import typer

app = typer.Typer(help="SunOwl: PV fleet monitoring and control.", no_args_is_help=True)


def _not_yet(name: str) -> None:
    typer.echo(f"'{name}' henüz yok")
    raise typer.Exit(code=1)


@app.command()
def sim(
    sites: int = typer.Option(10, help="Number of simulated sites"),
    inverters: int = typer.Option(35, help="Inverters per site"),
) -> None:
    """Run the simulator fleet (Modbus TCP servers)."""
    _not_yet("sim")


@app.command()
def collect(config: str = typer.Option("data/fleet.yaml", help="Fleet config path")) -> None:
    """Run the collector."""
    _not_yet("collect")


@app.command()
def api() -> None:
    """Run the FastAPI server."""
    _not_yet("api")


@app.command()
def bench() -> None:
    """Run the performance benchmark."""
    _not_yet("bench")


@app.callback()
def main() -> None:
    """SunOwl CLI."""


if __name__ == "__main__":
    app()
