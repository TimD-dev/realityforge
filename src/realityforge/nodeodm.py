"""The NodeODM engine: reconstruction on a NodeODM node, driven through pyodm.

A run has three phases, each reported through the progress callback: the photos are uploaded,
the node processes the task while this side polls it, and the results are downloaded into the
output folder. The whole engine output is kept, so the textured OBJ sits under
``odm_texturing`` next to the georeferencing offset file and the rest of the task output.
"""

from __future__ import annotations

import contextlib
import json
import time
from pathlib import Path
from typing import Any, Callable

from pyodm import Node
from pyodm.exceptions import NodeConnectionError, OdmError, TaskFailedError
from pyodm.types import TaskInfo

from realityforge.engine import EngineError, ProgressCallback, ReconstructionRequest
from realityforge.settings import ScanSettings

START_NODE_COMMAND = "docker compose up -d"
QUALITY_LEVELS = ("lowest", "low", "medium", "high", "ultra")
MIN_FEATURE_QUALITY = "high"
TASK_RECORD_FILENAME = "nodeodm_task.json"
CONSOLE_OUTPUT_FILENAME = "nodeodm_output.txt"
POLL_INTERVAL_SECONDS = 5.0
# Upload and download progress is reported when the percentage first reaches each step.
TRANSFER_REPORT_STEP = 10.0

Clock = Callable[[], float]


def task_options(settings: ScanSettings, boundary: dict[str, Any] | None) -> dict[str, Any]:
    """The NodeODM task options for a scan.

    Mesh size and quality come from the scan settings. The quality level drives the point cloud;
    feature extraction runs at the same level but never below high, the node's own default,
    because lower feature levels let the camera solution drift (ADR 0001). The rest is fixed:
    one texture material so the OBJ carries a single texture, no orthophoto and no report since
    the pipeline needs neither, and only the full 3D mesh, as the 2.5D mesh exists to serve the
    orthophoto. The boundary, when given, is the GeoJSON ingest wrote, passed inline as the
    node expects it.
    """
    if settings.quality not in QUALITY_LEVELS:
        raise EngineError(
            f"Unknown quality '{settings.quality}' in scan settings: one of {', '.join(QUALITY_LEVELS)}"
        )
    feature_quality = max(settings.quality, MIN_FEATURE_QUALITY, key=QUALITY_LEVELS.index)
    options: dict[str, Any] = {
        "mesh-size": settings.mesh_size,
        "texturing-single-material": True,
        "feature-quality": feature_quality,
        "pc-quality": settings.quality,
        "skip-orthophoto": True,
        "skip-report": True,
        "use-3dmesh": True,
    }
    if boundary is not None:
        options["boundary"] = json.dumps(boundary)
    return options


