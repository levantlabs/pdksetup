# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.3.2] - 2026-11-28

### Removed
- **ASAP5.** Its registry URL (`The-OpenROAD-Project-Attic/ASAP5`) never existed, so `pdk install asap5` could not succeed in any release. The URL was a pdksetup error; the real repo is `The-OpenROAD-Project/asap5`. Upstream has been unmaintained since 2023, and it ships only HSPICE model cards and Cadence views, with no LEF, Liberty, GDS or DRC for open tools. Its models do simulate in ngspice and reproduce the ASAP5 paper's device table, so it may return later as a simulation-only kit.

## [0.3.1] - 2026-11-28

### Added
- `examples/asap7_nmos_check.sp`: an ASAP7 install check that simulates one `nmos_rvt` and should give 37.8 µA per fin, against 37.85 µA in the ASAP7 paper. The README's ASAP7 section shows how to run it.
- Release privacy scan (`scripts/scan_release.py`). It looks for secrets, personal identity, private names and AI attribution in files, history and tags. It runs in a tracked pre-push hook (`.githooks/pre-push`), in CI on every push and pull request (`privacy` workflow), and on the built sdist and wheel before upload. Private configuration stays in a gitignored `.release-remote` file and in repository secrets. See CONTRIBUTING.md.
- The `publish` workflow now runs the full test matrix and the privacy scan on the release tag before building.
- `publish` GitHub Actions workflow. It builds from a release tag, checks that the tag matches the package version, runs `twine check --strict`, and uploads with PyPI trusted publishing (no stored token). Creating a GitHub Release publishes to PyPI, and a manual run publishes any tag to TestPyPI or PyPI.

### Changed
- pdksetup is on PyPI. The README quick start now installs it with `pipx install pdksetup` (or `pip install pdksetup`), and the editable install from a clone moved to a development note.

### Fixed
- Building the package no longer fails when another top-level directory (such as a local PDK test root) sits next to `pdksetup/` in the checkout.
- README: the ASAP7 "SRAM" standard cells are the high-Vt flavour, not memory. The config-template link now works when the README is shown on PyPI.

## [0.3.0] - 2026-11-28

### Changed
- **ASAP7 is now simulation-ready.** `pdk install asap7` no longer clones the raw 19 GB upstream repo, whose HSPICE level-72 cards ngspice and Xyce can't run. It runs IIC-OSIC-TOOLS' ASAP7 install recipe at a pinned, end-to-end-verified commit (`46c9966b` on `next_release`). The result is a ~114 MB `$PDK_ROOT/asap7` with ngspice (BSIM-CMG 107 via OSDI), Xyce and VACASK model libraries, the 7.5-track standard cells, and KLayout/LibreLane/xschem setup. Verified with ngspice 47: `nmos_rvt` gives 37.80 µA/fin against 37.85 µA/fin in the ASAP7 paper. Requires git ≥ 2.35, bash, python3, gzip and a working OpenVAF-Reloaded. All of these are checked before anything is changed. Linux/macOS only (Windows: WSL). Existing raw clones must be removed with `pdk uninstall asap7` first.
- `--version` now also accepts an IIC-OSIC-TOOLS commit or branch for asap7.

### Added
- `iic_recipe` install strategy and version source. Recipes run with their Docker-supplied inputs (Dockerfile pins, compiler wrapper, private temp dir) and build in staging before an atomic swap. Update checks compare a content fingerprint of the recipe, so unrelated upstream commits and branch merges don't show as updates.
- Version-aware runtime tool checks: registry entries can require a minimum major version (`runtime_tool_min_versions`). IHP SG13G2 and ASAP7 require ngspice ≥ 44, and an older ngspice on PATH is flagged with its path and version.
- README: "Getting a newer ngspice". Homebrew on macOS, or a verified build from source on Linux (ngspice 47, about 1.5 minutes, OSDI on by default), plus how to put it ahead of the system copy on PATH.

## [0.2.0] - 2026-08-24

### Added
- `pdk uninstall <pdk>` — removes a PDK's directory, its maintained symlinks, and its state entry, with a confirmation prompt (`--yes` to skip). Volare-managed PDKs are refused with guidance to use `volare rm`; non-symlink files at link paths are never touched.
- Automatic OSDI compilation for `ihp_sg13g2`: `pdk install` runs the PDK's `openvaf-compile-va.sh` whenever the models are missing or stale and an OpenVAF compiler (`openvaf-r`/`openvaf`) is on PATH, so an update recompiles transparently. Build failures warn and fall back to guidance; they never block the install. New registry fields: `post_install_build_cmd`, `post_install_build_cwd`, `post_install_build_requires`, `post_install_ready_note` (a short env/`.spiceinit` hint printed once models are compiled).
- Post-install note for `ihp_sg13g2` explaining that ngspice simulation requires OSDI-compiled Verilog-A models (PSP 103.6), with per-platform OpenVAF-Reloaded install steps (official prebuilt release archives for Linux, macOS, and Windows; keep `bin/` with `lib/`, Linux needs the LLVM 21 runtime) and the ngspice ≥ 44 requirement for OSDI v0.4 models — all verified end-to-end against a real SG13G2 NMOS simulation and full simulation setup (`PDK_ROOT`/`PDK` exports, `.spiceinit` placement). Registry entries gained an optional `post_install_note` field (supports `{dest}`/`{root}` placeholders resolved to the install path and PDK root).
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

[Unreleased]: https://github.com/levantlabs/pdksetup/compare/v0.3.2...HEAD
[0.3.2]: https://github.com/levantlabs/pdksetup/compare/v0.3.1...v0.3.2
[0.3.1]: https://github.com/levantlabs/pdksetup/compare/v0.3.0...v0.3.1
[0.3.0]: https://github.com/levantlabs/pdksetup/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/levantlabs/pdksetup/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/levantlabs/pdksetup/releases/tag/v0.1.0
