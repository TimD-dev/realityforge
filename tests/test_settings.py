from pathlib import Path

from realityforge.settings import find_repo_root, load_repo_settings, load_scan_settings


def test_missing_repo_settings_file_falls_back_to_repo_layout_defaults(tmp_path: Path):
    settings = load_repo_settings(tmp_path)

    assert settings.data_dir == tmp_path / "data"
    assert settings.work_dir == tmp_path / "work"
    assert settings.viewer_assets_dir == tmp_path / "godot" / "viewer" / "assets"
    assert settings.nodeodm_url == "http://localhost:3000"


def test_repo_settings_file_overrides_only_the_fields_it_names(tmp_path: Path):
    (tmp_path / "realityforge.toml").write_text('work_dir = "scratch"\nnodeodm_url = "http://odm:9000"\n')

    settings = load_repo_settings(tmp_path)

    assert settings.work_dir == tmp_path / "scratch"
    assert settings.nodeodm_url == "http://odm:9000"
    assert settings.data_dir == tmp_path / "data"
    assert settings.viewer_assets_dir == tmp_path / "godot" / "viewer" / "assets"


def test_missing_scan_settings_file_falls_back_to_defaults(tmp_path: Path):
    settings = load_scan_settings(tmp_path)

    assert settings.clip_fraction == 0.5
    assert settings.clipping is True
    assert settings.mesh_size == 200_000
    assert settings.quality == "medium"


def test_scan_settings_file_overrides_only_the_fields_it_names(tmp_path: Path):
    (tmp_path / "scan.toml").write_text('clip_fraction = 0.7\nquality = "high"\n')

    settings = load_scan_settings(tmp_path)

    assert settings.clip_fraction == 0.7
    assert settings.quality == "high"
    assert settings.clipping is True
    assert settings.mesh_size == 200_000


def test_repo_root_is_the_nearest_ancestor_holding_a_settings_file(tmp_path: Path):
    (tmp_path / "realityforge.toml").write_text("")
    nested = tmp_path / "data" / "tower_001"
    nested.mkdir(parents=True)

    assert find_repo_root(nested) == tmp_path


def test_repo_root_falls_back_to_the_start_folder_without_markers(tmp_path: Path):
    assert find_repo_root(tmp_path) == tmp_path
