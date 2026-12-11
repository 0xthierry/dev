# Multi-account Codex and Claude pools

[CLIProxyAPI](https://github.com/router-for-me/CLIProxyAPI) runs locally and translates
OpenAI Responses requests into Codex subscription requests. Each account completes
its own OAuth login; the proxy stores and refreshes those tokens separately. Pi
receives only a local proxy key, not the upstream OAuth credentials. Codex CLI stays
on its direct built-in OpenAI provider.
This is third-party software, not an OpenAI-supported account-pooling feature;
use only accounts you are authorized to use and comply with provider terms.

## Install and start

Included in `./setup.sh <host>` for both hosts. To deploy just this integration:

```bash
bash install/cliproxyapi.sh
bash configs/agents/install.sh --yes
```

The proxy installer requires Go, Git, and the platform C compiler (`cc`). It builds
CLIProxyAPI from checksum-verified v8.1.2 source with the repo-owned catalog-cache
patch, and builds the model registrar plugin. Both builds use Go 1.26.10 via
`GOTOOLCHAIN` (Go downloads that toolchain if absent). The second command syncs all
repository-managed agent configuration, not just the proxy. It preserves unrelated Pi providers and
Codex MCP entries. Pi defaults to the proxy, while Codex remains direct; enroll
accounts and start the service before using Pi through the pool.

Log in once per **distinct account**, choosing the appropriate account in your browser:

```bash
cliproxy login
cliproxy login
```

The helper uses device OAuth (enable device-code authorization in your ChatGPT
security settings if required). It works on SSH hosts without forwarding a callback
port. Repeating login with the same account refreshes that account, not pool size.
After a successful login, the helper restarts an active repository-managed service so
the plugin refreshes per-account model availability. No credentials are imported from
Pi or Codex CLI, or synchronized across machines.

On macOS, setup automatically enables and starts the LaunchAgent, including startup
at future logins. Stop any manually running `cliproxy serve` before running setup so
it can use port 8317. Repeated setup leaves an already loaded service running.

On Linux, start in a separate terminal with `cliproxy serve`, or activate the installed
service. The macOS commands below are only needed for manual activation:

```bash
# Linux (omarchy)
systemctl --user daemon-reload
systemctl --user enable --now cliproxyapi.service

# macOS
launchctl enable "gui/$(id -u)/dev.cliproxyapi"
launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/dev.cliproxyapi.plist"
```

Linux installation alone does not activate the service. Linux user-service lifetime
depends on the user's login/linger configuration; setup does not change system-wide linger.
After upgrading/reconfiguring an already running service, restart it explicitly.

## Use

```bash
cliproxy check                  # API authentication + model availability, no inference
cliproxy models                 # discover models exposed by logged-in accounts
cliproxy usage                  # live quota usage for all local Codex/Claude accounts
cliproxy usage --json           # normalized report for scripts (no tokens)
pi                             # GPT-6.3 Astra medium via pool
cliproxy pi                    # Explicit pool launcher, same model and reasoning
pi --provider cliproxyapi --model gpt-6.1-sol  # Select Sol instead
codex                          # Direct built-in OpenAI provider
```

In an existing Pi session, use `/model` and select provider `cliproxyapi`. Its entries
are merged into `~/.pi/agent/models.json`; the built-in model catalog remains intact.
Pi reads the key from its private file using command-backed authentication; no
environment export or wrapper is required. `cliproxy pi` remains an explicit proxy
selector. The helper intentionally has no Codex client command.

To bypass the proxy for a new Pi session:

```bash
pi --provider openai-codex --model gpt-6-astra
```

Direct Codex also supports `gpt-6.2-astra`. The older ID above is for this repo's
Pi 1.2.0 pin: pi.dev serves that version an older direct-provider catalog. Its
catalog response for Pi 1.6.0 includes `openai-codex/gpt-6.2-astra`; after a
compatible Pi upgrade, that ID can be used in the bypass command too. This is a
Pi catalog-version constraint, not an OpenAI entitlement limitation. The custom
`cliproxyapi/gpt-6.2-astra` mapping works with the current Pi pin.

Codex is repository-configured with `model_provider = "openai"` and uses its normal
direct authentication. Existing Pi sessions, project-level Pi settings, and agents
with explicitly pinned `openai-codex` providers do **not** automatically move to the
pool. Select `cliproxyapi` explicitly for those Pi agents when desired.

Pi uses standard `openai-responses`, rather than its special ChatGPT transport.
The repo's Codex-native compaction extension also supports this explicitly named
proxy provider: it sends `compaction_trigger` through `/v1/responses`, persists the
opaque result, and replaces Pi's placeholder with that artifact on later requests.
Manual and automatic compaction use this native path; failures cancel rather than
silently generating a Pi text summary. Requests remain routed through the account
pool, using only the local proxy key. Artifact bindings identify the proxy endpoint
and hashed local credential, not an upstream account. Normal requests and compaction
share a session routing key; affinity still allows account failover. A live probe
replayed an artifact successfully across two pooled credentials, but this is not a
universal cross-account portability guarantee. See the
[compaction extension](../agents/pi/extensions/codex-compaction/README.md) for failure
behavior and the real Pi compact/replay test.

The repo-managed Fast Mode extension explicitly opts eligible proxy-backed Luna payloads
into `service_tier: "priority"`. Pi uses SSE rather than WebSockets to avoid
connection-bound response chaining across accounts. Model access still depends on
account entitlements.
The repo-managed Pi catalog maps these twelve Codex chat models:

- `cliproxyapi/gpt-6.3-astra`
- `cliproxyapi/gpt-6.2-sol`
- `cliproxyapi/gpt-6.2-astra`
- `cliproxyapi/gpt-5.3-codex-spark`
- `cliproxyapi/gpt-5.5`
- `cliproxyapi/gpt-5.6-luna`
- `cliproxyapi/gpt-5.6-sol`
- `cliproxyapi/gpt-5.6-terra`
- `cliproxyapi/gpt-6-astra`
- `cliproxyapi/gpt-6-luna`
- `cliproxyapi/gpt-6.1-sol`
- `cliproxyapi/gpt-daybreak-blue-latest`

This is a pinned mapping in `configs/agents/pi/cliproxyapi-models.json`, not automatic
model discovery. Recheck the full Codex catalog when updating Pi. Spark is text-only
with 128K context. GPT-6.2 Sol uses 500K context; GPT-6.2 Astra and GPT-6.3
Astra use 272K, matching their live Codex catalog defaults. These mappings accept
text and images. GPT-6.3 Astra also advertises audio and an 872K maximum upstream;
this integration retains its supported text/image inputs and the default context
budget rather than enabling additional modalities or experimental limits. The older
Pi mappings retain their existing 272K/300K budgets. All retain the proxy's
conservative 32K output cap. Proxy limits and actual model limits may differ.
New Pi sessions and `cliproxy pi` default to GPT-6.3 Astra at `medium` reasoning.
New Codex CLI sessions also default to `gpt-6.3-astra` at `medium` reasoning,
using the direct OpenAI provider rather than the proxy. Existing sessions retain
their selections; use `/model` to switch them. Subagent guidance and `use-agent`
profiles are unchanged.
Reasoning mappings retain the proxy's disabled off/minimal settings and expose the
extended levels Pi supports. Subscription usage has no per-token cost estimate in
these custom entries.

A Pi mapping does not grant upstream access. CLIProxyAPI's upstream static catalogs
can omit newer IDs. The repo-owned `codex-current-models` plugin checks each
account's live Codex model catalog, registers the union of supported tracked IDs,
and keeps partially rolled-out models on eligible accounts. It uses the real model
IDs without aliases or substitution. Discovery uses Codex client version `0.177.1`:
live verification exposed GPT-6.3 Astra with that version but not with the previous
`0.169.0` request. This discovery compatibility version is independent of the
installed Codex CLI version. The plugin tracks GPT-6.3 Astra, both GPT-6.2 models,
GPT-6.1 Sol, GPT-6 Luna, and Daybreak. Models absent from every
account's live catalog are not registered by the plugin.

Live verification of both GPT-6.2 models returned `completed` responses with the
exact requested model ID through `/v1/responses`. Each also completed a real Pi
`read` tool round trip at `high` reasoning through the deployed proxy. This verifies
basic inference, streaming, and tool results, not every reasoning level or failover.
GPT-6.3 Astra also completed a real Pi `read` tool round trip at `medium`
reasoning through the deployed proxy, with the exact model ID in both assistant
turns. This verifies streaming and tool results; it does not validate audio,
expanded context, every reasoning level, or failover.
Image-generation and internal review IDs advertised by the proxy are not general
Codex chat models and are not included.

## Claude Code subscription pool (opt-in)

The same proxy also accepts Claude OAuth accounts. The pinned v8.1.2 binary
supports `--claude-login`; the helper exposes it separately from Codex login:

```bash
cliproxy login-claude
cliproxy login-claude          # Sign in with the OTHER Claude account
cliproxy models               # Confirm Claude models appear
cliproxy claude               # Claude Code through the local Claude account pool
cliproxy claude --model sonnet
```

Choose the intended account in the browser each time. Repeating the same account
refreshes it, rather than adding a second pool member. Browser OAuth uses callback
port 54545 by default. On an SSH host, use `cliproxy login-claude --no-browser`;
if completing the browser callback on your laptop, forward the callback port with
`ssh -L 54545:127.0.0.1:54545 <host>`. Follow the OAuth flow's prompts and never
paste tokens or callback URLs into chat or commit them.

`cliproxy claude` sets `ANTHROPIC_BASE_URL` to `http://127.0.0.1:8317` and reads the
existing private proxy key into `ANTHROPIC_AUTH_TOKEN` for that process only. It
clears inherited API-key, direct OAuth-token, and cloud-provider environment
selectors so they do not route this launch elsewhere. No global shell exports or
Claude settings changes are needed. Existing Claude skills, hooks, and settings
remain available; ordinary `claude` still uses its existing direct authentication.
Repo-managed Claude settings start with `claude-fable-5-2[1m]`. Each named `/model`
picker row selects that exact version at its catalog input limit: for example, **Opus
5.5 (1M)** selects `claude-opus-5-5[1m]`, **Fable 5.1 (1M)** selects
`claude-fable-5-1[1m]`, and Haiku 4.5 remains at 200K. The picker replaces the
built-in list; review its rows when the model catalog changes. This does not rewrite
manually typed IDs or grant access. On Claude Code 2.1.296, a bare ID can still
budget 200K. Select the named row and use `/context` to verify the client budget;
upstream acceptance depends on the account and provider.

### On-demand MCP tools through the proxy

`cliproxy claude` defaults `ENABLE_TOOL_SEARCH` to `true` for that child process.
Claude Code versions before 2.1.304 disable tool search by default behind custom
`ANTHROPIC_BASE_URL` gateways. Without this setting, every MCP tool schema can
enter the initial prompt, even when none of those tools is used. REA's large
catalog makes this especially expensive. This setting keeps every server
configured and its tools discoverable; it does not disable REA or other MCPs.
Ordinary `claude`, Pi, and the parent shell are unchanged.

An explicit nonempty environment value wins, so you can opt out or select an
automatic threshold for one launch:

```bash
ENABLE_TOOL_SEARCH=false cliproxy claude  # troubleshooting: eager tool loading
ENABLE_TOOL_SEARCH=auto:5 cliproxy claude # defer above a 5% context threshold
```

Exit and relaunch an existing session through the wrapper to load this setting:

```bash
cliproxy claude --resume <session-id>
```

Do not use bare `claude --resume` if you intend to retain proxy routing. Resuming
keeps conversation history; it does not promise a completely fresh context.
Use `/context` to inspect the new request's budget. Verification must cover both
`ToolSearch` discovery and a subsequent MCP call, because a gateway that rejects
`tool_reference` blocks could show a smaller prompt while breaking tool access.

Earlier verification on Claude Code 2.1.296 and CLIProxyAPI v7.3.12
successfully discovered `mcp__rea__binary_session` and called it with `{}`; it
returned `open: false`. A second verification used the deployed launcher's default
with normal hooks enabled and no `ENABLE_TOOL_SEARCH` override: its first request
used 44,133 input tokens, versus 565,568 in the diagnosed eager-loading session
in the same project. This is an illustrative comparison, not a controlled
benchmark: the prompt and runtime server-connection state differ between runs.
No server was removed.
See [Claude Code tool search through a gateway](https://code.claude.com/docs/en/mcp#tool-search-through-a-gateway).

Custom settings such as API-key helpers and model overrides may require separate
review if the client does not route as expected.

The existing round-robin/session-affinity configuration is shared by both providers;
Claude requests use Claude credentials, while Codex requests use Codex credentials.
The repo-owned Codex model plugin declines Claude scheduling requests. There is no
new Claude model mapping in Pi: this addition targets the Claude Code client.

This is third-party subscription routing, not an Anthropic-supported pooling
feature. Published community reports conflict on compatibility, and Anthropic
restricts subscription OAuth credential use. Review
[Anthropic's authentication rules](https://code.claude.com/docs/en/legal-and-compliance#authentication-and-credential-use).
An API key is a separate, metered billing path, not use of your subscription pool.
Successful login and model discovery do not establish working inference, policy
compliance, or automatic failover.

After enrolling both accounts, verify a short response with
`cliproxy claude --model sonnet -p 'Reply with OK only'`, then an interactive tool
call. Live inference and account failover require verification with your own
accounts; do not deliberately exhaust quotas to test failover. Use ordinary
`claude` to bypass the pool. Stopping the shared proxy also stops Pi's Codex pool.

## Routing and security

- New sessions are distributed round-robin; subsequent turns stay on the same account
  for cache reuse. Subagents inherit affinity when the client sends parent metadata.
- Unavailable/rate-limited accounts can fail over to another eligible account, keeping
  cooldowns enabled. There is no automatic fallback to a different model.
- Bootstrap buffering allows some failures inside HTTP 200 streams to fail over before
  output begins. Mid-stream failures and account-bound reasoning history are not
  guaranteed to recover transparently. This is not unlimited quota.
- Listener: `127.0.0.1:8317`; authenticated API and WebSockets; management UI/API
  and profiling disabled. The only enabled plugin is the repo-owned model registrar
  and scheduler. It reads existing Codex auth through CLIProxyAPI's host API, checks
  model availability against the Codex endpoint, and has no executor or authentication
  capability. Never expose the listener publicly.
- Private config/key: `~/.config/cliproxyapi/{config.yaml,api-key}` (0600). Setup
  keeps the v8 deployment UUID in `server-id` alongside them so restarting or
  rerunning setup does not regenerate it. The optional v8 session KV database is disabled.
- OAuth state: `~/.local/share/cliproxyapi/auth/` (directory 0700, service/helper umask 077).
  Never commit, paste, or share these files. Local processes running as your user can
  access them, just as they can access your direct CLI credentials.
- Request-body logging, including error-only request capture, is disabled via
  `commercial-mode`. Application diagnostics still exist; treat logs as private.
- v8.1.2 source is pinned by full commit and archive SHA256 in
  `install/cliproxyapi.sh`. The catalog-cache patch is repo-owned at
  `configs/cliproxyapi/patches/0001-persist-model-catalog.patch`. The build marker
  includes the source commit, patch digest, platform, and pinned Go toolchain.
  Review upstream changes before updating these pins.

## Durable model catalog and recovery

The patched proxy saves successfully validated remote model definitions to
`~/.local/share/cliproxyapi/models.json`, using private permissions and atomic
replacement. The helper and both service definitions set `CLIPROXYAPI_MODEL_CACHE`
to this path. This file contains model metadata, not account credentials.

On startup, the proxy restores a valid cached catalog before fetching updates.
Missing or corrupt caches fall back to the embedded catalog. Failed downloads
retain the working catalog and retry with capped exponential backoff and jitter,
rather than waiting three hours. Successful refreshes return to the normal
three-hour schedule and update model registrations without restarting the service.

An offline first install still only knows the embedded models until a fetch
succeeds. Cached model registration is not proof of account entitlement, and
inference still requires access to the provider. This patch covers the shared
`models.json` updater; the separate Codex-client and Devin catalogs are unchanged.

## Reversible account priority

```bash
cliproxy priority                 # safe filename / provider / priority listing
cliproxy priority list            # same listing; no credentials or quota requests
cliproxy priority <unique-auth-filename-substring> 10
cliproxy priority <unique-auth-filename-substring> 0  # explicitly revert to default
```

Use a unique substring from the listed auth **filename**, not an email or token
copied from an auth file. Ambiguous selectors and malformed integers are rejected
without changing credentials. Priority is a signed 64-bit integer; absent priority
means `0`, and higher values are preferred among eligible, ready accounts for the
requested provider/model. Equal-priority accounts retain round-robin routing.
Priority does not grant model access or bypass account cooldowns.

Existing sticky sessions retain their current account, even when a different
account has a higher priority. If the preferred account becomes unavailable,
requests may fall back to another eligible account; that session can remain on
the fallback after the preferred account recovers, until affinity expires or the
proxy restarts. A successful priority command restarts an active repository-managed
Linux user service or macOS LaunchAgent to load the preference and clear affinity.
If none is active, it prints a manual-restart note; it never starts a stopped service.
A restart failure exits nonzero, but the priority change remains saved.

The repo-installed Python stdlib helper edits only the top-level `priority` in
`~/.local/share/cliproxyapi/auth/*.json`. It preserves unrelated auth fields and
file owner/group/permissions, stages an atomic replacement, and never prints
JSON payloads, tokens, or raw exception details. Python 3.12 is already supplied
by the shared mise setup. No automatic expiry is installed: revert explicitly
with `0`.

Concurrent priority commands serialize through a private state-directory lock.
OAuth refresh writers do not share that lock: the helper detects content/metadata
changes immediately before replacement and refuses to overwrite them, but this
check is not a filesystem compare-and-swap. To eliminate the final check/replace
race with managed OAuth refresh, stop the service first, set priority, then start
it again (and stop any manually running proxy too). For example on Linux:

```bash
systemctl --user stop cliproxyapi.service
cliproxy priority <unique-auth-filename-substring> 10
systemctl --user start cliproxyapi.service
```

On macOS, use the existing `launchctl bootout` / `launchctl bootstrap` commands
for the `dev.cliproxyapi` LaunchAgent. If an update reports a concurrent change,
retry after stopping the writer rather than editing OAuth JSON by hand.

Verify without live OAuth or services:
`python3 configs/cliproxyapi/priority.test.py` and
`bash tests/cliproxy-helper.test.sh`.

## Account quota usage

`cliproxy usage` queries the Codex and Claude usage endpoints for every supported
account in `~/.local/share/cliproxyapi/auth/`. It shows provider-reported percent
**used**, reset times, and Claude extra-usage enablement. Codex window names follow
the durations returned by the provider: a primary window is not necessarily five
hours. Missing windows are not reported as zero usage.

The Bun helper reads existing OAuth access tokens privately, never prints them,
and does not refresh or modify credentials, run inference, restart the service,
or change billing settings. It works with the proxy stopped. Quotas include usage
from other clients on the same accounts; they are not just this proxy's traffic.
The report is not an invoice or a guarantee of model access.

`--json` emits a normalized report without raw provider payloads or credentials.
Account errors remain visible alongside successful results; failed lookups exit
nonzero. If a token has expired, allow the running proxy to refresh it or enroll
that account again with `cliproxy login` / `cliproxy login-claude`. These are
provider-specific subscription endpoints and their formats may change.

Verify the helper with `bun test configs/cliproxyapi/usage.test.ts` and
`bunx --no-install tsc -p configs/cliproxyapi/tsconfig.json`.

## Usage statistics and management

Usage statistics remain enabled, but the management API and UI are disabled
(empty management secret and disabled control panel). Statistics do not
reconstruct past usage or represent total subscription quota remaining across
other clients, and no management dashboard is available while management is disabled.
Previously generated management-key files are retained but unused; fresh installs
do not generate a management key unless the template requests one.

## Verify / troubleshoot

```bash
bash tests/cliproxyapi.test.sh
bash tests/cliproxy-helper.test.sh
bash tests/agents-install.test.sh
bash tests/ai-memory.test.sh
systemctl --user status cliproxyapi.service  # Linux
cliproxy check
```

`check` does not prove inference or failover works. After adding two accounts, test a
short conversation plus a tool call in Pi. Controlled account failover
and reasoning/tool-history replay need live verification; don't deliberately exhaust
accounts to test it. An empty model list means no usable account/model is loaded.
A missing key/service is fixed by the targeted installer/start commands above.

If `/loop` reports `Claude Code 2.1.258 does not support this model` despite a
newer local CLI, check the **running proxy**. v7.3.12 did not recognize the
`workload/cron` user-agent extension and could replace the actual client version
with its 2.1.258 fallback. [v8.1.2](https://github.com/router-for-me/CLIProxyAPI/releases/tag/v8.1.2)
recognizes scheduled and background Claude Code requests. Deploy the pinned build
and restart the active proxy; you do not need to change models or log in again.

To stop pooling, select Pi's direct provider as shown above (or change the repo default)
and stop the service:
`systemctl --user disable --now cliproxyapi.service` on Linux, or
`launchctl bootout "gui/$(id -u)/dev.cliproxyapi"` followed by
`launchctl disable "gui/$(id -u)/dev.cliproxyapi"` on macOS. Credentials are retained.

Upstream evidence (v7.3.12): `config.example.yaml`, `cmd/server/main.go`,
`sdk/cliproxy/auth/selector.go`, `internal/api/server_routes.go`,
`internal/runtime/executor/codex_executor_stream.go`, and
`internal/api/middleware/request_logging.go`. Client references:
[Codex configuration](https://developers.openai.com/codex/config-reference/) and
Pi's installed `docs/models.md`.
