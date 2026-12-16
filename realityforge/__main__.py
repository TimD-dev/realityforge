"""Run locally with ``uv run python -m realityforge <scan>``."""

import argparse
import logging
import sys
from pathlib import Path

from realityforge.errors import PipelineError
from realityforge.pipeline import STAGES, RepoPaths, run_pipeline


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m realityforge", description="Photos to Godot-ready GLB."
    )
    parser.add_argument("scan", help="Name of the scan folder under data/.")
    parser.add_argument(
        "--from",
        dest="from_stage",
        choices=STAGES,
        help="Rerun this stage and everything after it.",
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    try:
        run_pipeline(args.scan, RepoPaths(Path.cwd()), from_stage=args.from_stage)
    except PipelineError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
