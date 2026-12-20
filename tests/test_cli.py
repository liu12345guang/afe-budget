import json
from pathlib import Path

from afe_budget import ChainSpec, analyze
from afe_budget.cli import main
from afe_budget.report import render_markdown

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "rtd-frontend.json"


def test_cli_json(capsys) -> None:
    assert main([str(EXAMPLE)]) == 0
    payload = json.loads(capsys.readouterr().out)

    assert payload["name"] == "RTD front-end example"
    assert payload["noise"]["noise_limited_bits"] > 0
    assert payload["gain_window"]["feasible"] is True
    assert payload["warnings"][0]["code"] == "NOISE_LIMITED_RESOLUTION"


def test_cli_markdown(capsys) -> None:
    assert main([str(EXAMPLE), "--format", "markdown"]) == 0
    output = capsys.readouterr().out

    assert output.startswith("# AFE Budget Report: RTD front-end example")
    assert "## Warnings" in output
    assert "`NOISE_LIMITED_RESOLUTION`" in output
    assert "## Assumptions" in output


def test_cli_output_file(tmp_path: Path, capsys) -> None:
    output = tmp_path / "budget.json"
    assert main([str(EXAMPLE), "--output", str(output)]) == 0

    assert capsys.readouterr().out == ""
    assert json.loads(output.read_text(encoding="utf-8"))["name"] == "RTD front-end example"


def test_cli_reports_invalid_input(tmp_path: Path, capsys) -> None:
    invalid = tmp_path / "invalid.json"
    invalid.write_text("not json", encoding="utf-8")

    assert main([str(invalid)]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "afe-budget:" in captured.err


def test_markdown_is_ascii() -> None:
    spec = ChainSpec.model_validate_json(EXAMPLE.read_text(encoding="utf-8"))
    report = render_markdown(spec, analyze(spec))

    report.encode("ascii")
