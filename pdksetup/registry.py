from dataclasses import dataclass
from typing import Literal

InstallStrategy = Literal["volare", "custom", "iic_recipe"]
VersionSource = Literal[
    "volare", "github_release", "github_tag", "github_commit", "iic_recipe", "none"
]


@dataclass(frozen=True)
class IICRecipe:
    """A PDK install recipe from IIC-OSIC-TOOLS, run outside their Docker build.

    All paths are relative to the root of `repo_url`. `pin` is the default
    commit (None follows `branch`); `branch` is what `check-updates` compares
    against. Updates are detected by a fingerprint of the recipe's content
    (overlay tree, matching scripts, the Dockerfile pins the script uses), so
    the same recipe on a different commit or branch is not an update.
    """

    repo_url: str
    branch: str
    pin: str | None
    script: str
    script_dir: str
    script_patterns: tuple[str, ...]
    overlay: str
    dockerfile: str
    output_dir: str  # directory the script creates under $PDK_ROOT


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
    # Command that builds the artifacts, run automatically during install when
    # the artifacts are missing or stale AND one of `post_install_build_requires`
    # is on PATH. Runs with cwd = install dir / post_install_build_cwd.
    # Build failures warn but never block the install.
    post_install_build_cmd: tuple[str, ...] = ()
    post_install_build_cwd: str | None = None
    post_install_build_requires: tuple[str, ...] = ()
    # Short hint printed when all artifacts exist (fresh) after an install —
    # the "what now" for simulation setup. Supports {dest}/{root} placeholders.
    post_install_ready_note: str | None = None
    # Runtime tools that must be at least a given major version, with the
    # reason shown when they're too old: (tool, min_major, reason).
    runtime_tool_min_versions: tuple[tuple[str, int, str], ...] = ()
    # Only for install_strategy="iic_recipe".
    iic_recipe: IICRecipe | None = None


# ngspice can only simulate SG13G2 MOSFETs, resistors, and varactors through
# OSDI-compiled Verilog-A models (PSP 103.6 has no built-in SPICE equivalent;
# ngspice's old ADMS route is deprecated). The PDK ships the sources and a
# compile script but not the platform-specific .osdi binaries, so a plain
# clone is not sim-ready until the user compiles them once.
IHP_OSDI_NOTE = """\
ngspice simulation with this PDK needs compiled Verilog-A models (OSDI),
which are not shipped with the PDK. This tool compiles them for you during
install as soon as an OpenVAF compiler is available. To set up:

  1. Install OpenVAF-Reloaded — download the prebuilt archive for your
     platform from the project's releases page:
       https://github.com/OpenVAF/OpenVAF-Reloaded/releases
       Linux:    openvaf-r-*-linux-x86_64.tar.gz
       macOS:    openvaf-r-*-macos-aarch64.tar.gz (Apple Silicon)
                 or openvaf-r-*-macos-x86_64.tar.gz (Intel)
       Windows:  openvaf-r-*-windows-x86_64-ucrt.zip
     Extract the WHOLE archive somewhere (e.g. ~/.local/opt) keeping bin/
     and lib/ together, then symlink bin/openvaf-r into a directory on
     PATH. On Linux the binary also needs the LLVM 21 runtime
     (libLLVM.so.21.1): install your distro's libllvm21 package, or fetch
     it from https://apt.llvm.org and drop it into the archive's lib/.
  2. Re-run `pdk install ihp_sg13g2` — the models compile automatically.
     (Manual alternative: cd {dest}/ihp-sg13g2/libs.tech/verilog-a and run
     ./openvaf-compile-va.sh)
  3. Point ngspice at them (once per shell, or add to your shell profile):
       export PDK_ROOT={root}
       export PDK=ihp-sg13g2
     and copy or symlink {root}/ihp-sg13g2/libs.tech/ngspice/.spiceinit into
     your simulation directory or $HOME (ngspice only reads it from there).

Until then, MOSFET/resistor/varactor simulation in ngspice will fail.
Layout tools and HBT-only simulation (native VBIC) work without this step.
Heads-up: models built by openvaf-r use OSDI v0.4, which needs ngspice 44
or newer — distro packages are often older (Ubuntu 24.04 ships ngspice-42)."""


