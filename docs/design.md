# PDK Setup — Design

Architecture and design notes for `pdksetup`. Implementation lives under `pdksetup/`; user-facing docs are in [`../README.md`](../README.md).

## Goal

A Python CLI tool (`pdk`) that downloads, installs, and manages open-source Process Design Kits for IC design flows. Covers 10 PDKs total: 7 fabricatable (two flagged experimental) and 3 simulation-only / predictive.

---

## PDK Registry

| PDK | Node | Technology | Install Strategy | Status |
|---|---|---|---|---|
| sky130 | 130nm | Bulk CMOS | volare/ciel | Stable |
| gf180mcu | 180nm | Bulk CMOS | volare/ciel | Stable |
| ihp_sg13g2 | 130nm | BiCMOS + SiGe HBT | Custom (git, tag) | Stable |
| sky90fd | 90nm | FDSOI CMOS | Custom | **Experimental** |
| icsprout55 | 55nm | Bulk CMOS | Custom | **Experimental** |
| icps_minifab | 5–6µm | SOI CMOS (1-metal) | Custom | Stable |
| siepic_ebeam | — | Silicon photonics | Custom | Stable |
| asap7 | 7nm | FinFET predictive | Custom | **Simulation only** |
| asap5 | 5nm | FinFET predictive | Custom | **Simulation only** |
| freepdk45 | 45nm | Bulk predictive | Custom | **Simulation only** |

Each registry entry includes: name, display_name, node, technology, foundry, source URL, install strategy, version source, runtime tool requirements, license, and optional `experimental` and `fabricatable` flags. `fabricatable=False` marks simulation-only / predictive PDKs that can run digital/analog flows but not produce real silicon.

---

## Architecture

```
pdksetup/
├── pyproject.toml           # Package metadata; defines `pdk` script entry point
├── pdksetup/
│   ├── cli.py               # click-based CLI: install, uninstall, status, check-updates, config
│   ├── registry.py          # PDKEntry dataclass + all PDK definitions
│   ├── config.py            # Config loading: file → env → flag → default
│   ├── state.py             # Read/write $PDK_ROOT/.pdksetup/state.json
│   ├── updater.py           # check-updates: query GitHub / volare, compare to state
│   └── installers/
│       ├── base.py          # Shared: dep checks, temp dir, runtime tool checks
│       ├── volare.py        # sky130, gf180mcu via volare CLI
│       └── custom.py        # All other PDKs via git clone with submodules
├── examples/config.toml     # Annotated config template
├── tests/                   # pytest suite, mirrors source layout
└── README.md
```

Each installer is selected by the registry entry's `install_strategy` field (`volare` or `custom`). The custom installer further reads the entry's `version_source` to pick its ref-extraction strategy: `github_commit` records `git rev-parse --short HEAD`, while `github_tag` and `github_release` record `git describe --tags --abbrev=0` so that `check-updates` compares like-for-like against the remote.

---

## CLI Interface

```
pdk install <pdk>                          # Install a specific PDK
pdk install <pdk> --version <v>            # Pin version (volare-managed PDKs only)
pdk install --all                          # Install every fabricatable PDK
pdk install --all --skip-experimental      # Skip experimental PDKs
pdk install --all --include-simulation     # Also install simulation-only PDKs

pdk status                                 # Show all PDKs: installed flag + version
pdk status <pdk>                           # Status for one PDK

pdk uninstall <pdk>                        # Remove a PDK: dir, maintained symlinks, state
pdk uninstall <pdk> --yes                  # ...without the confirmation prompt

pdk check-updates                          # Check installed PDKs for updates
pdk check-updates <pdk>                    # Check one PDK

pdk config show                            # Show resolved configuration
pdk config set <key> <value>               # Persist a config value
```

Global options (accepted before or after the subcommand):

- `--pdk-root PATH` — override `pdk_root` for this invocation
- `--here` — shorthand for `--pdk-root $PWD`
- `--config PATH` — read/write a custom config TOML instead of the default

### `pdk status` output

