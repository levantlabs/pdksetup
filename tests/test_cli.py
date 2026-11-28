import dataclasses
import os

import pytest
from click.testing import CliRunner

from pdksetup.cli import main
from pdksetup.registry import REGISTRY_BY_NAME
from pdksetup.updater import UpdateResult


@pytest.fixture(autouse=True)
def _no_real_tool_version_probes(mocker):
    """Keep CLI tests hermetic: never run the host's real ngspice --version.

    Tests that exercise version checks patch tool_major_version themselves.
    """
    mocker.patch("pdksetup.cli.tool_major_version", return_value=None)


def test_help_exits_zero():
    result = CliRunner().invoke(main, ["--help"])
    assert result.exit_code == 0


def test_install_unknown_pdk_exits_nonzero():
    result = CliRunner().invoke(main, ["install", "notarealpdk"])
    assert result.exit_code != 0
    assert "Unknown PDK" in result.output


def test_status_shows_all_pdks(mocker, tmp_path):
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    result = CliRunner().invoke(main, ["status"])
    assert result.exit_code == 0
    for pdk in (
        "sky130",
        "gf180mcu",
        "ihp_sg13g2",
        "sky90fd",
        "icsprout55",
        "icps_minifab",
        "siepic_ebeam",
    ):
        assert pdk in result.output


def test_status_flags_experimental_pdks(mocker, tmp_path):
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    result = CliRunner().invoke(main, ["status"])
    assert "EXPERIMENTAL" in result.output


def test_status_single_pdk_filters(mocker, tmp_path):
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    result = CliRunner().invoke(main, ["status", "sky130"])
    assert result.exit_code == 0
    assert "sky130" in result.output
    assert "ihp_sg13g2" not in result.output


def test_status_unknown_pdk_errors(mocker, tmp_path):
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    result = CliRunner().invoke(main, ["status", "notreal"])
    assert result.exit_code != 0
    assert "Unknown PDK" in result.output


def test_config_show(mocker, tmp_path):
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    result = CliRunner().invoke(main, ["config", "show"])
    assert result.exit_code == 0
    assert "pdk_root" in result.output


def test_config_set(mocker, tmp_path):
    mocker.patch("pdksetup.config.CONFIG_PATH", tmp_path / "config.toml")
    result = CliRunner().invoke(main, ["config", "set", "pdk_root", "/tmp/test"])
    assert result.exit_code == 0


def test_install_all_filters_experimental_when_flag_given(mocker, tmp_path):
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    mock_volare = mocker.patch("pdksetup.cli.VolareInstaller")
    mock_custom = mocker.patch("pdksetup.cli.CustomInstaller")
    mocker.patch("pdksetup.cli.State")

    mock_volare.return_value.install.return_value = "v1.0.0"
    mock_custom.return_value.install.return_value = "v1.0.0"

    result = CliRunner().invoke(main, ["install", "--all", "--skip-experimental"])
    assert result.exit_code == 0

    # Extract first-positional arg (pdk name) from each custom install call
    custom_names = [
        call.args[0]
        for call in mock_custom.return_value.install.call_args_list
        if call.args
    ]
    assert "sky90fd" not in custom_names
    assert "icsprout55" not in custom_names
    # ihp_sg13g2 (now a custom-strategy PDK) is fabricatable + non-experimental,
    # so it must be in the install set.
    assert "ihp_sg13g2" in custom_names

    volare_names = [
        call.args[0]
        for call in mock_volare.return_value.install.call_args_list
        if call.args
    ]
    assert "sky130" in volare_names
    assert "gf180mcu" in volare_names


def test_check_updates_shows_update_available(mocker, tmp_path):
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    mocker.patch("pdksetup.cli.State.is_installed", return_value=True)
    mocker.patch("pdksetup.cli.State.list_installed", return_value=["ihp_sg13g2"])
    mocker.patch(
        "pdksetup.cli.Updater.check",
        return_value=UpdateResult(
            pdk_name="ihp_sg13g2",
            installed="v0.1.0",
            latest="v0.2.0",
            update_available=True,
        ),
    )
    result = CliRunner().invoke(main, ["check-updates"])
    assert result.exit_code == 0
    assert "update available" in result.output.lower()


def test_config_set_unknown_key_errors(mocker, tmp_path):
    mocker.patch("pdksetup.config.CONFIG_PATH", tmp_path / "config.toml")
    result = CliRunner().invoke(main, ["config", "set", "bogus", "x"])
    assert result.exit_code != 0


def test_install_version_with_non_volare_errors(mocker, tmp_path):
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    result = CliRunner().invoke(
        main, ["install", "ihp_sg13g2", "--version", "v0.2.0"]
    )
    assert result.exit_code != 0
    assert "--version only supported for volare" in result.output


def test_install_prints_runtime_tools_on_success(mocker, tmp_path):
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    mock_custom = mocker.patch("pdksetup.cli.CustomInstaller")
    mock_custom.return_value.install.return_value = "v0.2.0"
    mocker.patch("pdksetup.cli.State")

    result = CliRunner().invoke(main, ["install", "ihp_sg13g2"])
    assert result.exit_code == 0
    # Runtime tools for IHP include klayout and ngspice
    assert "klayout" in result.output
    assert "ngspice" in result.output
    assert "Runtime tools" in result.output