IHP_SIM_READY_NOTE = """\
To simulate with ngspice:
  export PDK_ROOT={root}
  export PDK=ihp-sg13g2
and copy or symlink {root}/ihp-sg13g2/libs.tech/ngspice/.spiceinit into your
simulation directory or $HOME (ngspice only reads it from there)."""


# OSDI models compiled by OpenVAF-Reloaded use the OSDI v0.4 interface.
NGSPICE_OSDI_MIN = ("ngspice", 44, "OSDI v0.4 models")


IIC_OSIC_TOOLS = "https://github.com/iic-jku/IIC-OSIC-TOOLS"

# Upstream ASAP7 ships only HSPICE level-72 cards, which neither ngspice nor
# Xyce can run as-is. IIC-OSIC-TOOLS' install recipe is the only open converter:
# it assembles $PDK_ROOT/asap7 from pinned slices of five repos, converts the
# cards for ngspice/Xyce/VACASK, and compiles BSIM-CMG 107 to OSDI. We run that
# recipe as-is (one line patched: its temp dir) rather than reimplementing it.
# The pin is the commit verified end to end: nmos_rvt at nfin=3, Vgs=Vds=0.7 V
# gives 37.80 uA/fin in ngspice 47 vs 37.85 uA/fin in the ASAP7 paper.
ASAP7_RECIPE = IICRecipe(
    repo_url=IIC_OSIC_TOOLS,
    branch="next_release",
    pin="46c9966bf02ac5041d9c7911f93e51e9110b1544",
    script="_build/images/open_pdks/scripts/install_asap7.sh",
    script_dir="_build/images/open_pdks/scripts",
    script_patterns=("*asap7*", "*bsimcmg*"),
    overlay="_build/images/open_pdks/asap7",
    dockerfile="_build/images/open_pdks/Dockerfile",
    output_dir="asap7",
)

ASAP7_MISSING_NOTE = """\
The ASAP7 simulation models are missing from {dest}.
Reinstall with `pdk install asap7` (needs OpenVAF-Reloaded on PATH)."""

ASAP7_SIM_READY_NOTE = """\
To simulate with ngspice:
  export PDK_ROOT={root}
and copy or symlink {dest}/libs.tech/ngspice/.spiceinit into your simulation
directory or $HOME, then load the models in your netlist:
  .lib $PDK_ROOT/asap7/libs.tech/ngspice/models/asap7.lib tt   (or ff, ss)
Xyce: .lib $PDK_ROOT/asap7/libs.tech/xyce/models/asap7.lib tt (built-in BSIM-CMG,
no plugin). Devices nmos_/pmos_{{lvt,rvt,slvt,sram}}: size with nfin, l=20n.
Note: this install includes IIC-OSIC-TOOLS additions (passives, 1.8 V devices,
extra gate lengths) with assumed parameters; they are not part of ASAP7."""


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
        post_install_build_cmd=("bash", "openvaf-compile-va.sh"),
        post_install_build_cwd="ihp-sg13g2/libs.tech/verilog-a",
        post_install_build_requires=("openvaf-r", "openvaf"),
        post_install_ready_note=IHP_SIM_READY_NOTE,
        runtime_tool_min_versions=(NGSPICE_OSDI_MIN,),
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
        foundry="Arizona State University / Arm Research (academic)",
        install_strategy="iic_recipe",
        source_url=IIC_OSIC_TOOLS,
        license="BSD-3-Clause",
        runtime_tools=("ngspice", "Xyce", "klayout", "openroad", "yosys"),
        version_source="iic_recipe",
        fabricatable=False,
        iic_recipe=ASAP7_RECIPE,
        post_install_note=ASAP7_MISSING_NOTE,
        post_install_artifacts=(
            "libs.tech/ngspice/models/asap7.lib",
            "libs.tech/ngspice/osdi/bsimcmg.osdi",
            "libs.tech/xyce/models/asap7.lib",
        ),
        post_install_label="simulation models",
        post_install_ready_note=ASAP7_SIM_READY_NOTE,
        runtime_tool_min_versions=(NGSPICE_OSDI_MIN,),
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
