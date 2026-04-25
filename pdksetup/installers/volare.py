import subprocess
from pathlib import Path
from pdksetup.installers.base import run


class VolareInstaller:
    def install(self, pdk_name: str, *, pdk_root: Path, version: str | None) -> str:
        if version is None:
            version = self._latest_version(pdk_name, pdk_root)
        run(
            ["volare", "fetch", "--pdk", pdk_name, "--pdk-root", str(pdk_root), version],
            check=True,
        )
        run(
            ["volare", "enable", "--pdk", pdk_name, "--pdk-root", str(pdk_root), version],
            check=True,
        )
        return version

    def _latest_version(self, pdk_name: str, pdk_root: Path) -> str:
        versions = self.list_versions(pdk_name, pdk_root=pdk_root)
        if not versions:
            raise RuntimeError(f"No versions found for {pdk_name}")
        return versions[0]

    def list_versions(self, pdk_name: str, *, pdk_root: Path) -> list[str]:
        result = subprocess.run(
            ["volare", "ls-remote", "--pdk", pdk_name, "--pdk-root", str(pdk_root)],
            check=True,
            capture_output=True,
            text=True,
        )
        return [line.strip() for line in result.stdout.splitlines() if line.strip()]