def test_install_marks_runtime_tool_present(mocker, tmp_path):
    """When shutil.which finds the tool, output shows ✓ and the path."""
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    mock_custom = mocker.patch("pdksetup.cli.CustomInstaller")
    mock_custom.return_value.install.return_value = "v0.2.0"
    mocker.patch("pdksetup.cli.State")
    # Pretend every tool is present at a fake path
    mocker.patch(
        "pdksetup.cli.check_runtime_tools",
        side_effect=lambda tools: [(t, f"/usr/bin/{t}") for t in tools],
    )

    result = CliRunner().invoke(main, ["install", "ihp_sg13g2"])
    assert result.exit_code == 0
    assert "✓" in result.output
    assert "/usr/bin/ngspice" in result.output
    assert "not found" not in result.output


def test_install_marks_runtime_tool_missing_with_hint(mocker, tmp_path):
    """When a tool isn't on PATH, output shows ✗ and an install hint."""
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    mock_custom = mocker.patch("pdksetup.cli.CustomInstaller")
    mock_custom.return_value.install.return_value = "v0.2.0"
    mocker.patch("pdksetup.cli.State")
    # Pretend no runtime tools are installed
    mocker.patch(
        "pdksetup.cli.check_runtime_tools",
        side_effect=lambda tools: [(t, None) for t in tools],
    )

    result = CliRunner().invoke(main, ["install", "ihp_sg13g2"])
    assert result.exit_code == 0
    assert "✗" in result.output
    assert "not found" in result.output
    # ngspice has a hint in RUNTIME_TOOL_HINTS
    assert "apt install ngspice" in result.output
    # User-facing disclaimer that missing tools don't block install
    assert "don't block the install" in result.output


def test_install_ihp_prints_osdi_guidance(mocker, tmp_path):
    """After installing IHP, the user is told ngspice needs compiled OSDI models."""
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    mock_custom = mocker.patch("pdksetup.cli.CustomInstaller")
    mock_custom.return_value.install.return_value = "v0.3.0"
    mocker.patch("pdksetup.cli.State")

    result = CliRunner().invoke(main, ["install", "ihp_sg13g2"])
    assert result.exit_code == 0
    assert "OSDI" in result.output
    assert "openvaf-compile-va.sh" in result.output
    # {dest} placeholder must be resolved to the actual install path
    assert str(tmp_path / "ihp_sg13g2") in result.output
    assert "{dest}" not in result.output


def test_install_non_ihp_pdk_prints_no_osdi_guidance(mocker, tmp_path):
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    mock_custom = mocker.patch("pdksetup.cli.CustomInstaller")
    mock_custom.return_value.install.return_value = "v1.0.0"
    mocker.patch("pdksetup.cli.State")

    result = CliRunner().invoke(main, ["install", "sky90fd"])
    assert result.exit_code == 0
    assert "OSDI" not in result.output


def _write_ihp_osdi_files(pdk_root):
    """Create the four .osdi files where the PDK's .spiceinit expects them."""
    osdi_dir = pdk_root / "ihp_sg13g2" / "ihp-sg13g2" / "libs.tech" / "ngspice" / "osdi"
    osdi_dir.mkdir(parents=True)
    for name in ("psp103", "psp103_nqs", "r3_cmc", "mosvar"):
        (osdi_dir / f"{name}.osdi").write_bytes(b"\x7fELF")
    return osdi_dir


def test_install_ihp_skips_osdi_guidance_when_already_compiled(mocker, tmp_path):
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    mock_custom = mocker.patch("pdksetup.cli.CustomInstaller")
    mock_custom.return_value.install.return_value = "v0.3.0"
    mocker.patch("pdksetup.cli.State")
    _write_ihp_osdi_files(tmp_path)

    result = CliRunner().invoke(main, ["install", "ihp_sg13g2"])
    assert result.exit_code == 0
    assert "openvaf-compile-va.sh" not in result.output
    assert "OSDI models: compiled" in result.output


def test_status_flags_ihp_osdi_missing(mocker, tmp_path):
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    mock_state = mocker.patch("pdksetup.cli.State").return_value
    mock_state.is_installed.side_effect = lambda name: name == "ihp_sg13g2"
    mock_state.get_version.return_value = "v0.3.0"
    mock_state.get_commit.return_value = None

    result = CliRunner().invoke(main, ["status", "ihp_sg13g2"])
    assert result.exit_code == 0
    assert "OSDI models: MISSING" in result.output


def test_status_flags_ihp_osdi_compiled(mocker, tmp_path):
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    mock_state = mocker.patch("pdksetup.cli.State").return_value
    mock_state.is_installed.side_effect = lambda name: name == "ihp_sg13g2"
    mock_state.get_version.return_value = "v0.3.0"
    mock_state.get_commit.return_value = None
    _write_ihp_osdi_files(tmp_path)
    os.symlink("ihp_sg13g2/ihp-sg13g2", tmp_path / "ihp-sg13g2")

    result = CliRunner().invoke(main, ["status", "ihp_sg13g2"])
    assert result.exit_code == 0
    assert "OSDI models: compiled" in result.output
    assert "MISSING" not in result.output


def _write_ihp_va_sources(pdk_root, mtime):
    """Create a Verilog-A source tree with every file set to `mtime`."""
    va_dir = pdk_root / "ihp_sg13g2" / "ihp-sg13g2" / "libs.tech" / "verilog-a"
    (va_dir / "psp103").mkdir(parents=True)
    for rel in ("psp103/psp103.va", "openvaf-compile-va.sh"):
        f = va_dir / rel
        f.write_text("// source")
        os.utime(f, (mtime, mtime))
    return va_dir


