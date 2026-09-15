"""Command-line entry point: ``realityforge run <scan>``."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from realityforge.engine import EngineError, FakeEngine
from realityforge.pipeline import run_pipeline
from realityforge.settings import find_repo_root, load_repo_settings
from realityforge.stages import PipelineError

# Until the NodeODM engine lands, every run uses the fake engine and the test fixture mesh.
# This only resolves in an editable checkout, which is the only place the tracer bullet runs.
FAKE_ENGINE_FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "fake_engine"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="realityforge", description="Photos to Godot-ready GLB.")
    subcommands = parser.add_subparsers(dest="command", required=True)
    run = subcommands.add_parser("run", help="Run every stage for one scan.")
    run.add_argument("scan", help="Name of the scan folder under the data directory.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    repo = load_repo_settings(find_repo_root(Path.cwd()))
    try:
        run_pipeline(args.scan, repo, FakeEngine(FAKE_ENGINE_FIXTURES))
    except (PipelineError, EngineError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
