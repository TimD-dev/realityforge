"""The NodeODM engine against a fake node: no Docker, no network."""

import json
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest
from conftest import FIXTURES
from pyodm.exceptions import NodeConnectionError, TaskFailedError
from pyodm.types import TaskInfo, TaskStatus

from realityforge.nodeodm import (
    START_NODE_COMMAND,
    TASK_RECORD_FILENAME,
    EngineError,
    NodeODMEngine,
    ReconstructionRequest,
    task_options,
)
from realityforge.scan import ScanSettings

NODE_URL = "http://localhost:3000"


def task_info(status: TaskStatus, progress: float, last_error: str = "") -> TaskInfo:
    """A task status as pyodm parses it from the node's JSON."""
    return TaskInfo(
        {
            "uuid": "task-1",
            "name": "tower_001",
            "dateCreated": 1_700_000_000_000,
            "processingTime": 1000,
            "status": {"code": status.value, "errorMessage": last_error},
            "options": [],
            "imagesCount": 3,
            "progress": progress,
        }
    )


class FakeTask:
    """Plays back a scripted list of status updates, then serves the fixture as the task output."""

    uuid = "task-1"

    def __init__(self, updates: list[TaskInfo], output: list[str], interrupt: bool = False) -> None:
        self.updates = updates
        self.console = output
        self.interrupt = interrupt
        self.canceled = False
        self.downloaded_to: Path | None = None
        self.after_update: Callable[[], None] = lambda: None
        """Called after each status update reaches the engine; tests use it to advance the clock."""

    def wait_for_completion(
        self, status_callback: Callable[[TaskInfo], None] | None = None, interval=3, **_
    ) -> None:
        for update in self.updates:
            if status_callback is not None:
                status_callback(update)
            self.after_update()
        if self.interrupt:
            raise KeyboardInterrupt
        if self.updates[-1].status in (TaskStatus.FAILED, TaskStatus.CANCELED):
            raise TaskFailedError(self.updates[-1].status)

    def info(self, with_output=None) -> TaskInfo:
        return self.updates[-1]

    def output(self, line=0) -> list[str]:
        return self.console[line:]

    def cancel(self) -> bool:
        self.canceled = True
        return True

    def download_assets(
        self, destination: str, progress_callback: Callable[[float], None] | None = None, **_
    ) -> str:
        shutil.copytree(FIXTURES / "fake_engine", destination, dirs_exist_ok=True)
        if progress_callback is not None:
            for percent in (25.0, 50.0, 75.0, 100.0):
                progress_callback(percent)
        self.downloaded_to = Path(destination)
        return destination


class FakeNode:
    """Records the task it is asked to create and hands back a scripted task."""

    def __init__(
        self,
        reachable: bool = True,
        updates: list[TaskInfo] | None = None,
        output: list[str] | None = None,
        interrupt: bool = False,
    ) -> None:
        self.reachable = reachable
        self.task = FakeTask(
            updates
            or [task_info(TaskStatus.RUNNING, 50.0), task_info(TaskStatus.COMPLETED, 100.0)],
            output or [],
            interrupt,
        )
        self.request: dict | None = None

    def info(self):
        if not self.reachable:
            raise NodeConnectionError("connection refused")
        return {"version": "2.2.1"}

    def create_task(
        self,
        files,
        options=None,
        name=None,
        progress_callback: Callable[[float], None] | None = None,
        **_,
    ) -> FakeTask:
        if not self.reachable:
            raise NodeConnectionError("connection refused")
        self.request = {"files": list(files), "options": dict(options or {}), "name": name}
        if progress_callback is not None:
            for index, _file in enumerate(files, 1):
                progress_callback(100.0 * index / len(files))
        return self.task


class FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def scan_dir(tmp_path: Path, write_photos) -> Path:
    """Three photos next to a settings file and a stray text file, as a scan folder looks on disk."""
    scan = tmp_path / "data" / "tower_001"
    write_photos(scan, 3)
    (scan / "scan.toml").write_text('quality = "medium"\n')
    (scan / "notes.txt").write_text("not a photo")
    return scan


@pytest.fixture
def output_dir(tmp_path: Path) -> Path:
    out = tmp_path / "work" / "tower_001" / "reconstruct"
    out.mkdir(parents=True)
    return out


def request(
    scan_dir: Path, boundary: Path | None = None, settings: ScanSettings | None = None
) -> ReconstructionRequest:
    """The request stages.reconstruct would build for ``scan_dir``: its photos in name order."""
    return ReconstructionRequest(
        scan=scan_dir.name,
        photos=tuple(sorted(scan_dir.glob("*.JPG"))),
        boundary_path=boundary,
        settings=settings or ScanSettings(),
    )