def _mock_installed_ihp(mocker, tmp_path):
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    mock_state = mocker.patch("pdksetup.cli.State").return_value
    mock_state.is_installed.side_effect = lambda name: name == "ihp_sg13g2"
    mock_state.get_version.return_value = "v0.3.0"
    mock_state.get_commit.return_value = None


def test_status_flags_ihp_osdi_stale_when_sources_newer(mocker, tmp_path):
    _mock_installed_ihp(mocker, tmp_path)
    osdi_dir = _write_ihp_osdi_files(tmp_path)
    os.symlink("ihp_sg13g2/ihp-sg13g2", tmp_path / "ihp-sg13g2")
    compiled_at = os.stat(osdi_dir / "psp103.osdi").st_mtime
    _write_ihp_va_sources(tmp_path, mtime=compiled_at + 3600)

    result = CliRunner().invoke(main, ["status", "ihp_sg13g2"])
    assert result.exit_code == 0
    assert "OSDI models: STALE" in result.output
    assert "MISSING" not in result.output


def test_status_flags_ihp_osdi_compiled_when_sources_older(mocker, tmp_path):
    _mock_installed_ihp(mocker, tmp_path)
    osdi_dir = _write_ihp_osdi_files(tmp_path)
    os.symlink("ihp_sg13g2/ihp-sg13g2", tmp_path / "ihp-sg13g2")
    compiled_at = os.stat(osdi_dir / "psp103.osdi").st_mtime
    _write_ihp_va_sources(tmp_path, mtime=compiled_at - 3600)

    result = CliRunner().invoke(main, ["status", "ihp_sg13g2"])
    assert result.exit_code == 0
    assert "OSDI models: compiled" in result.output
    assert "STALE" not in result.output


def test_install_ihp_reprints_guidance_when_osdi_stale(mocker, tmp_path):
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    mock_custom = mocker.patch("pdksetup.cli.CustomInstaller")
    mock_custom.return_value.install.return_value = "v0.3.0"
    mocker.patch("pdksetup.cli.State")
    osdi_dir = _write_ihp_osdi_files(tmp_path)
    compiled_at = os.stat(osdi_dir / "psp103.osdi").st_mtime
    _write_ihp_va_sources(tmp_path, mtime=compiled_at + 3600)

    result = CliRunner().invoke(main, ["install", "ihp_sg13g2"])
    assert result.exit_code == 0
    assert "older than" in result.output  # stale-specific lead-in
    assert "openvaf-compile-va.sh" in result.output


def _mock_ihp_install(mocker, tmp_path):
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    mock_custom = mocker.patch("pdksetup.cli.CustomInstaller")
    mock_custom.return_value.install.return_value = "v0.3.0"
    mocker.patch("pdksetup.cli.State")


def test_install_ihp_creates_upstream_layout_symlink(mocker, tmp_path):
    _mock_ihp_install(mocker, tmp_path)
    (tmp_path / "ihp_sg13g2" / "ihp-sg13g2").mkdir(parents=True)

    result = CliRunner().invoke(main, ["install", "ihp_sg13g2"])
    assert result.exit_code == 0
    link = tmp_path / "ihp-sg13g2"
    assert link.is_symlink()
    assert os.readlink(link) == "ihp_sg13g2/ihp-sg13g2"  # relative, root relocatable
    assert link.resolve() == (tmp_path / "ihp_sg13g2" / "ihp-sg13g2").resolve()


def test_install_ihp_link_creation_is_idempotent(mocker, tmp_path):
    _mock_ihp_install(mocker, tmp_path)
    (tmp_path / "ihp_sg13g2" / "ihp-sg13g2").mkdir(parents=True)

    for _ in range(2):
        result = CliRunner().invoke(main, ["install", "ihp_sg13g2"])
        assert result.exit_code == 0
    assert os.readlink(tmp_path / "ihp-sg13g2") == "ihp_sg13g2/ihp-sg13g2"


def test_install_ihp_repairs_wrong_symlink(mocker, tmp_path):
    _mock_ihp_install(mocker, tmp_path)
    (tmp_path / "ihp_sg13g2" / "ihp-sg13g2").mkdir(parents=True)
    os.symlink("somewhere/else", tmp_path / "ihp-sg13g2")

    result = CliRunner().invoke(main, ["install", "ihp_sg13g2"])
    assert result.exit_code == 0
    assert os.readlink(tmp_path / "ihp-sg13g2") == "ihp_sg13g2/ihp-sg13g2"


def test_install_ihp_leaves_real_directory_untouched(mocker, tmp_path):
    """A real (non-symlink) dir at the link path is never clobbered."""
    _mock_ihp_install(mocker, tmp_path)
    collision = tmp_path / "ihp-sg13g2"
    collision.mkdir()
    (collision / "keep.txt").write_text("user data")

    result = CliRunner().invoke(main, ["install", "ihp_sg13g2"])
    assert result.exit_code == 0
    assert not collision.is_symlink()
    assert (collision / "keep.txt").read_text() == "user data"
    assert "Warning" in result.output


def test_status_flags_missing_upstream_link(mocker, tmp_path):
    _mock_installed_ihp(mocker, tmp_path)

    result = CliRunner().invoke(main, ["status", "ihp_sg13g2"])
    assert result.exit_code == 0
    assert "ihp-sg13g2 link: MISSING" in result.output


