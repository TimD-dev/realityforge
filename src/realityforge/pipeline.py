"""The pipeline entry point: runs every stage for one scan."""

from __future__ import annotations

import logging
from pathlib import Path

from realityforge import stages
from realityforge.engine import Engine
from realityforge.settings import RepoSettings, load_scan_settings

log = logging.getLogger("realityforge")


def run_pipeline(scan: str, repo: RepoSettings, engine: Engine) -> Path:
    """Run ingest, reconstruct, postprocess and export for ``scan``.

    Returns the path of the GLB in the viewer assets folder.
    """
    scan_dir = repo.data_dir / scan
    work = repo.work_dir / scan
    scan_settings = load_scan_settings(scan_dir)

    log.info("[%s] ingest", scan)
    stages.ingest(scan, scan_dir, work / "ingest")
    log.info("[%s] reconstruct", scan)
    engine_output = stages.reconstruct(engine, scan_dir, scan_settings, work / "reconstruct")
    log.info("[%s] postprocess", scan)
    glb_path = stages.postprocess(scan, engine_output, work / "postprocess")
    log.info("[%s] export", scan)
    exported = stages.export(glb_path, repo.viewer_assets_dir, work / "export")
    log.info("[%s] done: %s", scan, exported)
    return exported
