from pathlib import Path

import pytest
import responses

from pdksetup.registry import PDKEntry
from pdksetup.state import State
from pdksetup.updater import Updater


@pytest.fixture
def ihp_entry() -> PDKEntry:
    return PDKEntry(
        name="ihp_sg13g2",
        display_name="IHP SG13G2",
        node="130nm",
        technology="BiCMOS + SiGe HBT",
        foundry="IHP",
        install_strategy="ihp",
        source_url="https://github.com/IHP-GmbH/IHP-Open-PDK",
        license="Apache-2.0",
        runtime_tools=("klayout",),
        version_source="github_tag",
    )


@pytest.fixture
def icps_entry() -> PDKEntry:
    return PDKEntry(
        name="icps_minifab",
        display_name="ICPS Minimal Fab",
        node="5um",
        technology="SOI",
        foundry="AIST",
        install_strategy="custom",
        source_url="https://github.com/mineda-support/ICPS2023_5",
        license="Apache-2.0",
        runtime_tools=("klayout",),
        version_source="github_commit",
    )


@pytest.fixture
def release_entry() -> PDKEntry:
    return PDKEntry(
        name="icsprout55",
        display_name="ICsprout 55nm",
        node="55nm",
        technology="Bulk CMOS",
        foundry="ICsprout",
        install_strategy="custom",
        source_url="https://github.com/openecos-projects/icsprout55-pdk",
        license="Apache-2.0",
        runtime_tools=("klayout",),
        version_source="github_release",
    )


@pytest.fixture
def volare_entry() -> PDKEntry:
    return PDKEntry(
        name="sky130",
        display_name="SkyWater SKY130",
        node="130nm",
        technology="Bulk CMOS",
        foundry="SkyWater",
        install_strategy="volare",
        source_url="https://github.com/google/skywater-pdk",
        license="Apache-2.0",
        runtime_tools=("magic",),
        version_source="volare",
    )


@pytest.fixture
def none_entry() -> PDKEntry:
    return PDKEntry(
        name="weird_pdk",
        display_name="Weird PDK",
        node="n/a",
        technology="n/a",
        foundry="n/a",
        install_strategy="custom",
        source_url="https://example.com/weird",
        license="MIT",
        runtime_tools=(),
        version_source="none",
    )


@responses.activate
def test_github_tag_source_returns_latest_tag(tmp_path: Path, ihp_entry: PDKEntry) -> None:
    responses.add(
        responses.GET,
        "https://api.github.com/repos/IHP-GmbH/IHP-Open-PDK/tags",
        json=[{"name": "v1.1.0"}, {"name": "v1.0.0"}],
        status=200,
    )
    state = State(tmp_path)
    state.record("ihp_sg13g2", version="v1.0.0")

    result = Updater().check(ihp_entry, state=state)

    assert result.latest == "v1.1.0"
    assert result.installed == "v1.0.0"
    assert result.update_available is True


@responses.activate
def test_github_commit_source_returns_sha(tmp_path: Path, icps_entry: PDKEntry) -> None:
    responses.add(
        responses.GET,
        "https://api.github.com/repos/mineda-support/ICPS2023_5",
        json={"default_branch": "master"},
        status=200,
    )
    responses.add(
        responses.GET,
        "https://api.github.com/repos/mineda-support/ICPS2023_5/commits/master",
        json={"sha": "abc12345def67890", "commit": {}},
        status=200,
    )
    state = State(tmp_path)
    state.record("icps_minifab", version=None, commit="oldhash")

    result = Updater().check(icps_entry, state=state)

    assert result.latest == "abc12345"
    assert result.update_available is True


