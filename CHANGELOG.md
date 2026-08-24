# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Post-install note for `ihp_sg13g2` explaining that ngspice simulation requires OSDI-compiled Verilog-A models (PSP 103.6), with one-time instructions: install OpenVAF-Reloaded and run the PDK's `openvaf-compile-va.sh`. Registry entries gained an optional `post_install_note` field (supports a `{dest}` placeholder resolved to the install path).
- OSDI compile-state detection for `ihp_sg13g2`: `pdk status` now shows `OSDI models: compiled` or `OSDI models: MISSING`, and the install-time note is suppressed once the four `.osdi` files exist. Driven by new registry fields `post_install_artifacts` and `post_install_label`.
- Upstream-layout symlink for `ihp_sg13g2`: installs now maintain `$PDK_ROOT/ihp-sg13g2 → ihp_sg13g2/ihp-sg13g2` (relative, self-healing, never clobbers a real directory) so the PDK's `.spiceinit`, `xschemrc`, and docs resolve with the single tool-wide `PDK_ROOT`. The post-install note gained a step covering `PDK`/`PDK_ROOT` exports and `.spiceinit` placement, `pdk status` flags a broken link, and notes support a `{root}` placeholder. New registry field: `post_install_links`.
- `pdk check-updates` now shows the same setup flags as `pdk status` (OSDI state, link health) and warns before an update that currently-compiled models may need recompiling afterwards.
- Staleness detection for compiled OSDI models: if a PDK update leaves Verilog-A sources newer than the compiled `.osdi` files (make-style mtime comparison via the new `post_install_sources` registry field), `pdk status` shows `OSDI models: STALE` and `pdk install` re-prints the compile instructions with a recompile lead-in.

## [0.1.0] - 2026-04-25

### Added
- Initial public release.
- CLI (`pdk`) for installing and managing 10 open-source PDKs.
- Fabricatable PDKs: sky130, gf180mcu, ihp_sg13g2, sky90fd (experimental), icsprout55 (experimental), icps_minifab, siepic_ebeam.
- Simulation-only PDKs (excluded from `--all` unless `--include-simulation` is passed): asap7, asap5, freepdk45.
- Two install strategies: volare-managed (sky130, gf180mcu) and git-clone-with-submodules for everything else, with the recorded ref driven by the registry's `version_source` field.
- Subcommands: `pdk install`, `pdk status`, `pdk check-updates`, `pdk config show/set`.
- Layered configuration: CLI flag > env var > config file > default.
- `--here` shorthand and `--config PATH` for custom config locations, accepted before or after the subcommand.
- Path expansion (`~`, `$VAR`, `${VAR}`) on every path value.
- Runtime-tool reporting after install (✓/✗ with install hints; missing tools never block the install).
- Graceful HTTP failure for `check-updates` (per-PDK degradation, not abort).
- 96 pytest tests covering the registry, config, state, updater, installers, and CLI.

[Unreleased]: https://github.com/levantlabs/pdksetup/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/levantlabs/pdksetup/releases/tag/v0.1.0