def make_engine(
    node: FakeNode, clock: FakeClock | None = None, heartbeat: float = 60.0
) -> NodeODMEngine:
    return NodeODMEngine(connect=lambda url: node, clock=clock or FakeClock(), heartbeat=heartbeat)


def test_task_options_come_from_the_scan_settings_with_the_fixed_flags():
    options = task_options(ScanSettings(mesh_size=50_000, quality="high"), boundary=None)

    assert options == {
        "mesh-size": 50_000,
        "texturing-single-material": True,
        "feature-quality": "high",
        "pc-quality": "high",
        "skip-orthophoto": True,
        "skip-report": True,
        "use-3dmesh": True,
    }


def test_features_are_extracted_at_high_quality_even_when_the_scan_quality_is_lower():
    # Feature quality below high drifted the tower reconstruction; see ADR 0001.
    options = task_options(ScanSettings(quality="medium"), boundary=None)

    assert options["feature-quality"] == "high"
    assert options["pc-quality"] == "medium"


def test_a_scan_quality_above_high_raises_the_feature_quality_with_it():
    options = task_options(ScanSettings(quality="ultra"), boundary=None)

    assert options["feature-quality"] == "ultra"
    assert options["pc-quality"] == "ultra"


def test_task_options_carry_the_boundary_as_a_compact_geojson_string():
    boundary = {"type": "FeatureCollection", "features": []}

    options = task_options(ScanSettings(), boundary=boundary)

    assert options["boundary"] == '{"type": "FeatureCollection", "features": []}'
    assert json.loads(options["boundary"]) == boundary


def test_unknown_quality_is_rejected_naming_the_valid_levels():
    with pytest.raises(EngineError, match="quality 'best'.*lowest, low, medium, high, ultra"):
        task_options(ScanSettings(quality="best"), boundary=None)


def test_unreachable_node_fails_before_uploading_and_names_the_compose_command(
    scan_dir, output_dir
):
    node = FakeNode(reachable=False)
    progress = []

    with pytest.raises(EngineError) as raised:
        make_engine(node).reconstruct(
            request(scan_dir, None, ScanSettings()), output_dir, lambda f, m: progress.append(m)
        )

    message = str(raised.value)
    assert f"NodeODM is not reachable at {NODE_URL}" in message
    assert START_NODE_COMMAND in message
    assert node.request is None
    assert progress == []


def test_reconstruct_uploads_the_photos_submits_the_options_and_downloads_the_output(
    scan_dir, output_dir
):
    node = FakeNode()
    boundary = scan_dir.parent.parent / "work" / "tower_001" / "ingest" / "boundary.geojson"
    boundary.parent.mkdir(parents=True)
    boundary.write_text(json.dumps({"type": "FeatureCollection", "features": []}, indent=2))

    result = make_engine(node).reconstruct(
        request(scan_dir, boundary, ScanSettings(mesh_size=80_000, quality="low")),
        output_dir,
        lambda f, m: None,
    )

    assert result == output_dir
    submission = node.request
    assert submission is not None
    assert submission["name"] == "tower_001"
    assert [Path(f).name for f in submission["files"]] == [
        "photo_000.JPG",
        "photo_001.JPG",
        "photo_002.JPG",
    ]
    assert submission["options"] == {
        "mesh-size": 80_000,
        "texturing-single-material": True,
        "feature-quality": "high",
        "pc-quality": "low",
        "skip-orthophoto": True,
        "skip-report": True,
        "use-3dmesh": True,
        "boundary": '{"type": "FeatureCollection", "features": []}',
    }
    assert node.task.downloaded_to == output_dir
    assert (output_dir / "box.obj").is_file()
    assert (output_dir / "odm_georeferencing" / "odm_georeferencing_model_geo.txt").is_file()
    record = json.loads((output_dir / TASK_RECORD_FILENAME).read_text())
    assert record == {
        "node_url": NODE_URL,
        "task_uuid": "task-1",
        "photo_count": 3,
        "options": submission["options"],
    }


def test_without_a_boundary_no_boundary_option_is_submitted(scan_dir, output_dir):
    node = FakeNode()

    make_engine(node).reconstruct(
        request(scan_dir, None, ScanSettings()), output_dir, lambda f, m: None
    )

    submission = node.request
    assert submission is not None
    assert "boundary" not in submission["options"]


