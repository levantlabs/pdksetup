import json
from pathlib import Path
import pytest
from pdksetup.state import State


def test_record_and_read_version(tmp_path):
    state = State(tmp_path)
    state.record("sky130", version="0.0.486")
    assert state.get_version("sky130") == "0.0.486"


def test_missing_pdk_returns_none(tmp_path):
    state = State(tmp_path)
    assert state.get_version("sky130") is None


def test_is_installed_true(tmp_path):
    state = State(tmp_path)
    state.record("sky130", version="0.0.486")
    assert state.is_installed("sky130") is True


def test_is_installed_false(tmp_path):
    state = State(tmp_path)
    assert state.is_installed("sky130") is False


def test_record_unversioned_pdk(tmp_path):
    state = State(tmp_path)
    state.record("icps_minifab", version=None, commit="abc123")
    assert state.is_installed("icps_minifab") is True
    assert state.get_version("icps_minifab") is None
    assert state.get_commit("icps_minifab") == "abc123"


def test_state_persists_across_instances(tmp_path):
    State(tmp_path).record("sky130", version="0.0.486")
    assert State(tmp_path).get_version("sky130") == "0.0.486"


def test_list_installed(tmp_path):
    state = State(tmp_path)
    state.record("sky130", version="0.0.486")
    state.record("gf180mcu", version="0.0.10")
    assert set(state.list_installed()) == {"sky130", "gf180mcu"}


def test_corrupt_state_file_warns_on_stderr(tmp_path, capsys):
    """A corrupt state.json should warn on stderr, not silently report empty."""
    state_dir = tmp_path / ".pdksetup"
    state_dir.mkdir()
    (state_dir / "state.json").write_text("{not valid json")

    state = State(tmp_path)
    assert state.is_installed("sky130") is False  # still recovers gracefully

    err = capsys.readouterr().err
    assert str(state_dir / "state.json") in err
    assert "unreadable" in err.lower()


def test_corrupt_state_file_warns_at_most_once_per_instance(tmp_path, capsys):
    """Repeated reads on a corrupt file must not spam the user with warnings."""
    state_dir = tmp_path / ".pdksetup"
    state_dir.mkdir()
    (state_dir / "state.json").write_text("not json")

    state = State(tmp_path)
    state.is_installed("sky130")
    state.is_installed("gf180mcu")
    state.list_installed()
    state.get_version("sky130")

    err = capsys.readouterr().err
    assert err.lower().count("unreadable") == 1


def test_missing_state_file_does_not_warn(tmp_path, capsys):
    """A non-existent state file is the normal first-run case; no warning."""
    state = State(tmp_path)
    state.is_installed("sky130")
    assert capsys.readouterr().err == ""


def test_remove_deletes_entry(tmp_path):
    state = State(tmp_path)
    state.record("ihp_sg13g2", version="v0.3.0")
    state.remove("ihp_sg13g2")
    assert state.is_installed("ihp_sg13g2") is False


def test_remove_missing_entry_is_noop(tmp_path):
    state = State(tmp_path)
    state.remove("never_installed")  # must not raise
    assert state.is_installed("never_installed") is False


def test_remove_keeps_other_entries(tmp_path):
    state = State(tmp_path)
    state.record("ihp_sg13g2", version="v0.3.0")
    state.record("asap7", version=None, commit="abc12345")
    state.remove("ihp_sg13g2")
    assert state.is_installed("asap7") is True


def test_record_and_read_fingerprint(tmp_path):
    state = State(tmp_path)
    state.record("asap7", version=None, commit="46c9966b", fingerprint="fp1")
    assert state.get_fingerprint("asap7") == "fp1"
    assert state.get_commit("asap7") == "46c9966b"


def test_fingerprint_absent_for_legacy_entries(tmp_path):
    state = State(tmp_path)
    state.record("asap7", version=None, commit="d24f8b8")
    assert state.get_fingerprint("asap7") is None
