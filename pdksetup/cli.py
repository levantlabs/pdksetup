from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

from pdksetup.config import CONFIG_PATH, Config
from pdksetup.installers.base import (
    INSTALL_DEPS,
    RUNTIME_TOOL_HINTS,
    check_deps,
    check_runtime_tools,
    tool_major_version,
)
from pdksetup.installers.custom import CustomInstaller
from pdksetup.installers.iic import IICRecipeInstaller
from pdksetup.installers.volare import VolareInstaller
from pdksetup.registry import REGISTRY, REGISTRY_BY_NAME, PDKEntry
from pdksetup.state import State
from pdksetup.updater import Updater

# On a real terminal, let Rich auto-fit. When stdout is piped or captured
# (CI, CliRunner, redirected output) Rich would otherwise default to 80
# columns and truncate PDK names mid-string with an ellipsis, so we widen.
console = Console(width=None if sys.stdout.isatty() else 200)

_PDK_ROOT_OPTION = click.option(
    "--pdk-root",
    type=click.Path(),
    default=None,
    help="Override PDK_ROOT for this invocation.",
)

_CONFIG_OPTION = click.option(
    "--config",
    "config_path",
    type=click.Path(),
    default=None,
    help="Use a different config.toml instead of ~/.config/pdksetup/config.toml.",
)

_HERE_OPTION = click.option(
    "--here",
    is_flag=True,
    default=False,
    help="Use the current working directory as pdk_root (shorthand for --pdk-root $PWD).",
)


def _resolve_pdk_root(
    ctx: click.Context, pdk_root: str | None, here: bool = False
) -> str | None:
    """Resolution order: --here > --pdk-root (subcommand) > --pdk-root (group)."""
    if here:
        return os.getcwd()
    return pdk_root if pdk_root is not None else ctx.obj.get("pdk_root_flag")


def _resolve_config_path(ctx: click.Context, config_path: str | None) -> Path | None:
    """Subcommand --config wins over group --config. Returns Path or None."""
    chosen = config_path if config_path is not None else ctx.obj.get("config_path")
    return Path(chosen) if chosen is not None else None


def _ensure_post_install_links(pdk: PDKEntry, pdk_root: Path) -> None:
    """Create or repair the registry-declared symlinks under pdk_root.

    A correct link is left alone; a wrong or dangling symlink is replaced.
    Anything that isn't a symlink is never clobbered — warn and move on.
    """
    for link_name, target in pdk.post_install_links:
        link = pdk_root / link_name
        if link.is_symlink():
            if os.readlink(link) == target:
                continue
            link.unlink()
        elif link.exists():
            console.print(
                f"[yellow]Warning:[/yellow] {link} exists but is not a symlink "
                f"(expected a link to {target}); leaving it untouched. Upstream "
                f"tooling may not resolve $PDK_ROOT/{link_name} correctly."
            )
            continue
        os.symlink(target, link)


def _post_install_links_ok(pdk: PDKEntry, pdk_root: Path) -> bool:
    """True when every declared link exists, points as declared, and resolves."""
    for link_name, target in pdk.post_install_links:
        link = pdk_root / link_name
        if not (link.is_symlink() and os.readlink(link) == target and link.exists()):
            return False
    return True


def _missing_post_install_artifacts(pdk: PDKEntry, dest: Path) -> list[str]:
    """Relative paths from post_install_artifacts that don't exist under dest."""
    return [a for a in pdk.post_install_artifacts if not (dest / a).exists()]


def _post_install_label(pdk: PDKEntry) -> str:
    return pdk.post_install_label or "post-install artifacts"


def _find_build_tool(pdk: PDKEntry) -> str | None:
    """First tool from post_install_build_requires found on PATH, if any."""
    return next(
        (t for t in pdk.post_install_build_requires if shutil.which(t)), None
    )