def test_status_quiet_when_upstream_link_ok(mocker, tmp_path):
    _mock_installed_ihp(mocker, tmp_path)
    (tmp_path / "ihp_sg13g2" / "ihp-sg13g2").mkdir(parents=True)
    os.symlink("ihp_sg13g2/ihp-sg13g2", tmp_path / "ihp-sg13g2")

    result = CliRunner().invoke(main, ["status", "ihp_sg13g2"])
    assert result.exit_code == 0
    assert "link" not in result.output


def test_install_ihp_note_covers_spiceinit_setup(mocker, tmp_path):
    _mock_ihp_install(mocker, tmp_path)

    result = CliRunner().invoke(main, ["install", "ihp_sg13g2"])
    assert result.exit_code == 0
    assert ".spiceinit" in result.output
    assert "PDK=ihp-sg13g2" in result.output
    # {root} placeholder resolves to the shared pdk_root, not the clone dir
    assert f"PDK_ROOT={tmp_path}" in result.output
    assert "{root}" not in result.output


def test_stale_lead_in_survives_missing_label(mocker, tmp_path):
    """A labelless entry must fall back to generic wording, never print 'None'."""
    entry = dataclasses.replace(
        REGISTRY_BY_NAME["ihp_sg13g2"], post_install_label=None
    )
    mocker.patch.dict("pdksetup.cli.REGISTRY_BY_NAME", {"ihp_sg13g2": entry})
    _mock_ihp_install(mocker, tmp_path)
    osdi_dir = _write_ihp_osdi_files(tmp_path)
    compiled_at = os.stat(osdi_dir / "psp103.osdi").st_mtime
    _write_ihp_va_sources(tmp_path, mtime=compiled_at + 3600)

    result = CliRunner().invoke(main, ["install", "ihp_sg13g2"])
    assert result.exit_code == 0
    assert "None" not in result.output
    assert "older than" in result.output


def test_stale_lead_in_wording_is_not_ihp_specific(mocker, tmp_path):
    """Generic mechanism must not mention Verilog-A — that's the note's job."""
    _mock_ihp_install(mocker, tmp_path)
    osdi_dir = _write_ihp_osdi_files(tmp_path)
    compiled_at = os.stat(osdi_dir / "psp103.osdi").st_mtime
    _write_ihp_va_sources(tmp_path, mtime=compiled_at + 3600)

    result = CliRunner().invoke(main, ["install", "ihp_sg13g2"])
    assert result.exit_code == 0
    lead_in = result.output.split("ngspice simulation")[0]  # before the note body
    assert "Verilog-A" not in lead_in
    assert "sources they were built from" in lead_in


def _mock_check_updates_ihp(mocker, tmp_path, *, update_available):
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    mocker.patch("pdksetup.cli.State.is_installed", return_value=True)
    mocker.patch("pdksetup.cli.State.list_installed", return_value=["ihp_sg13g2"])
    mocker.patch(
        "pdksetup.cli.Updater.check",
        return_value=UpdateResult(
            pdk_name="ihp_sg13g2",
            installed="v0.3.0",
            latest="v0.4.0" if update_available else "v0.3.0",
            update_available=update_available,
        ),
    )


def test_check_updates_shows_osdi_missing(mocker, tmp_path):
    _mock_check_updates_ihp(mocker, tmp_path, update_available=False)

    result = CliRunner().invoke(main, ["check-updates"])
    assert result.exit_code == 0
    assert "OSDI models: MISSING" in result.output


def test_check_updates_warns_recompile_before_updating(mocker, tmp_path):
    """Compiled models + available update → warn the pull may stale them."""
    _mock_check_updates_ihp(mocker, tmp_path, update_available=True)
    _write_ihp_osdi_files(tmp_path)
    os.symlink("ihp_sg13g2/ihp-sg13g2", tmp_path / "ihp-sg13g2")

    result = CliRunner().invoke(main, ["check-updates"])
    assert result.exit_code == 0
    assert "OSDI models: compiled" in result.output
    assert "recompile" in result.output.lower()


def test_check_updates_no_recompile_warning_when_up_to_date(mocker, tmp_path):
    _mock_check_updates_ihp(mocker, tmp_path, update_available=False)
    _write_ihp_osdi_files(tmp_path)
    os.symlink("ihp_sg13g2/ihp-sg13g2", tmp_path / "ihp-sg13g2")

    result = CliRunner().invoke(main, ["check-updates"])
    assert result.exit_code == 0
    assert "recompile" not in result.output.lower()


def _mock_openvaf_present(mocker):
    mocker.patch("pdksetup.cli._find_build_tool", return_value="openvaf-r")


def test_install_ihp_autocompiles_when_openvaf_present(mocker, tmp_path):
    _mock_ihp_install(mocker, tmp_path)
    _mock_openvaf_present(mocker)

    def fake_build(cmd, **kwargs):
        _write_ihp_osdi_files(tmp_path)
        return mocker.Mock(returncode=0)

    mock_run = mocker.patch("pdksetup.cli.subprocess.run", side_effect=fake_build)

    result = CliRunner().invoke(main, ["install", "ihp_sg13g2"])
    assert result.exit_code == 0
    cmd, kwargs = mock_run.call_args[0][0], mock_run.call_args[1]
    assert cmd == ["bash", "openvaf-compile-va.sh"]
    assert kwargs["cwd"] == (
        tmp_path / "ihp_sg13g2" / "ihp-sg13g2" / "libs.tech" / "verilog-a"
    )
    assert "Compiling OSDI models" in result.output
    assert "OSDI models: compiled" in result.output
    assert "Install OpenVAF-Reloaded" not in result.output  # note suppressed


