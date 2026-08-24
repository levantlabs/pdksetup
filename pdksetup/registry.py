from dataclasses import dataclass
from typing import Literal

InstallStrategy = Literal["volare", "custom"]
VersionSource = Literal["volare", "github_release", "github_tag", "github_commit", "none"]


@dataclass(frozen=True)
class PDKEntry:
    name: str
    display_name: str
    node: str
    technology: str
    foundry: str
    install_strategy: InstallStrategy
    source_url: str
    license: str
    runtime_tools: tuple[str, ...]
    version_source: VersionSource = "github_release"
    experimental: bool = False
    fabricatable: bool = True  # False = simulation/predictive-only PDKs
    # Guidance printed after a successful install. May contain a {dest}
    # placeholder, resolved by the CLI to the PDK's install directory.
    post_install_note: str | None = None
    # Files (relative to the install dir) that the post-install step produces.
    # When all exist, the note is suppressed; `pdk status` reports them as
    # compiled/missing under `post_install_label`.
    post_install_artifacts: tuple[str, ...] = ()
    post_install_label: str | None = None
    # Files or directories (relative to the install dir) the artifacts are
    # built from. If any source file is newer than the oldest artifact, the
    # artifacts are reported as stale (make-style mtime comparison).
    post_install_sources: tuple[str, ...] = ()
    # Symlinks maintained under pdk_root: (link_name, target) pairs, both
    # relative to pdk_root, created/repaired on every install so upstream
    # tooling that expects a specific layout resolves without user setup.
    post_install_links: tuple[tuple[str, str], ...] = ()


# ngspice can only simulate SG13G2 MOSFETs, resistors, and varactors through
# OSDI-compiled Verilog-A models (PSP 103.6 has no built-in SPICE equivalent;
# ngspice's old ADMS route is deprecated). The PDK ships the sources and a
# compile script but not the platform-specific .osdi binaries, so a plain
# clone is not sim-ready until the user compiles them once.
IHP_OSDI_NOTE = """\
ngspice simulation with this PDK needs compiled Verilog-A models (OSDI),
which are not shipped with the PDK. To build them (one-time step):

  1. Install OpenVAF-Reloaded (or OpenVAF) and put it on your PATH:
     https://github.com/OpenVAF/OpenVAF-Reloaded
  2. Compile the models with the PDK's own script:
       cd {dest}/ihp-sg13g2/libs.tech/verilog-a
       ./openvaf-compile-va.sh
     This writes psp103.osdi, psp103_nqs.osdi, r3_cmc.osdi, and mosvar.osdi
     into libs.tech/ngspice/osdi/, where the PDK's .spiceinit expects them.
  3. Point ngspice at them (once per shell, or add to your shell profile):
       export PDK_ROOT={root}
       export PDK=ihp-sg13g2
     and copy or symlink {root}/ihp-sg13g2/libs.tech/ngspice/.spiceinit into
     your simulation directory or $HOME (ngspice only reads it from there).
     The ihp-sg13g2 path is a symlink this tool maintains so upstream
     tooling (.spiceinit, xschemrc, docs) resolves without changes.

Until then, MOSFET/resistor/varactor simulation in ngspice will fail.
Layout tools and HBT-only simulation (native VBIC) work without this step."""


