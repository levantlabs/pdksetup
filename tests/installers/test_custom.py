from unittest.mock import MagicMock

import pytest

from pdksetup.installers.custom import CustomInstaller


SOURCES = {
    "sky90fd": "https://github.com/google/sky90fd-pdk",
    "icsprout55": "https://github.com/openecos-projects/icsprout55-pdk",
    "icps_minifab": "https://github.com/mineda-support/ICPS2023_5",
    "siepic_ebeam": "https://github.com/SiEPIC/SiEPIC_EBeam_PDK",
}


@pytest.mark.parametrize("pdk_name,source_url", list(SOURCES.items()))
def test_install_clones_repo_if_not_present(mocker, tmp_path, pdk_name, source_url):
    mock_run = mocker.patch("pdksetup.installers.custom.run")
    mocker.patch(
        "pdksetup.installers.custom.CustomInstaller._current_ref",
        return_value="abc123",
    )
    CustomInstaller().install(pdk_name, source_url=source_url, pdk_root=tmp_path)
    clone_calls = [
        c for c in mock_run.call_args_list if c.args[0][:2] == ["git", "clone"]
    ]
    assert len(clone_calls) == 1
    # The source URL should appear somewhere in the clone command.
    assert source_url in clone_calls[0].args[0]
    # Submodules must be recursed so submodule-based repos don't clone empty.
    assert "--recurse-submodules" in clone_calls[0].args[0]


@pytest.mark.parametrize("pdk_name,source_url", list(SOURCES.items()))
def test_install_pulls_if_repo_already_exists(mocker, tmp_path, pdk_name, source_url):
    mock_run = mocker.patch("pdksetup.installers.custom.run")
    mocker.patch(
        "pdksetup.installers.custom.CustomInstaller._current_ref",
        return_value="abc123",
    )
    dest = tmp_path / pdk_name
    dest.mkdir()
    (dest / ".git").mkdir()
    CustomInstaller().install(pdk_name, source_url=source_url, pdk_root=tmp_path)
    mock_run.assert_any_call(
        ["git", "-C", str(dest), "pull", "--ff-only"],
    )
    # After pull, submodules must be updated.
    mock_run.assert_any_call(
        ["git", "-C", str(dest), "submodule", "update", "--init", "--recursive"],
    )


def test_install_returns_ref(mocker, tmp_path):
    mocker.patch("pdksetup.installers.custom.run")
    mocker.patch(
        "pdksetup.installers.custom.CustomInstaller._current_ref",
        return_value="deadbee",
    )
    ref = CustomInstaller().install(
        "sky90fd",
        source_url=SOURCES["sky90fd"],
        pdk_root=tmp_path,
    )
    assert ref == "deadbee"


def test_current_ref_returns_stripped_ref_on_success(mocker, tmp_path):
    mocker.patch(
        "pdksetup.installers.custom.subprocess.run",
        return_value=MagicMock(returncode=0, stdout="abc1234\n"),
    )
    assert CustomInstaller()._current_ref(tmp_path) == "abc1234"


def test_current_ref_returns_unknown_on_failure(mocker, tmp_path):
    mocker.patch(
        "pdksetup.installers.custom.subprocess.run",
        return_value=MagicMock(returncode=1, stdout=""),
    )
    assert CustomInstaller()._current_ref(tmp_path) == "unknown"


def test_install_with_tag_strategy_returns_tag(mocker, tmp_path):
    """ref_strategy='tag' must record `git describe --tags`, not the SHA.

    Required for PDKs whose Updater compares against tag names
    (version_source=github_tag or github_release) — recording a SHA in
    state would make every check-updates run report 'update available'.
    """
    mocker.patch("pdksetup.installers.custom.run")
    mock_sub = mocker.patch(
        "pdksetup.installers.custom.subprocess.run",
        return_value=MagicMock(returncode=0, stdout="v1.2.3\n"),
    )
    ref = CustomInstaller().install(
        "ihp_sg13g2",
        source_url="https://github.com/IHP-GmbH/IHP-Open-PDK",
        pdk_root=tmp_path,
        ref_strategy="tag",
    )
    assert ref == "v1.2.3"
    cmd = mock_sub.call_args.args[0]
    assert "describe" in cmd and "--tags" in cmd


def test_install_default_strategy_is_commit(mocker, tmp_path):
    """Omitting ref_strategy keeps the existing 'short SHA' behavior."""
    mocker.patch("pdksetup.installers.custom.run")
    mock_sub = mocker.patch(
        "pdksetup.installers.custom.subprocess.run",
        return_value=MagicMock(returncode=0, stdout="abc1234\n"),
    )
    ref = CustomInstaller().install(
        "asap5",
        source_url="https://github.com/The-OpenROAD-Project-Attic/ASAP5",
        pdk_root=tmp_path,
    )
    assert ref == "abc1234"
    cmd = mock_sub.call_args.args[0]
    assert "rev-parse" in cmd and "--short" in cmd
