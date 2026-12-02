from typer.testing import CliRunner

from sunowl.cli import app

runner = CliRunner()


def test_help() -> None:
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    for cmd in ("sim", "collect", "api", "bench"):
        assert cmd in result.output


def test_stub_commands_say_not_yet() -> None:
    result = runner.invoke(app, ["bench"])
    assert result.exit_code == 1
    assert "henüz yok" in result.output
