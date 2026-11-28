import os
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from pdksetup.installers import iic
from pdksetup.installers.iic import (
    IICRecipeInstaller,
    RecipeError,
    check_prereqs,
    parse_dockerfile_args,
    patch_src_dir,
    recipe_fingerprint,
    resolve_ref,
    script_env,
    select_scripts,
)
from pdksetup.registry import IICRecipe

RECIPE = IICRecipe(
    repo_url="https://github.com/iic-jku/IIC-OSIC-TOOLS",
    branch="next_release",
    pin="46c9966b" + "0" * 32,
    script="_build/images/open_pdks/scripts/install_asap7.sh",
    script_dir="_build/images/open_pdks/scripts",
    script_patterns=("*asap7*", "*bsimcmg*"),
    overlay="_build/images/open_pdks/asap7",
    dockerfile="_build/images/open_pdks/Dockerfile",
    output_dir="asap7",
)

DOCKERFILE = """\
ARG TOOL_IMAGE_OPENVAF="registry.example/openvaf:latest"
FROM ${TOOL_IMAGE_OPENVAF} AS openvaf
ARG ASAP7_PDK_R1P7_REPO_URL="https://github.com/The-OpenROAD-Project/asap7_pdk_r1p7.git"
ARG ASAP7_PDK_R1P7_REPO_COMMIT="58d72c9d291e186a77468586ab0c43d8a21eda6a"
ARG CMC_JL_REPO_COMMIT=548cc7aec3fabcc6765b38eaa8ecef1b2630607a
ARG UNRELATED_SKY130_COMMIT="deadbeef"
RUN bash /images/open_pdks/scripts/install_asap7.sh
"""

SCRIPT = """\
#!/bin/bash
SRC_DIR="/tmp/asap7-src"
for v in ASAP7_PDK_R1P7_REPO_URL ASAP7_PDK_R1P7_REPO_COMMIT CMC_JL_REPO_COMMIT; do
	[ -z "${!v}" ] && exit 1
done
clone_pinned "$ASAP7_PDK_R1P7_REPO_URL" "$ASAP7_PDK_R1P7_REPO_COMMIT" pdk
"""


# --- Dockerfile pins -------------------------------------------------------


def test_parse_dockerfile_args_strips_quotes():
    args = parse_dockerfile_args(DOCKERFILE)
    assert args["ASAP7_PDK_R1P7_REPO_COMMIT"] == "58d72c9d291e186a77468586ab0c43d8a21eda6a"
    assert args["CMC_JL_REPO_COMMIT"] == "548cc7aec3fabcc6765b38eaa8ecef1b2630607a"


def test_script_env_keeps_only_args_the_script_references():
    env = script_env(DOCKERFILE, SCRIPT)
    assert set(env) == {
        "ASAP7_PDK_R1P7_REPO_URL",
        "ASAP7_PDK_R1P7_REPO_COMMIT",
        "CMC_JL_REPO_COMMIT",
    }


def test_script_env_ignores_prefix_matches():
    """ASAP7_PDK must not match ASAP7_PDK_R1P7_REPO_URL in the script."""
    env = script_env('ARG ASAP7_PDK="x"\n', SCRIPT)
    assert env == {}


# --- SRC_DIR patch ---------------------------------------------------------


def test_patch_src_dir_reads_env_instead_of_tmp():
    patched = patch_src_dir(SCRIPT)
    assert 'SRC_DIR="${PDKSETUP_SRC_DIR:?}"' in patched
    assert "/tmp/asap7-src" not in patched


def test_patch_src_dir_fails_loudly_if_line_missing():
    with pytest.raises(RecipeError, match="SRC_DIR"):
        patch_src_dir("#!/bin/bash\necho no src dir here\n")


def test_patch_src_dir_fails_loudly_if_line_duplicated():
    with pytest.raises(RecipeError, match="SRC_DIR"):
        patch_src_dir('SRC_DIR="/a"\nSRC_DIR="/b"\n')


# --- Fingerprint -----------------------------------------------------------