def _run_post_install_build(pdk: PDKEntry, dest: Path) -> None:
    """Build the PDK's post-install artifacts if a required tool is on PATH.

    Silently skips when no tool from post_install_build_requires is found
    (the post-install note then guides the user). Build failures warn but
    never block the install — success is judged afterwards by re-checking
    the artifacts, not by trusting the exit code alone.
    """
    tool = _find_build_tool(pdk)
    if pdk.post_install_build_requires and tool is None:
        return
    label = _post_install_label(pdk)
    console.print(f"Compiling {label}" + (f" (using {tool})..." if tool else "..."))
    cwd = dest / pdk.post_install_build_cwd if pdk.post_install_build_cwd else dest
    try:
        proc = subprocess.run(list(pdk.post_install_build_cmd), cwd=cwd)
    except OSError as exc:
        console.print(
            f"[yellow]Warning:[/yellow] could not run the {label} build "
            f"({exc}); follow the manual steps below."
        )
        return
    if proc.returncode != 0:
        console.print(
            f"[yellow]Warning:[/yellow] {label} build exited with code "
            f"{proc.returncode}; follow the manual steps below."
        )


def _pdk_flags(pdk: PDKEntry, *, installed: bool, pdk_root: Path) -> str:
    """Flags-column text shared by `status` and `check-updates`."""
    parts = []
    if pdk.experimental:
        parts.append("EXPERIMENTAL")
    if not pdk.fabricatable:
        parts.append("SIMULATION")
    if installed and pdk.post_install_artifacts:
        label = _post_install_label(pdk)
        dest = pdk_root / pdk.name
        if _missing_post_install_artifacts(pdk, dest):
            parts.append(f"[yellow]{label}: MISSING[/yellow]")
        elif _post_install_artifacts_stale(pdk, dest):
            parts.append(f"[yellow]{label}: STALE[/yellow]")
        else:
            parts.append(f"{label}: compiled")
    if installed and pdk.post_install_links and not _post_install_links_ok(pdk, pdk_root):
        for link_name, _ in pdk.post_install_links:
            parts.append(
                f"[yellow]{link_name} link: MISSING (reinstall to fix)[/yellow]"
            )
    return " ".join(parts)


def _post_install_artifacts_stale(pdk: PDKEntry, dest: Path) -> bool:
    """True when any source file is newer than the oldest artifact.

    Call only when no artifacts are missing. Sources that don't exist on disk
    contribute nothing, so an absent source tree never reports stale.
    """
    if not pdk.post_install_sources or not pdk.post_install_artifacts:
        return False
    source_mtimes = []
    for src in pdk.post_install_sources:
        path = dest / src
        if path.is_file():
            source_mtimes.append(path.stat().st_mtime)
        elif path.is_dir():
            source_mtimes.extend(
                f.stat().st_mtime for f in path.rglob("*") if f.is_file()
            )
    if not source_mtimes:
        return False
    oldest_artifact = min((dest / a).stat().st_mtime for a in pdk.post_install_artifacts)
    return max(source_mtimes) > oldest_artifact


def _print_runtime_tools(pdk: PDKEntry) -> None:
    """Render the runtime-tools availability block printed after install."""
    if not pdk.runtime_tools:
        return
    console.print("")
    console.print("Runtime tools for this PDK:")
    missing: list[str] = []
    minimums = {tool: (major, why) for tool, major, why in pdk.runtime_tool_min_versions}
    for name, path in check_runtime_tools(pdk.runtime_tools):
        if path and name in minimums:
            major, why = minimums[name]
            found = tool_major_version(name, path)
            if found is not None and found < major:
                console.print(
                    f"  [red]✗[/red] {name}  ({path} is {name}-{found}; "
                    f"needs ≥ {major} for {why}; distro packages are often older — "
                    f"see the README's \"Getting a newer {name}\")"
                )
                missing.append(name)
                continue
            label = f"{path}, {name}-{found}" if found is not None else path
            console.print(f"  [green]✓[/green] {name}  [dim]({label})[/dim]")
        elif path:
            console.print(f"  [green]✓[/green] {name}  [dim]({path})[/dim]")
        else:
            hint = RUNTIME_TOOL_HINTS.get(name)
            suffix = f" — {hint}" if hint else ""
            console.print(f"  [red]✗[/red] {name}  (not found{suffix})")
            missing.append(name)
    if missing:
        console.print(
            "[dim]Missing tools don't block the install; they only limit "
            "what you can do with this PDK. See IIC-OSIC-TOOLS for a "
            "container with the full stack.[/dim]"
        )


