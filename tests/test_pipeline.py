import json
import logging
import struct
from pathlib import Path

import pytest
import trimesh

from realityforge.pipeline import run_pipeline
from realityforge.stages import PipelineError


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

    run_pipeline("tower_001", repo, fake_engine)

    work = repo.work_dir / "tower_001"
    assert sorted(p.name for p in work.iterdir()) == ["export", "ingest", "postprocess", "reconstruct"]
    manifest = json.loads((work / "ingest" / "manifest.json").read_text())
    assert manifest["photo_count"] == 3
    assert manifest["gps_found"] is False
    assert list((work / "reconstruct").glob("*.obj")) == [work / "reconstruct" / "box.obj"]
    assert (work / "postprocess" / "tower_001.glb").is_file()
    record = json.loads((work / "export" / "export.json").read_text())
    assert Path(record["exported_to"]) == repo.viewer_assets_dir / "tower_001.glb"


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

    mesh = trimesh.load(exported, force="mesh")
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

    request = json.loads((repo.work_dir / "tower_001" / "reconstruct" / "fake_engine_request.json").read_text())
    assert request["settings"] == {
        "clip_fraction": 0.5,
        "clipping": True,
        "mesh_size": 200_000,
        "quality": "high",
    }
    assert request["boundary_path"] is None
