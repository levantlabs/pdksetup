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

def test_version_sources():
    by_name = {p.name: p for p in REGISTRY}
    assert by_name["sky130"].version_source == "volare"
    assert by_name["gf180mcu"].version_source == "volare"
    assert by_name["ihp_sg13g2"].version_source == "github_tag"
    assert by_name["sky90fd"].version_source == "github_tag"
    assert by_name["icsprout55"].version_source == "github_release"
    assert by_name["icps_minifab"].version_source == "github_commit"
    assert by_name["siepic_ebeam"].version_source == "github_commit"