def test_install_ihp_no_autocompile_without_compiler(mocker, tmp_path):
    _mock_ihp_install(mocker, tmp_path)
    mocker.patch("pdksetup.cli._find_build_tool", return_value=None)
    mock_run = mocker.patch("pdksetup.cli.subprocess.run")

    result = CliRunner().invoke(main, ["install", "ihp_sg13g2"])
    assert result.exit_code == 0
    mock_run.assert_not_called()
    assert "Install OpenVAF-Reloaded" in result.output


def test_install_ihp_build_failure_warns_and_shows_note(mocker, tmp_path):
    _mock_ihp_install(mocker, tmp_path)
    _mock_openvaf_present(mocker)
    mocker.patch(
        "pdksetup.cli.subprocess.run",
        return_value=mocker.Mock(returncode=1),
    )

    result = CliRunner().invoke(main, ["install", "ihp_sg13g2"])
    assert result.exit_code == 0  # compile failure never blocks the install
    assert "Warning" in result.output
    assert "Install OpenVAF-Reloaded" in result.output


def test_install_ihp_build_tool_missing_at_exec_warns(mocker, tmp_path):
    """bash absent (e.g. Windows): FileNotFoundError → warn, note, exit 0."""
    _mock_ihp_install(mocker, tmp_path)
    _mock_openvaf_present(mocker)
    mocker.patch("pdksetup.cli.subprocess.run", side_effect=FileNotFoundError("bash"))

    result = CliRunner().invoke(main, ["install", "ihp_sg13g2"])
    assert result.exit_code == 0
    assert "Warning" in result.output
    assert "Install OpenVAF-Reloaded" in result.output


def test_install_ihp_recompiles_stale_models(mocker, tmp_path):
    _mock_ihp_install(mocker, tmp_path)
    _mock_openvaf_present(mocker)
    osdi_dir = _write_ihp_osdi_files(tmp_path)
    compiled_at = os.stat(osdi_dir / "psp103.osdi").st_mtime
    _write_ihp_va_sources(tmp_path, mtime=compiled_at + 3600)

    def fake_rebuild(cmd, **kwargs):
        for f in osdi_dir.iterdir():
            os.utime(f, (compiled_at + 7200, compiled_at + 7200))
        return mocker.Mock(returncode=0)

    mock_run = mocker.patch("pdksetup.cli.subprocess.run", side_effect=fake_rebuild)

    result = CliRunner().invoke(main, ["install", "ihp_sg13g2"])
    assert result.exit_code == 0
    mock_run.assert_called_once()
    assert "OSDI models: compiled" in result.output
    assert "older than" not in result.output  # staleness self-healed


def test_install_ihp_skips_build_when_models_fresh(mocker, tmp_path):
    _mock_ihp_install(mocker, tmp_path)
    _mock_openvaf_present(mocker)
    _write_ihp_osdi_files(tmp_path)
    mock_run = mocker.patch("pdksetup.cli.subprocess.run")

    result = CliRunner().invoke(main, ["install", "ihp_sg13g2"])
    assert result.exit_code == 0
    mock_run.assert_not_called()
    assert "OSDI models: compiled" in result.output


def test_install_ihp_prints_sim_setup_once_compiled(mocker, tmp_path):
    """After a successful compile, the short env/.spiceinit hint appears."""
    _mock_ihp_install(mocker, tmp_path)
    _write_ihp_osdi_files(tmp_path)

    result = CliRunner().invoke(main, ["install", "ihp_sg13g2"])
    assert result.exit_code == 0
    assert ".spiceinit" in result.output
    assert "PDK=ihp-sg13g2" in result.output
    assert "{root}" not in result.output


def _real_ihp_install_at(mocker, tmp_path):
    """Config mocked to tmp_path; State/dirs are real so uninstall can act."""
    from pdksetup.state import State as RealState

    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    (tmp_path / "ihp_sg13g2" / "ihp-sg13g2").mkdir(parents=True)
    os.symlink("ihp_sg13g2/ihp-sg13g2", tmp_path / "ihp-sg13g2")
    RealState(tmp_path).record("ihp_sg13g2", version="v0.3.0")


def test_uninstall_removes_dir_links_and_state(mocker, tmp_path):
    from pdksetup.state import State as RealState

    _real_ihp_install_at(mocker, tmp_path)

    result = CliRunner().invoke(main, ["uninstall", "ihp_sg13g2", "--yes"])
    assert result.exit_code == 0
    assert not (tmp_path / "ihp_sg13g2").exists()
    assert not (tmp_path / "ihp-sg13g2").is_symlink()
    assert RealState(tmp_path).is_installed("ihp_sg13g2") is False
    assert "removed" in result.output.lower()


def test_uninstall_asks_for_confirmation(mocker, tmp_path):
    _real_ihp_install_at(mocker, tmp_path)

    result = CliRunner().invoke(main, ["uninstall", "ihp_sg13g2"], input="n\n")
    assert result.exit_code != 0  # aborted
    assert (tmp_path / "ihp_sg13g2").exists()  # nothing deleted


