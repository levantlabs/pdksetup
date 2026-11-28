import json
import sys
from datetime import datetime, timezone
from pathlib import Path


class State:
    def __init__(self, pdk_root: Path) -> None:
        self._path = pdk_root / ".pdksetup" / "state.json"
        self._corruption_warned = False

    def _read(self) -> dict:
        if not self._path.exists():
            return {}
        try:
            return json.loads(self._path.read_text())
        except json.JSONDecodeError:
            if not self._corruption_warned:
                print(
                    f"warning: state file {self._path} is unreadable; "
                    "treating as empty (re-running an install will overwrite it)",
                    file=sys.stderr,
                )
                self._corruption_warned = True
            return {}

    def _write(self, data: dict) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(json.dumps(data, indent=2))

    def record(
        self,
        name: str,
        *,
        version: str | None,
        commit: str | None = None,
        fingerprint: str | None = None,
    ) -> None:
        data = self._read()
        entry = {
            "version": version,
            "commit": commit,
            "installed_at": datetime.now(timezone.utc).isoformat(),
        }
        if fingerprint is not None:
            entry["fingerprint"] = fingerprint
        data[name] = entry
        self._write(data)

    def get_fingerprint(self, name: str) -> str | None:
        return self._read().get(name, {}).get("fingerprint")

    def remove(self, name: str) -> None:
        data = self._read()
        if name in data:
            del data[name]
            self._write(data)

    def get_version(self, name: str) -> str | None:
        return self._read().get(name, {}).get("version")

    def get_commit(self, name: str) -> str | None:
        return self._read().get(name, {}).get("commit")

    def is_installed(self, name: str) -> bool:
        return name in self._read()

    def list_installed(self) -> list[str]:
        return list(self._read().keys())
