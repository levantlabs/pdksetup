"""Install a PDK by running an IIC-OSIC-TOOLS install recipe outside Docker.

IIC-OSIC-TOOLS builds some PDKs (ASAP7) from pinned slices of upstream repos
with a shell script that its Docker build runs. We run the same script, at a
pinned commit, with three things the Docker build would otherwise supply:

* the Dockerfile `ARG` pins the script reads, passed as environment variables;
* `$TOOLS/openvaf/bin/openvaf`, a two-line wrapper around the user's compiler;
* a private temp directory, by rewriting the script's one `SRC_DIR=` line to
  read `$PDKSETUP_SRC_DIR` (the original is a fixed `/tmp` path).

The script deletes and recreates `$PDK_ROOT/<output_dir>`, so it runs against
a staging root inside the real PDK root, and the result is renamed into place
only after it built completely. The live install is never touched by the
script itself. Everything that can fail cheaply (tools, git version, compiler
that actually runs, a legacy clone in the way) is checked before anything on
disk changes.
"""

from __future__ import annotations

import base64
import fnmatch
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from pdksetup.installers.base import run
from pdksetup.registry import IICRecipe

# `git sparse-checkout set --no-cone` (used by the recipe) needs git 2.35:
# that release unified `init` and `set`, giving `set` its mode options.
MIN_GIT = (2, 35)

_COMPILERS = ("openvaf-r", "openvaf")
_SHA_RE = re.compile(r"^[0-9a-f]{7,40}$")
_ARG_RE = re.compile(r'^\s*ARG\s+([A-Za-z_][A-Za-z0-9_]*)=(.*)$', re.MULTILINE)
_SRC_DIR_RE = re.compile(r"^SRC_DIR=.*$", re.MULTILINE)


class RecipeError(Exception):
    """A recipe install can't proceed; the message is shown to the user."""


# --- Pure helpers (shared with the updater) --------------------------------


def parse_dockerfile_args(text: str) -> dict[str, str]:
    """`ARG NAME=value` lines of a Dockerfile, with surrounding quotes removed."""
    return {name: value.strip().strip('"').strip("'") for name, value in _ARG_RE.findall(text)}


def script_env(dockerfile_text: str, script_text: str) -> dict[str, str]:
    """The Dockerfile ARGs the install script refers to, as its environment.

    Selecting by reference (rather than a hard-coded list) keeps the
    environment in step with whatever the pinned script expects.
    """
    return {
        name: value
        for name, value in parse_dockerfile_args(dockerfile_text).items()
        if re.search(rf"(?<![A-Za-z0-9_]){re.escape(name)}(?![A-Za-z0-9_])", script_text)
    }


def patch_src_dir(script_text: str) -> str:
    """Point the script's temp directory at $PDKSETUP_SRC_DIR.

    Reading an environment variable (instead of interpolating a path) means a
    PDK root containing spaces or `$` can't break the script. Exactly one
    `SRC_DIR=` line must exist; anything else means the upstream script
    changed shape and we refuse rather than guess.
    """
    patched, count = _SRC_DIR_RE.subn('SRC_DIR="${PDKSETUP_SRC_DIR:?}"', script_text)
    if count != 1:
        raise RecipeError(
            f"Expected exactly one SRC_DIR= line in the IIC install script, found "
            f"{count}. The upstream recipe changed; pdksetup needs an update."
        )
    return patched


def select_scripts(names, patterns: tuple[str, ...]) -> list[str]:
    return sorted(n for n in names if any(fnmatch.fnmatch(n, p) for p in patterns))


def recipe_fingerprint(
    overlay_tree: str, script_blobs: dict[str, str], env: dict[str, str]
) -> str:
    """Content fingerprint of a recipe.

    Inputs are git object IDs (content hashes) and pin values, so the same
    recipe yields the same fingerprint on any commit or branch.
    """
    lines = [f"overlay {overlay_tree}"]
    lines += [f"script {name} {sha}" for name, sha in sorted(script_blobs.items())]
    lines += [f"pin {name}={value}" for name, value in sorted(env.items())]
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()[:16]


# --- Prerequisites ---------------------------------------------------------