REGISTRY: list[PDKEntry] = [
    PDKEntry(
        name="sky130",
        display_name="SkyWater SKY130",
        node="130nm",
        technology="Bulk CMOS",
        foundry="SkyWater Technology",
        install_strategy="volare",
        source_url="https://github.com/google/skywater-pdk",
        license="Apache-2.0",
        runtime_tools=("magic", "klayout", "xschem", "ngspice", "netgen", "openroad"),
        version_source="volare",
    ),
    PDKEntry(
        name="gf180mcu",
        display_name="GlobalFoundries GF180MCU",
        node="180nm",
        technology="Bulk CMOS",
        foundry="GlobalFoundries",
        install_strategy="volare",
        source_url="https://github.com/google/gf180mcu-pdk",
        license="Apache-2.0",
        runtime_tools=("magic", "klayout", "xschem", "ngspice", "netgen", "openroad"),
        version_source="volare",
    ),
    PDKEntry(
        name="ihp_sg13g2",
        display_name="IHP SG13G2",
        node="130nm",
        technology="BiCMOS + SiGe HBT",
        foundry="IHP – Leibniz-Institut für innovative Mikroelektronik",
        install_strategy="custom",
        source_url="https://github.com/IHP-GmbH/IHP-Open-PDK",
        license="Apache-2.0",
        runtime_tools=("klayout", "ngspice", "xschem", "openroad"),
        version_source="github_tag",
        post_install_note=IHP_OSDI_NOTE,
        post_install_artifacts=(
            "ihp-sg13g2/libs.tech/ngspice/osdi/psp103.osdi",
            "ihp-sg13g2/libs.tech/ngspice/osdi/psp103_nqs.osdi",
            "ihp-sg13g2/libs.tech/ngspice/osdi/r3_cmc.osdi",
            "ihp-sg13g2/libs.tech/ngspice/osdi/mosvar.osdi",
        ),
        post_install_label="OSDI models",
        post_install_sources=("ihp-sg13g2/libs.tech/verilog-a",),
        post_install_links=(("ihp-sg13g2", "ihp_sg13g2/ihp-sg13g2"),),
    ),
    PDKEntry(
        name="sky90fd",
        display_name="SkyWater SKY90FD",
        node="90nm",
        technology="FDSOI CMOS",
        foundry="SkyWater Technology",
        install_strategy="custom",
        source_url="https://github.com/google/sky90fd-pdk",
        license="Apache-2.0",
        runtime_tools=("magic", "klayout", "xschem", "ngspice"),
        version_source="github_tag",
        experimental=True,
    ),
    PDKEntry(
        name="icsprout55",
        display_name="ICsprout 55nm",
        node="55nm",
        technology="Bulk CMOS",
        foundry="ICsprout Integrated Circuit Co., Ltd.",
        install_strategy="custom",
        source_url="https://github.com/openecos-projects/icsprout55-pdk",
        license="Apache-2.0",
        runtime_tools=("klayout", "openroad", "yosys"),
        version_source="github_release",
        experimental=True,
    ),
    PDKEntry(
        name="icps_minifab",
        display_name="ICPS Minimal Fab",
        node="5–6µm",
        technology="SOI CMOS (1-metal)",
        foundry="AIST – National Institute of Advanced Industrial Science and Technology",
        install_strategy="custom",
        source_url="https://github.com/mineda-support/ICPS2023_5",
        license="Apache-2.0",
        runtime_tools=("klayout", "xschem", "ngspice"),
        version_source="github_commit",
    ),
    PDKEntry(
        name="siepic_ebeam",
        display_name="SiEPIC EBeam PDK",
        node="SOI photonics",
        technology="Silicon photonics (EBeam)",
        foundry="SiEPICfab / University of British Columbia",
        install_strategy="custom",
        source_url="https://github.com/SiEPIC/SiEPIC_EBeam_PDK",
        license="MIT",
        runtime_tools=("klayout",),
        version_source="github_commit",
    ),
    # --- Simulation-only (predictive) PDKs ------------------------------------
    PDKEntry(
        name="asap7",
        display_name="ASAP7 (predictive)",
        node="7nm",
        technology="FinFET predictive",
        foundry="Arizona State University (academic)",
        install_strategy="custom",
        source_url="https://github.com/The-OpenROAD-Project/asap7",
        license="BSD-3-Clause",
        runtime_tools=("klayout", "openroad", "yosys"),
        version_source="github_commit",
        fabricatable=False,
    ),
    PDKEntry(
        name="asap5",
        display_name="ASAP5 (predictive)",
        node="5nm",
        technology="FinFET predictive",
        foundry="Arizona State University (academic)",
        install_strategy="custom",
        source_url="https://github.com/The-OpenROAD-Project-Attic/ASAP5",
        license="BSD-3-Clause",
        runtime_tools=("klayout", "openroad", "yosys"),
        version_source="github_commit",
        fabricatable=False,
    ),
    PDKEntry(
        name="freepdk45",
        display_name="FreePDK45 (predictive)",
        node="45nm",
        technology="Bulk CMOS predictive",
        foundry="North Carolina State University (academic)",
        install_strategy="custom",
        source_url="https://github.com/mflowgen/freepdk-45nm",
        license="BSD",
        runtime_tools=("klayout", "ngspice", "openroad", "yosys"),
        version_source="github_commit",
        fabricatable=False,
    ),
]

REGISTRY_BY_NAME: dict[str, PDKEntry] = {p.name: p for p in REGISTRY}
