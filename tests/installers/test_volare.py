import pytest
from pathlib import Path
from pdksetup.installers.volare import VolareInstaller


def test_install_sky130_calls_volare(mocker, tmp_path):
    mock_run = mocker.patch("pdksetup.installers.volare.run")
    VolareInstaller().install("sky130", pdk_root=tmp_path, version="0.0.486")
    mock_run.assert_any_call(
        ["volare", "fetch", "--pdk", "sky130", "--pdk-root", str(tmp_path), "0.0.486"],
        check=True,
    )


def test_install_without_version_fetches_latest(mocker, tmp_path):
    mock_run = mocker.patch("pdksetup.installers.volare.run")
    mocker.patch(
        "pdksetup.installers.volare.VolareInstaller._latest_version",
        return_value="0.0.486",
    )
    VolareInstaller().install("sky130", pdk_root=tmp_path, version=None)
    mock_run.assert_any_call(
        ["volare", "fetch", "--pdk", "sky130", "--pdk-root", str(tmp_path), "0.0.486"],
        check=True,
    )


def test_list_versions_calls_volare_ls(mocker, tmp_path):
    mocker.patch(
        "pdksetup.installers.volare.subprocess.run",
        return_value=mocker.Mock(stdout="0.0.486\n0.0.485\n0.0.484\n"),
    )
    versions = VolareInstaller().list_versions("sky130", pdk_root=tmp_path)
    assert "0.0.486" in versions