def git_version() -> tuple[int, int] | None:
    try:
        proc = subprocess.run(["git", "--version"], capture_output=True, text=True, timeout=10, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return None
    match = re.search(r"(\d+)\.(\d+)", proc.stdout or "")
    return (int(match.group(1)), int(match.group(2))) if match else None


def _runs_ok(path: str) -> tuple[bool, str]:
    """Run `<path> --version`; (ok, detail). Catches binaries that can't start."""
    try:
        proc = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=30, check=False
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return False, str(exc)
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()
        return False, f"exit {proc.returncode}: {detail[-1] if detail else 'no output'}"
    return True, ""


def check_prereqs(which=shutil.which) -> str:
    """Check everything the recipe needs; return the compiler path.

    Raises RecipeError listing every problem at once. Runs before anything
    on disk is changed.
    """
    if os.name == "nt":
        raise RecipeError(
            "This PDK's install runs a bash recipe and needs Linux or macOS. "
            "On Windows, use WSL. Nothing was changed."
        )

    problems = []
    for tool in ("bash", "python3", "gzip"):
        if not which(tool):
            problems.append(f"{tool} not found on PATH")

    version = git_version()
    if version is None:
        problems.append("git not found on PATH")
    elif version < MIN_GIT:
        problems.append(
            f"git {version[0]}.{version[1]} is too old; needs ≥ {MIN_GIT[0]}.{MIN_GIT[1]} "
            "(for `git sparse-checkout set --no-cone`)"
        )

    compiler = next((p for p in (which(c) for c in _COMPILERS) if p), None)
    if compiler is None:
        problems.append(
            "OpenVAF not found on PATH (openvaf-r or openvaf); it compiles the "
            "BSIM-CMG model. See the README's OpenVAF install steps."
        )
    else:
        ok, detail = _runs_ok(compiler)
        if not ok:
            problems.append(
                f"{compiler} is on PATH but fails to run ({detail}). On Linux this is "
                "usually the missing libLLVM 21 runtime; see the README's libLLVM recipe."
            )

    if problems:
        raise RecipeError(
            "ASAP7 install prerequisites not met (nothing was changed):\n  - "
            + "\n  - ".join(problems)
        )
    return compiler


# --- Ref resolution --------------------------------------------------------


def _ls_remote(repo_url: str, branch: str) -> str | None:
    proc = subprocess.run(
        ["git", "ls-remote", repo_url, f"refs/heads/{branch}"],
        capture_output=True, text=True, timeout=60, check=False,
    )
    first = (proc.stdout or "").split()
    return first[0] if proc.returncode == 0 and first else None


def resolve_ref(recipe: IICRecipe, version: str | None) -> str:
    """The commit to install: an explicit sha or branch, else the pin, else the branch head."""
    target = version or recipe.pin or recipe.branch
    if _SHA_RE.match(target):
        return target
    sha = _ls_remote(recipe.repo_url, target)
    if sha is None:
        raise RecipeError(f"No branch '{target}' in {recipe.repo_url}.")
    return sha


# --- Installer -------------------------------------------------------------


def _git(clone: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(clone), *args], capture_output=True, text=True, check=True
    ).stdout


def local_fingerprint(clone: Path, sha: str, recipe: IICRecipe, env: dict[str, str]) -> str:
    """Fingerprint from a local checkout; equals the updater's API-based one."""
    overlay_tree = _git(clone, "rev-parse", f"{sha}:{recipe.overlay}").strip()
    blobs = {}
    for line in _git(clone, "ls-tree", sha, f"{recipe.script_dir}/").splitlines():
        meta, path = line.split("\t", 1)
        _mode, kind, obj = meta.split()
        name = path.rsplit("/", 1)[-1]
        if kind == "blob":
            blobs[name] = obj
    selected = {n: blobs[n] for n in select_scripts(blobs, recipe.script_patterns)}
    return recipe_fingerprint(overlay_tree, selected, env)


def _read_checkout(clone: Path, recipe: IICRecipe) -> tuple[str, str, str, str]:
    """(full sha, script text, Dockerfile text, fingerprint) of the checkout."""
    sha = _git(clone, "rev-parse", "HEAD").strip()
    script_text = (clone / recipe.script).read_text()
    docker_text = (clone / recipe.dockerfile).read_text()
    fp = local_fingerprint(clone, sha, recipe, script_env(docker_text, script_text))
    return sha, script_text, docker_text, fp


def _with_git_config(env: dict[str, str], key: str, value: str) -> dict[str, str]:
    """Append one setting via git's GIT_CONFIG_COUNT mechanism (git ≥ 2.31).

    Affects only the child process, and keeps any settings the user already
    passes this way (e.g. a proxy).
    """
    count = int(env.get("GIT_CONFIG_COUNT", "0") or 0)
    return {
        **env,
        "GIT_CONFIG_COUNT": str(count + 1),
        f"GIT_CONFIG_KEY_{count}": key,
        f"GIT_CONFIG_VALUE_{count}": value,
    }


def _swap_into_place(new: Path, dest: Path, work: Path) -> None:
    """Replace `dest` with `new` by rename; restore the old one on failure."""
    if dest.exists() or dest.is_symlink():
        previous = work / "previous"
        os.rename(dest, previous)
        try:
            os.rename(new, dest)
        except OSError:
            os.rename(previous, dest)
            raise
    else:
        os.rename(new, dest)


