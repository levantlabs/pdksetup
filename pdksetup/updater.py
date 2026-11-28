from dataclasses import dataclass

import requests

from pdksetup.installers.iic import remote_fingerprint
from pdksetup.registry import PDKEntry
from pdksetup.state import State

GITHUB_API = "https://api.github.com"


@dataclass(frozen=True)
class UpdateResult:
    pdk_name: str
    installed: str | None
    latest: str | None
    update_available: bool


class Updater:
    def check(self, entry: PDKEntry, *, state: State) -> UpdateResult:
        if entry.version_source == "iic_recipe":
            return self._check_iic_recipe(entry, state=state)
        pdk_name = entry.name
        installed = state.get_version(pdk_name) or state.get_commit(pdk_name)
        is_installed = state.is_installed(pdk_name)

        latest = self._fetch_latest(entry)

        if not is_installed or latest is None:
            return UpdateResult(pdk_name, installed, latest, update_available=False)

        update_available = latest != installed
        return UpdateResult(pdk_name, installed, latest, update_available)

    def _fetch_latest(self, entry: PDKEntry) -> str | None:
        if entry.version_source == "volare":
            return None
        if entry.version_source == "github_tag":
            return self._fetch_latest_tag(entry.source_url)
        if entry.version_source == "github_release":
            return self._fetch_latest_release(entry.source_url)
        if entry.version_source == "github_commit":
            return self._fetch_latest_commit(entry.source_url)
        return None

    def _fetch_latest_tag(self, source_url: str) -> str | None:
        repo = _repo_path(source_url)
        try:
            r = requests.get(f"{GITHUB_API}/repos/{repo}/tags", timeout=10)
            r.raise_for_status()
            tags = r.json()
        except (requests.RequestException, ValueError):
            return None
        return tags[0]["name"] if tags else None

    def _fetch_latest_release(self, source_url: str) -> str | None:
        repo = _repo_path(source_url)
        try:
            r = requests.get(f"{GITHUB_API}/repos/{repo}/releases/latest", timeout=10)
            if r.status_code == 404:
                return self._fetch_latest_tag(source_url)
            r.raise_for_status()
            return r.json().get("tag_name")
        except (requests.RequestException, ValueError):
            return None

    def _fetch_latest_commit(self, source_url: str) -> str | None:
        repo = _repo_path(source_url)
        try:
            r = requests.get(f"{GITHUB_API}/repos/{repo}", timeout=10)
            r.raise_for_status()
            default_branch = r.json().get("default_branch", "main")
            r = requests.get(
                f"{GITHUB_API}/repos/{repo}/commits/{default_branch}", timeout=10
            )
            r.raise_for_status()
            return r.json()["sha"][:8]
        except (requests.RequestException, ValueError, KeyError):
            return None


    def _check_iic_recipe(self, entry: PDKEntry, *, state: State) -> UpdateResult:
        """Compare recipe content, not commit IDs.

        The same recipe on a newer commit (or after IIC merges `next_release`
        into `main`) has the same fingerprint, so it is not an update.
        """
        name = entry.name
        installed = state.get_commit(name)
        repo = _repo_path(entry.iic_recipe.repo_url)

        def get_json(path: str):
            r = requests.get(f"{GITHUB_API}/repos/{repo}/{path}", timeout=10)
            r.raise_for_status()
            return r.json()

        try:
            head, remote_fp = remote_fingerprint(entry.iic_recipe, get_json)
        except (requests.RequestException, ValueError, KeyError, StopIteration):
            return UpdateResult(name, installed, None, update_available=False)

        if not state.is_installed(name):
            return UpdateResult(name, installed, head, update_available=False)
        if state.get_fingerprint(name) == remote_fp:
            return UpdateResult(name, installed, installed, update_available=False)
        return UpdateResult(name, installed, head, update_available=True)


def _repo_path(source_url: str) -> str:
    return (
        source_url.replace("https://github.com/", "")
        .rstrip("/")
        .removesuffix(".git")
    )
