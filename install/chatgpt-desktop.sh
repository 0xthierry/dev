#!/usr/bin/env bash
# Official ChatGPT Linux desktop (including Codex), Omarchy only.
# Registration is separate from Omarchy's user-controlled update lifecycle.

# Only migrate the exact legacy adapter launcher reviewed for this integration.
# Do not create a compatibility entrypoint on hosts that never had the adapter.
migrate_chatgpt_legacy_launcher() {
  local target="$HOME/.local/bin/codex-linux"
  local source="$REPO_ROOT/configs/chatgpt-desktop/codex-linux"
  local backup
  if [[ ! -e "$target" && ! -L "$target" ]]; then
    return 0
  fi
  if [[ -L "$target" ]] && [[ "$(readlink "$target")" == "$source" ]]; then
    log_item "Codex compatibility launcher: already configured"
    return 0
  fi
  if [[ -L "$target" || ! -f "$target" ]] || ! cmp -s "$target" <(
    printf '%s\n' '#!/usr/bin/env bash' 'set -euo pipefail' \
      "export CODEX_LINUX_RUNTIME_DIR=\"$HOME/.local/state/codex-app-in-linux/runtime\"" \
      "exec \"$HOME/.local/opt/codex-app-in-linux/run-codex-linux.sh\" \"\$@\""
  ); then
    log_item "ERROR: unrecognized Codex launcher at $target; leaving it unchanged for manual review"
    return 1
  fi
  if [[ ! -x "$source" ]]; then
    log_item "ERROR: missing executable compatibility launcher: $source"
    return 1
  fi
  # mktemp reserves a unique backup without clobbering any prior backup.
  backup="$(mktemp "${target}.before-official.XXXXXX")" || return 1
  cp -p -- "$target" "$backup" || return 1
  ln -sfn -- "$source" "$target" || return 1
  log_item "Codex compatibility launcher: now opens official ChatGPT; original saved at $backup"
}

install_chatgpt_desktop() (
  [[ "${SETUP_HOST:-}" == "omarchy" ]] || return 0
  local helper="$REPO_ROOT/configs/chatgpt-desktop/register-arch-repository.sh"
  local checksum="47b705e0a8ce689900432b56fbec8e23dc6d55478e1048b1968893be3a4959e1"
  local architecture server signatures
  log_section "ChatGPT Desktop (official Linux app, includes Codex)"
  if ! printf '%s  %s\n' "$checksum" "$helper" | sha256sum --check --status; then
    log_item "ERROR: ChatGPT registration helper checksum mismatch; refusing execution"
    return 1
  fi
  architecture="$(uname -m)"
  case "$(uname -s):$architecture" in
    Linux:x86_64|Linux:aarch64) ;;
    *) log_item "ERROR: official ChatGPT requires Linux x86_64 or aarch64"; return 1 ;;
  esac

  # Planning must not invoke package managers, even for read-only queries.
  if (( ${DRY_RUN:-0} )); then
    log_item "Would check the signed OpenAI repository; register only if missing:"
    dry_run_cmd sudo bash "$helper"
    log_item "No automatic package transaction. If the official app is missing, complete the manual Omarchy update/install flow in INSTALL.md."
    log_item "Once installed, would back up and migrate only a recognized existing codex-linux adapter launcher."
    return 0
  fi

  server="$(pacman-conf --repo openai-chatgpt Server 2>/dev/null)" || server=""
  signatures="$(pacman-conf --repo openai-chatgpt SigLevel 2>/dev/null)" || signatures=""
  if [[ "$server" != "https://persistent.oaistatic.com/codex-app-prod/linux/arch/$architecture" ]] \
    || [[ "$signatures" != $'PackageRequired\nPackageTrustedOnly\nDatabaseRequired\nDatabaseTrustedOnly' ]]; then
    log_item "Registering the signed repository only; no package installation or system upgrade."
    run_cmd sudo bash "$helper" || return $?
    # Existing conflicting config is never overwritten by the helper. Recheck
    # effective settings so a shadowed Include cannot be mistaken for readiness.
    server="$(pacman-conf --repo openai-chatgpt Server 2>/dev/null)" || return 1
    signatures="$(pacman-conf --repo openai-chatgpt SigLevel 2>/dev/null)" || return 1
    if [[ "$server" != "https://persistent.oaistatic.com/codex-app-prod/linux/arch/$architecture" ]] \
      || [[ "$signatures" != $'PackageRequired\nPackageTrustedOnly\nDatabaseRequired\nDatabaseTrustedOnly' ]]; then
      log_item "ERROR: effective OpenAI repository configuration is not correct; review pacman configuration."
      return 1
    fi
  fi

  if pacman -Q chatgpt-bin >/dev/null 2>&1; then
    log_item "ChatGPT: official package and signed repository already configured; updates use omarchy update"
    migrate_chatgpt_legacy_launcher || return $?
    return 0
  fi
  if pacman -Q chatgpt-desktop >/dev/null 2>&1; then
    log_item "AUR chatgpt-desktop conflicts with official chatgpt-bin; replacement must be explicitly approved in pacman's interactive transaction."
  fi
  log_item "ACTION REQUIRED: signed repository ready, but official chatgpt-bin is not installed."
  log_item "1. Run omarchy update interactively and verify it actually completed all update phases."
  log_item "   A cancelled update can exit 0: do not chain installation with && or infer completion from exit status."
  log_item "2. Only after a completed update, run: sudo pacman -S --needed chatgpt-bin"
  log_item "   Review conflict replacement if offered; do not uninstall first or delete profiles."
  log_item "3. Rerun this setup component to verify convergence. See INSTALL.md."
  return 1
)