class IICRecipeInstaller:
    def install(
        self,
        pdk_name: str,
        *,
        recipe: IICRecipe,
        pdk_root: Path,
        artifacts: tuple[str, ...],
        version: str | None = None,
    ) -> tuple[str, str]:
        """Build and install; return (short commit, recipe fingerprint)."""
        pdk_root = Path(pdk_root)
        dest = pdk_root / recipe.output_dir
        if (dest / ".git").exists():
            raise RecipeError(
                f"{dest} is a git clone from an older pdksetup (the raw upstream "
                f"{pdk_name} checkout). Remove it with `pdk uninstall {pdk_name}`, "
                f"then install again. Nothing was changed."
            )
        compiler = check_prereqs()
        sha = resolve_ref(recipe, version)

        pdk_root.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(dir=pdk_root, prefix=".pdksetup_tmp_"))
        try:
            clone = work / "iic"
            run(["git", "clone", "--quiet", "--filter=blob:none", "--no-checkout",
                 recipe.repo_url, str(clone)])
            run(["git", "-C", str(clone), "sparse-checkout", "set", "--no-cone",
                 f"/{recipe.script_dir}/", f"/{recipe.overlay}/", f"/{recipe.dockerfile}"])
            try:
                run(["git", "-C", str(clone), "checkout", "--quiet", sha])
            except subprocess.CalledProcessError as exc:
                raise RecipeError(
                    f"Commit {sha[:8]} is not in {recipe.repo_url} (upstream history "
                    f"may have been rewritten). Try `pdk install {pdk_name} "
                    f"--version {recipe.branch}`, or upgrade pdksetup. Nothing was changed."
                ) from exc
            full_sha, script_text, docker_text, fingerprint = _read_checkout(clone, recipe)

            # The patched copy sits next to the original: the script finds its
            # helpers and overlay relative to its own location.
            script = clone / recipe.script
            patched = script.with_name(script.stem + ".pdksetup" + script.suffix)
            patched.write_text(patch_src_dir(script_text))

            shim = work / "tools" / "openvaf" / "bin" / "openvaf"
            shim.parent.mkdir(parents=True)
            shim.write_text('#!/bin/sh\nexec "$PDKSETUP_OPENVAF" "$@"\n')
            shim.chmod(0o755)

            stage = work / "root"
            stage.mkdir()
            env = {
                **os.environ,
                **script_env(docker_text, script_text),
                "PDK_ROOT": str(stage),
                "TOOLS": str(work / "tools"),
                "PDKSETUP_SRC_DIR": str(work / "src"),
                "PDKSETUP_OPENVAF": compiler,
            }
            # The script checks out commits by sha; git's detached-HEAD
            # advice would print a paragraph per source repo.
            env = _with_git_config(env, "advice.detachedHead", "false")
            print(
                f"Building {pdk_name} from IIC-OSIC-TOOLS {full_sha[:8]} "
                f"(about a minute; compiles BSIM-CMG with {Path(compiler).name})...",
                flush=True,
            )
            run(["bash", str(patched)], env=env, cwd=str(work))

            built = stage / recipe.output_dir
            missing = [a for a in artifacts if not (built / a).exists()]
            if missing:
                raise RecipeError(
                    "The IIC recipe finished but these files are missing: "
                    + ", ".join(missing) + ". Nothing was changed."
                )
            _swap_into_place(built, dest, work)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        return full_sha[:8], fingerprint


# --- Remote fingerprint (for check-updates) --------------------------------


def remote_fingerprint(recipe: IICRecipe, get_json) -> tuple[str, str]:
    """(short head sha, fingerprint) of `recipe.branch`, via the GitHub API.

    `get_json(path)` returns the decoded JSON of `GET /repos/<repo>/<path>`.
    Uses the same object IDs as `local_fingerprint`, so they agree by
    construction for identical content.
    """
    ref = f"?ref={recipe.branch}"
    head = get_json(f"commits/{recipe.branch}")["sha"]

    parent, overlay_name = recipe.overlay.rsplit("/", 1)
    overlay_tree = next(
        e["sha"] for e in get_json(f"contents/{parent}{ref}")
        if e["name"] == overlay_name and e["type"] == "dir"
    )
    blobs = {
        e["name"]: e["sha"] for e in get_json(f"contents/{recipe.script_dir}{ref}")
        if e["type"] == "file"
    }
    selected = {n: blobs[n] for n in select_scripts(blobs, recipe.script_patterns)}

    def text(path: str) -> str:
        return base64.b64decode(get_json(f"contents/{path}{ref}")["content"]).decode()

    env = script_env(text(recipe.dockerfile), text(recipe.script))
    return head[:8], recipe_fingerprint(overlay_tree, selected, env)