class _TransferReporter:
    """Reports a transfer percentage the first time it reaches each step, so a long upload or
    download shows movement without a line per file or chunk."""

    def __init__(self, progress: ProgressCallback, message: str) -> None:
        self._progress = progress
        self._message = message
        self._last_step = -1

    def __call__(self, percent: float) -> None:
        step = int(percent // TRANSFER_REPORT_STEP)
        if step > self._last_step:
            self._last_step = step
            self._progress(percent / 100, self._message)


class _ProcessingReporter:
    """Reports the node's status whenever it changes, and again once ``heartbeat`` seconds have
    passed without a change, so a long stage never looks hung."""

    def __init__(self, progress: ProgressCallback, clock: Clock, heartbeat: float) -> None:
        self._progress = progress
        self._clock = clock
        self._heartbeat = heartbeat
        self._started = clock()
        self._last_reported = self._started
        self._last_state: tuple[Any, int] | None = None

    def __call__(self, info: TaskInfo) -> None:
        now = self._clock()
        state = (info.status, round(info.progress))
        if state == self._last_state and now - self._last_reported < self._heartbeat:
            return
        self._last_state = state
        self._last_reported = now
        elapsed = int(now - self._started)
        self._progress(
            info.progress / 100,
            f"{info.status.name.lower()} on the node, {elapsed // 60}:{elapsed % 60:02d} elapsed",
        )


class NodeODMEngine:
    """Reconstructs on the NodeODM node at ``url``.

    ``connect`` turns the URL into a pyodm node and exists so tests can hand in a fake; ``clock``
    and ``heartbeat`` govern how often unchanged processing status is repeated.
    """

    def __init__(
        self,
        url: str,
        *,
        connect: Callable[[str], Any] = Node.from_url,
        heartbeat: float = 60.0,
        clock: Clock = time.monotonic,
    ) -> None:
        self.url = url
        self._connect = connect
        self._heartbeat = heartbeat
        self._clock = clock

    def reconstruct(self, request: ReconstructionRequest, output_dir: Path, progress: ProgressCallback) -> Path:
        boundary = None if request.boundary_path is None else json.loads(request.boundary_path.read_text())
        options = task_options(request.settings, boundary)
        photos = request.photos
        node = self._reachable_node()

        upload = _TransferReporter(progress, f"uploading {len(photos)} photos to {self.url}")
        upload(0.0)
        try:
            task = node.create_task(
                [str(photo) for photo in photos],
                options,
                name=request.scan,
                progress_callback=upload,
            )
        except OdmError as error:
            raise EngineError(f"Uploading the photos to NodeODM at {self.url} failed: {error}") from error
        self._write_task_record(output_dir, task.uuid, len(photos), options)

        try:
            task.wait_for_completion(
                status_callback=_ProcessingReporter(progress, self._clock, self._heartbeat),
                interval=POLL_INTERVAL_SECONDS,
            )
        except KeyboardInterrupt:
            with contextlib.suppress(OdmError):
                task.cancel()
            raise
        except TaskFailedError as error:
            raise self._failed_task_error(task, output_dir) from error
        except OdmError as error:
            raise EngineError(f"Lost contact with NodeODM at {self.url} while waiting for the task: {error}") from error

        try:
            task.download_assets(str(output_dir), progress_callback=_TransferReporter(progress, "downloading results"))
        except OdmError as error:
            raise EngineError(f"Downloading the results from NodeODM at {self.url} failed: {error}") from error
        return output_dir

    def _reachable_node(self) -> Any:
        """The node at the URL, checked with one request so an absent node fails before any upload."""
        node = self._connect(self.url)
        try:
            node.info()
        except NodeConnectionError as error:
            raise EngineError(
                f"NodeODM is not reachable at {self.url} ({error}).\n"
                f"Start it from the repo root with: {START_NODE_COMMAND}"
            ) from error
        except OdmError as error:
            raise EngineError(f"NodeODM at {self.url} did not answer as expected: {error}") from error
        return node

    def _write_task_record(self, output_dir: Path, task_uuid: str, photo_count: int, options: dict[str, Any]) -> None:
        """Record which task on which node holds this reconstruction, with the options submitted."""
        record = {"node_url": self.url, "task_uuid": task_uuid, "photo_count": photo_count, "options": options}
        output_dir.mkdir(parents=True, exist_ok=True)
        (output_dir / TASK_RECORD_FILENAME).write_text(json.dumps(record, indent=2))

    def _failed_task_error(self, task: Any, output_dir: Path) -> EngineError:
        """The error for a task that failed or was cancelled on the node.

        Saves the node's console output next to the task record first, since that is where the
        cause of a failure shows.
        """
        try:
            info = task.info()
            console = task.output()
        except OdmError as error:
            return EngineError(
                f"NodeODM task {task.uuid} failed and the node at {self.url} could not be asked why: {error}"
            )
        log_path = output_dir / CONSOLE_OUTPUT_FILENAME
        log_path.write_text("".join(f"{line}\n" for line in console))
        reason = info.last_error or f"task status {info.status.name.lower()}"
        return EngineError(f"NodeODM task failed: {reason}. The node's console output is in {log_path}")