def test_uninstall_confirmation_yes_proceeds(mocker, tmp_path):
    _real_ihp_install_at(mocker, tmp_path)

    result = CliRunner().invoke(main, ["uninstall", "ihp_sg13g2"], input="y\n")
    assert result.exit_code == 0
    assert not (tmp_path / "ihp_sg13g2").exists()


def test_uninstall_unknown_pdk_errors(mocker, tmp_path):
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    result = CliRunner().invoke(main, ["uninstall", "notreal", "--yes"])
    assert result.exit_code != 0
    assert "Unknown PDK" in result.output


def test_uninstall_not_installed_is_graceful(mocker, tmp_path):
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    result = CliRunner().invoke(main, ["uninstall", "ihp_sg13g2", "--yes"])
    assert result.exit_code == 0
    assert "not installed" in result.output.lower()


def test_uninstall_refuses_volare_pdks(mocker, tmp_path):
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    result = CliRunner().invoke(main, ["uninstall", "sky130", "--yes"])
    assert result.exit_code != 0
    assert "volare" in result.output.lower()


def test_uninstall_leaves_non_symlink_link_path_alone(mocker, tmp_path):
    """If the link path is a real directory (user data), never delete it."""
    from pdksetup.state import State as RealState

    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    (tmp_path / "ihp_sg13g2").mkdir()
    collision = tmp_path / "ihp-sg13g2"
    collision.mkdir()
    (collision / "keep.txt").write_text("user data")
    RealState(tmp_path).record("ihp_sg13g2", version="v0.3.0")

    result = CliRunner().invoke(main, ["uninstall", "ihp_sg13g2", "--yes"])
    assert result.exit_code == 0
    assert (collision / "keep.txt").read_text() == "user data"


def test_status_no_osdi_flag_when_ihp_not_installed(mocker, tmp_path):
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    mock_state = mocker.patch("pdksetup.cli.State").return_value
    mock_state.is_installed.return_value = False
    mock_state.get_version.return_value = None
    mock_state.get_commit.return_value = None

    result = CliRunner().invoke(main, ["status", "ihp_sg13g2"])
    assert result.exit_code == 0
    assert "OSDI" not in result.output


def test_check_updates_not_installed_pdk_shows_not_installed(mocker, tmp_path):
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    # Don't mark anything installed
    mocker.patch("pdksetup.cli.State.is_installed", return_value=False)
    check_spy = mocker.patch("pdksetup.cli.Updater.check")

    result = CliRunner().invoke(main, ["check-updates", "sky130"])
    assert result.exit_code == 0
    assert "not installed" in result.output
    check_spy.assert_not_called()


def test_install_all_excludes_simulation_by_default(mocker, tmp_path):
    """`pdk install --all` must NOT install simulation-only PDKs without --include-simulation."""
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    mock_volare = mocker.patch("pdksetup.cli.VolareInstaller")
    mock_custom = mocker.patch("pdksetup.cli.CustomInstaller")
    mocker.patch("pdksetup.cli.State")
    mock_volare.return_value.install.return_value = "v"
    mock_custom.return_value.install.return_value = "sha"

    result = CliRunner().invoke(main, ["install", "--all"])
    assert result.exit_code == 0, result.output
    installed_custom = [
        c.args[0] for c in mock_custom.return_value.install.call_args_list
    ]
    assert "asap7" not in installed_custom
    assert "asap5" not in installed_custom
    assert "freepdk45" not in installed_custom
    # fabricatable customs still go through
    assert "icps_minifab" in installed_custom


def test_install_all_with_include_simulation_includes_sim_pdks(mocker, tmp_path):
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    mocker.patch("pdksetup.cli.VolareInstaller")
    mock_custom = mocker.patch("pdksetup.cli.CustomInstaller")
    mock_iic = mocker.patch("pdksetup.cli.IICRecipeInstaller")
    mocker.patch("pdksetup.cli.State")
    mock_custom.return_value.install.return_value = "sha"
    mock_iic.return_value.install.return_value = ("46c9966b", "fp")

    result = CliRunner().invoke(main, ["install", "--all", "--include-simulation"])
    assert result.exit_code == 0, result.output
    installed_custom = [
        c.args[0] for c in mock_custom.return_value.install.call_args_list
    ]
    installed_iic = [c.args[0] for c in mock_iic.return_value.install.call_args_list]
    assert "asap7" in installed_iic
    assert "asap5" in installed_custom
    assert "freepdk45" in installed_custom


def test_status_flags_simulation_pdks(mocker, tmp_path):
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    result = CliRunner().invoke(main, ["status"])
    assert result.exit_code == 0, result.output
    assert "SIMULATION" in result.output
    assert "asap7" in result.output


def test_install_single_simulation_pdk_works_without_flag(mocker, tmp_path):
    """`pdk install asap5` (single arg) should work — the flag only gates --all."""
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    mock_custom = mocker.patch("pdksetup.cli.CustomInstaller")
    mocker.patch("pdksetup.cli.State")
    mock_custom.return_value.install.return_value = "sha"
    result = CliRunner().invoke(main, ["install", "asap5"])
    assert result.exit_code == 0, result.output
    assert mock_custom.return_value.install.called


def test_here_flag_uses_cwd_as_pdk_root(monkeypatch, tmp_path):
    """--here should install into the current working directory."""
    monkeypatch.delenv("PDK_ROOT", raising=False)
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(main, ["status", "--here"])
    assert result.exit_code == 0, result.output
    assert f"Scanning: {tmp_path}" in result.output