def test_select_scripts_matches_patterns_only():
    names = ["install_asap7.sh", "fix_bsimcmg107_va.py", "install_sky130.sh", "asap7_models.py"]
    assert select_scripts(names, RECIPE.script_patterns) == [
        "asap7_models.py",
        "fix_bsimcmg107_va.py",
        "install_asap7.sh",
    ]


def test_fingerprint_is_order_independent():
    a = recipe_fingerprint("tree1", {"a.py": "b1", "b.sh": "b2"}, {"X": "1", "Y": "2"})
    b = recipe_fingerprint("tree1", {"b.sh": "b2", "a.py": "b1"}, {"Y": "2", "X": "1"})
    assert a == b


@pytest.mark.parametrize(
    "overlay,scripts,pins",
    [
        ("tree2", {"a.py": "b1"}, {"X": "1"}),  # overlay changed
        ("tree1", {"a.py": "b9"}, {"X": "1"}),  # a script changed
        ("tree1", {"a.py": "b1"}, {"X": "9"}),  # a pin changed
        ("tree1", {"a.py": "b1", "c.py": "b3"}, {"X": "1"}),  # script added
    ],
)
def test_fingerprint_changes_when_any_input_changes(overlay, scripts, pins):
    base = recipe_fingerprint("tree1", {"a.py": "b1"}, {"X": "1"})
    assert recipe_fingerprint(overlay, scripts, pins) != base


# --- Ref resolution --------------------------------------------------------


def test_resolve_ref_defaults_to_pin(mocker):
    ls_remote = mocker.patch("pdksetup.installers.iic._ls_remote")
    assert resolve_ref(RECIPE, None) == RECIPE.pin
    ls_remote.assert_not_called()


def test_resolve_ref_follows_branch_when_no_pin(mocker):
    mocker.patch("pdksetup.installers.iic._ls_remote", return_value="f" * 40)
    unpinned = IICRecipe(**{**RECIPE.__dict__, "pin": None})
    assert resolve_ref(unpinned, None) == "f" * 40


def test_resolve_ref_accepts_explicit_sha(mocker):
    ls_remote = mocker.patch("pdksetup.installers.iic._ls_remote")
    assert resolve_ref(RECIPE, "abc1234") == "abc1234"
    ls_remote.assert_not_called()


def test_resolve_ref_resolves_branch_name(mocker):
    mocker.patch("pdksetup.installers.iic._ls_remote", return_value="e" * 40)
    assert resolve_ref(RECIPE, "next_release") == "e" * 40


def test_resolve_ref_unknown_branch_errors(mocker):
    mocker.patch("pdksetup.installers.iic._ls_remote", return_value=None)
    with pytest.raises(RecipeError, match="no-such-branch"):
        resolve_ref(RECIPE, "no-such-branch")


# --- Prerequisites ---------------------------------------------------------


def _which_all(name):
    return f"/usr/bin/{name}"


def test_prereqs_pass_returns_compiler(mocker):
    mocker.patch("pdksetup.installers.iic.os.name", "posix")
    mocker.patch("pdksetup.installers.iic.git_version", return_value=(2, 43))
    mocker.patch("pdksetup.installers.iic._runs_ok", return_value=(True, ""))
    assert check_prereqs(which=_which_all) == "/usr/bin/openvaf-r"


def test_prereqs_prefer_openvaf_r_then_openvaf(mocker):
    mocker.patch("pdksetup.installers.iic.os.name", "posix")
    mocker.patch("pdksetup.installers.iic.git_version", return_value=(2, 43))
    mocker.patch("pdksetup.installers.iic._runs_ok", return_value=(True, ""))
    which = lambda n: None if n == "openvaf-r" else f"/opt/{n}"
    assert check_prereqs(which=which) == "/opt/openvaf"


def test_prereqs_report_missing_compiler(mocker):
    mocker.patch("pdksetup.installers.iic.os.name", "posix")
    mocker.patch("pdksetup.installers.iic.git_version", return_value=(2, 43))
    which = lambda n: None if n.startswith("openvaf") else f"/usr/bin/{n}"
    with pytest.raises(RecipeError, match="OpenVAF") as exc:
        check_prereqs(which=which)
    assert "nothing was changed" in str(exc.value).lower()


