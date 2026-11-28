"""Tests for scripts/scan_release.py, run as a subprocess on throwaway repos.

The scanner is copied out of this repo for each test so it never falls back to
the maintainer's private .release-remote. Sensitive-looking strings are built
at runtime so this file itself passes the real scan.
"""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCANNER = Path(__file__).resolve().parents[1] / "scripts" / "scan_release.py"
IDENTITY = "Test Person <tester@example.com>"
HOME_PATH = "/ho" + "me/alice"
EMAIL = "alice" + "@" + "corp.com"
TOKEN = "gh" + "p_" + "a" * 30
AI_TRAILER = "Co-Authored" + "-By: Claude <noreply" + "@" + "anthropic.com>"


def _git(repo: Path, *args: str, env=None) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false", *args],
        capture_output=True, text=True, check=True, env=env,
    ).stdout


@pytest.fixture
def tool(tmp_path):
    """A private copy of the scanner, outside any repo with a .release-remote."""
    dest = tmp_path / "tool" / "scripts" / "scan_release.py"
    dest.parent.mkdir(parents=True)
    shutil.copy(SCANNER, dest)
    return dest


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "repo"
    r.mkdir()
    _git(r, "init", "-q", "-b", "main")
    _git(r, "config", "user.name", "Test Person")
    _git(r, "config", "user.email", "tester@example.com")
    (r / "README.md").write_text("A clean project.\n")
    _git(r, "add", "-A")
    _git(r, "commit", "-q", "-m", "init")
    return r


def _commit(repo: Path, message: str, files: dict[str, str] | None = None, env=None) -> str:
    for name, text in (files or {"change.txt": message}).items():
        (repo / name).write_text(text)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message, env=env)
    return _git(repo, "rev-parse", "HEAD").strip()


def _scan(tool, root, *args, names="zebracorp", identities=IDENTITY, monkeypatch=None):
    env = {"PATH": "/usr/bin:/bin", "HOME": str(root.parent)}
    if names is not None:
        env["RELEASE_PRIVATE_NAMES"] = names
    if identities is not None:
        env["RELEASE_IDENTITIES"] = identities
    proc = subprocess.run([sys.executable, "-I", str(tool), str(root), *args],
                          capture_output=True, text=True, env=env, check=False)
    return proc.returncode, proc.stdout


def test_clean_repo_passes(tool, repo):
    assert _scan(tool, repo, "--history")[0] == 0


def test_unarmed_without_private_names_refuses(tool, repo):
    code, out = _scan(tool, repo, names=None)
    assert code == 3 and "UNARMED" in out


def test_explicitly_empty_list_arms(tool, repo):
    assert _scan(tool, repo, names="")[0] == 0


def test_private_name_is_found_but_never_printed(tool, repo):
    _commit(repo, "docs", {"notes.md": "see the ZebraCorp cluster\n"})
    code, out = _scan(tool, repo)
    assert code == 1
    assert "notes.md:1: private-name" in out
    assert "zebracorp" not in out.lower()


@pytest.mark.parametrize("text,rule", [
    (HOME_PATH + "/pdk", "home-path"),
    ("contact " + EMAIL, "email"),
    ("token=" + TOKEN, "access-token"),
    ("built from a session at claude" + ".ai/code/x", "ai-attribution"),
])
def test_secrets_and_identity_shapes_are_found_without_echo(tool, repo, text, rule):
    _commit(repo, "add", {"f.txt": text + "\n"})
    code, out = _scan(tool, repo)
    assert code == 1 and f"f.txt:1: {rule}" in out
    assert TOKEN not in out and EMAIL not in out


def test_public_project_data_is_allowlisted(tool, repo):
    _commit(repo, "meta", {"f.txt": "info" + "@levant-labs.com\n/ho" + "me/you/pdk\n"
                                    "https://github.com/levantlabs/pdksetup\n"})
    assert _scan(tool, repo)[0] == 0


def test_tracked_private_config_is_refused(tool, repo):
    _commit(repo, "oops", {".release-remote": 'RELEASE_PRIVATE_NAMES="x"\n'})
    code, out = _scan(tool, repo, names=None, identities=None)
    assert code == 2 and "untracked and gitignored" in out


def test_gitignored_private_config_is_read(tool, repo):
    _commit(repo, "ignore", {".gitignore": ".release-remote\n"})
    (repo / ".release-remote").write_text('RELEASE_PRIVATE_NAMES="zebracorp"\n')
    _commit(repo, "docs", {"notes.md": "zebracorp\n"})
    code, out = _scan(tool, repo, names=None, identities=None)
    assert code == 1 and "private-name" in out


def test_history_finds_what_the_tree_no_longer_has(tool, repo):
    _commit(repo, "add", {"f.txt": HOME_PATH + "\n"})
    _commit(repo, "remove", {"f.txt": "clean\n"})
    assert _scan(tool, repo)[0] == 0
    code, out = _scan(tool, repo, "--history")
    assert code == 1 and "home-path" in out


def test_new_ai_trailer_fails_but_historical_one_is_exempt(tool, repo):
    old = _commit(repo, "old work\n\n" + AI_TRAILER, {"a.txt": "a"})
    tool.write_text(tool.read_text().replace(
        "HISTORICAL_CUTOFF = '", f"HISTORICAL_CUTOFF = '{old}'  # was '"))
    assert _scan(tool, repo, "--history")[0] == 0

    new = _commit(repo, "new work\n\n" + AI_TRAILER, {"b.txt": "b"})
    code, out = _scan(tool, repo, "--history")
    assert code == 1
    assert f"{new[:12]} [commit]:" in out and "ai-attribution" in out
    assert old[:12] not in out


def test_human_squash_merge_coauthor_is_allowed(tool, repo):
    _commit(repo, "feature\n\nCo-authored-by: Pat <12345+pat@users.noreply.github.com>", {"c.txt": "c"})
    assert _scan(tool, repo, "--history")[0] == 0


def test_identity_outside_allowlist_is_found(tool, repo):
    import os
    env = {**os.environ, "GIT_AUTHOR_NAME": "Someone", "GIT_AUTHOR_EMAIL": "s@example.org"}
    _commit(repo, "x", env=env)
    code, out = _scan(tool, repo, "--history")
    assert code == 1 and "author outside allowlist" in out


def test_github_web_merge_committer_is_allowed(tool, repo):
    import os
    env = {**os.environ, "GIT_COMMITTER_NAME": "GitHub", "GIT_COMMITTER_EMAIL": "noreply@github.com"}
    _commit(repo, "merged in the web UI", env=env)
    assert _scan(tool, repo, "--history")[0] == 0


def test_history_without_identities_is_refused(tool, repo):
    code, out = _scan(tool, repo, "--history", identities=None)
    assert code == 2 and "RELEASE_IDENTITIES" in out


def test_history_ignores_local_only_branches(tool, repo):
    _git(repo, "checkout", "-q", "-b", "scratch")
    _commit(repo, "local only", {"f.txt": HOME_PATH + "\n"})
    _git(repo, "checkout", "-q", "main")
    assert _scan(tool, repo, "--history")[0] == 0


def test_plain_directory_is_scanned_like_an_unpacked_dist(tool, tmp_path):
    d = tmp_path / "unpacked" / "pkg-1.0"
    d.mkdir(parents=True)
    (d / "PKG-INFO").write_text("Author-email: " + EMAIL + "\n")
    code, out = _scan(tool, tmp_path / "unpacked")
    assert code == 1 and "pkg-1.0/PKG-INFO:1: email" in out
