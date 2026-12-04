# Bash Machine Setup Toolkit

Personal machine setup. One repo, two hosts, one command: `./setup.sh <host>`. Single source of truth for every machine Thierry uses.

## Hosts

| Host | OS | Package Manager | Notes |
|---|---|---|---|
| `macbook` | macOS | Homebrew | Laptop, also installs GUI casks |
| `omarchy` | Arch Linux | pacman + AUR | Desktop, runs Hyprland |

Shared CLI tools, shell, and editor across both hosts. Host-specific bits live in `install/hosts/{host}.sh`.

## Canonical Omarchy Setup

- `~/dev` is the canonical setup checkout. Normal `./setup.sh omarchy` targets an already-working packaged Quattro (4.x) desktop; it is not an Omarchy major-version migration and requires no migration checkout or cutover tools. Initial official ChatGPT installation requires a separately completed `omarchy update`; routine setup only registers its signed repository.
- Preserve the real `~/.config/hypr` directory, stock Lua entrypoint, and current live monitors, scale, workspaces, shortcuts, and dictation defaults. Ordinary setup must not activate a personal overlay. Personal settings are opt-in, never an automatic replacement for the working desktop. `scripts/quattro-global-workspaces` is the separate opt-in for global IDs 1–9, HDMI-A-2 workspace 5, and the Quattro-style workspace widget; it does not change monitor geometry or scale.
- Docker starts automatically at boot: enable `docker.service`, and start it during setup only when inactive or failed. Preserve running/transitioning engines and their workloads; never stop or restart Docker merely to apply setup policy. The packaged service starts its required `docker.socket`; do not mask that socket or rely on socket-only activation. Verify startup through systemd without connecting a Docker client.
- Keep the Docker slice policy at `CPUQuota=1600%`, `MemoryHigh=24G`, `MemoryMax=32G`, `MemorySwapMax=8G`; do not conflate system resource policies with optional desktop settings.
- Obsolete 3.x cutover scripts/tests/runbooks and the ARM Parallels guide are [historical Git references](docs/history/README.md), not supported setup paths.

## Two-Layer Model

Setup has two independent layers:

- **Packages** — `install/packages/common.sh` plus host arrays (`HOST_BREW_CASKS`, `HOST_PACMAN_PACKAGES`, `HOST_AUR_PACKAGES`). Installed by `install/brew.sh` and `install/pacman.sh`.
- **Configs** — `install/configs.sh` symlinks repo-owned directories into their expected locations. `HOST_CONFIG_TARGETS` picks which configs each host gets.

The two layers don't validate each other. **Most recurring bug:** config deployed (e.g. `EDITOR=nvim`) but the binary missing from the package list. When adding a config target, also add the tool to the package list.

## Config Targets

