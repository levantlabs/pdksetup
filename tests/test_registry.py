from pdksetup.registry import REGISTRY, PDKEntry


FABRICATABLE = {
    "sky130", "gf180mcu", "ihp_sg13g2",
    "sky90fd", "icsprout55", "icps_minifab", "siepic_ebeam",
}
SIMULATION_ONLY = {"asap7", "asap5", "freepdk45"}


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
        if pdk.name != "ihp_sg13g2":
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
        if pdk.name != "ihp_sg13g2":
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


def test_version_sources():
    by_name = {p.name: p for p in REGISTRY}
    assert by_name["sky130"].version_source == "volare"
    assert by_name["gf180mcu"].version_source == "volare"
    assert by_name["ihp_sg13g2"].version_source == "github_tag"
    assert by_name["sky90fd"].version_source == "github_tag"
    assert by_name["icsprout55"].version_source == "github_release"
    assert by_name["icps_minifab"].version_source == "github_commit"
    assert by_name["siepic_ebeam"].version_source == "github_commit"