def _install_and_record(
    pdk: PDKEntry, *, config: Config, state: State, version: str | None
) -> str:
    """Install a single PDK, record state, print runtime-tools info, return version."""
    if pdk.install_strategy == "volare":
        installer = VolareInstaller()
        installed_version = installer.install(
            pdk.name, pdk_root=config.pdk_root, version=version
        )
        state.record(pdk.name, version=installed_version)
    elif pdk.install_strategy == "custom":
        # Pick the ref strategy that matches what Updater will compare against.
        # Mismatches caused check-updates to perpetually report "update available".
        ref_strategy = "commit" if pdk.version_source == "github_commit" else "tag"
        installer = CustomInstaller()
        installed_ref = installer.install(
            pdk.name,
            source_url=pdk.source_url,
            pdk_root=config.pdk_root,
            ref_strategy=ref_strategy,
        )
        if pdk.version_source == "github_commit":
            state.record(pdk.name, version=None, commit=installed_ref)
        else:
            state.record(pdk.name, version=installed_ref)
        installed_version = installed_ref
    elif pdk.install_strategy == "iic_recipe":
        installed_ref, fingerprint = IICRecipeInstaller().install(
            pdk.name,
            recipe=pdk.iic_recipe,
            pdk_root=config.pdk_root,
            artifacts=pdk.post_install_artifacts,
            version=version,
        )
        state.record(pdk.name, version=None, commit=installed_ref, fingerprint=fingerprint)
        installed_version = installed_ref
    else:
        raise ValueError(f"Unknown install_strategy {pdk.install_strategy!r}")

    console.print(f"[green]✓ {pdk.display_name} installed.[/green]")
    _ensure_post_install_links(pdk, Path(config.pdk_root))
    _print_runtime_tools(pdk)
    if pdk.post_install_note:
        dest = Path(config.pdk_root) / pdk.name

        def _artifact_state() -> tuple[bool, bool]:
            # No declared artifacts means we can't verify — treat as missing
            # so the note is always shown.
            m = not pdk.post_install_artifacts or bool(
                _missing_post_install_artifacts(pdk, dest)
            )
            return m, (not m and _post_install_artifacts_stale(pdk, dest))

        missing, stale = _artifact_state()
        if (missing or stale) and pdk.post_install_build_cmd:
            _run_post_install_build(pdk, dest)
            missing, stale = _artifact_state()
        note = pdk.post_install_note.format(dest=dest, root=Path(config.pdk_root))
        if missing or stale:
            console.print("")
            if stale:
                console.print(
                    f"[yellow]Note:[/yellow] The compiled {_post_install_label(pdk)} "
                    "are older than the sources they were built from (likely a "
                    "PDK update) — rebuild them:"
                )
                console.print(note)
            else:
                console.print(f"[yellow]Note:[/yellow] {note}")
        else:
            if pdk.post_install_label:
                console.print(
                    f"  [green]✓[/green] {pdk.post_install_label}: compiled"
                )
            if pdk.post_install_ready_note:
                console.print(
                    pdk.post_install_ready_note.format(
                        dest=dest, root=Path(config.pdk_root)
                    )
                )
    return installed_version


@click.group()
@click.option("--pdk-root", type=click.Path(), default=None, help="Override PDK_ROOT.")
@click.option(
    "--config",
    "config_path",
    type=click.Path(),
    default=None,
    help="Use a different config.toml instead of ~/.config/pdksetup/config.toml.",
)
@click.pass_context
def main(ctx: click.Context, pdk_root: str | None, config_path: str | None) -> None:
    """pdksetup — install and manage open-source PDKs."""
    ctx.ensure_object(dict)
    ctx.obj["pdk_root_flag"] = pdk_root
    ctx.obj["config_path"] = config_path


