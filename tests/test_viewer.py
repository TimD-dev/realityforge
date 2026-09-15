"""Headless checks of the viewer Godot project. Skipped when no Godot binary is available."""

import glob
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from realityforge.pipeline import run_pipeline
from realityforge.settings import RepoSettings

REPO_ROOT = Path(__file__).resolve().parents[1]
VIEWER_PROJECT = REPO_ROOT / "godot" / "viewer"
CHECK_SCRIPT = Path(__file__).parent / "godot" / "check_viewer.gd"
WINDOWS_INSTALL_PATTERN = r"C:\Program Files\Godot*\Godot_v4*_console.exe"


def find_godot() -> str | None:
    """The Godot binary named by GODOT_BIN, found on PATH, or in a default Windows install."""
    if os.environ.get("GODOT_BIN"):
        return os.environ["GODOT_BIN"]
    on_path = shutil.which("godot") or shutil.which("godot4")
    if on_path:
        return on_path
    installed = glob.glob(WINDOWS_INSTALL_PATTERN)
    return max(installed, key=os.path.getmtime) if installed else None


GODOT = find_godot()
pytestmark = pytest.mark.skipif(GODOT is None, reason="no Godot binary: set GODOT_BIN or put godot on PATH")


def godot(project: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """Run the Godot binary headless against ``project``."""
    assert GODOT is not None
    return subprocess.run(
        [GODOT, "--headless", "--path", str(project), *args],
        capture_output=True,
        text=True,
        timeout=300,
        check=False,
    )


def import_project(project: Path) -> None:
    """Run Godot's editor import step, the headless equivalent of opening the project."""
    result = godot(project, "--import")
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    error_lines = [line for line in output.splitlines() if line.startswith("ERROR")]
    assert not error_lines, output


def run_checks(project: Path, *glb_paths: str) -> None:
    """Run the GDScript checks inside ``project``; each GLB path must load as a textured scene."""
    result = godot(project, "-s", str(CHECK_SCRIPT), "--", *glb_paths)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.fixture
def viewer_project(repo: RepoSettings) -> Path:
    """A copy of the committed viewer project, with an empty assets folder and no import cache,
    at the place the ``repo`` fixture exports to."""

    def skip_generated(directory: str, names: list[str]) -> set[str]:
        if Path(directory) == VIEWER_PROJECT / "assets":
            return set(names)
        return {name for name in names if name == ".godot" or name.endswith(".import")}

    project = repo.viewer_assets_dir.parent
    shutil.copytree(VIEWER_PROJECT, project, ignore=skip_generated)
    return project


def test_viewer_project_opens_and_its_main_scene_has_camera_light_and_environment(viewer_project: Path):
    import_project(viewer_project)

    run_checks(viewer_project)


def test_exported_glb_imports_into_the_viewer_as_a_textured_mesh(
    viewer_project: Path, repo: RepoSettings, fake_engine, write_photos
):
    write_photos(repo.data_dir / "tower_001")
    run_pipeline("tower_001", repo, fake_engine)

    import_project(viewer_project)

    run_checks(viewer_project, "res://assets/tower_001.glb")
