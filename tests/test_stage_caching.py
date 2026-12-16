import logging
from pathlib import Path

import pytest

from realityforge.errors import PipelineError
from realityforge.pipeline import STAGE_DONE_MARKER, STAGES, run_pipeline


def test_every_stage_folder_holds_a_completion_marker_after_a_clean_run(
    repo, fake_engine, write_photos
):
    write_photos(repo.data_dir / "tower_001")

    run_pipeline("tower_001", repo, fake_engine)

    work = repo.work_dir / "tower_001"
    assert STAGES == ("ingest", "reconstruct", "postprocess", "export")
    assert [(work / stage / STAGE_DONE_MARKER).is_file() for stage in STAGES] == [True] * 4


def drop_sentinels(work: Path) -> None:
    """Leave a file in every stage folder; it survives only if the stage is not rerun."""
    for stage in STAGES:
        (work / stage / "sentinel.txt").write_text("left over from the previous run")


def surviving_sentinels(work: Path) -> list[str]:
    return [stage for stage in STAGES if (work / stage / "sentinel.txt").is_file()]


def test_second_run_of_a_complete_scan_skips_every_stage_and_reports_it(
    repo, fake_engine, write_photos, caplog
):
    write_photos(repo.data_dir / "tower_001")
    run_pipeline("tower_001", repo, fake_engine)
    work = repo.work_dir / "tower_001"
    drop_sentinels(work)

    with caplog.at_level(logging.INFO, logger="realityforge"):
        exported = run_pipeline("tower_001", repo, fake_engine)

    assert surviving_sentinels(work) == ["ingest", "reconstruct", "postprocess", "export"]
    assert exported == repo.viewer_assets_dir / "tower_001.glb"
    messages = [r.getMessage() for r in caplog.records]
    assert [m for m in messages if "done, skipped" in m] == [
        "[tower_001] ingest: done, skipped",
        "[tower_001] reconstruct: done, skipped",
        "[tower_001] postprocess: done, skipped",
        "[tower_001] export: done, skipped",
    ]


def test_stage_folder_without_its_marker_is_pending_and_rerun_from_scratch(
    repo, fake_engine, write_photos
):
    write_photos(repo.data_dir / "tower_001")
    run_pipeline("tower_001", repo, fake_engine)
    work = repo.work_dir / "tower_001"
    drop_sentinels(work)
    (work / "reconstruct" / STAGE_DONE_MARKER).unlink()

    run_pipeline("tower_001", repo, fake_engine)

    assert surviving_sentinels(work) == ["ingest", "postprocess", "export"]
    assert (work / "reconstruct" / STAGE_DONE_MARKER).is_file()
    assert (work / "reconstruct" / "box.obj").is_file()


def test_rerun_from_postprocess_discards_postprocess_and_export_and_keeps_earlier_output(
    repo, fake_engine, write_photos
):
    write_photos(repo.data_dir / "tower_001")
    run_pipeline("tower_001", repo, fake_engine)
    work = repo.work_dir / "tower_001"
    drop_sentinels(work)

    run_pipeline("tower_001", repo, fake_engine, from_stage="postprocess")

    assert surviving_sentinels(work) == ["ingest", "reconstruct"]
    assert [(work / stage / STAGE_DONE_MARKER).is_file() for stage in STAGES] == [True] * 4
    assert (work / "postprocess" / "tower_001.glb").is_file()
    assert (repo.viewer_assets_dir / "tower_001.glb").is_file()


def test_rerun_from_an_unknown_stage_fails_listing_the_valid_stage_names(
    repo, fake_engine, write_photos
):
    write_photos(repo.data_dir / "tower_001")

    with pytest.raises(PipelineError) as raised:
        run_pipeline("tower_001", repo, fake_engine, from_stage="polish")

    assert str(raised.value) == (
        "Unknown stage 'polish': valid stages are ingest, reconstruct, postprocess, export"
    )
    assert not (repo.work_dir / "tower_001").exists()


def test_rerun_rejects_a_path_in_place_of_a_scan_name(repo):
    with pytest.raises(PipelineError, match="Expected a scan folder name"):
        run_pipeline("../data/tower_001", repo, from_stage="ingest")