@responses.activate
def test_github_commit_uses_default_branch_from_repo_metadata(
    tmp_path: Path, icps_entry: PDKEntry
) -> None:
    responses.add(
        responses.GET,
        "https://api.github.com/repos/mineda-support/ICPS2023_5",
        json={"default_branch": "develop"},
        status=200,
    )
    responses.add(
        responses.GET,
        "https://api.github.com/repos/mineda-support/ICPS2023_5/commits/develop",
        json={"sha": "deadbeefcafebabe", "commit": {}},
        status=200,
    )
    state = State(tmp_path)
    state.record("icps_minifab", version=None, commit="oldhash")

    result = Updater().check(icps_entry, state=state)

    assert result.latest == "deadbeef"
    assert result.update_available is True


@responses.activate
def test_up_to_date_returns_false(tmp_path: Path, ihp_entry: PDKEntry) -> None:
    responses.add(
        responses.GET,
        "https://api.github.com/repos/IHP-GmbH/IHP-Open-PDK/tags",
        json=[{"name": "v1.1.0"}],
        status=200,
    )
    state = State(tmp_path)
    state.record("ihp_sg13g2", version="v1.1.0")

    result = Updater().check(ihp_entry, state=state)

    assert result.installed == "v1.1.0"
    assert result.latest == "v1.1.0"
    assert result.update_available is False


@responses.activate
def test_not_installed_returns_none_installed(
    tmp_path: Path, ihp_entry: PDKEntry
) -> None:
    responses.add(
        responses.GET,
        "https://api.github.com/repos/IHP-GmbH/IHP-Open-PDK/tags",
        json=[{"name": "v1.1.0"}],
        status=200,
    )
    state = State(tmp_path)

    result = Updater().check(ihp_entry, state=state)

    assert result.installed is None
    assert result.latest == "v1.1.0"
    assert result.update_available is False


def test_volare_source_returns_none(tmp_path: Path, volare_entry: PDKEntry) -> None:
    state = State(tmp_path)
    state.record("sky130", version="0.0.486")

    result = Updater().check(volare_entry, state=state)

    assert result.latest is None
    assert result.update_available is False


@responses.activate
def test_github_release_source_returns_tag_name(
    tmp_path: Path, release_entry: PDKEntry
) -> None:
    responses.add(
        responses.GET,
        "https://api.github.com/repos/openecos-projects/icsprout55-pdk/releases/latest",
        json={"tag_name": "0.0.486"},
        status=200,
    )
    state = State(tmp_path)
    state.record("icsprout55", version="0.0.485")

    result = Updater().check(release_entry, state=state)

    assert result.latest == "0.0.486"
    assert result.update_available is True


@responses.activate
def test_github_release_falls_back_to_tags_on_404(
    tmp_path: Path, release_entry: PDKEntry
) -> None:
    responses.add(
        responses.GET,
        "https://api.github.com/repos/openecos-projects/icsprout55-pdk/releases/latest",
        json={"message": "Not Found"},
        status=404,
    )
    responses.add(
        responses.GET,
        "https://api.github.com/repos/openecos-projects/icsprout55-pdk/tags",
        json=[{"name": "v1.0"}],
        status=200,
    )
    state = State(tmp_path)
    state.record("icsprout55", version="v0.9")

    result = Updater().check(release_entry, state=state)

    assert result.latest == "v1.0"
    assert result.update_available is True


def test_none_version_source_returns_none_latest(
    tmp_path: Path, none_entry: PDKEntry
) -> None:
    state = State(tmp_path)
    state.record("weird_pdk", version="1.0")

    result = Updater().check(none_entry, state=state)

    assert result.latest is None
    assert result.update_available is False


@responses.activate
def test_http_error_returns_none_latest(tmp_path: Path, ihp_entry: PDKEntry) -> None:
    responses.add(
        responses.GET,
        "https://api.github.com/repos/IHP-GmbH/IHP-Open-PDK/tags",
        json={"message": "API rate limit exceeded"},
        status=403,
    )
    state = State(tmp_path)
    state.record("ihp_sg13g2", version="v1.0.0")

    result = Updater().check(ihp_entry, state=state)

    assert result.latest is None
    assert result.update_available is False