def test_prereqs_run_the_compiler_not_just_find_it(mocker):
    """A compiler on PATH that can't start (e.g. missing libLLVM) must fail early."""
    mocker.patch("pdksetup.installers.iic.os.name", "posix")
    mocker.patch("pdksetup.installers.iic.git_version", return_value=(2, 43))
    mocker.patch(
        "pdksetup.installers.iic._runs_ok",
        return_value=(False, "exit 127: libLLVM.so.21.1: cannot open shared object file"),
    )
    with pytest.raises(RecipeError, match="libLLVM"):
        check_prereqs(which=_which_all)


def test_prereqs_reject_old_git(mocker):
    mocker.patch("pdksetup.installers.iic.os.name", "posix")
    mocker.patch("pdksetup.installers.iic.git_version", return_value=(2, 34))
    mocker.patch("pdksetup.installers.iic._runs_ok", return_value=(True, ""))
    with pytest.raises(RecipeError, match="2.35"):
        check_prereqs(which=_which_all)


def test_prereqs_reject_windows(mocker):
    mocker.patch("pdksetup.installers.iic.os.name", "nt")
    with pytest.raises(RecipeError, match="WSL"):
        check_prereqs(which=_which_all)


def test_prereqs_list_every_problem_at_once(mocker):
    mocker.patch("pdksetup.installers.iic.os.name", "posix")
    mocker.patch("pdksetup.installers.iic.git_version", return_value=(2, 30))
    which = lambda n: None if n in ("gzip", "openvaf-r", "openvaf") else f"/usr/bin/{n}"
    with pytest.raises(RecipeError) as exc:
        check_prereqs(which=which)
    msg = str(exc.value)
    assert "gzip" in msg and "2.35" in msg and "OpenVAF" in msg


def test_git_version_parses_distro_suffixes(mocker):
    mocker.patch(
        "pdksetup.installers.iic.subprocess.run",
        return_value=MagicMock(returncode=0, stdout="git version 2.39.3 (Apple Git-146)\n"),
    )
    assert iic.git_version() == (2, 39)


# --- Installer: safety -----------------------------------------------------


def test_install_refuses_legacy_raw_clone_before_touching_anything(mocker, tmp_path):
    legacy = tmp_path / "asap7"
    (legacy / ".git").mkdir(parents=True)
    (legacy / "keep.txt").write_text("old clone")
    prereqs = mocker.patch("pdksetup.installers.iic.check_prereqs")
    mock_run = mocker.patch("pdksetup.installers.iic.run")

    with pytest.raises(RecipeError, match="pdk uninstall asap7"):
        IICRecipeInstaller().install(
            "asap7", recipe=RECIPE, pdk_root=tmp_path, artifacts=()
        )
    prereqs.assert_not_called()
    mock_run.assert_not_called()
    assert (legacy / "keep.txt").read_text() == "old clone"


def test_install_failed_prereqs_leave_existing_install_untouched(mocker, tmp_path):
    existing = tmp_path / "asap7"
    existing.mkdir()
    (existing / "marker").write_text("v1")
    mocker.patch(
        "pdksetup.installers.iic.check_prereqs",
        side_effect=RecipeError("OpenVAF not found"),
    )
    mock_run = mocker.patch("pdksetup.installers.iic.run")

    with pytest.raises(RecipeError):
        IICRecipeInstaller().install(
            "asap7", recipe=RECIPE, pdk_root=tmp_path, artifacts=()
        )
    mock_run.assert_not_called()
    assert (existing / "marker").read_text() == "v1"
    assert not list(tmp_path.glob(".pdksetup_tmp_*"))


# --- Installer: build and swap ---------------------------------------------


ARTIFACTS = ("libs.tech/ngspice/models/asap7.lib",)


