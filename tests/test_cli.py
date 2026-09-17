from pathlib import Path

import pytest

from realityforge.main import main as cli_main
from realityforge.main import nodeodm_engine
from realityforge.nodeodm import NodeODMEngine
from realityforge.settings import RepoSettings


@pytest.fixture
def cli_repo(tmp_path: Path, monkeypatch, write_photos) -> Path:
    """A repo root with a settings file and a scan called tower_001, as the current directory."""
    (tmp_path / "realityforge.toml").write_text("")
    write_photos(tmp_path / "data" / "tower_001")
    monkeypatch.chdir(tmp_path)
    return tmp_path


@pytest.fixture
def main(fake_engine):
    """The CLI entry point with the fake engine in place of the NodeODM node."""
    return lambda argv: cli_main(argv, engine_factory=lambda repo: fake_engine)


def test_the_default_engine_is_nodeodm_at_the_url_in_the_repo_settings():
    engine = nodeodm_engine(RepoSettings(nodeodm_url="http://odm:9000"))

    assert isinstance(engine, NodeODMEngine)
    assert engine.url == "http://odm:9000"


def test_run_subcommand_exports_glb_relative_to_the_repo_root(cli_repo: Path, monkeypatch, main):
    monkeypatch.chdir(cli_repo / "data")

    exit_code = main(["run", "tower_001"])

    assert exit_code == 0
    assert (cli_repo / "godot" / "viewer" / "assets" / "tower_001.glb").is_file()


def test_run_subcommand_reports_pipeline_errors_and_exits_nonzero(tmp_path: Path, monkeypatch, capsys, main):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data" / "empty_scan").mkdir(parents=True)

    exit_code = main(["run", "empty_scan"])

    assert exit_code == 1
    assert "'empty_scan' has no readable photos" in capsys.readouterr().err


def test_run_without_a_scan_name_is_a_usage_error(main):
    with pytest.raises(SystemExit) as raised:
        main(["run"])

    assert raised.value.code == 2


def test_run_from_an_unknown_stage_reports_the_valid_names_and_exits_nonzero(cli_repo: Path, capsys, main):
    exit_code = main(["run", "tower_001", "--from", "polish"])

    assert exit_code == 1
    assert "valid stages are ingest, reconstruct, postprocess, export" in capsys.readouterr().err


def test_run_from_a_stage_reaches_the_pipeline(cli_repo: Path, main):
    assert main(["run", "tower_001"]) == 0
    work = cli_repo / "work" / "tower_001"
    for stage in ("reconstruct", "postprocess"):
        (work / stage / "sentinel.txt").write_text("")

    exit_code = main(["run", "tower_001", "--from", "postprocess"])

    assert exit_code == 0
    assert (work / "reconstruct" / "sentinel.txt").is_file()
    assert not (work / "postprocess" / "sentinel.txt").exists()


def test_status_subcommand_prints_each_stage_as_done_or_pending(cli_repo: Path, capsys, main):
    assert main(["run", "tower_001"]) == 0
    (cli_repo / "work" / "tower_001" / "export" / "done").unlink()
    capsys.readouterr()

    exit_code = main(["status", "tower_001"])

    assert exit_code == 0
    assert capsys.readouterr().out.splitlines() == [
        "ingest       done",
        "reconstruct  done",
        "postprocess  done",
        "export       pending",
    ]
