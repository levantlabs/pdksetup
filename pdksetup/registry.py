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
