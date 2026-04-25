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

CI runs the same suite against Python 3.11, 3.12, and 3.13 on every push and pull request.

## Pull requests

1. Branch from `master`.
2. Add or update tests for any behavior change.
3. Keep commits focused. Subject lines follow `type: short summary` (e.g. `fix:`, `feat:`, `docs:`, `refactor:`, `chore:`).
4. CI must pass before review.

For non-trivial design changes, open an issue first to align on direction before writing the code.

## Adding a new PDK

Most PDKs need only a registry entry — see existing ones in `pdksetup/registry.py`:

1. Add a `PDKEntry(...)` to `REGISTRY`. Pick `install_strategy="custom"` unless the PDK is volare-managed, and pick `version_source` to match how upstream versions the PDK (`github_tag`, `github_release`, or `github_commit` for projects without versioning).
2. List the PDK's runtime EDA tools in `runtime_tools`. If a tool isn't already in `RUNTIME_TOOL_HINTS` in `pdksetup/installers/base.py`, add a one-line install hint there too.
3. Update the expected sets in `tests/test_registry.py`.
4. Add a section to the **PDK Reference** in `README.md`.

If the PDK needs a non-trivial install flow that doesn't fit `git clone --recurse-submodules`, add a new installer class in `pdksetup/installers/` following the pattern in `volare.py` and wire it into the dispatch in `pdksetup/cli.py:_install_and_record`.

## Architecture

See [`docs/design.md`](docs/design.md) for an overview of the registry, installer dispatch, configuration layering, and update-check version sources.