| Source | Deployed To | Method |
|---|---|---|
| `configs/nvim/` | `~/.config/nvim` | symlink |
| `configs/hypr-quattro/` | Optional, manually reviewed personal settings | Omarchy 4.x only. Ordinary setup preserves the real user config directory, stock Lua entrypoint, and current desktop; it does not insert an overlay import. Review individual settings separately; never deploy a complete desktop config. |
| `configs/herdr/config.toml` | `~/.config/herdr/config.toml` | symlink |
| `configs/browser-diagnostics/` | `~/.local/bin/chrome-devtools-cli`, `~/.local/bin/browser-diagnostics` | `install/browser-diagnostics.sh`; diagnostic-only CLI, frozen package-local Bun dependencies and launcher links (omarchy/macbook only) |
| `configs/browser-automation/` | `~/.local/bin/{playwriter,playwriter-mcp,chrome-devtools-mcp}`, native client MCP entries | `install/browser-automation.sh` via `install/mcp.sh`; pinned runtimes on all hosts; Cua is primary for qualified GUI work in its scoped clients, Playwriter retains verified browser gaps and is primary outside that scope, Chrome DevTools supplies diagnostics/capability fallback; ChatGPT uses explicit `chatgpt-browser-mcp` tunnels and account authorization |
| Cua Driver | `~/.local/bin/{cua-driver,cua-driver-mcp}`, `~/.cua-driver/`, host-scoped skills/MCP; `/Applications/CuaDriver.app` and user LaunchAgent on Mac | `install/cua-driver.sh`; checksum- and Sigstore-verified 0.59.4. Omarchy: Claude Code/Pi/Codex/Antigravity, native Wayland service plus private X11 endpoint and allowlisted display/window helpers. MacBook: runtime and **Pi only**, manual OS permissions; no other Mac client registration. No Hyprland plugin, new browser profile, or permission bypass. |
| `configs/creative-mcp/` | Blender add-on/runtime, `~/.local/bin/{blender-mcp,roblox-studio-mcp,chatgpt-creative-mcp}`, Claude/Codex MCP entries | `install/creative-mcp.sh`; macbook/omarchy only; native Studio on Mac, Vinegar on Linux; ChatGPT tunnel is explicit-start and requires account authorization |
| `configs/rea/` | `~/.local/bin/{rea,rea-mcp}`, `~/.local/share/rea/`, shared MCP entries | `install/rea.sh`, `install/rea-prereqs.sh`, and `install/rea-ghidra.sh`; pinned REA/Frida, isolated Node/npm and Ghidra 12.1.4/JDK 21, shared Rizin/GDB and Linux LLDB; macOS uses Xcode LLDB; commercial engines remain separate |
| `configs/claude-desktop-patch/` | pinned vendor `/Applications/Claude.app` and shared `~/.local/bin/claude` engine | macbook only; `install/claude-desktop-patch.sh` and `scripts/claude_desktop_*`; Desktop 4.23118.1 / Code 2.1.321, checksum-pinned; snapshot patch is staging-only because macOS rejects ad-hoc signing with restricted vendor entitlements |
| Moshi host integration | `~/.local/bin/herdr`, refreshed agent hooks, `moshi-hook` user service, mosh firewall rule | `install/moshi.sh` |
| `configs/shell/` | sourced via `~/.zshrc` / `~/.zshenv` | written by `install/shell.sh` |
| `configs/agents/` | `~/.agents/`, `~/.claude/`, `~/.codex/`, `~/.pi/agent/` | special installer |

**Agent config is special-cased.** `configs/agents/install.sh` installs shared agents/skills/hooks (Codex gets agent copies with model stripping); syncs `claude-settings.json` into `~/.claude/settings.json`; copies `codex-config.toml`; copies `pi-settings.json` into `~/.pi/agent/settings.json`; removes the legacy repo-managed `~/.pi/agent/models.json` symlink and merges only the `cliproxyapi` custom provider into that file, preserving other providers and Pi's built-in model catalog; links shared `configs/agents/agents` to `~/.pi/agent/agents`; symlinks each shared skill into `~/.pi/agent/skills` without rewriting skill frontmatter; links Pi-owned `configs/agents/pi/{prompts,extensions}` to `~/.pi/agent/{prompts,extensions}` (including pinned, vendor-generated Herdr and Moshi Pi hooks and the unmodified upstream ai-memory extension, which owns both memory tools and lifecycle capture; do not also register ai-memory in Pi native MCP); and links `configs/agents/pi/APPEND_SYSTEM.md` to `~/.pi/agent/APPEND_SYSTEM.md` for Pi-specific appended system instructions. Claude-only skills live in `configs/agents/claude/skills/` and are linked into `~/.claude/skills` only (not `~/.agents`, `~/.codex`, or `~/.pi`). Vendored Plannotator core skills live in `configs/agents/plannotator/skills/` and are linked into Claude and Codex only; Pi gets the equivalent commands from its pinned extension package. The installer links shared `configs/agents/AGENTS.md` into `~/.agents/AGENTS.md`, `~/.codex/AGENTS.md`, `~/.claude/CLAUDE.md`, and `~/.pi/agent/AGENTS.md`, backing up existing entries. Shared skills include `writing-pr` for pull request titles and bodies. Pi settings exclude `~/.agents`, `~/.claude`, and `~/.codex` resources so Pi only sees repo-managed Pi resources.

