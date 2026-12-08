# Pinned Codex CLI

`install/codex-cli.sh` installs `@openai/codex@0.174.0` into an isolated,
versioned npm prefix at `~/.local/share/codex-cli/0.174.0`. It resolves Node's
absolute executable during setup and verifies the installed CLI's version
before linking `~/.local/bin/codex` to this launcher. Startup executes the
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
