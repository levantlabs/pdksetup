import re
import shutil
import subprocess
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

INSTALL_DEPS = ["git", "python3"]  # required by all installers

# Short hint strings shown when a runtime tool isn't on PATH. Prefer the
# distro-packaged name where most users will succeed with `apt install`, and
# a source URL otherwise. Missing tools never block an install — this is
# purely for user guidance.
RUNTIME_TOOL_HINTS: dict[str, str] = {
    "magic": "https://github.com/RTimothyEdwards/magic",
    "klayout": "apt install klayout  |  https://www.klayout.org",
    "xschem": "https://github.com/StefanSchippers/xschem",
    "ngspice": "apt install ngspice  |  http://ngspice.sourceforge.net",
    "netgen": "apt install netgen-lvs",
    "openroad": "https://github.com/The-OpenROAD-Project/OpenROAD",
    "yosys": "apt install yosys  |  https://github.com/YosysHQ/yosys",
    "Xyce": "https://xyce.sandia.gov",
}

# How to read a tool's major version: regex applied to `<tool> --version`
# output. Tools not listed here are only checked for presence.
VERSION_PROBES: dict[str, str] = {
    "ngspice": r"ngspice-(\d+)",
}


def tool_major_version(tool: str, path: str) -> int | None:
    """Major version of the tool at `path`, or None if it can't be determined.

    Never raises: an unreadable version is reported as unknown, not as old.
    """
    pattern = VERSION_PROBES.get(tool)
    if pattern is None:
        return None
    try:
        proc = subprocess.run(
            [path, "--version"], capture_output=True, text=True, timeout=10, check=False
        )
    except (OSError, subprocess.SubprocessError):
        return None
    match = re.search(pattern, (proc.stdout or "") + (proc.stderr or ""))
    return int(match.group(1)) if match else None


def check_runtime_tools(tools: tuple[str, ...]) -> list[tuple[str, str | None]]:
    """Return [(tool_name, path_or_None)] for each tool in `tools`.

    Uses shutil.which() to detect presence on PATH. Never raises.
    """
    return [(t, shutil.which(t)) for t in tools]


@dataclass
class DepCheckResult:
    missing_required: list[str] = field(default_factory=list)
    missing_optional: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return len(self.missing_required) == 0


def check_deps(required: list[str], optional: list[str]) -> DepCheckResult:
    result = DepCheckResult()
    for dep in required:
        if not shutil.which(dep):
            result.missing_required.append(dep)
    for dep in optional:
        if not shutil.which(dep):
            result.missing_optional.append(dep)
    return result


@contextmanager
def temp_install_dir(target: Path):
    # Ensure target.parent (typically pdk_root) exists, otherwise mkdtemp
    # raises FileNotFoundError on a brand-new install root.
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(dir=target.parent, prefix=".pdksetup_tmp_"))
    try:
        yield tmp
        # success: move contents into target
        target.mkdir(parents=True, exist_ok=True)
        for item in tmp.iterdir():
            shutil.move(str(item), str(target / item.name))
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def run(cmd: list[str], **kwargs) -> subprocess.CompletedProcess:
    kwargs.setdefault("check", True)
    return subprocess.run(cmd, **kwargs)
