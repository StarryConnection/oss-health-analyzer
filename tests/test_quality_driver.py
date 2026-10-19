"""Driver output boundaries must be checked before reading or copying inputs."""
import pytest

from scripts.evaluate_model_quality import baseline


def test_output_outside_acceptance_is_refused_before_input_read(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    outside = tmp_path / "outside"
    with pytest.raises(ValueError, match="non-linked"):
        baseline(repo, outside)
    assert not outside.exists()


def test_acceptance_root_itself_is_not_a_run_directory(tmp_path):
    repo = tmp_path / "repo"
    root = repo / "build" / "acceptance"
    root.mkdir(parents=True)
    with pytest.raises(ValueError, match="non-linked"):
        baseline(repo, root)
    assert list(root.iterdir()) == []


def test_parent_link_cannot_be_hidden_by_resolve(tmp_path):
    repo = tmp_path / "repo"
    root = repo / "build" / "acceptance"
    root.mkdir(parents=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    link = root / "alias"
    try:
        link.symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("OS does not permit creating a test symlink")
    with pytest.raises(ValueError, match="non-linked"):
        baseline(repo, link / "run")
    assert list(outside.iterdir()) == []