def test_here_flag_overrides_pdk_root_flag(monkeypatch, tmp_path):
    """--here should take precedence over --pdk-root /elsewhere."""
    monkeypatch.delenv("PDK_ROOT", raising=False)
    monkeypatch.chdir(tmp_path)
    result = CliRunner().invoke(
        main, ["status", "--pdk-root", "/tmp/somewhere_else", "--here"]
    )
    assert result.exit_code == 0, result.output
    assert f"Scanning: {tmp_path}" in result.output
    assert "somewhere_else" not in result.output


def test_status_prints_scanning_header(mocker, tmp_path):
    """status should show which pdk_root it's reading from."""
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    result = CliRunner().invoke(main, ["status"])
    assert result.exit_code == 0
    assert "Scanning:" in result.output
    assert str(tmp_path) in result.output


def test_status_hints_when_nothing_installed(mocker, tmp_path):
    """When no PDKs are installed at the resolved root, show re-point hints."""
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    result = CliRunner().invoke(main, ["status"])
    assert result.exit_code == 0
    assert "No installs recorded" in result.output
    assert "--pdk-root" in result.output
    assert "PDK_ROOT=" in result.output


def test_check_updates_prints_scanning_header(mocker, tmp_path):
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )
    result = CliRunner().invoke(main, ["check-updates"])
    assert result.exit_code == 0
    assert "Scanning:" in result.output
    assert str(tmp_path) in result.output


def test_config_flag_uses_custom_config_path_for_set(tmp_path):
    """`pdk config set --config PATH` must write to PATH, not to ~/.config."""
    custom = tmp_path / "custom.toml"
    result = CliRunner().invoke(
        main,
        ["config", "set", "pdk_root", "/opt/demo", "--config", str(custom)],
    )
    assert result.exit_code == 0, result.output
    assert custom.exists()
    assert "/opt/demo" in custom.read_text()
    assert str(custom) in result.output  # echoed in the success message


def test_config_flag_uses_custom_config_path_for_show(tmp_path, monkeypatch):
    """`pdk config show --config PATH` must read PATH."""
    custom = tmp_path / "custom.toml"
    custom.write_text('[pdksetup]\npdk_root = "/from/custom"\n')
    # Strip env so only the config file drives the result
    monkeypatch.delenv("PDK_ROOT", raising=False)
    monkeypatch.delenv("VOLARE_ROOT", raising=False)

    result = CliRunner().invoke(main, ["config", "show", "--config", str(custom)])
    assert result.exit_code == 0, result.output
    assert "/from/custom" in result.output
    assert str(custom) in result.output  # "config file = ..." line


def test_config_flag_is_honored_before_subcommand_too(tmp_path, monkeypatch):
    """`pdk --config PATH config show` (group placement) must also work."""
    custom = tmp_path / "custom.toml"
    custom.write_text('[pdksetup]\npdk_root = "/from/group"\n')
    monkeypatch.delenv("PDK_ROOT", raising=False)

    result = CliRunner().invoke(main, ["--config", str(custom), "config", "show"])
    assert result.exit_code == 0, result.output
    assert "/from/group" in result.output


def test_pdk_root_accepted_after_subcommand(tmp_path):
    """--pdk-root must work when placed after the subcommand, not just before."""
    custom_root = tmp_path / "after"
    result = CliRunner().invoke(
        main, ["config", "show", "--pdk-root", str(custom_root)]
    )
    assert result.exit_code == 0, result.output
    assert str(custom_root) in result.output


def test_pdk_root_accepted_before_subcommand(tmp_path):
    """--pdk-root must keep working in the original group-level position."""
    custom_root = tmp_path / "before"
    result = CliRunner().invoke(
        main, ["--pdk-root", str(custom_root), "config", "show"]
    )
    assert result.exit_code == 0, result.output
    assert str(custom_root) in result.output


def test_pdk_root_on_subcommand_wins_over_group(tmp_path):
    """When given in both places, the subcommand value wins."""
    group_root = tmp_path / "group"
    sub_root = tmp_path / "sub"
    result = CliRunner().invoke(
        main,
        [
            "--pdk-root", str(group_root),
            "config", "show",
            "--pdk-root", str(sub_root),
        ],
    )
    assert result.exit_code == 0, result.output
    assert str(sub_root) in result.output
    assert str(group_root) not in result.output


# --- asap7 via the IIC-OSIC-TOOLS recipe ------------------------------------


def _cfg(mocker, tmp_path):
    mocker.patch(
        "pdksetup.cli.Config.load",
        return_value=mocker.Mock(pdk_root=tmp_path, volare_root=tmp_path / ".volare"),
    )


def test_install_asap7_records_commit_and_fingerprint(mocker, tmp_path):
    _cfg(mocker, tmp_path)
    mock_iic = mocker.patch("pdksetup.cli.IICRecipeInstaller")
    mock_iic.return_value.install.return_value = ("46c9966b", "fp123")
    mock_state = mocker.patch("pdksetup.cli.State").return_value

    result = CliRunner().invoke(main, ["install", "asap7"])

    assert result.exit_code == 0, result.output
    kwargs = mock_iic.return_value.install.call_args.kwargs
    assert kwargs["version"] is None
    assert "libs.tech/ngspice/osdi/bsimcmg.osdi" in kwargs["artifacts"]
    mock_state.record.assert_called_with(
        "asap7", version=None, commit="46c9966b", fingerprint="fp123"
    )


