import subprocess
import pytest
from pdksetup.installers.base import (
    check_deps,
    check_runtime_tools,
    temp_install_dir,
    DepCheckResult,
    RUNTIME_TOOL_HINTS,
)


def test_check_deps_all_present(mocker):
    mocker.patch("shutil.which", return_value="/usr/bin/git")
    result = check_deps(required=["git"], optional=["ngspice"])
    assert result.ok is True
    assert result.missing_required == []


def test_check_deps_missing_required(mocker):
    mocker.patch("shutil.which", side_effect=lambda x: None if x == "git" else "/usr/bin/x")
    result = check_deps(required=["git", "python3"], optional=[])
    assert result.ok is False
    assert "git" in result.missing_required


def test_check_deps_missing_optional_does_not_fail(mocker):
    mocker.patch("shutil.which", side_effect=lambda x: None if x == "ngspice" else "/usr/bin/x")
    result = check_deps(required=["git"], optional=["ngspice"])
    assert result.ok is True
    assert "ngspice" in result.missing_optional


def test_temp_install_dir_cleans_up_on_exception(tmp_path):
    try:
        with temp_install_dir(tmp_path) as d:
            (d / "partial_file").touch()
            raise RuntimeError("simulated failure")
    except RuntimeError:
        pass
    assert not (tmp_path / "partial_file").exists()


def test_temp_install_dir_does_not_clean_up_on_success(tmp_path):
    with temp_install_dir(tmp_path) as d:
        (d / "result_file").touch()
    assert (tmp_path / "result_file").exists()


def test_temp_install_dir_creates_parent_if_missing(tmp_path):
    """Fresh install into a PDK_ROOT that doesn't exist yet must work.

    Regression: mkdtemp(dir=target.parent) raised FileNotFoundError when
    target.parent didn't exist, breaking IHP/Custom installs on a brand-new
    PDK_ROOT (e.g. default ~/.pdk on a first-time user).
    """
    fresh_root = tmp_path / "fresh_pdk_root"
    target = fresh_root / "some_pdk"
    assert not fresh_root.exists()

    with temp_install_dir(target) as d:
        (d / "f.txt").touch()

    assert (target / "f.txt").exists()


def test_check_runtime_tools_returns_path_when_found(mocker):
    mocker.patch(
        "shutil.which",
        side_effect=lambda t: f"/usr/bin/{t}" if t in ("ngspice", "klayout") else None,
    )
    results = check_runtime_tools(("ngspice", "klayout", "nonexistent"))
    assert results == [
        ("ngspice", "/usr/bin/ngspice"),
        ("klayout", "/usr/bin/klayout"),
        ("nonexistent", None),
    ]


def test_check_runtime_tools_empty_input():
    assert check_runtime_tools(()) == []


def test_runtime_tool_hints_covers_common_tools():
    """Every tool name in the registry should have an install hint."""
    from pdksetup.registry import REGISTRY
    all_tools = {t for p in REGISTRY for t in p.runtime_tools}
    missing_hints = all_tools - RUNTIME_TOOL_HINTS.keys()
    assert not missing_hints, (
        f"Runtime tools used in registry with no install hint: {missing_hints}"
    )


def test_tool_major_version_parses_ngspice(mocker):
    from pdksetup.installers.base import tool_major_version

    mocker.patch(
        "pdksetup.installers.base.subprocess.run",
        return_value=subprocess.CompletedProcess(
            [], 0, stdout="******\n** ngspice-47 : Circuit level simulation program\n", stderr=""
        ),
    )
    assert tool_major_version("ngspice", "/usr/bin/ngspice") == 47


def test_tool_major_version_unknown_tool_is_none():
    from pdksetup.installers.base import tool_major_version

    assert tool_major_version("klayout", "/usr/bin/klayout") is None


def test_tool_major_version_unparseable_or_broken_is_none(mocker):
    from pdksetup.installers.base import tool_major_version

    mocker.patch("pdksetup.installers.base.subprocess.run", side_effect=OSError("boom"))
    assert tool_major_version("ngspice", "/usr/bin/ngspice") is None
