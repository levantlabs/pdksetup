from dataclasses import dataclass

import requests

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


def _repo_path(source_url: str) -> str:
    return (
        source_url.replace("https://github.com/", "")
        .rstrip("/")
        .removesuffix(".git")
    )
