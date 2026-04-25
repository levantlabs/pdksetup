import subprocess
from pathlib import Path

from pdksetup.installers.base import run, temp_install_dir


class CustomInstaller:
    """Clone (or pull) a PDK from a git repo and report the installed ref.

    `ref_strategy` controls which git ref gets recorded in state.json so that
    `pdk check-updates` later compares like-for-like against the remote:

    - "commit" (default): short SHA via `git rev-parse --short HEAD`. Use for
      registry entries with version_source="github_commit".
    - "tag": latest tag via `git describe --tags --abbrev=0`. Use for entries
      with version_source="github_tag" or "github_release".
    """

    def install(
        self,
        pdk_name: str,
        *,
        source_url: str,
        pdk_root: Path,
        ref_strategy: str = "commit",
    ) -> str:
        dest = pdk_root / pdk_name
        if (dest / ".git").exists():
            run(["git", "-C", str(dest), "pull", "--ff-only"])
            # Always sync submodules after pull — some PDKs (e.g. ASAP7) keep
            # their real content in submodules, and a plain clone/pull without
            # this step leaves an almost-empty skeleton.
            run(["git", "-C", str(dest), "submodule", "update", "--init", "--recursive"])
        else:
            with temp_install_dir(dest) as tmp:
                run(["git", "clone", "--recurse-submodules", source_url, str(tmp)])
        return self._current_ref(dest, strategy=ref_strategy)

    def _current_ref(self, dest: Path, *, strategy: str = "commit") -> str:
        if strategy == "tag":
            cmd = ["git", "-C", str(dest), "describe", "--tags", "--abbrev=0"]
        else:
            cmd = ["git", "-C", str(dest), "rev-parse", "--short", "HEAD"]
        result = subprocess.run(cmd, capture_output=True, text=True)
        return result.stdout.strip() if result.returncode == 0 else "unknown"