@main.command()
@click.argument("pdk_name", required=False)
@click.option("--all", "install_all", is_flag=True, help="Install every fabricatable PDK in the registry.")
@click.option("--skip-experimental", is_flag=True, help="Skip experimental PDKs when using --all.")
@click.option(
    "--include-simulation",
    is_flag=True,
    help="Include simulation-only PDKs (ASAP7, ASAP5, FreePDK45) when using --all.",
)
@click.option(
    "--version",
    default=None,
    help="Version to install: a volare version (sky130, gf180mcu) or an "
    "IIC-OSIC-TOOLS commit/branch (asap7).",
)
@_PDK_ROOT_OPTION
@_HERE_OPTION
@_CONFIG_OPTION
@click.pass_context
def install(
    ctx: click.Context,
    pdk_name: str | None,
    install_all: bool,
    skip_experimental: bool,
    include_simulation: bool,
    version: str | None,
    pdk_root: str | None,
    here: bool,
    config_path: str | None,
) -> None:
    """Install a PDK (or all PDKs with --all)."""
    cfg = Config.load(
        pdk_root_flag=_resolve_pdk_root(ctx, pdk_root, here=here),
        config_path=_resolve_config_path(ctx, config_path),
    )
    state = State(cfg.pdk_root)

    dep = check_deps(INSTALL_DEPS, [])
    if not dep.ok:
        raise click.ClickException(
            f"Missing required dependencies: {', '.join(dep.missing_required)}"
        )

    if install_all:
        targets = [
            p for p in REGISTRY
            if not (skip_experimental and p.experimental)
            and (include_simulation or p.fabricatable)
        ]
    else:
        if not pdk_name:
            raise click.ClickException("Provide a PDK name or use --all.")
        pdk = REGISTRY_BY_NAME.get(pdk_name)
        if pdk is None:
            raise click.ClickException(
                f"Unknown PDK: {pdk_name!r}. Run `pdk status` to list available PDKs."
            )
        targets = [pdk]

    if version is not None and any(
        p.install_strategy not in ("volare", "iic_recipe") for p in targets
    ):
        raise click.UsageError(
            "--version only supported for volare-installed PDKs (sky130, gf180mcu) "
            "and asap7 (an IIC-OSIC-TOOLS commit or branch)"
        )

    failures: list[tuple[PDKEntry, Exception]] = []
    for pdk in targets:
        console.print(f"[bold]Installing {pdk.name}[/bold] ({pdk.display_name})...")
        try:
            _install_and_record(pdk, config=cfg, state=state, version=version)
        except Exception as exc:  # noqa: BLE001 - surface every failure
            failures.append((pdk, exc))
            console.print(
                f"[red]✗ {pdk.display_name} failed:[/red] "
                f"{type(exc).__name__}: {exc}"
            )

    if failures:
        summary = ", ".join(
            f"{pdk.name} ({type(exc).__name__}: {exc})" for pdk, exc in failures
        )
        raise click.ClickException(f"{len(failures)} install(s) failed: {summary}")


