"""The pipeline entry point: runs every stage for one scan."""

from __future__ import annotations

import logging
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING

from realityforge.errors import PipelineError
from realityforge.mesh import postprocess
from realityforge.scan import Manifest, ScanSettings, ingest, load_scan_settings

if TYPE_CHECKING:
    from realityforge.nodeodm import Reconstruct

log = logging.getLogger("realityforge")

STAGES = ("ingest", "reconstruct", "postprocess", "export")
STAGE_DONE_MARKER = "done"


@dataclass(frozen=True)
class RepoPaths:
    root: Path

    @property
    def data_dir(self) -> Path:
        return self.root / "data"

    @property
    def work_dir(self) -> Path:
        return self.root / "work"

    @property
    def viewer_assets_dir(self) -> Path:
        return self.root / "godot" / "viewer" / "assets"


def _discard(output_dir: Path) -> None:
    if output_dir.exists():
        shutil.rmtree(output_dir)


def _reconstruct(
    scan_dir: Path,
    settings: ScanSettings,
    ingest_output: Path,
    output_dir: Path,
    reconstruct: Reconstruct | None,
) -> None:
    # Only import pyodm when reconstruction actually runs.
    from realityforge.nodeodm import NodeODMEngine, ReconstructionRequest

    if reconstruct is None:
        reconstruct = NodeODMEngine().reconstruct
    manifest = Manifest.read(ingest_output)
    request = ReconstructionRequest(
        scan=manifest.scan,
        photos=tuple(scan_dir / name for name in manifest.photos),
        boundary_path=None if manifest.boundary is None else ingest_output / manifest.boundary,
        settings=settings,
    )
    output_dir.mkdir(parents=True, exist_ok=True)

    def report(fraction: float, message: str) -> None:
        log.info("reconstruct %3.0f%% %s", fraction * 100, message)

    reconstruct(request, output_dir, report)


def _export(glb_path: Path, target: Path, output_dir: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(glb_path, target)
    output_dir.mkdir(parents=True, exist_ok=True)


def run_pipeline(
    scan: str,
    repo: RepoPaths,
    reconstruct: Reconstruct | None = None,
    *,
    from_stage: str | None = None,
) -> Path:
    """Reuse finished stages unless reset with ``from_stage``. Return the viewer GLB path."""
    if not scan or scan in (".", "..") or Path(scan).name != scan:
        raise PipelineError(f"Expected a scan folder name, got '{scan}'")
    if from_stage is not None and from_stage not in STAGES:
        raise PipelineError(f"Unknown stage '{from_stage}': valid stages are {', '.join(STAGES)}")
    scan_dir = repo.data_dir / scan
    work = repo.work_dir / scan
    settings = load_scan_settings(scan_dir)
    output = {stage: work / stage for stage in STAGES}
    if from_stage is not None:
        for stage in reversed(STAGES[STAGES.index(from_stage) :]):
            _discard(output[stage])
    glb_path = output["postprocess"] / f"{scan}.glb"
    exported = repo.viewer_assets_dir / glb_path.name

    steps: dict[str, Callable[[], None]] = {
        "ingest": lambda: ingest(scan, scan_dir, settings, output["ingest"]),
        "reconstruct": lambda: _reconstruct(
            scan_dir, settings, output["ingest"], output["reconstruct"], reconstruct
        ),
        "postprocess": lambda: postprocess(
            output["reconstruct"], Manifest.read(output["ingest"]).orbit, glb_path
        ),
        "export": lambda: _export(glb_path, exported, output["export"]),
    }
    for stage in STAGES:
        marker = output[stage] / STAGE_DONE_MARKER
        if marker.is_file():
            log.info("[%s] %s: done, skipped", scan, stage)
            continue
        log.info("[%s] %s", scan, stage)
        _discard(output[stage])
        steps[stage]()
        marker.write_text(datetime.now(UTC).isoformat())
    log.info("[%s] done: %s", scan, exported)
    return exported
