from pathlib import Path

from app.mlb_experiment import source_label


def test_report_source_labels_are_relative_to_repository():
    assert source_label(Path(__file__)) == "tests/test_privacy.py"
    assert source_label(Path("app/roi.py")) == "app/roi.py"


def test_external_source_paths_publish_only_the_basename(tmp_path):
    path = tmp_path / "private-directory" / "source.py"
    assert source_label(path) == "source.py"