@main.command()
@click.argument("pdk_name")
@click.option("--yes", is_flag=True, default=False, help="Skip the confirmation prompt.")
@_PDK_ROOT_OPTION
@_HERE_OPTION
@_CONFIG_OPTION
@click.pass_context
def uninstall(
    ctx: click.Context,
    pdk_name: str,
    yes: bool,
    pdk_root: str | None,
    here: bool,
    config_path: str | None,
) -> None:
    """Remove an installed PDK: its directory, maintained symlinks, and state."""
    cfg = Config.load(
        pdk_root_flag=_resolve_pdk_root(ctx, pdk_root, here=here),
        config_path=_resolve_config_path(ctx, config_path),
    )
    state = State(cfg.pdk_root)

    pdk = REGISTRY_BY_NAME.get(pdk_name)
    if pdk is None:
        raise click.ClickException(
            f"Unknown PDK: {pdk_name!r}. Run `pdk status` to list available PDKs."
        )
    if pdk.install_strategy == "volare":
        raise click.ClickException(
            f"{pdk.name} is managed by volare, which owns its files under "
            f"{cfg.volare_root} — remove it with `volare rm` instead."
        )

    dest = Path(cfg.pdk_root) / pdk.name
    if not state.is_installed(pdk.name) and not dest.exists():
        console.print(f"{pdk.name} is not installed at {cfg.pdk_root}; nothing to do.")
        return

    if not yes:
        click.confirm(
            f"Remove {dest}, its maintained symlinks, and its state entry?",
            abort=True,
        )

    if dest.exists():
        shutil.rmtree(dest)
    for link_name, target in pdk.post_install_links:
        link = Path(cfg.pdk_root) / link_name
        # Only remove symlinks we maintain — never a real file or directory.
        if link.is_symlink() and os.readlink(link) == target:
            link.unlink()
    state.remove(pdk.name)
    console.print(f"[green]✓ {pdk.display_name} removed.[/green]")


@main.command()
@click.argument("pdk_name", required=False)
@_PDK_ROOT_OPTION
@_HERE_OPTION
@_CONFIG_OPTION
@click.pass_context
def status(
    ctx: click.Context,
    pdk_name: str | None,
    pdk_root: str | None,
    here: bool,
    config_path: str | None,
) -> None:
    """Show installed status for every known PDK (or a single PDK)."""
    cfg = Config.load(
        pdk_root_flag=_resolve_pdk_root(ctx, pdk_root, here=here),
        config_path=_resolve_config_path(ctx, config_path),
    )
    state = State(cfg.pdk_root)

    if pdk_name:
        pdk = REGISTRY_BY_NAME.get(pdk_name)
        if pdk is None:
            raise click.ClickException(
                f"Unknown PDK: {pdk_name!r}. Run `pdk status` to list available PDKs."
            )
        targets = [pdk]
    else:
        targets = list(REGISTRY)

    console.print(f"[dim]Scanning:[/dim] {cfg.pdk_root}")

    table = Table(title="PDK Status")
    table.add_column("PDK")
    table.add_column("Display Name")
    table.add_column("Node")
    table.add_column("Installed")
    table.add_column("Version")
    table.add_column("Flags", overflow="fold", no_wrap=False)

    for pdk in targets:
        installed = state.is_installed(pdk.name)
        version = state.get_version(pdk.name) or state.get_commit(pdk.name) or "-"
        flags = _pdk_flags(pdk, installed=installed, pdk_root=Path(cfg.pdk_root))
        table.add_row(
            pdk.name,
            pdk.display_name,
            pdk.node,
            "yes" if installed else "no",
            version if installed else "-",
            flags,
        )

    console.print(table)

    if not any(state.is_installed(p.name) for p in targets):
        console.print(
            "[dim]No installs recorded at this root. If you installed elsewhere, "
            "point at it with one of:[/dim]\n"
            "  [dim]pdk status --pdk-root /path/to/root[/dim]\n"
            "  [dim]PDK_ROOT=/path/to/root pdk status[/dim]\n"
            "  [dim]pdk config set pdk_root /path/to/root[/dim]"
        )


