# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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
