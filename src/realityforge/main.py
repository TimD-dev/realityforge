"""Command-line entry point: ``realityforge run <scan>`` and ``realityforge status <scan>``."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import Callable

from realityforge.engine import Engine, EngineError
from realityforge.pipeline import STAGES, run_pipeline, stage_status
from realityforge.settings import RepoSettings, find_repo_root, load_repo_settings
from realityforge.stages import PipelineError

EngineFactory = Callable[[RepoSettings], Engine]


def nodeodm_engine(repo: RepoSettings) -> Engine:
    """The NodeODM engine at the node URL in the repo settings."""
    # Imported here: pyodm pulls in requests, a third of a second that a status check
    # or a run skipping every stage should not pay.
    from realityforge.nodeodm import NodeODMEngine

    return NodeODMEngine(repo.nodeodm_url)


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


def main(argv: list[str] | None = None, engine_factory: EngineFactory = nodeodm_engine) -> int:
    """Run the CLI; ``engine_factory`` builds the reconstruction engine from the repo settings."""
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    repo = load_repo_settings(find_repo_root(Path.cwd()))
    if args.command == "status":
        width = max(len(stage) for stage in STAGES)
        for stage, state in stage_status(args.scan, repo):
            print(f"{stage:<{width}}  {state}")
        return 0
    try:
        run_pipeline(args.scan, repo, engine_factory(repo), from_stage=args.from_stage)
    except (PipelineError, EngineError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