@main.command("check-updates")
@click.argument("pdk_name", required=False)
@_PDK_ROOT_OPTION
@_HERE_OPTION
@_CONFIG_OPTION
@click.pass_context
def check_updates(
    ctx: click.Context,
    pdk_name: str | None,
    pdk_root: str | None,
    here: bool,
    config_path: str | None,
) -> None:
    """Check for available updates for installed PDKs."""
    cfg = Config.load(
        pdk_root_flag=_resolve_pdk_root(ctx, pdk_root, here=here),
        config_path=_resolve_config_path(ctx, config_path),
    )
    state = State(cfg.pdk_root)
    updater = Updater()

    if pdk_name:
        pdk = REGISTRY_BY_NAME.get(pdk_name)
        if pdk is None:
            raise click.ClickException(f"Unknown PDK: {pdk_name!r}.")
        targets = [pdk]
    else:
        installed_names = set(state.list_installed())
        targets = [p for p in REGISTRY if p.name in installed_names]

    console.print(f"[dim]Scanning:[/dim] {cfg.pdk_root}")

    if not targets:
        console.print(
            "No PDKs installed at this root. Run `pdk install <name>` first, "
            "or point at a different root with `--pdk-root /path`."
        )
        return

    table = Table(title="Update Check")
    table.add_column("PDK")
    table.add_column("Installed")
    table.add_column("Latest")
    table.add_column("Status")
    table.add_column("Flags", overflow="fold", no_wrap=False)

    recompile_after_update: list[PDKEntry] = []
    recipe_updates: list[PDKEntry] = []
    for pdk in targets:
        installed = state.is_installed(pdk.name)
        flag = _pdk_flags(pdk, installed=installed, pdk_root=Path(cfg.pdk_root))
        if not installed:
            table.add_row(pdk.name, "-", "-", "not installed", flag)
            continue
        result = updater.check(pdk, state=state)
        if result.update_available:
            status_text = "[yellow]update available[/yellow]"
            dest = Path(cfg.pdk_root) / pdk.name
            if pdk.install_strategy == "iic_recipe":
                # A reinstall rebuilds everything, so no recompile hint.
                recipe_updates.append(pdk)
            elif pdk.post_install_artifacts and not _missing_post_install_artifacts(
                pdk, dest
            ):
                recompile_after_update.append(pdk)
        elif result.latest is None:
            status_text = "unknown"
        else:
            status_text = "up to date"
        table.add_row(
            pdk.name,
            result.installed or "-",
            result.latest or "-",
            status_text,
            flag,
        )

    console.print(table)

    for pdk in recipe_updates:
        recipe = pdk.iic_recipe
        verified = (recipe.pin or "")[:8]
        console.print(
            f"[dim]{pdk.name}: the IIC-OSIC-TOOLS recipe on {recipe.branch} has "
            f"changed since your install. `pdk install {pdk.name}` installs the "
            f"commit this pdksetup verified ({verified}); to take the newer recipe, "
            f"run `pdk install {pdk.name} --version {recipe.branch}` (not yet "
            f"verified by pdksetup).[/dim]"
        )

    for pdk in recompile_after_update:
        console.print(
            f"[dim]Updating {pdk.name} may change the sources its "
            f"{_post_install_label(pdk)} were built from. After updating, run "
            f"`pdk status {pdk.name}` and recompile if they show as STALE.[/dim]"
        )


@main.group()
def config() -> None:
    """Show or modify pdksetup configuration."""


@config.command("show")
@_PDK_ROOT_OPTION
@_CONFIG_OPTION
@click.pass_context
def config_show(
    ctx: click.Context,
    pdk_root: str | None,
    config_path: str | None,
) -> None:
    """Print the current resolved configuration."""
    resolved_path = _resolve_config_path(ctx, config_path)
    cfg = Config.load(
        pdk_root_flag=_resolve_pdk_root(ctx, pdk_root),
        config_path=resolved_path,
    )
    console.print(f"config file = {resolved_path or CONFIG_PATH}")
    console.print(f"pdk_root    = {cfg.pdk_root}")
    console.print(f"volare_root = {cfg.volare_root}")


@config.command("set")
@click.argument("key")
@click.argument("value")
@_CONFIG_OPTION
@click.pass_context
def config_set(
    ctx: click.Context,
    key: str,
    value: str,
    config_path: str | None,
) -> None:
    """Persist KEY=VALUE to the config file."""
    resolved_path = _resolve_config_path(ctx, config_path)
    try:
        Config.set(key, value, config_path=resolved_path)
    except ValueError as exc:
        raise click.ClickException(str(exc))
    console.print(
        f"[green]✓[/green] Set {key} = {value} "
        f"(written to {resolved_path or CONFIG_PATH})"
    )


if __name__ == "__main__":
    main()
