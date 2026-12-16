import json
import logging
import shutil
import struct
from functools import partial
from pathlib import Path

import pytest
import trimesh
from conftest import FIXTURES, reconstruct_fixture
from PIL import Image

from realityforge.errors import PipelineError
from realityforge.pipeline import STAGE_DONE_MARKER, run_pipeline


def glb_json(path: Path) -> dict:
    """Parse the JSON chunk of a GLB file, independent of any loader."""
    data = path.read_bytes()
    magic, _version, _length = struct.unpack_from("<4sII", data, 0)
    assert magic == b"glTF"
    chunk_length, chunk_type = struct.unpack_from("<I4s", data, 12)
    assert chunk_type == b"JSON"
    return json.loads(data[20 : 20 + chunk_length])


def test_run_produces_glb_named_after_scan_in_viewer_assets(repo, fake_engine, write_photos):
    write_photos(repo.data_dir / "tower_001")

    run_pipeline("tower_001", repo, fake_engine)

    assert (repo.viewer_assets_dir / "tower_001.glb").is_file()


def test_work_folder_holds_one_subfolder_per_stage_with_its_output(repo, fake_engine, write_photos):
    write_photos(repo.data_dir / "tower_001", 3)
    Image.new("RGB", (8, 8)).save(repo.data_dir / "tower_001" / "phone.png")

    run_pipeline("tower_001", repo, fake_engine)

    work = repo.work_dir / "tower_001"
    assert sorted(p.name for p in work.iterdir()) == [
        "export",
        "ingest",
        "postprocess",
        "reconstruct",
    ]
    manifest = json.loads((work / "ingest" / "manifest.json").read_text())
    assert manifest["photo_count"] == 4
    assert manifest["photos"] == ["phone.png", "photo_000.JPG", "photo_001.JPG", "photo_002.JPG"]
    assert manifest["gps_found"] is False
    assert manifest["orbit"] is None
    assert manifest["boundary"] is None
    assert not (work / "ingest" / "boundary.geojson").exists()
    assert list((work / "reconstruct").glob("*.obj")) == [work / "reconstruct" / "box.obj"]
    assert (work / "postprocess" / "tower_001.glb").is_file()
    assert (work / "export" / STAGE_DONE_MARKER).is_file()


def test_scan_without_readable_photos_fails_with_clear_message(repo, fake_engine):
    scan_dir = repo.data_dir / "empty_scan"
    scan_dir.mkdir(parents=True)
    (scan_dir / "notes.txt").write_text("not a photo")
    (scan_dir / "broken.jpg").write_bytes(b"definitely not a jpeg")

    with pytest.raises(PipelineError, match="'empty_scan' has no readable photos"):
        run_pipeline("empty_scan", repo, fake_engine)

    assert not (repo.work_dir / "empty_scan").exists()


def test_exported_glb_stands_y_up_on_the_origin(repo, fake_engine, write_photos):
    # The fixture box is Z-up, spans x 10..12, y 20..23, z 5..9: 2 wide, 3 deep, 4 tall.
    write_photos(repo.data_dir / "tower_001")

    exported = run_pipeline("tower_001", repo, fake_engine)

    mesh = trimesh.load_mesh(exported)
    low, high = mesh.bounds
    assert low[1] == pytest.approx(0.0)
    assert high[1] == pytest.approx(4.0)
    assert (low[0] + high[0]) / 2 == pytest.approx(0.0)
    assert (low[2] + high[2]) / 2 == pytest.approx(0.0)
    assert high[0] - low[0] == pytest.approx(2.0)
    assert high[2] - low[2] == pytest.approx(3.0)


def test_exported_glb_embeds_its_texture(repo, fake_engine, write_photos):
    write_photos(repo.data_dir / "tower_001")

    exported = run_pipeline("tower_001", repo, fake_engine)

    document = glb_json(exported)
    assert len(document["images"]) == 1
    image = document["images"][0]
    assert "bufferView" in image and "uri" not in image
    assert document["materials"][0]["pbrMetallicRoughness"]["baseColorTexture"] == {"index": 0}


def test_ingest_warns_that_no_gps_was_found_and_clipping_is_skipped(
    repo, fake_engine, write_photos, caplog
):
    write_photos(repo.data_dir / "tower_001")

    with caplog.at_level(logging.WARNING, logger="realityforge"):
        run_pipeline("tower_001", repo, fake_engine)

    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert warnings == ["Scan 'tower_001': no GPS found, clipping skipped"]


def test_scan_settings_next_to_photos_reach_the_engine_with_defaults_for_absent_fields(
    repo, fake_engine, write_photos
):
    write_photos(repo.data_dir / "tower_001")
    (repo.data_dir / "tower_001" / "scan.toml").write_text('quality = "high"\n')

    run_pipeline("tower_001", repo, fake_engine)

    request = json.loads(
        (repo.work_dir / "tower_001" / "reconstruct" / "fake_engine_request.json").read_text()
    )
    assert request["settings"] == {
        "clip_fraction": 0.5,
        "clipping": True,
        "mesh_size": 200_000,
        "quality": "high",
    }
    assert request["boundary_path"] is None
    assert request["photos"] == ["photo_000.JPG", "photo_001.JPG", "photo_002.JPG"]


