#!/usr/bin/env bash
# Shared, setup-time-only Codex installation; preserve account dispatch and CODEX_HOME.
set -euo pipefail
# shellcheck source=install/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
CODEX_CLI_REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

install_codex_cli() {
  local version="0.174.0"
  local runtime="$HOME/.local/share/codex-cli/$version"
  local target="$HOME/.local/bin/codex"
  local launcher="$CODEX_CLI_REPO_ROOT/configs/codex-cli/codex"
  local entry="$runtime/lib/node_modules/@openai/codex/bin/codex.js"
  local reference="$CODEX_CLI_REPO_ROOT/configs/codex-cli/omarchy-npm-launcher.reference"
  local node_bin="" mise_bin="" actual="" backup=""
  local -a npm_cmd=(npm) node_cmd=(node)

  # Never overwrite a user launcher, or the outer Omarchy account dispatcher.
  if [[ -L "$target" ]]; then
    if [[ "$(resolve_symlink_target "$target")" != "$launcher" ]]; then
      printf 'error: refusing unknown Codex launcher symlink: %s\n' "$target" >&2
      return 1
    fi
  elif [[ -e "$target" ]] && ! { [[ -f "$target" ]] && cmp -s "$target" "$reference"; }; then
    printf 'error: refusing unknown Codex launcher: %s\n' "$target" >&2
    return 1
  fi

  if (( ${DRY_RUN:-0} )); then
    dry_run_cmd npm install --global --prefix "$runtime" --no-audit --no-fund "@openai/codex@$version"
    log_item "Codex: verify $version and link $target (back up only the recognized Omarchy npm wrapper)"
    return 0
  fi

  if [[ -x "$runtime/node" && -f "$entry" ]]; then
    actual="$("$runtime/node" "$entry" --version 2>/dev/null)" || actual=""
  fi
  if [[ "$actual" != "codex-cli $version" ]]; then
    if ! command -v npm >/dev/null 2>&1 || ! command -v node >/dev/null 2>&1; then
      mise_bin="$(resolve_mise_bin)" || { echo 'error: npm/Node or mise is required to install Codex' >&2; return 1; }
      npm_cmd=("$mise_bin" exec node -- npm)
      node_cmd=("$mise_bin" exec node -- node)
    fi
    node_bin="$("${node_cmd[@]}" -p 'process.execPath')"
    [[ "$node_bin" = /* && -x "$node_bin" ]] || { echo 'error: Node did not resolve to an absolute executable' >&2; return 1; }
    "${npm_cmd[@]}" install --global --prefix "$runtime" --no-audit --no-fund "@openai/codex@$version"
    # Resolve shims during setup, never during launch or in a project's Node context.
    ln -sfn "$node_bin" "$runtime/node"
    actual="$("$runtime/node" "$entry" --version)" || return 1
    if [[ "$actual" != "codex-cli $version" ]]; then
      printf 'error: expected Codex %s, got %s; launcher unchanged\n' "$version" "$actual" >&2
      return 1
    fi
  fi

  mkdir -p "$HOME/.local/bin"
  if [[ ! -L "$target" ]]; then
    if [[ -e "$target" ]]; then
      backup="$(next_backup_path "$target")"
      mv "$target" "$backup"
      log_item "Codex: backed up recognized Omarchy wrapper to $backup"
    fi
    ln -s "$launcher" "$target"
  fi
  log_item "Codex CLI: pinned $version (no startup package resolution)"
}

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  install_codex_cli
fi