def test_progress_is_reported_through_upload_processing_and_download(scan_dir, output_dir):
    clock = FakeClock()
    node = FakeNode(
        updates=[
            task_info(TaskStatus.QUEUED, 0.0),
            task_info(TaskStatus.RUNNING, 0.0),
            task_info(TaskStatus.RUNNING, 30.0),
            task_info(TaskStatus.RUNNING, 30.0),
            task_info(TaskStatus.COMPLETED, 100.0),
        ]
    )
    reports: list[tuple[float, str]] = []

    make_engine(node, clock).reconstruct(
        request(scan_dir, None, ScanSettings()),
        output_dir,
        lambda f, m: reports.append((round(f, 2), m)),
    )

    assert reports == [
        (0.0, f"uploading 3 photos to {NODE_URL}"),
        (0.33, f"uploading 3 photos to {NODE_URL}"),
        (0.67, f"uploading 3 photos to {NODE_URL}"),
        (1.0, f"uploading 3 photos to {NODE_URL}"),
        (0.0, "queued on the node, 0:00 elapsed"),
        (0.0, "running on the node, 0:00 elapsed"),
        (0.3, "running on the node, 0:00 elapsed"),
        (1.0, "completed on the node, 0:00 elapsed"),
        (0.25, "downloading results"),
        (0.5, "downloading results"),
        (0.75, "downloading results"),
        (1.0, "downloading results"),
    ]


def test_unchanged_progress_is_repeated_once_the_heartbeat_interval_has_passed(
    scan_dir, output_dir
):
    clock = FakeClock()
    updates = [task_info(TaskStatus.RUNNING, 30.0) for _ in range(4)] + [
        task_info(TaskStatus.COMPLETED, 100.0)
    ]
    node = FakeNode(updates=updates)
    node.task.after_update = lambda: setattr(clock, "now", clock.now + 25.0)
    reports: list[str] = []

    make_engine(node, clock, heartbeat=60.0).reconstruct(
        request(scan_dir, None, ScanSettings()), output_dir, lambda f, m: reports.append(m)
    )

    assert [m for m in reports if "on the node" in m] == [
        "running on the node, 0:00 elapsed",
        "running on the node, 1:15 elapsed",
        "completed on the node, 1:40 elapsed",
    ]


def test_failed_task_raises_with_the_node_error_and_saves_the_console_output(scan_dir, output_dir):
    node = FakeNode(
        updates=[
            task_info(TaskStatus.RUNNING, 10.0),
            task_info(TaskStatus.FAILED, 10.0, "Process exited with code 1"),
        ],
        output=["[INFO] running opensfm", "[ERROR] not enough matches"],
    )

    with pytest.raises(EngineError) as raised:
        make_engine(node).reconstruct(
            request(scan_dir, None, ScanSettings()), output_dir, lambda f, m: None
        )

    log = output_dir / "nodeodm_output.txt"
    assert str(raised.value) == (
        f"NodeODM task failed: Process exited with code 1. The node's console output is in {log}"
    )
    assert log.read_text() == "[INFO] running opensfm\n[ERROR] not enough matches\n"


def test_cancelled_task_without_an_error_message_reports_its_status(scan_dir, output_dir):
    node = FakeNode(
        updates=[task_info(TaskStatus.RUNNING, 10.0), task_info(TaskStatus.CANCELED, 10.0)]
    )

    with pytest.raises(EngineError, match="NodeODM task failed: task status canceled"):
        make_engine(node).reconstruct(
            request(scan_dir, None, ScanSettings()), output_dir, lambda f, m: None
        )


def failing_output(line=0):
    raise NodeConnectionError("connection reset")


def test_failed_task_whose_node_stops_answering_still_raises_an_engine_error(scan_dir, output_dir):
    node = FakeNode(updates=[task_info(TaskStatus.FAILED, 10.0, "Process exited with code 1")])
    node.task.output = failing_output

    with pytest.raises(
        EngineError,
        match="task task-1 failed and the node .* could not be asked why: connection reset",
    ):
        make_engine(node).reconstruct(
            request(scan_dir, None, ScanSettings()), output_dir, lambda f, m: None
        )

    assert not (output_dir / "nodeodm_output.txt").exists()


def test_interrupting_the_wait_cancels_the_task_on_the_node(scan_dir, output_dir):
    node = FakeNode(updates=[task_info(TaskStatus.RUNNING, 10.0)], interrupt=True)

    with pytest.raises(KeyboardInterrupt):
        make_engine(node).reconstruct(
            request(scan_dir, None, ScanSettings()), output_dir, lambda f, m: None
        )

    assert node.task.canceled is True