```
Scanning: /opt/pdks
                                           PDK Status
┏━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━┳━━━━━━━━━━━┳━━━━━━━━━┳━━━━━━━━━━━━━━┓
┃ PDK         ┃ Display Name             ┃ Node   ┃ Installed ┃ Version ┃ Flags        ┃
┡━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━╇━━━━━━━━━━━╇━━━━━━━━━╇━━━━━━━━━━━━━━┩
│ sky130      │ SkyWater SKY130          │ 130nm  │ yes       │ 0.0.486 │              │
│ ihp_sg13g2  │ IHP SG13G2               │ 130nm  │ yes       │ v0.2.0  │              │
│ sky90fd     │ SkyWater SKY90FD         │ 90nm   │ no        │ -       │ EXPERIMENTAL │
│ asap7       │ ASAP7 (predictive)       │ 7nm    │ no        │ -       │ SIMULATION   │
└─────────────┴──────────────────────────┴────────┴───────────┴─────────┴──────────────┘
```

`pdk check-updates` shows a separate Update Check table with Installed / Latest / Status columns.

---

## Configuration

Four layers, highest priority wins:

1. CLI flag (`--pdk-root`, `--here`)
2. Environment variable (`PDK_ROOT`, `VOLARE_ROOT`)
3. Config file (`~/.config/pdksetup/config.toml` by default; override with `--config PATH`)
4. Default (`~/.pdk` for `pdk_root`, `~/.volare` for `volare_root`)

`~`, `$VAR`, and `${VAR}` are expanded in every path value regardless of source. Relative paths are resolved against the current working directory at load time.

`PDK_ROOT` is the same environment variable Magic, Xschem, OpenROAD, and other EDA tools read, so once set it's picked up by the whole flow.

```toml
# ~/.config/pdksetup/config.toml
[pdksetup]
pdk_root = "~/.pdk"
volare_root = "~/.volare"
```

The config file is created lazily — the first `pdk config set` writes both the parent directory and the file.

---

## Dependency Handling

### Install-time dependencies
Checked before any install begins. Missing required deps block the install with a list of what's missing.

Required for all PDKs: `git`, `python3`.

### Runtime tool information
Reported after a successful install. Each tool in the PDK's registry entry is checked with `shutil.which()` and shown as present (✓) or missing (✗). Missing tools **do not block the install** — they only affect what the user can do with the PDK. For missing tools, a short install hint (apt command or source URL) is printed, drawn from `RUNTIME_TOOL_HINTS` in `pdksetup/installers/base.py`.

Example post-install output:
```
✓ IHP SG13G2 installed.

Runtime tools for this PDK:
  ✓ klayout   (/usr/bin/klayout)
  ✓ ngspice   (/usr/bin/ngspice)
  ✗ xschem    (not found — https://github.com/StefanSchippers/xschem)
  ✗ openroad  (not found — https://github.com/The-OpenROAD-Project/OpenROAD)
Missing tools don't block the install; they only limit what you can do with
this PDK. See IIC-OSIC-TOOLS for a container with the full stack.
```

Auto-installing dependencies is explicitly not supported. The CLI only reports what is and isn't present — the user chooses what to install.

### Post-install notes
A registry entry may carry a `post_install_note` — guidance printed after a successful install for setup steps the installer doesn't perform itself. A `{dest}` placeholder in the note is resolved to the PDK's install directory. The entry may also declare `post_install_artifacts` (paths relative to the install dir that the step produces) plus a `post_install_label`: when all artifacts exist, the install-time note is suppressed and `pdk status` shows `<label>: compiled` in the Flags column; when any are missing, status shows `<label>: MISSING`. A third field, `post_install_sources`, lists the files or directories the artifacts are built from; if any source file is newer than the oldest artifact (make-style mtime comparison), status shows `<label>: STALE` and install re-prints the note with a recompile lead-in. This catches the case where a PDK update changes the Verilog-A sources after the user compiled. Absent sources never report stale, and false "stale" is benign (it just prompts a cheap recompile), while false "fresh" requires deliberately back-dated files.