def test_install_asap7_accepts_version_for_iic_commit(mocker, tmp_path):
    _cfg(mocker, tmp_path)
    mock_iic = mocker.patch("pdksetup.cli.IICRecipeInstaller")
    mock_iic.return_value.install.return_value = ("abc12345", "fp")
    mocker.patch("pdksetup.cli.State")

    result = CliRunner().invoke(main, ["install", "asap7", "--version", "next_release"])

    assert result.exit_code == 0, result.output
    assert mock_iic.return_value.install.call_args.kwargs["version"] == "next_release"


def test_install_asap7_prereq_failure_is_reported_and_exits_nonzero(mocker, tmp_path):
    from pdksetup.installers.iic import RecipeError

    _cfg(mocker, tmp_path)
    mock_iic = mocker.patch("pdksetup.cli.IICRecipeInstaller")
    mock_iic.return_value.install.side_effect = RecipeError(
        "ASAP7 install prerequisites not met (nothing was changed):\n  - OpenVAF not found"
    )
    mocker.patch("pdksetup.cli.State")

    result = CliRunner().invoke(main, ["install", "asap7"])

    assert result.exit_code != 0
    assert "OpenVAF not found" in result.output
    assert "nothing was changed" in result.output


def test_runtime_tools_flag_ngspice_too_old(mocker, tmp_path):
    _cfg(mocker, tmp_path)
    mock_iic = mocker.patch("pdksetup.cli.IICRecipeInstaller")
    mock_iic.return_value.install.return_value = ("46c9966b", "fp")
    mocker.patch("pdksetup.cli.State")
    mocker.patch(
        "pdksetup.cli.check_runtime_tools",
        side_effect=lambda tools: [(t, f"/usr/bin/{t}") for t in tools],
    )
    mocker.patch("pdksetup.cli.tool_major_version", return_value=42)

    result = CliRunner().invoke(main, ["install", "asap7"])

    assert result.exit_code == 0, result.output
    assert "/usr/bin/ngspice is ngspice-42" in result.output
    assert "needs ≥ 44" in result.output
    # The distro hint ("apt install ngspice") is what got the old one; point
    # at the README's upgrade steps instead.
    assert "apt install ngspice" not in result.output
    assert "README" in result.output


def test_runtime_tools_show_ngspice_version_when_ok(mocker, tmp_path):
    _cfg(mocker, tmp_path)
    mock_iic = mocker.patch("pdksetup.cli.IICRecipeInstaller")
    mock_iic.return_value.install.return_value = ("46c9966b", "fp")
    mocker.patch("pdksetup.cli.State")
    mocker.patch(
        "pdksetup.cli.check_runtime_tools",
        side_effect=lambda tools: [(t, f"/usr/bin/{t}") for t in tools],
    )
    mocker.patch("pdksetup.cli.tool_major_version", return_value=47)

    result = CliRunner().invoke(main, ["install", "asap7"])

    assert "ngspice-47" in result.output
    assert "needs ≥" not in result.output


def test_runtime_tools_unknown_version_is_not_flagged(mocker, tmp_path):
    """If the version can't be read, don't claim it's too old."""
    _cfg(mocker, tmp_path)
    mock_iic = mocker.patch("pdksetup.cli.IICRecipeInstaller")
    mock_iic.return_value.install.return_value = ("46c9966b", "fp")
    mocker.patch("pdksetup.cli.State")
    mocker.patch(
        "pdksetup.cli.check_runtime_tools",
        side_effect=lambda tools: [(t, f"/usr/bin/{t}") for t in tools],
    )
    mocker.patch("pdksetup.cli.tool_major_version", return_value=None)

    result = CliRunner().invoke(main, ["install", "asap7"])

    assert "needs ≥" not in result.output


def _mock_check_updates_asap7(mocker, tmp_path, *, update_available):
    _cfg(mocker, tmp_path)
    mocker.patch("pdksetup.cli.State.is_installed", return_value=True)
    mocker.patch("pdksetup.cli.State.list_installed", return_value=["asap7"])
    mocker.patch(
        "pdksetup.cli.Updater.check",
        return_value=UpdateResult(
            pdk_name="asap7",
            installed="46c9966b",
            latest="99999999" if update_available else "46c9966b",
            update_available=update_available,
        ),
    )
    for rel in REGISTRY_BY_NAME["asap7"].post_install_artifacts:
        f = tmp_path / "asap7" / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("x")


def test_check_updates_asap7_names_the_command_that_takes_the_update(mocker, tmp_path):
    """A plain reinstall returns to the pin, so the hint must name --version."""
    _mock_check_updates_asap7(mocker, tmp_path, update_available=True)

    result = CliRunner().invoke(main, ["check-updates", "asap7"])

    assert result.exit_code == 0, result.output
    out = " ".join(result.output.split())
    assert "pdk install asap7 --version next_release" in out
    assert "46c9966b" in out  # the verified default, so users know what plain install gives
    assert "recompile" not in out.lower()  # an IIC reinstall rebuilds everything


def test_check_updates_asap7_up_to_date_prints_no_hint(mocker, tmp_path):
    _mock_check_updates_asap7(mocker, tmp_path, update_available=False)

    result = CliRunner().invoke(main, ["check-updates", "asap7"])

    assert "--version" not in result.output
