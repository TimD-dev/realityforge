"""Reconstruction on a running NodeODM node.

Runs only with ``pytest --nodeodm``, against the node URL in the repo settings, and skips itself
when the tower photos are not on disk. Start the node with ``docker compose up -d`` first.
"""

import json
from pathlib import Path

import pytest
from conftest import link_tower_photos, tower_photos

from realityforge.nodeodm import TASK_RECORD_FILENAME, NodeODMEngine
from realityforge.pipeline import run_pipeline
from realityforge.settings import find_repo_root, load_repo_settings

# Every 6th of the 104 tower photos: 18 views about 21 degrees apart, close enough to match
# and spread around the whole orbit so the fitted boundary encloses the tower.
TOWER_RECONSTRUCT_STEP = 6


@pytest.fixture
def nodeodm_url(request: pytest.FixtureRequest) -> str:
    if not request.config.getoption("--nodeodm"):
        pytest.skip("pass --nodeodm to reconstruct on a NodeODM node")
    return load_repo_settings(find_repo_root(Path(__file__).parents[1])).nodeodm_url


@pytest.fixture
def tower_orbit_scan(repo) -> Path:
    return link_tower_photos(repo, tower_photos()[::TOWER_RECONSTRUCT_STEP])


def test_reconstruct_on_the_node_returns_a_textured_obj_with_material_and_texture_files(
    nodeodm_url, repo, tower_orbit_scan
):
    # nodeodm_url comes first so a default run skips before any tower photo is linked.
    exported = run_pipeline("tower_001", repo, NodeODMEngine(nodeodm_url))

    reconstruct = repo.work_dir / "tower_001" / "reconstruct"
    (obj,) = sorted(reconstruct.rglob("*.obj"))
    material = obj.with_suffix(".mtl")
    assert material.is_file()
    lines = material.read_text().splitlines()
    materials = [line for line in lines if line.startswith("newmtl")]
    textures = [line.split(maxsplit=1)[1] for line in lines if line.startswith("map_Kd")]
    assert len(materials) == 1
    assert len(textures) == 1
    assert (obj.parent / textures[0]).is_file()
    assert (reconstruct / "odm_georeferencing" / "odm_georeferencing_model_geo.txt").is_file()
    record = json.loads((reconstruct / TASK_RECORD_FILENAME).read_text())
    assert record["photo_count"] == len(list(tower_orbit_scan.glob("*.JPG")))
    assert "boundary" in record["options"]
    assert exported.is_file()
