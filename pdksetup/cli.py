from __future__ import annotations

import os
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
)
from pdksetup.installers.custom import CustomInstaller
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


def _print_runtime_tools(pdk: PDKEntry) -> None:
    """Render the runtime-tools availability block printed after install."""
    if not pdk.runtime_tools:
        return
    console.print("")
    console.print("Runtime tools for this PDK:")
    missing: list[str] = []
    for name, path in check_runtime_tools(pdk.runtime_tools):
        if path:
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
    else:
        raise ValueError(f"Unknown install_strategy {pdk.install_strategy!r}")

    console.print(f"[green]✓ {pdk.display_name} installed.[/green]")
    _print_runtime_tools(pdk)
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
@click.option("--version", default=None, help="Specific version to install (volare only).")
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

    if version is not None and any(p.install_strategy != "volare" for p in targets):
        raise click.UsageError(
            "--version only supported for volare-installed PDKs (sky130, gf180mcu)"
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
        flag_parts = []
        if pdk.experimental:
            flag_parts.append("EXPERIMENTAL")
        if not pdk.fabricatable:
            flag_parts.append("SIMULATION")
        flags = " ".join(flag_parts)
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

    for pdk in targets:
        flag_parts = []
        if pdk.experimental:
            flag_parts.append("EXPERIMENTAL")
        if not pdk.fabricatable:
            flag_parts.append("SIMULATION")
        flag = " ".join(flag_parts)
        if not state.is_installed(pdk.name):
            table.add_row(pdk.name, "-", "-", "not installed", flag)
            continue
        result = updater.check(pdk, state=state)
        if result.update_available:
            status_text = "[yellow]update available[/yellow]"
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
