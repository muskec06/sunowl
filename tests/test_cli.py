from typer.testing import CliRunner

from sunowl.cli import app

runner = CliRunner()


def test_help() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    for cmd in ("sim", "collect", "api", "bench"):
        assert cmd in result.output