### Post-install build (auto-compile)
When a registry entry declares `post_install_build_cmd` (+ `post_install_build_cwd`, relative to the install dir), the install runs it automatically whenever the artifacts are missing or stale AND one of `post_install_build_requires` is on PATH — so `pdk install ihp_sg13g2` both compiles the OSDI models on first install (if OpenVAF is present) and recompiles them after a PDK update. The compiler itself is never downloaded (the note points at the project's own prebuilt release binaries for Linux/macOS/Windows — official artifacts only, no third-party taps or mirrors). Build failures — nonzero exit, or the command not being runnable (e.g. no `bash` on Windows) — warn and fall through to the manual note; success is judged by re-checking the artifacts afterwards, not by exit code. When artifacts end up present and fresh, `post_install_ready_note` prints the short simulation-setup hint (env vars + `.spiceinit` placement) so first-time users aren't left without step 3.

### Post-install links
IHP's upstream tooling (`.spiceinit`, `xschemrc`, docs) hardcodes `$PDK_ROOT/ihp-sg13g2/...`, i.e. it requires `PDK_ROOT` to directly contain `ihp-sg13g2` — but our clone lives at `<pdk_root>/ihp_sg13g2/ihp-sg13g2/`, one level too deep. Rather than documenting a special IHP-only `PDK_ROOT` (two conflicting meanings of the same variable) or rewriting tracked files (breaks `git pull --ff-only`), the install maintains a relative symlink `<pdk_root>/ihp-sg13g2 → ihp_sg13g2/ihp-sg13g2`, declared via the registry's `post_install_links` field (`(link_name, target)` pairs relative to `pdk_root`). This makes the single tool-wide `PDK_ROOT` correct for all PDKs by construction. Links are created or repaired on every install (wrong/dangling symlinks are replaced; anything that isn't a symlink is never clobbered — a warning is printed instead). `pdk status` flags a broken or missing link with `<name> link: MISSING (reinstall to fix)`. Notes may use a `{root}` placeholder (the resolved `pdk_root`) alongside `{dest}`.

The Flags column is rendered by a single helper (`_pdk_flags`) shared by `status` and `check-updates`, so both commands report EXPERIMENTAL/SIMULATION, artifact state (MISSING/STALE/compiled), and link health identically. `check-updates` additionally prints a hint under the table when an update is available for a PDK whose artifacts are currently compiled — updating may change the sources they were built from, so the user is pointed at `pdk status` + recompile. All user-facing wording in the generic mechanism is PDK-neutral (entries without a `post_install_label` fall back to "post-install artifacts"); PDK-specific wording lives only in the registry's note text. Currently only `ihp_sg13g2` uses this: ngspice simulation of its MOSFETs/resistors/varactors requires OSDI-compiled Verilog-A models (PSP 103.6 has no built-in SPICE equivalent, and neither IHP nor ngspice ships the platform-specific `.osdi` binaries), so the note walks the user through installing OpenVAF-Reloaded and running the PDK's own `openvaf-compile-va.sh`.

### Partial install cleanup
Every install runs in a temp directory (`$PDK_ROOT/.pdksetup_tmp_*`) created by `temp_install_dir` in `installers/base.py`. On failure the temp directory is removed and no partial state is left on disk. On success, contents are moved into the real target directory.

---

## Update Checking

`updater.py` queries each PDK's version source via the `version_source` field on its registry entry:

- **`volare`** (sky130, gf180mcu) — no remote query; volare manages versioning itself, so `check-updates` reports `unknown`.
- **`github_tag`** (ihp_sg13g2, sky90fd) — query GitHub tags API, return the first tag.
- **`github_release`** (icsprout55) — query GitHub `/releases/latest`; fall back to tags on 404.
- **`github_commit`** (icps_minifab, siepic_ebeam, asap7, asap5, freepdk45) — query repo metadata for the default branch, then fetch the latest commit on that branch. Returns the 8-char short SHA, matching what `installers/custom.py` records via `git rev-parse --short HEAD`.

Installed versions are read from `$PDK_ROOT/.pdksetup/state.json`, written by every install. HTTP errors (rate limits, timeouts, 404s) degrade per-PDK — one failed lookup does not abort the sweep.

---

## README Structure

1. **Quick Start** — prerequisites, `pip install -e .`, recommended IIC-OSIC-TOOLS, `pdk install --all`
2. **PDK Reference** — one section per PDK with node, technology, foundry, status, shuttle/tapeout access, runtime tools, source repo, license
3. **CLI Reference** — full subcommand and option documentation
4. **Configuration** — resolution order, path expansion, custom config file location
5. **Tool Compatibility Matrix** — which EDA tools work with which PDK
6. **Experimental PDKs** — SKY90FD and ICsprout 55nm: what experimental means, known limitations

---

## Out of Scope

- Auto-installing missing runtime EDA tools (Magic, KLayout, OpenROAD, etc.) — covered by IIC-OSIC-TOOLS.
- Docker/container setup — IIC-OSIC-TOOLS is referenced in the README as the recommended container option.
- Analysis scripts — possible future phase.
