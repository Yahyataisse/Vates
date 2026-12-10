"""Tests for the Vates Typer CLI."""

from typer.testing import CliRunner

from vates.cli.main import app

runner = CliRunner()


def test_cli_version_and_about() -> None:
    res = runner.invoke(app, ["--version"])
    assert res.exit_code == 0
    assert "Vates" in res.stdout
    assert "Yahya Taisse" in res.stdout

    about = runner.invoke(app, ["about"])
    assert about.exit_code == 0
    assert "Yahya Taisse" in about.stdout


def test_cli_hardware_and_models(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("VATES_HOME", str(tmp_path))
    hw = runner.invoke(app, ["hardware"])
    assert hw.exit_code == 0
    assert "Memory (RAM)" in hw.stdout

    mods = runner.invoke(app, ["models"])
    assert mods.exit_code == 0
    assert "Curated Hugging Face Catalog" in mods.stdout