def prepare_ingest_output(work: Path, manifest: dict) -> None:
    """Write a finished ingest stage so the pipeline skips it and works from this manifest."""
    ingest = work / "ingest"
    ingest.mkdir(parents=True)
    (ingest / "manifest.json").write_text(json.dumps(manifest))
    (ingest / STAGE_DONE_MARKER).write_text("prepared")


# The fake engine's offset file puts its output frame at UTM 32N (395190, 5673114). The orbit
# centre below is utm.from_latlon(51.2, 7.5) == (395201.31, 5673135.24), so it sits at
# (11.31, 21.24) in the engine frame: inside the fixture box, off its centre by (0.31, -0.26).
ORBIT_MANIFEST = {
    "scan": "tower_001",
    "photo_count": 3,
    "photos": ["photo_000.JPG", "photo_001.JPG", "photo_002.JPG"],
    "gps_found": True,
    "gps_count": 3,
    "orbit": {"latitude": 51.2, "longitude": 7.5, "radius": 40.0},
    "boundary": None,
}


def test_with_an_orbit_the_exported_glb_stands_on_the_orbit_centre(repo, fake_engine, write_photos):
    write_photos(repo.data_dir / "tower_001")
    prepare_ingest_output(repo.work_dir / "tower_001", ORBIT_MANIFEST)

    exported = run_pipeline("tower_001", repo, fake_engine)

    low, high = trimesh.load_mesh(exported).bounds
    assert (low[0], high[0]) == pytest.approx((10 - 11.3104, 12 - 11.3104), abs=1e-3)
    assert (low[1], high[1]) == pytest.approx((0.0, 4.0))
    assert (low[2], high[2]) == pytest.approx((-(23 - 21.2412), -(20 - 21.2412)), abs=1e-3)


def test_reconstruct_hands_the_boundary_ingest_wrote_to_the_engine(repo, fake_engine, write_photos):
    write_photos(repo.data_dir / "tower_001")
    work = repo.work_dir / "tower_001"
    prepare_ingest_output(work, {**ORBIT_MANIFEST, "boundary": "boundary.geojson"})
    (work / "ingest" / "boundary.geojson").write_text(
        '{"type": "FeatureCollection", "features": []}'
    )

    run_pipeline("tower_001", repo, fake_engine)

    request = json.loads((work / "reconstruct" / "fake_engine_request.json").read_text())
    assert Path(request["boundary_path"]) == work / "ingest" / "boundary.geojson"


def write_curtained_fixture(fixture_dir: Path) -> None:
    """An engine output like the real one: a 20 m ground square at z=0 carrying a 2 by 2 by 4 box,
    with a 10 m curtain hanging off one edge of the ground in 1 m rows, textured like the box fixture."""
    shutil.copytree(FIXTURES / "fake_engine", fixture_dir)
    (fixture_dir / "box.obj").unlink()
    Point = tuple[float, float, float]
    vertices: list[Point] = []
    faces: list[tuple[int, int, int]] = []

    def quad(a: Point, b: Point, c: Point, d: Point) -> None:
        start = len(vertices) + 1
        vertices.extend([a, b, c, d])
        faces.extend([(start, start + 1, start + 2), (start, start + 2, start + 3)])

    quad((-10, -10, 0), (10, -10, 0), (10, 10, 0), (-10, 10, 0))
    for x0, y0, x1, y1 in ((-1, -1, 1, -1), (1, -1, 1, 1), (1, 1, -1, 1), (-1, 1, -1, -1)):
        quad((x0, y0, 0), (x1, y1, 0), (x1, y1, 4), (x0, y0, 4))
    quad((-1, -1, 4), (1, -1, 4), (1, 1, 4), (-1, 1, 4))
    for row in range(10):
        quad((10, -10, -row), (10, 10, -row), (10, 10, -row - 1), (10, -10, -row - 1))
    lines = ["mtllib box.mtl", "usemtl box"]
    lines += [f"v {x} {y} {z}" for x, y, z in vertices]
    lines += ["vt 0 0", "vt 1 0", "vt 1 1", "vt 0 1"]
    lines += [
        f"f {a}/{(a - 1) % 4 + 1} {b}/{(b - 1) % 4 + 1} {c}/{(c - 1) % 4 + 1}" for a, b, c in faces
    ]
    (fixture_dir / "curtained.obj").write_text("\n".join(lines) + "\n")


def test_postprocess_drops_the_curtain_and_stands_the_ground_at_the_origin(
    repo, write_photos, tmp_path
):
    write_photos(repo.data_dir / "tower_001")
    write_curtained_fixture(tmp_path / "curtained_engine")

    exported = run_pipeline(
        "tower_001", repo, partial(reconstruct_fixture, tmp_path / "curtained_engine")
    )

    mesh = trimesh.load_mesh(exported)
    low, high = mesh.bounds
    # The ground is at Y=0 with the box standing on it. Of the curtain, only the top row survives,
    # since faces go when they lie entirely a metre or more below the ground.
    assert high[1] == pytest.approx(4.0)
    assert low[1] == pytest.approx(-1.0)
    ground = mesh.vertices[abs(mesh.vertices[:, 0]) < 5]
    assert ground[:, 1].min() == pytest.approx(0.0)
    assert len(glb_json(exported)["images"]) == 1
