# Contributing

Issues and pull requests welcome at https://github.com/levantlabs/pdksetup.

## Development setup

Requires Python 3.11+ and `git`.

```bash
git clone git@github.com:levantlabs/pdksetup.git
cd pdksetup
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

## Running tests

```bash
pytest -q
```

CI runs the same suite against Python 3.11, 3.12, and 3.13 on every push and pull request, plus the privacy scan below.

## Pull requests

1. Branch from `main`.
2. Add or update tests for any behavior change.
3. Keep commits focused. Subject lines follow `type: short summary` (e.g. `fix:`, `feat:`, `docs:`, `refactor:`, `chore:`).
4. CI must pass before review.

For non-trivial design changes, open an issue first to align on direction before writing the code.

## Privacy scan

`scripts/scan_release.py` refuses to publish anything that carries a secret
(keys, tokens), a personal identity (home paths, email addresses, the
maintainer's login or hostname), a private name, or AI-assistant attribution
(co-author trailers, "generated with" footers, session links). It scans every
tracked file, including file names and image metadata, and with `--history`
every commit, file version and tag reachable from `HEAD` and the tags. Findings
never print the matched text. Expected public data is allowlisted in the script,
each entry with its reason.

The private part of the configuration is never committed. It lives in a
gitignored `.release-remote` file locally and in the repository secrets of the
same names on GitHub:

```bash
RELEASE_PRIVATE_NAMES="name1 name2"      # names that must never appear
RELEASE_IDENTITIES="Name <email>"         # allowed commit identities (';'-separated)
```

After creating or changing `.release-remote`, copy it into the repository secrets with `scripts/set_scan_secrets.sh`. It sends the values to `gh secret set` on stdin and prints only their lengths. Without a name list the scan refuses to run (`UNARMED`) instead of passing. The
scanner also refuses a `.release-remote` that is tracked or not gitignored.

**Before pushing:** enable the pre-push hook once per clone. CI repeats the scan,
but a push to `main` is public before CI runs, so the hook is the real gate.

```bash
git config core.hooksPath .githooks
python3 scripts/scan_release.py . --history   # what the hook runs
```

Commits up to v0.3.0 carry co-author trailers from before this rule. They are
accepted as history (`HISTORICAL_CUTOFF`); any newer commit with one fails.

## Releasing

1. Bump `version` in `pyproject.toml`, and move the `[Unreleased]` CHANGELOG
   entries into a dated section with a compare link.
2. Commit as `chore: release X.Y.Z`, then create an annotated tag `vX.Y.Z`. The
   pre-push hook scans the push.
3. Run `gh release create vX.Y.Z --verify-tag --notes-file <changelog section>`.
4. The `publish` workflow runs the test matrix and the privacy scan on the tag.
   It builds the sdist and wheel and scans those exact files, then waits for
   approval in the `pypi` environment before uploading to PyPI.

## Adding a new PDK

Most PDKs need only a registry entry — see existing ones in `pdksetup/registry.py`:

1. Add a `PDKEntry(...)` to `REGISTRY`. Pick `install_strategy="custom"` unless the PDK is volare-managed, and pick `version_source` to match how upstream versions the PDK (`github_tag`, `github_release`, or `github_commit` for projects without versioning).
2. List the PDK's runtime EDA tools in `runtime_tools`. If a tool isn't already in `RUNTIME_TOOL_HINTS` in `pdksetup/installers/base.py`, add a one-line install hint there too.
3. Update the expected sets in `tests/test_registry.py`.
4. Add a section to the **PDK Reference** in `README.md`.

If the PDK needs a non-trivial install flow that doesn't fit `git clone --recurse-submodules`, add a new installer class in `pdksetup/installers/` following the pattern in `volare.py` and wire it into the dispatch in `pdksetup/cli.py:_install_and_record`.

## Architecture

See [`docs/design.md`](docs/design.md) for an overview of the registry, installer dispatch, configuration layering, and update-check version sources.
