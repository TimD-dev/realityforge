"""Ingest on real tower photos, which carry DJI GPS EXIF. Skipped when they are not on disk."""

import json
import logging

import pytest
from conftest import boundary_radii

from realityforge.pipeline import run_pipeline


def read_ingest(repo) -> tuple[dict, dict | None]:
    ingest = repo.work_dir / "tower_001" / "ingest"
    manifest = json.loads((ingest / "manifest.json").read_text())
    boundary = ingest / "boundary.geojson"
    return manifest, json.loads(boundary.read_text()) if boundary.is_file() else None


def warnings_logged(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]


def test_ingest_fits_the_orbit_and_writes_a_boundary_at_the_clip_fraction(
    repo, tower_scan, fake_engine
):
    (tower_scan / "scan.toml").write_text("clip_fraction = 0.25\n")
    photo_count = len(list(tower_scan.glob("*.JPG")))

    run_pipeline("tower_001", repo, fake_engine)

    manifest, boundary = read_ingest(repo)
    assert manifest["gps_found"] is True
    assert manifest["gps_count"] == manifest["photo_count"] == photo_count
    orbit = manifest["orbit"]
    assert 10.0 < orbit["radius"] < 200.0
    assert manifest["boundary"] == "boundary.geojson"
    assert boundary is not None
    assert boundary_radii(boundary, orbit["latitude"], orbit["longitude"]) == pytest.approx(
        orbit["radius"] * 0.25, abs=0.01
    )


def test_clipping_disabled_keeps_the_orbit_but_writes_no_boundary_and_warns(
    repo, tower_scan, fake_engine, caplog
):
    (tower_scan / "scan.toml").write_text("clipping = false\n")

    with caplog.at_level(logging.WARNING, logger="realityforge"):
        run_pipeline("tower_001", repo, fake_engine)

    manifest, boundary = read_ingest(repo)
    assert manifest["orbit"] is not None
    assert manifest["boundary"] is None
    assert boundary is None
    assert warnings_logged(caplog) == [
        "Scan 'tower_001': clipping disabled in scan settings, clipping skipped"
    ]
    request = json.loads(
        (repo.work_dir / "tower_001" / "reconstruct" / "fake_engine_request.json").read_text()
    )
    assert request["boundary_path"] is None


def test_fewer_than_three_gps_photos_give_no_orbit_and_warn_with_the_count(
    repo, tower_scan, fake_engine, write_photos, caplog
):
    for photo in sorted(tower_scan.glob("*.JPG"))[2:]:
        photo.unlink()
    write_photos(tower_scan, 1)

    with caplog.at_level(logging.WARNING, logger="realityforge"):
        run_pipeline("tower_001", repo, fake_engine)

    manifest, boundary = read_ingest(repo)
    assert manifest["photo_count"] == 3
    assert manifest["gps_count"] == 2
    assert manifest["orbit"] is None
    assert boundary is None
    assert warnings_logged(caplog) == [
        "Scan 'tower_001': GPS found in only 2 of 3 photos, at least 3 needed, clipping skipped"
    ]
