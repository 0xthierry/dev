#!/usr/bin/env bash
# Exercise the MacBook ChatGPT upgrade without touching installed applications.
set -euo pipefail
# shellcheck source=install/brew.sh
source "$(dirname "$0")/../install/brew.sh"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export BREW_CALLS="$work/calls"
cat > "$work/brew" <<'BREW'
#!/usr/bin/env bash
echo "$*" >> "$BREW_CALLS"
if [[ $1 == list ]]; then exit "${LIST_STATUS:-0}"; fi
BREW
chmod +x "$work/brew"
PATH="$work:$PATH"
upgrade_brew_casks_to_latest chatgpt
diff -u <(printf '%s\n' 'list --cask --versions chatgpt' 'update' 'upgrade --cask --greedy chatgpt') "$BREW_CALLS"
if LIST_STATUS=1 upgrade_brew_casks_to_latest chatgpt; then
  echo 'missing required ChatGPT installation reported success' >&2
  exit 1
fi
