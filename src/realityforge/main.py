"""Command-line entry point: ``realityforge run <scan>`` and ``realityforge status <scan>``."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from realityforge.engine import EngineError, FakeEngine
from realityforge.pipeline import STAGES, run_pipeline, stage_status
from realityforge.settings import find_repo_root, load_repo_settings
from realityforge.stages import PipelineError

# Until the NodeODM engine lands, every run uses the fake engine and the test fixture mesh.
# This only resolves in an editable checkout, which is the only place the tracer bullet runs.
FAKE_ENGINE_FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "fake_engine"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="realityforge", description="Photos to Godot-ready GLB.")
    subcommands = parser.add_subparsers(dest="command", required=True)
    run = subcommands.add_parser("run", help="Run every stage for one scan, skipping stages already done.")
    _add_scan_argument(run)
    run.add_argument(
        "--from",
        dest="from_stage",
        metavar="STAGE",
        help=f"Discard this stage's output and everything after it, then rerun from there. "
        f"One of: {', '.join(STAGES)}.",
    )
    status = subcommands.add_parser("status", help="Show each stage of a scan as done or pending.")
    _add_scan_argument(status)
    return parser


def _add_scan_argument(subcommand: argparse.ArgumentParser) -> None:
    subcommand.add_argument("scan", help="Name of the scan folder under the data directory.")


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    repo = load_repo_settings(find_repo_root(Path.cwd()))
    if args.command == "status":
        width = max(len(stage) for stage in STAGES)
        for stage, state in stage_status(args.scan, repo):
            print(f"{stage:<{width}}  {state}")
        return 0
    try:
        run_pipeline(args.scan, repo, FakeEngine(FAKE_ENGINE_FIXTURES), from_stage=args.from_stage)
    except (PipelineError, EngineError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
