from pdksetup.registry import REGISTRY, PDKEntry


FABRICATABLE = {
    "sky130", "gf180mcu", "ihp_sg13g2",
    "sky90fd", "icsprout55", "icps_minifab", "siepic_ebeam",
}
SIMULATION_ONLY = {"asap7", "freepdk45"}


def test_registry_has_all_fabricatable_pdks():
    names = {p.name for p in REGISTRY if p.fabricatable}
    assert names == FABRICATABLE


def test_registry_has_all_simulation_pdks():
    names = {p.name for p in REGISTRY if not p.fabricatable}
    assert names == SIMULATION_ONLY


def test_simulation_pdks_are_flagged_not_fabricatable():
    by_name = {p.name: p for p in REGISTRY}
    for name in SIMULATION_ONLY:
        assert by_name[name].fabricatable is False, f"{name} must be flagged non-fabricatable"


def test_fabricatable_pdks_are_flagged_fabricatable():
    by_name = {p.name: p for p in REGISTRY}
    for name in FABRICATABLE:
        assert by_name[name].fabricatable is True, f"{name} must be fabricatable"

def test_experimental_pdks_are_flagged():
    by_name = {p.name: p for p in REGISTRY}
    assert by_name["sky90fd"].experimental is True
    assert by_name["icsprout55"].experimental is True

def test_stable_pdks_are_not_experimental():
    by_name = {p.name: p for p in REGISTRY}
    for name in ("sky130", "gf180mcu", "ihp_sg13g2", "icps_minifab", "siepic_ebeam"):
        assert by_name[name].experimental is False

def test_install_strategies():
    by_name = {p.name: p for p in REGISTRY}
    assert by_name["sky130"].install_strategy == "volare"
    assert by_name["gf180mcu"].install_strategy == "volare"
    for name in (
        "ihp_sg13g2",
        "sky90fd",
        "icsprout55",
        "icps_minifab",
        "siepic_ebeam",
        "freepdk45",
    ):
        assert by_name[name].install_strategy == "custom"

def test_all_entries_have_required_fields():
    for pdk in REGISTRY:
        assert pdk.name
        assert pdk.display_name
        assert pdk.node
        assert pdk.technology
        assert pdk.source_url.startswith("https://")
        assert pdk.license
        assert isinstance(pdk.runtime_tools, tuple)

def test_ihp_has_osdi_post_install_note():
    by_name = {p.name: p for p in REGISTRY}
    note = by_name["ihp_sg13g2"].post_install_note
    assert note is not None
    # Must tell the user what's needed, where to get it, and how to compile.
    assert "OSDI" in note
    assert "openvaf" in note.lower()
    assert "openvaf-compile-va.sh" in note
    assert "{dest}" in note  # placeholder for the resolved install path


def test_other_pdks_have_no_post_install_note():
    for pdk in REGISTRY:
        if pdk.name not in ("ihp_sg13g2", "asap7"):
            assert pdk.post_install_note is None, f"{pdk.name} unexpectedly has a note"


def test_ihp_declares_osdi_artifacts():
    by_name = {p.name: p for p in REGISTRY}
    ihp = by_name["ihp_sg13g2"]
    assert ihp.post_install_label == "OSDI models"
    # Relative paths under the install dir; must match what .spiceinit loads.
    expected = {
        "ihp-sg13g2/libs.tech/ngspice/osdi/psp103.osdi",
        "ihp-sg13g2/libs.tech/ngspice/osdi/psp103_nqs.osdi",
        "ihp-sg13g2/libs.tech/ngspice/osdi/r3_cmc.osdi",
        "ihp-sg13g2/libs.tech/ngspice/osdi/mosvar.osdi",
    }
    assert set(ihp.post_install_artifacts) == expected


def test_other_pdks_declare_no_artifacts():
    for pdk in REGISTRY:
        if pdk.name not in ("ihp_sg13g2", "asap7"):
            assert pdk.post_install_artifacts == ()


def test_ihp_declares_verilog_a_sources_for_staleness():
    by_name = {p.name: p for p in REGISTRY}
    assert by_name["ihp_sg13g2"].post_install_sources == (
        "ihp-sg13g2/libs.tech/verilog-a",
    )


