#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TEST_TMP_DIR=""

cleanup() {
  if [[ -n "$TEST_TMP_DIR" ]]; then
    rm -rf "$TEST_TMP_DIR"
  fi
}

fail() {
  printf 'not ok: %s\n' "$1" >&2
  return 1
}

assert_file_contains() {
  local name="$1"
  local path="$2"
  local expected="$3"

  if grep -Fq -- "$expected" "$path"; then
    printf 'ok: %s\n' "$name"
  else
    fail "$name"
  fi
}

assert_file_excludes() {
  local name="$1"
  local path="$2"
  local unexpected="$3"

  if ! grep -Fq -- "$unexpected" "$path"; then
    printf 'ok: %s\n' "$name"
  else
    fail "$name"
  fi
}

assert_json() {
  local name="$1"
  local path="$2"
  local expression="$3"

  if jq -e "$expression" "$path" >/dev/null; then
    printf 'ok: %s\n' "$name"
  else
    fail "$name"
  fi
}

main() {
  TEST_TMP_DIR="$(mktemp -d)"
  trap cleanup EXIT

  local test_home="$TEST_TMP_DIR/home"
  local claude_state_before="$TEST_TMP_DIR/claude-state-before.json"
  mkdir -p "$test_home/.claude" "$test_home/.codex"
  # A previous setup linked the retired browser skill into all agent clients.
  local legacy_target
  for legacy_target in .agents .codex .claude .pi/agent; do
    mkdir -p "$test_home/$legacy_target/skills"
    ln -s "$REPO_ROOT/configs/agents/skills/agent-browser" "$test_home/$legacy_target/skills/agent-browser"
  done

  cat > "$test_home/.codex/config.toml" <<'EOF'
model = "locally-overridden-model"

[mcp_servers.figma]
url = "https://mcp.figma.test/mcp"

[mcp_servers.figma.http_headers]
X-Test-Region = "local"

[local_only]
remove_me = true

[mcp_servers.filesystem]
command = "filesystem-mcp"
args = ["--safe"]

[mcp_servers.filesystem.env]
TEST_TOKEN = "fixture-only"
EOF

  cat > "$test_home/.claude/settings.json" <<'EOF'
{
  "agentPushNotifEnabled": true,
  "env": {
    "PATH": "stale-runtime-path"
  },
  "enabledPlugins": {
    "figma@claude-plugins-official": true,
    "local-mcp@example": false,
    "typescript-lsp@claude-plugins-official": false
  }
}
EOF

  cat > "$test_home/.claude.json" <<'EOF'
{
  "autoCompactEnabled": false,
  "mcpServers": {
    "user-server": {
      "type": "http",
      "url": "https://mcp.example.test"
    }
  }
}
EOF
  cp "$test_home/.claude.json" "$claude_state_before"
  mkdir -p "$test_home/.pi/agent"
  printf '%s\n' '{"providers":{"local-test":{"baseUrl":"http://localhost:1234/v1"}}}' > "$test_home/.pi/agent/models.json"

  # Arrange: preserve both user-owned files and symlinks when deploying global instructions.
  printf '%s\n' 'Existing Codex instructions' > "$test_home/.codex/AGENTS.md"
  printf '%s\n' 'Existing Claude instructions' > "$TEST_TMP_DIR/claude-instructions.md"
  ln -s "$TEST_TMP_DIR/claude-instructions.md" "$test_home/.claude/CLAUDE.md"

  # Act / Assert: dry-run must not replace instructions or deploy new resources.
  HOME="$test_home" "$REPO_ROOT/configs/agents/install.sh" --yes --dry-run > "$TEST_TMP_DIR/dry-run.log"
  assert_file_contains "dry-run preserves Codex instructions" "$test_home/.codex/AGENTS.md" 'Existing Codex instructions'
  [[ ! -e "$test_home/.pi/agent/AGENTS.md" ]] || fail "dry-run created global Pi instructions"
  [[ ! -e "$test_home/.pi/agent/skills/writing-pr" ]] || fail "dry-run installed writing-pr"
  [[ ! -e "$test_home/.pi/agent/agents/advisor.md" ]] || fail "dry-run installed advisor"
  [[ ! -e "$test_home/.pi/agent/skills/engineering-principles" ]] || fail "dry-run installed engineering-principles"
  assert_file_contains "dry-run includes global instructions" "$TEST_TMP_DIR/dry-run.log" 'pi AGENTS.md'

  [[ ! -e "$test_home/.cache/claude-tmp" ]] || fail "dry-run created Claude temp directory"

  # Act
  HOME="$test_home" "$REPO_ROOT/configs/agents/install.sh" --yes >/dev/null

  # Refresh only the Claude command policy; leave local model choices and hooks intact.
  local policy_fixture="$TEST_TMP_DIR/claude-policy"
  mkdir -p "$policy_fixture/.claude"
  ln -s "$REPO_ROOT/configs/agents/hooks" "$policy_fixture/.claude/hooks"
  printf '%s\n' '{"model":"keep","permissions":{"allow":["Read"]},"hooks":{"PreToolUse":[{"matcher":"Read","hooks":[]}]}}' > "$policy_fixture/.claude/settings.json"
  HOME="$policy_fixture" "$REPO_ROOT/configs/agents/install.sh" --claude-deny-only
  HOME="$policy_fixture" "$REPO_ROOT/configs/agents/install.sh" --claude-deny-only
  assert_json 'policy-only refresh preserves unrelated settings and does not duplicate hooks' "$policy_fixture/.claude/settings.json" '.model == "keep" and .permissions.allow == ["Read"] and (.permissions.deny | index("Bash(pacman -S*)") != null) and [.hooks.PreToolUse[].matcher] == ["Bash", "Read"]'

  # Assert: deployed Plannotator integrations can reach plan review in each harness.
  python3 - "$test_home" <<'PY'
import json
import pathlib
import sys
import tomllib

home = pathlib.Path(sys.argv[1])
claude = json.loads((home / '.claude/settings.json').read_text())
deny = claude['permissions']['deny']
assert {'EnterPlanMode', 'ExitPlanMode'}.isdisjoint(deny)
assert not any(rule.startswith(('Bash(git ', 'Bash(sudo ', 'Bash(rm ')) for rule in deny)
assert {'Bash(pacman -S*)', 'Bash(yay -S*)', 'Bash(brew install *)'}.issubset(deny)
assert any(entry['matcher'] == 'Bash' and any('guard-rm.py' in h['command'] for h in entry['hooks'])
           for entry in claude['hooks']['PreToolUse'])
assert (home / '.claude/hooks/guard-rm.py').is_file()
assert claude['hooks']['PermissionRequest'] == [{
    'matcher': 'ExitPlanMode',
    'hooks': [{'type': 'command', 'command': 'plannotator', 'timeout': 345600}],
}]
codex = tomllib.loads((home / '.codex/config.toml').read_text())
assert (codex['model_provider'], codex['model'], codex['model_reasoning_effort']) == (
    'openai', 'gpt-6.3-astra', 'medium')
print('ok: deploys GPT-6.3 Astra medium as the direct Codex default')
assert codex['features']['hooks'] is True
assert json.loads((home / '.codex/hooks.json').read_text()) == {
    'hooks': {'Stop': [{'hooks': [{
        'type': 'command', 'command': str(home / '.local/bin/plannotator'),
        'timeout': 345600,
    }]}]},
}
pi = json.loads((home / '.pi/agent/settings.json').read_text())
assert len([p for p in pi['packages'] if isinstance(p, str)
            and p.startswith('npm:@plannotator/pi-extension@')]) == 1
assert [p for p in pi['packages'] if isinstance(p, str)
        and p.startswith('npm:pi-agy-provider')] == ['npm:pi-agy-provider@1.1.13']
assert [p for p in pi['packages'] if isinstance(p, str) and 'pi-claude-code' in p] == [
    'git:github.com/earendil-works/pi-claude-code@d5b5e04c314d3452d357174d16d10dda34daa2d2']
assert pi['antigravity'] == {'toolMode': 'pi', 'driver': 'acp'}
assert (pi['defaultProvider'], pi['defaultModel'], pi['defaultThinkingLevel']) == (
    'cliproxyapi', 'gpt-6.3-astra', 'medium')
print('ok: deploys pinned Antigravity Pi package with ACP/Pi tools without changing the default model')
assert (home / '.claude/skills/plannotator-review/SKILL.md').is_file()
assert (home / '.codex/skills/plannotator-review/SKILL.md').is_file()
assert not (home / '.pi/agent/skills/plannotator-review').exists()
print('ok: deploys Claude plan permissions, Codex Stop hook, and Pi package without duplicate review skills')
PY

  # Assert: temp paths are absolute, host-specific, private, and restored on rerun.
  jq -e --arg tmp "$test_home/.cache/claude-tmp" '
    .env.CLAUDE_CODE_TMPDIR == $tmp and .env.TMPDIR == $tmp
    and .env.DISABLE_AUTOUPDATER == "1"
  ' "$test_home/.claude/settings.json" >/dev/null || fail "incorrect Claude temp settings"
  [[ -d "$test_home/.cache/claude-tmp" && ! -L "$test_home/.cache/claude-tmp" ]] || fail "missing private Claude temp directory"
  chmod 755 "$test_home/.cache/claude-tmp"
  HOME="$test_home" "$REPO_ROOT/configs/agents/install.sh" --yes >/dev/null
  python3 -c 'import os, stat, sys; assert stat.S_IMODE(os.stat(sys.argv[1]).st_mode) == 0o700' "$test_home/.cache/claude-tmp"
  printf 'ok: Claude temp settings and private directory survive repeated installs\n'

  # Assert
  local target
  for target in .agents/AGENTS.md .codex/AGENTS.md .claude/CLAUDE.md .pi/agent/AGENTS.md; do
    [[ -L "$test_home/$target" ]] || fail "missing global instructions link: $target"
    [[ "$(readlink "$test_home/$target")" == "$REPO_ROOT/configs/agents/AGENTS.md" ]] || fail "wrong global instructions source: $target"
  done
  assert_file_contains "backs up existing Codex instructions" "$test_home/.codex/AGENTS.md.bak" 'Existing Codex instructions'
  [[ -L "$test_home/.claude/CLAUDE.md.bak" ]] || fail "did not preserve Claude instructions symlink"
  assert_file_contains "preserves Claude symlink target" "$TEST_TMP_DIR/claude-instructions.md" 'Existing Claude instructions'
  for target in .agents .codex .claude .pi/agent; do
    [[ "$(readlink "$test_home/$target/skills/writing-pr")" == "$REPO_ROOT/configs/agents/skills/writing-pr" ]] || fail "missing writing-pr skill link: $target"
    assert_file_contains "deploys writing-pr into $target" "$test_home/$target/skills/writing-pr/SKILL.md" 'name: writing-pr'
  done

  # Assert: file-backed profiles and progressively disclosed references survive installation unchanged.
  local profile reference
  for profile in advisor worker; do
    cmp -s "$test_home/.pi/agent/agents/$profile.md" "$REPO_ROOT/configs/agents/agents/$profile.md" || fail "Pi did not preserve $profile profile"
    printf 'ok: Pi deploys the unchanged %s profile\n' "$profile"
  done
  python3 - "$REPO_ROOT/configs/agents/agents" "$test_home" <<'PY'
import pathlib
import re
import sys
import tomllib

source, home = map(pathlib.Path, sys.argv[1:])
profiles = {path.relative_to(source): path.read_text()
            for path in source.rglob('*.md') if path.read_text().startswith('---\n')}
assert profiles, 'no source profiles discovered'
assert not {str(path): text.split('---', 2)[1] for path, text in profiles.items()
            if re.search(r'^(provider|model|effort):', text.split('---', 2)[1], re.M)}
deployed = {path: (home / '.pi/agent/agents' / path).read_text() for path in profiles}
assert deployed == profiles, 'Pi changed shipped profiles during deployment'
codex = {path.stem: tomllib.loads(path.read_text())
         for path in (home / '.codex/agents').glob('*.toml')}
assert set(codex) == {path.stem for path in profiles
                      if len(path.parts) == 1 and path.stem != 'oracle'}
assert all(set(profile) == {'name', 'description', 'sandbox_mode', 'developer_instructions'}
           for profile in codex.values()), 'generated Codex profiles contain execution pins'
assert all(profile['name'] == name and profile['sandbox_mode'] == 'workspace-write'
           and profile['developer_instructions'].strip() == profiles[pathlib.Path(name + '.md')].split('---', 2)[2].strip()
           for name, profile in codex.items()), 'Codex changed profile identity or instructions'
print('ok: deploys every Pi profile unchanged without execution pins and generates inheriting Codex profiles')
PY

  # Assert: even legacy source execution settings cannot re-pin generated Codex agents.
  mkdir -p "$TEST_TMP_DIR/converter-source"
  cat > "$TEST_TMP_DIR/converter-source/inherited.md" <<'EOF'
---
name: inherited
description: Keep the profile instructions.
provider: old-provider
model: haiku
effort: low
---

Follow the assigned task.
EOF
  "$REPO_ROOT/configs/agents/md-to-codex-toml.sh" "$TEST_TMP_DIR/converter-source" "$TEST_TMP_DIR/converter-target" >/dev/null
  python3 - "$TEST_TMP_DIR/converter-target/inherited.toml" <<'PY'
import pathlib
import sys
import tomllib

assert tomllib.loads(pathlib.Path(sys.argv[1]).read_text()) == {
    'name': 'inherited',
    'description': 'Keep the profile instructions.',
    'sandbox_mode': 'workspace-write',
    'developer_instructions': 'Follow the assigned task.\n',
}
print('ok: Codex conversion preserves profile content without translating legacy execution pins')
PY
  for target in .agents .codex .claude .pi/agent; do
    [[ "$(readlink "$test_home/$target/skills/engineering-principles")" == "$REPO_ROOT/configs/agents/skills/engineering-principles" ]] || fail "missing engineering-principles skill link: $target"
    for reference in "$REPO_ROOT/configs/agents/skills/engineering-principles/SKILL.md" "$REPO_ROOT/configs/agents/skills/engineering-principles/references/"*.md; do
      local relative="${reference#"$REPO_ROOT/configs/agents/skills/engineering-principles/"}"
      cmp -s "$test_home/$target/skills/engineering-principles/$relative" "$reference" || fail "installer did not preserve $target engineering-principles/$relative"
    done
    printf 'ok: %s deploys every engineering principle reference unchanged\n' "$target"
  done

  local skill
  for target in .agents .codex .claude .pi/agent; do
    for skill in playwriter chrome-devtools browser-diagnostics web-performance-investigation; do
      [[ "$(readlink "$test_home/$target/skills/$skill")" == "$REPO_ROOT/configs/agents/skills/$skill" ]] || fail "missing $skill skill link: $target"
      cmp -s "$test_home/$target/skills/$skill/SKILL.md" "$REPO_ROOT/configs/agents/skills/$skill/SKILL.md" || fail "installer rewrote $skill for $target"
    done
    cmp -s "$test_home/$target/skills/browser-diagnostics/references/mcp-tools.md" "$REPO_ROOT/configs/agents/skills/browser-diagnostics/references/mcp-tools.md" || fail "missing progressively disclosed MCP reference: $target"
  done
  assert_file_excludes "leaves native MCP registration to shared catalog installer" "$test_home/.codex/config.toml" '[mcp_servers.chrome-devtools]'
  assert_file_excludes "does not register diagnostics as a Pi extension" "$test_home/.pi/agent/settings.json" 'chrome-devtools'
  printf 'ok: installs browser skills; shared MCP setup owns native registrations\n'

  for legacy_target in .agents .codex .claude .pi/agent; do
    [[ ! -e "$test_home/$legacy_target/skills/agent-browser" && ! -L "$test_home/$legacy_target/skills/agent-browser" ]] || fail "retired agent-browser skill remains: $legacy_target"
  done
  assert_json "replaces retired CLI permissions with Playwriter" "$test_home/.claude/settings.json" '.permissions.allow | index("Bash(playwriter:*)") != null and index("Bash(agent-browser:*)") == null and index("Bash(npx agent-browser:*)") == null'
  [[ "$(readlink "$test_home/.pi/agent/skills/control-browser")" == "$REPO_ROOT/configs/agents/pi/extensions/browser-use/skills/control-browser" ]] || fail "missing control-browser skill in Pi"
  printf 'ok: migrates browser skills and retains explicit control-browser opt-in\n'

  assert_json "preserves unrelated Pi provider" "$test_home/.pi/agent/models.json" '.providers["local-test"].baseUrl == "http://localhost:1234/v1"'
  assert_json "adds Pi Responses proxy provider" "$test_home/.pi/agent/models.json" '.providers.cliproxyapi.api == "openai-responses"'
  assert_json "maps the complete pinned Codex catalog without duplicates" "$test_home/.pi/agent/models.json" '
    [.providers.cliproxyapi.models[].id] | sort == [
      "gpt-5.3-codex-spark", "gpt-5.5", "gpt-5.6-luna",
      "gpt-5.6-sol", "gpt-5.6-terra", "gpt-6-astra", "gpt-6-luna",
      "gpt-6.1-sol", "gpt-6.2-astra", "gpt-6.2-sol", "gpt-6.3-astra", "gpt-daybreak-blue-latest"
    ]'
  assert_json "preserves Spark text-only input and smaller context" "$test_home/.pi/agent/models.json" '
    .providers.cliproxyapi.models[] | select(.id == "gpt-5.3-codex-spark") |
    .input == ["text"] and .contextWindow == 128000'
  assert_json "preserves the per-model context budgets including GPT-6.3" "$test_home/.pi/agent/models.json" '
    [.providers.cliproxyapi.models[] | select(.id != "gpt-5.3-codex-spark")] |
    all(.input == ["text", "image"] and
      .contextWindow == (if .id == "gpt-5.5" or .id == "gpt-6.2-astra" or .id == "gpt-6.3-astra" then 272000
                        elif .id == "gpt-6.2-sol" then 500000 else 300000 end))'
  assert_json "keeps conservative proxy output and reasoning settings" "$test_home/.pi/agent/models.json" '
    .providers.cliproxyapi.models | all(
      .maxTokens == 32768 and .reasoning == true and
      .thinkingLevelMap.off == null and .thinkingLevelMap.minimal == null and
      .thinkingLevelMap.xhigh == "xhigh" and
      (if (.id | test("^gpt-(5[.]6-|6-|6[.][123]-)|^gpt-daybreak")) then .thinkingLevelMap.max == "max"
       else (.thinkingLevelMap | has("max") | not) end)
    )'
  assert_json "defaults Pi to proxy" "$test_home/.pi/agent/settings.json" '.defaultProvider == "cliproxyapi"'
  assert_json "defaults Pi sessions to GPT-6.3 Astra" "$test_home/.pi/agent/settings.json" '.defaultModel == "gpt-6.3-astra"'
  assert_json "defaults Pi sessions to medium reasoning" "$test_home/.pi/agent/settings.json" '.defaultThinkingLevel == "medium"'
  assert_file_contains "keeps Codex on the direct OpenAI provider" "$test_home/.codex/config.toml" 'model_provider = "openai"'
  assert_file_excludes "does not add the proxy provider to Codex" "$test_home/.codex/config.toml" 'cliproxyapi'
  cp "$test_home/.pi/agent/models.json" "$TEST_TMP_DIR/first-pi-models.json"

  assert_file_contains "preserves Codex Figma MCP server" "$test_home/.codex/config.toml" '[mcp_servers.figma]'
  assert_file_contains "preserves Codex nested MCP table" "$test_home/.codex/config.toml" '[mcp_servers.filesystem.env]'
  assert_file_contains "preserves Codex MCP values" "$test_home/.codex/config.toml" 'TEST_TOKEN = "fixture-only"'
  assert_file_excludes "drops unmanaged Codex settings" "$test_home/.codex/config.toml" '[local_only]'
  assert_file_excludes "replaces unmanaged Codex model" "$test_home/.codex/config.toml" 'locally-overridden-model'

  assert_json "preserves Figma Claude plugin" "$test_home/.claude/settings.json" '.enabledPlugins["figma@claude-plugins-official"] == true'
  assert_json "preserves disabled local Claude plugin" "$test_home/.claude/settings.json" '.enabledPlugins["local-mcp@example"] == false'
  assert_json "canonical Claude plugin value wins" "$test_home/.claude/settings.json" '.enabledPlugins["typescript-lsp@claude-plugins-official"] == true'
  assert_json "drops runtime-injected Claude env" "$test_home/.claude/settings.json" '.env.PATH == null'
  assert_json "drops other local-only Claude settings" "$test_home/.claude/settings.json" '.agentPushNotifEnabled == null'
  assert_json "defaults Claude sessions to Fable 5.2 with explicit 1M context" "$test_home/.claude/settings.json" '.model == "claude-fable-5-2[1m]"'
  assert_json "picker selects the same model version at its advertised context size" "$test_home/.claude/settings.json" '
    .modelPicker.replaceBuiltInOptions and (.modelPicker.options | map(.model) |
      index("claude-opus-5-5[1m]") != null and index("claude-fable-5-1[1m]") != null and
      index("claude-fable-5-2[1m]") != null and index("claude-haiku-4-5-20251001") != null) and
    all(.modelPicker.options[]; (.model | endswith("[1m]")) == (.label | endswith("(1M)")))'
  assert_json "defaults Claude sessions to high reasoning" "$test_home/.claude/settings.json" '.effortLevel == "high"'

  assert_json "enables Claude auto-compaction" "$test_home/.claude.json" '.autoCompactEnabled == true'
  if [[ "$(jq -cS 'del(.autoCompactEnabled)' "$claude_state_before")" == "$(jq -cS 'del(.autoCompactEnabled)' "$test_home/.claude.json")" ]]; then
    printf 'ok: preserves Claude user-scoped MCP state\n'
  else
    fail "preserves Claude user-scoped MCP state"
  fi

  if command -v python3 >/dev/null; then
    python3 -c 'import sys, tomllib; tomllib.load(open(sys.argv[1], "rb"))' "$test_home/.codex/config.toml"
    printf 'ok: rendered Codex config is valid TOML\n'
  fi

  local first_codex_config="$TEST_TMP_DIR/first-codex-config.toml"
  local first_claude_settings="$TEST_TMP_DIR/first-claude-settings.json"
  cp "$test_home/.codex/config.toml" "$first_codex_config"
  cp "$test_home/.claude/settings.json" "$first_claude_settings"
  HOME="$test_home" "$REPO_ROOT/configs/agents/install.sh" --yes >/dev/null

  # Assert: re-running setup must leave the links and their first backups unchanged.
  for target in .agents/AGENTS.md .codex/AGENTS.md .claude/CLAUDE.md .pi/agent/AGENTS.md; do
    [[ "$(readlink "$test_home/$target")" == "$REPO_ROOT/configs/agents/AGENTS.md" ]] || fail "global instructions link changed: $target"
    [[ ! -e "$test_home/$target.bak.1" && ! -L "$test_home/$target.bak.1" ]] || fail "repeated global instructions backup: $target"
  done
  assert_file_contains "retains original Codex backup" "$test_home/.codex/AGENTS.md.bak" 'Existing Codex instructions'
  assert_file_contains "retains original Claude backup" "$test_home/.claude/CLAUDE.md.bak" 'Existing Claude instructions'

  if cmp -s "$test_home/.codex/config.toml" "$first_codex_config" &&
    cmp -s "$test_home/.claude/settings.json" "$first_claude_settings" &&
    cmp -s "$test_home/.pi/agent/models.json" "$TEST_TMP_DIR/first-pi-models.json"; then
    printf 'ok: agent config sync is idempotent\n'
  else
    fail "agent config sync is idempotent"
  fi
}

main "$@"
