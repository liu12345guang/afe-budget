"""Command-line interface for AFE Budget."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError

from . import __version__
from .analysis import analyze
from .models import ChainSpec
from .report import render_markdown


def _write_stdout(text: str) -> None:
    """Write Unicode text, falling back to UTF-8 bytes on narrow console encodings."""
    try:
        sys.stdout.write(text)
        return
    except UnicodeEncodeError:
        pass
    if hasattr(sys.stdout, "buffer"):
        sys.stdout.flush()
        sys.stdout.buffer.write(text.encode("utf-8"))
        sys.stdout.buffer.flush()
    else:
        sys.stdout.write(text.encode("ascii", "backslashreplace").decode("ascii"))


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="afe-budget",
        description="Compute a first-pass sensor-to-ADC analog front-end budget.",
    )
    parser.add_argument(
        "input",
        type=Path,
        help="Path to a JSON design file, or '-' to read JSON from stdin.",
    )
    parser.add_argument(
        "--format",
        choices=("json", "markdown"),
        default="json",
        help="Output format (default: json).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Write the result to this file instead of stdout.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the CLI and return a process exit code."""
    args = _build_parser().parse_args(argv)
    try:
        if str(args.input) == "-":
            raw = sys.stdin.read()
        else:
            raw = args.input.read_text(encoding="utf-8")
        spec = ChainSpec.model_validate_json(raw)
        result = analyze(spec)
        if args.format == "json":
            payload = json.dumps(result.model_dump(mode="json"), indent=2, ensure_ascii=False)
            text = payload + "\n"
        else:
            text = render_markdown(spec, result)
        if args.output is not None:
            args.output.write_text(text, encoding="utf-8")
        else:
            _write_stdout(text)
        return 0
    except (OSError, ValidationError, ValueError) as exc:
        print(f"afe-budget: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