def test_ihp_declares_upstream_layout_link():
    """Upstream tooling requires $PDK_ROOT/ihp-sg13g2 to exist directly."""
    by_name = {p.name: p for p in REGISTRY}
    assert by_name["ihp_sg13g2"].post_install_links == (
        ("ihp-sg13g2", "ihp_sg13g2/ihp-sg13g2"),
    )


def test_other_pdks_declare_no_links():
    for pdk in REGISTRY:
        if pdk.name != "ihp_sg13g2":
            assert pdk.post_install_links == ()


def test_ihp_declares_auto_build():
    by_name = {p.name: p for p in REGISTRY}
    ihp = by_name["ihp_sg13g2"]
    assert ihp.post_install_build_cmd == ("bash", "openvaf-compile-va.sh")
    assert ihp.post_install_build_cwd == "ihp-sg13g2/libs.tech/verilog-a"
    # Either compiler on PATH enables the build; openvaf-r preferred.
    assert ihp.post_install_build_requires == ("openvaf-r", "openvaf")


def test_ihp_note_gives_per_platform_openvaf_install_steps():
    by_name = {p.name: p for p in REGISTRY}
    note = by_name["ihp_sg13g2"].post_install_note
    # Official artifacts only: the project's own release binaries, all platforms.
    assert "https://github.com/OpenVAF/OpenVAF-Reloaded/releases" in note
    assert "linux-x86_64" in note
    assert "macos-aarch64" in note
    assert "macos-x86_64" in note
    assert "windows-x86_64-ucrt" in note
    # No third-party install channels (e.g. personal Homebrew taps).
    assert "robtaylor" not in note
    assert "brew" not in note
    # E2E-verified caveats: the archive must stay intact (bin/ + lib/), the
    # Linux binary needs the LLVM 21 runtime, and OSDI v0.4 needs ngspice 44+.
    assert "bin/openvaf-r" in note
    assert "libLLVM" in note
    assert "ngspice 44" in note
    # With auto-compile, re-running install is the documented path.
    assert "pdk install ihp_sg13g2" in note


def test_ihp_declares_sim_ready_note():
    by_name = {p.name: p for p in REGISTRY}
    ready = by_name["ihp_sg13g2"].post_install_ready_note
    assert ready is not None
    assert ".spiceinit" in ready
    assert "PDK=ihp-sg13g2" in ready
    assert "{root}" in ready


def test_version_sources():
    by_name = {p.name: p for p in REGISTRY}
    assert by_name["sky130"].version_source == "volare"
    assert by_name["gf180mcu"].version_source == "volare"
    assert by_name["ihp_sg13g2"].version_source == "github_tag"
    assert by_name["sky90fd"].version_source == "github_tag"
    assert by_name["icsprout55"].version_source == "github_release"
    assert by_name["icps_minifab"].version_source == "github_commit"
    assert by_name["siepic_ebeam"].version_source == "github_commit"


def test_asap7_installs_via_pinned_iic_recipe():
    by_name = {p.name: p for p in REGISTRY}
    asap7 = by_name["asap7"]
    assert asap7.install_strategy == "iic_recipe"
    assert asap7.version_source == "iic_recipe"
    recipe = asap7.iic_recipe
    assert recipe is not None
    assert recipe.repo_url == "https://github.com/iic-jku/IIC-OSIC-TOOLS"
    assert recipe.branch == "next_release"
    # Default install is the commit verified end-to-end (BSIM-CMG 107).
    assert recipe.pin == "46c9966bf02ac5041d9c7911f93e51e9110b1544"
    assert recipe.output_dir == "asap7"


def test_asap7_declares_the_files_simulators_read():
    by_name = {p.name: p for p in REGISTRY}
    assert set(by_name["asap7"].post_install_artifacts) == {
        "libs.tech/ngspice/models/asap7.lib",
        "libs.tech/ngspice/osdi/bsimcmg.osdi",
        "libs.tech/xyce/models/asap7.lib",
    }


def test_osdi_pdks_require_ngspice_44():
    by_name = {p.name: p for p in REGISTRY}
    for name in ("ihp_sg13g2", "asap7"):
        mins = {tool: v for tool, v, _ in by_name[name].runtime_tool_min_versions}
        assert mins.get("ngspice") == 44, name


def test_asap5_is_not_offered():
    """Removed in 0.3.2: its upstream is unmaintained, it has no open layout
    views, and the registry URL never existed (so no install could succeed)."""
    assert "asap5" not in {p.name for p in REGISTRY}
