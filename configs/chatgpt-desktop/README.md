# Official ChatGPT Linux desktop repository integration

## Upstream reference (never execute on Omarchy)

`install-arch.sh` is an **unchanged reference copy** of OpenAI's published installer:

- Documentation: <https://learn.chatgpt.com/docs/linux/linux-app>
- Source: <https://persistent.oaistatic.com/codex-app-prod/linux/install-arch.sh>
- Reviewed 2026-12-04; SHA-256: `28cdd57ead23283d43522340ad5bf919a733bc1c356b55c671d0311968aa6cd9`
- Primary signing fingerprint: `3BFA0E4AE8B8CC16A2D9BA684A3B4A566C4660E4`.
- Bootstrap candidates: 26.1123.101703, 26.1123.92249, 26.1123.91003.

**Do not run the upstream installer on Omarchy:** its direct `pacman -Syu`
transaction is blocked by Omarchy's guard. Omarchy requires its own update
lifecycle for transcripts, snapshots, keyrings, migrations, hooks and restarts.
No guard bypass is supported by this integration.

## Repository-owned derivative

`register-arch-repository.sh` is explicitly a **modified derivative**, not the
upstream installer. It retains the reviewed HTTPS download/fallback rules,
exact key fingerprint and signed database checks, imports the verified key,
and registers the same signed repository. It removes package downloads and
package verification (there is no package installation), and removes the entire
bootstrap package transaction. Later pacman installation verifies packages under
`Required DatabaseRequired TrustedOnly`. The wrapper checksum-pins this helper.

Registration never refreshes pacman databases, installs packages, runs an update,
or removes anything. Existing differing repository files are refused. Correct
effective repository configuration is reused without privileged work. Setup
stops with manual readiness instructions if `chatgpt-bin` is not installed.

The versioned x86_64 database for 26.1123.101703 was separately signature-verified
during integration. Its `chatgpt-bin` provides and conflicts with `chatgpt`, as
does AUR `chatgpt-desktop`. Package replacement therefore stays an explicit
interactive transaction, after a successfully completed `omarchy update`.
An update cancelled at the initial confirmation can exit 0: never use its exit
status alone or an `&&` chain to authorize installation. See the
[manual install/migration flow](../../INSTALL.md#official-chatgpt-and-codex-desktop-on-omarchy).
Profiles and the DMG adapter are never deleted by this integration. After the
official package is ready, an existing exactly recognized `codex-linux` adapter
launcher is backed up to a unique adjacent `codex-linux.before-official.*` file
and linked to this directory's executable compatibility launcher. It forwards
arguments to `/usr/bin/chatgpt`; existing desktop entries stay unchanged. Fresh
hosts get no alias, reruns make no duplicate backup, and arbitrary launchers,
symlinks or directories fail closed rather than being overwritten.

When updating, stage the official source, review trust roots, signature checks
and fallback rules, update the unchanged reference and derivative separately,
then update provenance and the wrapper's derivative checksum. Preserve the
registration-only boundary and rerun the isolated integration tests.
