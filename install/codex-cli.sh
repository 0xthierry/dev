#!/usr/bin/env bash
# Shared, setup-time-only Codex installation; preserve account dispatch and CODEX_HOME.
set -euo pipefail
# shellcheck source=install/lib.sh
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
CODEX_CLI_REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

install_codex_cli() (
  local version="" base="$HOME/.local/share/codex-cli"
  local runtime="$base/current" staging="" selection=""
  local target="$HOME/.local/bin/codex"
  local launcher="$CODEX_CLI_REPO_ROOT/configs/codex-cli/codex"
  local entry="lib/node_modules/@openai/codex/bin/codex.js"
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

  if [[ -e "$runtime" && ! -L "$runtime" ]]; then
    printf 'error: refusing unmanaged Codex runtime selection: %s\n' "$runtime" >&2
    return 1
  fi
  if (( ${DRY_RUN:-0} )); then
    dry_run_cmd npm view --prefer-online @openai/codex@latest version
    log_item "Codex: install and verify latest stable in a new runtime, then atomically select it and link $target"
    return 0
  fi

  if ! command -v npm >/dev/null 2>&1 || ! command -v node >/dev/null 2>&1; then
    mise_bin="$(resolve_mise_bin)" || { echo 'error: npm/Node or mise is required to install Codex' >&2; return 1; }
    npm_cmd=("$mise_bin" exec node -- npm)
    node_cmd=("$mise_bin" exec node -- node)
  fi
  # Resolve latest once per setup, then install that exact stable version.
  version="$("${npm_cmd[@]}" view --prefer-online @openai/codex@latest version)" || return 1
  if [[ ! "$version" =~ ^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]]; then
    printf 'error: npm returned an invalid stable Codex version: %s\n' "$version" >&2
    return 1
  fi
  if [[ -x "$runtime/node" && -f "$runtime/$entry" ]]; then
    actual="$("$runtime/node" "$runtime/$entry" --version 2>/dev/null)" || actual=""
  fi
  if [[ "$actual" != "codex-cli $version" ]]; then
    node_bin="$("${node_cmd[@]}" -p 'process.execPath')" || return 1
    [[ "$node_bin" = /* && -x "$node_bin" ]] || { echo 'error: Node did not resolve to an absolute executable' >&2; return 1; }
    mkdir -p "$base"
    # Never mutate the selected runtime, including when repairing a broken version.
    staging="$(mktemp -d "$base/$version.XXXXXX")" || return 1
    trap '[[ -z "$selection" ]] || rm -f "$selection"; [[ -z "$staging" ]] || rm -rf "$staging"' EXIT
    "${npm_cmd[@]}" install --global --prefix "$staging" --no-audit --no-fund "@openai/codex@$version" || return 1
    # Resolve shims during setup, never during launch or in a project's Node context.
    ln -s "$node_bin" "$staging/node" || return 1
    actual="$("$staging/node" "$staging/$entry" --version)" || return 1
    if [[ "$actual" != "codex-cli $version" ]]; then
      printf 'error: expected Codex %s, got %s; launcher unchanged\n' "$version" "$actual" >&2
      return 1
    fi
    selection="$staging.selection"
    ln -s "${staging##*/}" "$selection" || return 1
    # Retain the verified runtime from here on, even if interrupted at publication.
    staging=""
    # rename(2) replaces the pointer itself, not its directory destination.
    "$node_bin" -e 'require("fs").renameSync(process.argv[1], process.argv[2])' "$selection" "$runtime" || return 1
    selection=""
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
  log_item "Codex CLI: latest stable $version (no startup package resolution)"
)

if [[ "${BASH_SOURCE[0]}" == "$0" ]]; then
  install_codex_cli
fi
