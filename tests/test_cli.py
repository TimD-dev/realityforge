from pathlib import Path

import pytest

from realityforge.main import main


def test_run_subcommand_exports_glb_relative_to_the_repo_root(tmp_path: Path, monkeypatch, write_photos):
    (tmp_path / "realityforge.toml").write_text("")
    write_photos(tmp_path / "data" / "tower_001")
    monkeypatch.chdir(tmp_path / "data")

    exit_code = main(["run", "tower_001"])

    assert exit_code == 0
    assert (tmp_path / "godot" / "viewer" / "assets" / "tower_001.glb").is_file()


def test_run_subcommand_reports_pipeline_errors_and_exits_nonzero(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "data" / "empty_scan").mkdir(parents=True)

    exit_code = main(["run", "empty_scan"])

    assert exit_code == 1
    assert "'empty_scan' has no readable photos" in capsys.readouterr().err


def test_run_without_a_scan_name_is_a_usage_error():
    with pytest.raises(SystemExit) as raised:
        main(["run"])

    assert raised.value.code == 2