## Principles

- **Everything goes through the repo.** Never install packages or edit deployed configs directly (`~/.config/nvim`, `~/.claude/settings.json`, etc.). If a change can't be reproduced by `./setup.sh <host>` on a fresh machine, it doesn't exist.
- **Idempotent and non-destructive.** Setup never deletes user data or removes packages.
- **Shared by default, host-specific by exception.**
- **Declarative package lists.** Add to `install/packages/common.sh` or a host array — never `brew install X` / `pacman -S X` directly.

## Brew vs pacman naming

Names differ between Homebrew and pacman (`tree-sitter-cli` vs `tree-sitter`, `make` vs `gnumake`). Shared tools go in **both** `COMMON_BREW_FORMULAE` and `COMMON_PACMAN_PACKAGES`.

## Common Tasks

| Task | Location |
|---|---|
| Shared Neon/Datadog US5/Figma/ai-memory/REA/Playwriter/Chrome DevTools/Blender/Roblox MCP | `configs/mcp/`, `install/mcp.sh`; merge after agent/hook installers, including Antigravity CLI at `~/.gemini/config/mcp_config.json`; OAuth, Playwriter extension authorization, and ChatGPT tunnel/account authorization remain explicit |
| Add/update REA MCP | `configs/rea/`, `install/rea.sh`, `install/rea-prereqs.sh`, `install/rea-ghidra.sh`, shared MCP catalog; locked npm dependencies plus explicit Frida prebuild, no launch-time downloads; isolated Ghidra 12.1.4/JDK 21 leaves the old ghidra-cli runtime and global Java unchanged |
| Add shared CLI tool | `install/packages/common.sh` |
| Google Antigravity CLI | `install/antigravity-cli.sh`, wired through `install/hosts/common.sh`; SHA-512-pinned official `agy` binary on both hosts, distinct from the editor. Authentication is explicit; setup does not run upstream's shell-modifying `agy install`. Pi additionally loads pinned `npm:pi-agy-provider@1.1.13` through `configs/agents/pi-settings.json` with ACP/Pi tools; keep Astra's default unchanged and preserve the full upstream package. Native/special orchestration modes are not equivalent to Pi's tool permissions; see `INSTALL.md`. |
| Official ChatGPT/Codex Linux desktop | Omarchy only: `install/chatgpt-desktop.sh` uses the checksum-pinned registration-only derivative in `configs/chatgpt-desktop/`; unchanged upstream installer is reference only, never executed. Setup never upgrades the OS: explicitly complete `omarchy update`, review completion (cancellation can exit 0), then `sudo pacman -S --needed chatgpt-bin`. No AUR declaration; existing `chatgpt-desktop` replacement stays interactive. Never bypass Omarchy guards or automatically remove packages, profiles or the old DMG adapter. Once the official app is installed, only the exactly recognized existing `codex-linux` adapter launcher is backed up and linked to the repo compatibility launcher; fresh hosts get no alias and unknown launchers are refused. |
| MacBook Superwhisper | `superwhisper` Homebrew cask in `install/hosts/macbook.sh`; app permissions/sign-in remain manual. Do not alter Omarchy dictation or remove Handy. |
| Lua/Luau servers and Lua linting | `install/packages/common.sh` (LuaLS + Luacheck), `install/lua-lsp.sh` (checksum-pinned standalone Luau + Claude plugin registration), `configs/agents/claude/plugins/` (local Luau plugin), `configs/nvim/` (system `lua_ls` + Luacheck; `luau-lsp.nvim` in `lua/custom/plugins/luau.lua` runs the standalone Luau binary and must not be paired with nvim-lspconfig's `luau_lsp`); `.lua` is Lua, `.luau` is standard Luau outside a Rojo project and Roblox Luau (types, sourcemap, Studio companion, StyLua, Selene) inside one; Rojo, StyLua and Selene come from each project's `rokit.toml` |
| Roblox toolchain manager | `install/rokit.sh` (checksum-pinned Rokit, self-installed into `~/.rokit` on every host); `configs/shell/zshenv` sources `~/.rokit/env`; Rojo, Wally, Selene, StyLua and Lune are pinned per project in `rokit.toml`, never installed globally |
| Multi-account Codex proxy for Pi | `install/cliproxyapi.sh`, `configs/cliproxyapi/`, `scripts/cliproxy` (default Pi provider; Codex CLI stays direct; OAuth state stays local) |
| Shared Claude/Codex/Pi project memory | `install/ai-memory.sh` installs pinned ai-memory v3.5.1 and delegates to upstream `setup --yes --agent claude-code --agent codex --agent pi`, plus `install-mcp --client claude-desktop`. Antigravity uses upstream-generated MCP/hooks/skills with a guarded staged MCP merge in `configs/ai-memory/antigravity-client.py`, preserving existing disable/tool-restriction options and refusing transport conflicts. Native platform data/config/service paths; Claude Code uses upstream's session-aware bridge, Desktop uses session-less, Codex uses upstream's plugin-style stdio bridge with upstream tool approvals preserved. Pi uses the stock generated `configs/agents/pi/extensions/ai-memory-pi.ts` for tools AND capture; no native Pi ai-memory MCP entry. Codex's own app-server API persists trust only for the eight exact reviewed repo-managed ai-memory hook commands; unknown commands fail closed, unrelated hook trust and disabled states are preserved, and no blanket trust bypass is used. |
| Add tool config | `configs/cli/` plus `install/tools.sh` if needed |
| Browser control and diagnostics | `configs/browser-automation/`, `install/browser-automation.sh`, shared `playwriter` / `chrome-devtools` skills and native MCP catalog; Playwriter uses existing extension tabs, Chrome DevTools attaches only to local CDP `127.0.0.1:9222`; `configs/browser-diagnostics/` retains its separate bounded diagnostic-only CLI; no agent-browser dependency |
| Add/update Cua Driver | `install/cua-driver.sh`, `configs/cua-driver/`, host config targets and `configs/mcp/catalog.json` client allowlists; keep runtime/skills aligned and verify signatures with shared `cosign`. Omarchy gets four native agents; MacBook gets **Pi only**. Keep Mac bundle signing identity, manual permissions, and skill backups outside discovery roots. Do not enable a Hyprland input plugin without an explicit request and release-kit compatibility verification. |
| Add/update Blender or Roblox MCP | `install/creative-mcp.sh`, `install/blender-mcp.sh`, `install/creative-mcp-tunnel.sh`, `configs/creative-mcp/`; preserve unrelated client entries, pin Blender dependencies and Linux tunnel releases; never start a ChatGPT tunnel during setup |
| Add Herdr/Moshi integration | `install/herdr.sh`, `install/moshi.sh`, generated hooks under `configs/agents/{hooks,pi/extensions}/`, and the host's `HOST_CONFIG_TARGETS` |
| Add/update Omarchy PSVR2 | `install/psvr2.sh`, `configs/psvr2/`, `install/psvr2-permissions.sh`, `configs/omarchy/psvr2/`, Omarchy `psvr2` target and `steamvr-linux-fixes-layer-bin` AUR package; pinned Ignition/Toolkit/UnitySetup, Steam owns Sony driver files; never auto-flash or jailbreak |
| Omarchy dictation | No repo-owned setup or backend selection; Quattro inherits the stock backend and bindings; do not install Voxtype or add dictation overrides. macOS Handy is independent. |
| Add shell behavior | `configs/shell/` plus `install/shell.sh` |
| Add shared env var | `install/env.sh` |
| Add host-specific env, SSH, or configs | `install/hosts/{host}.sh` |
| Add repo-owned config deploy | `install/configs.sh` |

## Host Scope

Default to shared. Only touch `install/hosts/{host}.sh` when the user names a host.

| User says | Location |
|---|---|
| "add X" / "for all hosts" | shared layers |
| "on omarchy" / "only macbook" | `install/hosts/{host}.sh` |
| Ambiguous | Ask |

## Testing

Offline Quattro tests resolve `OMARCHY_TEST_UPSTREAM`, defaulting to
`~/.cache/dev-setup/omarchy-test-upstream`, rather than a sibling migration
checkout. Supply pristine Omarchy v4.5.0 sources pinned to
`ac2690cd7be4f47e4a255f5e2e78d904d436b068`; this fixture is for tests only,
not normal setup. `tests/hypr-quattro.test.py` also accepts `--upstream`.

```bash
bash -n setup.sh install/*.sh install/hosts/*.sh
shellcheck setup.sh install/*.sh install/hosts/*.sh
python3 tests/lua-lsp.test.py
python3 tests/rokit.test.py
python3 tests/antigravity-cli.test.py
python3 tests/chatgpt-desktop.test.py
python3 tests/claude-desktop-snapshot-patch.test.py
python3 tests/claude-desktop-install.test.py
# Requires installed Neovim plugins, LuaLS, Luau LSP, and Luacheck:
nvim --headless -u NONE -l tests/neovim-lua-lsp.lua
nvim --headless -u NONE -l tests/neovim-lua-lint.lua
bash tests/ai-memory.test.sh
# Uses the installed pinned ai-memory binary in disposable homes, without a server:
python3 tests/ai-memory-antigravity.test.py
python3 tests/ai-memory-skills.test.py
~/.local/share/mcp-services/venv/bin/python tests/mcp-clients.test.py
python3 tests/mcp-runtime.test.py
python3 tests/browser-automation.test.py
python3 tests/rea.test.py
python3 tests/rea-ghidra.test.py
# Requires installed REA; real stdio MCP against an isolated JS fixture and Frida discovery:
python3 scripts/check-rea-mcp.py --frida
bash tests/blender-mcp.test.sh
python3 tests/creative-mcp.test.py
python3 tests/creative-mcp-tunnel.test.py
bash tests/browser-diagnostics.test.sh
bash tests/cua-driver.test.sh
python3 -B tests/cua-driver-macos.test.py
python3 tests/cua-driver-mcp.test.py
# Requires the installed managed Cua daemon; discovery/read-only guide, not GUI acceptance:
python3 scripts/check-cua-mcp.py
bash tests/cua-omarchy-display.test.sh
bash tests/cua-omarchy-window.test.sh
python3 tests/psvr2.test.py
udevadm verify configs/omarchy/psvr2/70-xrhardware.rules
bun run test:browser-diagnostics
bun run typecheck:browser-diagnostics
bun run lint:browser-diagnostics
bun test configs/agents/skills/roblox-open-cloud-api/scripts
# Uses an isolated browser fixture, not the user's Brave session:
bun run test:browser-diagnostics:e2e
python3 tests/setup-hosts.test.py
python3 tests/docker-startup.test.py
bash tests/quattro-config-deploy.test.sh
python3 tests/hypr-quattro.test.py
python3 docs/history/verify-archive.py
./setup.sh omarchy --dry-run
./setup.sh macbook --dry-run
```

For agent hooks:

```bash
cd configs/agents/hooks
bun test
bun run lint
```

## Workflow

Trunk-based — commits go directly to `main`. Conventional commit messages (`feat(scope):`, `fix(scope):`). No PRs, no CI; pre-commit hook runs `bash -n`.