def _fake_build(stage_marker: str, *, produce_artifacts: bool = True):
    """Return a `run` side effect that fakes git + the IIC script."""

    def side_effect(cmd, **kwargs):
        if cmd[:2] == ["git", "clone"]:
            (Path(cmd[-1]) / RECIPE.script_dir).mkdir(parents=True)
        if cmd[0] == "bash":
            out = Path(kwargs["env"]["PDK_ROOT"]) / "asap7"
            out.mkdir(parents=True)
            (out / "marker").write_text(stage_marker)
            if produce_artifacts:
                lib = out / ARTIFACTS[0]
                lib.parent.mkdir(parents=True)
                lib.write_text("* lib")
        return MagicMock(returncode=0)

    return side_effect


@pytest.fixture
def fake_clone(mocker):
    """Stub out the git checkout and its metadata reads."""
    mocker.patch("pdksetup.installers.iic.check_prereqs", return_value="/usr/bin/openvaf-r")
    mocker.patch("pdksetup.installers.iic.resolve_ref", return_value=RECIPE.pin)
    mocker.patch(
        "pdksetup.installers.iic._read_checkout",
        return_value=("a" * 40, SCRIPT, DOCKERFILE, "fp123"),
    )


def test_install_runs_patched_script_with_pins_and_shim(mocker, tmp_path, fake_clone):
    mock_run = mocker.patch("pdksetup.installers.iic.run", side_effect=_fake_build("new"))

    sha, fp = IICRecipeInstaller().install(
        "asap7", recipe=RECIPE, pdk_root=tmp_path, artifacts=ARTIFACTS
    )

    bash_call = next(c for c in mock_run.call_args_list if c.args[0][0] == "bash")
    env = bash_call.kwargs["env"]
    assert env["ASAP7_PDK_R1P7_REPO_COMMIT"] == "58d72c9d291e186a77468586ab0c43d8a21eda6a"
    assert "UNRELATED_SKY130_COMMIT" not in env
    assert env["PDKSETUP_OPENVAF"] == "/usr/bin/openvaf-r"
    # The build happens in staging inside pdk_root, never in the live dir.
    assert Path(env["PDK_ROOT"]).parent.parent == tmp_path
    assert Path(env["PDK_ROOT"]) != tmp_path
    # The script IIC expects at $TOOLS/openvaf/bin/openvaf is a wrapper, not a symlink.
    shim_path = Path(env["TOOLS"]) / "openvaf" / "bin" / "openvaf"
    assert sha == "a" * 8 and fp == "fp123"
    assert (tmp_path / "asap7" / "marker").read_text() == "new"
    assert not list(tmp_path.glob(".pdksetup_tmp_*"))  # work dir cleaned up
    assert not shim_path.exists()  # ...including the shim


def test_install_shim_execs_compiler_from_env(mocker, tmp_path, fake_clone):
    captured = {}

    def side_effect(cmd, **kwargs):
        if cmd[0] == "bash":
            shim = Path(kwargs["env"]["TOOLS"]) / "openvaf" / "bin" / "openvaf"
            captured["text"] = shim.read_text()
            captured["exec"] = os.access(shim, os.X_OK)
            captured["symlink"] = shim.is_symlink()
        return _fake_build("new")(cmd, **kwargs)

    mocker.patch("pdksetup.installers.iic.run", side_effect=side_effect)
    IICRecipeInstaller().install("asap7", recipe=RECIPE, pdk_root=tmp_path, artifacts=ARTIFACTS)
    assert captured["exec"] and not captured["symlink"]
    assert '"$PDKSETUP_OPENVAF"' in captured["text"]


def test_reinstall_replaces_previous_install_without_nesting(mocker, tmp_path, fake_clone):
    old = tmp_path / "asap7"
    old.mkdir()
    (old / "marker").write_text("old")
    (old / "stale_only_in_old").write_text("x")
    mocker.patch("pdksetup.installers.iic.run", side_effect=_fake_build("new"))

    IICRecipeInstaller().install("asap7", recipe=RECIPE, pdk_root=tmp_path, artifacts=ARTIFACTS)

    assert (tmp_path / "asap7" / "marker").read_text() == "new"
    assert not (tmp_path / "asap7" / "stale_only_in_old").exists()
    assert not (tmp_path / "asap7" / "asap7").exists()  # no nesting


