"""The pipeline entry point: runs every stage for one scan."""

from __future__ import annotations

import logging
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from realityforge import stages
from realityforge.engine import Engine
from realityforge.settings import RepoSettings, load_scan_settings
from realityforge.stages import PipelineError

log = logging.getLogger("realityforge")

STAGES = ("ingest", "reconstruct", "postprocess", "export")
STAGE_DONE_MARKER = "done"

StageStep = Callable[[], object]


def _is_done(work: Path, stage: str) -> bool:
    return (work / stage / STAGE_DONE_MARKER).is_file()


def _discard(output_dir: Path) -> None:
    """Remove a stage's output folder so nothing stale survives its rerun."""
    if output_dir.exists():
        shutil.rmtree(output_dir)


def stage_status(scan: str, repo: RepoSettings) -> list[tuple[str, str]]:
    """Each stage of ``scan`` in pipeline order, paired with ``"done"`` or ``"pending"``."""
    work = repo.work_dir / scan
    return [(stage, "done" if _is_done(work, stage) else "pending") for stage in STAGES]


def run_pipeline(
    scan: str, repo: RepoSettings, engine: Engine, from_stage: str | None = None
) -> Path:
    """Run ingest, reconstruct, postprocess and export for ``scan``.

    A stage whose output already carries its completion marker is skipped. With ``from_stage``,
    that stage's output and everything after it is discarded first, so those stages rerun.
    Returns the path of the GLB in the viewer assets folder.
    """
    if from_stage is not None and from_stage not in STAGES:
        raise PipelineError(f"Unknown stage '{from_stage}': valid stages are {', '.join(STAGES)}")
    scan_dir = repo.data_dir / scan
    work = repo.work_dir / scan
    scan_settings = load_scan_settings(scan_dir)
    output = {stage: work / stage for stage in STAGES}
    if from_stage is not None:
        for stage in STAGES[STAGES.index(from_stage) :]:
            _discard(output[stage])
    glb_path = output["postprocess"] / f"{scan}.glb"

    steps: dict[str, StageStep] = {
        "ingest": lambda: stages.ingest(scan, scan_dir, scan_settings, output["ingest"]),
        "reconstruct": lambda: stages.reconstruct(
            engine, scan_dir, stages.find_boundary(output["ingest"]), scan_settings, output["reconstruct"]
        ),
        "postprocess": lambda: stages.postprocess(
            output["reconstruct"], stages.read_orbit(output["ingest"]), glb_path
        ),
        "export": lambda: stages.export(glb_path, repo.viewer_assets_dir, output["export"]),
    }
    for stage in STAGES:
        if _is_done(work, stage):
            log.info("[%s] %s: done, skipped", scan, stage)
            continue
        log.info("[%s] %s", scan, stage)
        _discard(output[stage])
        steps[stage]()
        (output[stage] / STAGE_DONE_MARKER).write_text(datetime.now(timezone.utc).isoformat())
    exported = repo.viewer_assets_dir / glb_path.name
    log.info("[%s] done: %s", scan, exported)
    return exported
