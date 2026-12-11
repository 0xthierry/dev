# Codex CLI updates

## Running daemon and model discovery

The CLI executable and its managed app-server daemon are separate installations.
A new CLI banner does not prove the daemon serving its model picker is current.
Check both with `codex app-server daemon version`. To explicitly replace a stale
daemon with the installed CLI, run:

```bash
codex app-server daemon update --from-cli --yes
codex app-server daemon version
codex debug models
```

The update pins the daemon to that CLI package and restarts a running daemon;
active or queued work may be interrupted. Setup does not run it automatically.
`codex app-server daemon update` without `--from-cli` returns to upstream
production updates. The desktop app has its own bundled engine and must be
reopened after its package is updated.

## Installation

`install/codex-cli.sh` checks npm's `latest` tag for `@openai/codex` on each
setup run. It installs that exact stable version into an isolated prefix under
`~/.local/share/codex-cli/`, resolves Node's absolute executable, and verifies
`codex --version` before switching the launcher to that release. Startup executes the
installed upstream entrypoint directly: no npm, npx, mise, or package fetch.

The outer Omarchy account dispatcher and its `CODEX_HOME` selection are
untouched. Arguments and environment pass through unchanged. This does not
change daemon settings, sandbox settings, authentication, or account data.

`omarchy-npm-launcher.reference` is the verbatim existing Omarchy wrapper
captured from `~/.local/bin/codex` on 2026-12-08. It is comparison data only,
never executed. Only a regular file exactly matching it may be backed up to
`codex.bak` (or the next available numbered backup). Unknown launchers and
symlinks are refused; the managed symlink is safe to rerun.

Focused deployment from the repository root:

```sh
bash install/codex-cli.sh
```

Preview without mutation: `DRY_RUN=1 bash install/codex-cli.sh`.
Regression coverage: `python3 tests/codex-cli.test.py` (real shells/Node and
filesystem, with npm installation replaced by an isolated package fixture).