def test_failed_build_keeps_previous_install(mocker, tmp_path, fake_clone):
    old = tmp_path / "asap7"
    old.mkdir()
    (old / "marker").write_text("old")

    def boom(cmd, **kwargs):
        if cmd[:2] == ["git", "clone"]:
            (Path(cmd[-1]) / RECIPE.script_dir).mkdir(parents=True)
        if cmd[0] == "bash":
            raise iic.subprocess.CalledProcessError(1, cmd)
        return MagicMock(returncode=0)

    mocker.patch("pdksetup.installers.iic.run", side_effect=boom)
    with pytest.raises(iic.subprocess.CalledProcessError):
        IICRecipeInstaller().install("asap7", recipe=RECIPE, pdk_root=tmp_path, artifacts=ARTIFACTS)
    assert (tmp_path / "asap7" / "marker").read_text() == "old"
    assert not list(tmp_path.glob(".pdksetup_tmp_*"))


def test_build_without_expected_artifacts_is_an_error(mocker, tmp_path, fake_clone):
    mocker.patch(
        "pdksetup.installers.iic.run",
        side_effect=_fake_build("new", produce_artifacts=False),
    )
    with pytest.raises(RecipeError, match="asap7.lib"):
        IICRecipeInstaller().install("asap7", recipe=RECIPE, pdk_root=tmp_path, artifacts=ARTIFACTS)
    assert not (tmp_path / "asap7").exists()


def test_install_silences_git_detached_head_advice(mocker, tmp_path, fake_clone):
    """IIC's script checks out commits by sha; git's advice is noise for users."""
    mock_run = mocker.patch("pdksetup.installers.iic.run", side_effect=_fake_build("new"))
    IICRecipeInstaller().install("asap7", recipe=RECIPE, pdk_root=tmp_path, artifacts=ARTIFACTS)
    env = next(c for c in mock_run.call_args_list if c.args[0][0] == "bash").kwargs["env"]
    keys = {env[f"GIT_CONFIG_KEY_{i}"]: env[f"GIT_CONFIG_VALUE_{i}"]
            for i in range(int(env["GIT_CONFIG_COUNT"]))}
    assert keys["advice.detachedHead"] == "false"


def test_install_keeps_users_existing_git_env_config(mocker, tmp_path, fake_clone, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "http.proxy")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "http://proxy:3128")
    mock_run = mocker.patch("pdksetup.installers.iic.run", side_effect=_fake_build("new"))
    IICRecipeInstaller().install("asap7", recipe=RECIPE, pdk_root=tmp_path, artifacts=ARTIFACTS)
    env = next(c for c in mock_run.call_args_list if c.args[0][0] == "bash").kwargs["env"]
    keys = {env[f"GIT_CONFIG_KEY_{i}"]: env[f"GIT_CONFIG_VALUE_{i}"]
            for i in range(int(env["GIT_CONFIG_COUNT"]))}
    assert keys == {"http.proxy": "http://proxy:3128", "advice.detachedHead": "false"}


def test_unreachable_pin_is_a_clear_error(mocker, tmp_path):
    """If upstream rewrites history and the commit is gone, say what to do."""
    mocker.patch("pdksetup.installers.iic.check_prereqs", return_value="/usr/bin/openvaf-r")

    def side_effect(cmd, **kwargs):
        if cmd[:2] == ["git", "clone"]:
            (Path(cmd[-1])).mkdir(parents=True)
        if "checkout" in cmd:
            raise iic.subprocess.CalledProcessError(128, cmd)
        return MagicMock(returncode=0)

    mocker.patch("pdksetup.installers.iic.run", side_effect=side_effect)
    with pytest.raises(RecipeError) as exc:
        IICRecipeInstaller().install("asap7", recipe=RECIPE, pdk_root=tmp_path, artifacts=ARTIFACTS)
    msg = str(exc.value)
    assert RECIPE.pin[:8] in msg and "--version next_release" in msg
    assert not list(tmp_path.glob(".pdksetup_tmp_*"))
