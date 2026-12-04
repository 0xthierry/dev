#!/usr/bin/env python3
"""Offline shell integration: real wrapper/hash/files, isolated OS/provider stubs.

Registration tests redirect /etc into the fixture and bypass only its root
preflight. They do not install packages or prove live GUI functionality.
"""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ChatGPTInstallerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="chatgpt-desktop-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.repo = self.root / "repo"
        shutil.copytree(ROOT / "configs/chatgpt-desktop", self.repo / "configs/chatgpt-desktop")
        self.vendor = self.repo / "configs/chatgpt-desktop/register-arch-repository.sh"
        self.state = self.root / "installed"
        self.transaction = self.root / "transaction"
        self.env = dict(os.environ, PATH=f"{self.bin}:/usr/bin:/bin", HOME=str(self.root),
                        REPO_ROOT=str(self.repo), SETUP_HOST="omarchy", DRY_RUN="0",
                        STATE=str(self.state), TRANSACTION=str(self.transaction),
                        REGISTERED=str(self.root / "registered"),
                        AUR="0", CONFIGURED="1", SIGNATURES="1", ARCH="x86_64")
        self.script("uname", 'case "$1" in -s) echo Linux;; -m) echo "$ARCH";; esac')
        self.script("pacman", '''case "$*" in
  '-Q chatgpt-desktop') [ "$AUR" = 1 ];;
  '-Q chatgpt-bin') [ -f "$STATE" ];;
  *) printf '%s\\n' "$*" > "$TRANSACTION";;
esac''')
        self.script("pacman-conf", '''[ "$CONFIGURED" = 1 ] || [ -f "$REGISTERED" ] || exit 1
case "$*" in
  *Server) echo "https://persistent.oaistatic.com/codex-app-prod/linux/arch/$ARCH";;
  *SigLevel) if [ "$SIGNATURES" = 1 ] || [ -f "$REGISTERED" ]; then
    printf '%s\\n' PackageRequired PackageTrustedOnly DatabaseRequired DatabaseTrustedOnly
    else echo Never; fi;;
esac''')
        self.script("sudo", 'printf "%s\\n" "$@" > "$TRANSACTION"; touch "$REGISTERED"')

    def script(self, name, content):
        path = self.bin / name
        path.write_text("#!/bin/sh\n" + content + "\n")
        path.chmod(0o755)

    def run_wrapper(self):
        return subprocess.run(["bash", "-eu", "-c",
                               f'source "{ROOT}/install/lib.sh"; '
                               f'source "{ROOT}/install/chatgpt-desktop.sh"; install_chatgpt_desktop'],
                              env=self.env, capture_output=True, text=True)

    def test_fresh_registration_stops_for_manual_update_then_converges(self):
        self.env["CONFIGURED"] = "0"
        result = self.run_wrapper()
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(self.transaction.read_text(), f"bash\n{self.vendor}\n")
        self.assertIn("ACTION REQUIRED: signed repository ready", result.stdout)
        self.assertFalse(self.state.exists())
        self.transaction.unlink()
        # The separately authorized update/install completes outside setup.
        self.state.touch()
        result = self.run_wrapper()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("official package and signed repository already configured", result.stdout)
        self.assertFalse(self.transaction.exists())

    def test_dry_run_prints_command_without_installing(self):
        self.env["DRY_RUN"] = "1"
        result = self.run_wrapper()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"[dry-run] sudo bash {self.vendor}", result.stdout)
        self.assertFalse(self.state.exists())
        self.assertFalse(self.transaction.exists())

    def test_corrupt_vendor_is_rejected_even_in_dry_run(self):
        self.env["DRY_RUN"] = "1"
        self.vendor.write_text(self.vendor.read_text() + "\necho altered\n")
        result = self.run_wrapper()
        self.assertEqual(result.returncode, 1)
        self.assertIn("checksum mismatch; refusing execution", result.stdout)
        self.assertFalse(self.transaction.exists())

    def test_macbook_does_not_install(self):
        self.env["SETUP_HOST"] = "macbook"
        self.vendor.unlink()
        result = self.run_wrapper()
        self.assertEqual((result.returncode, result.stdout), (0, ""))
        self.assertFalse(self.transaction.exists())

    def test_unsupported_architecture_is_rejected(self):
        self.env["ARCH"] = "riscv64"
        result = self.run_wrapper()
        self.assertEqual(result.returncode, 1)
        self.assertIn("requires Linux x86_64 or aarch64", result.stdout)
        self.assertFalse(self.transaction.exists())

    def test_aur_conflict_requires_explicit_migration(self):
        self.env["AUR"] = "1"
        result = self.run_wrapper()
        self.assertEqual(result.returncode, 1)
        self.assertIn("AUR chatgpt-desktop conflicts with official chatgpt-bin", result.stdout)
        self.assertIn("sudo pacman -S --needed chatgpt-bin", result.stdout)
        self.assertIn("A cancelled update can exit 0", result.stdout)
        self.assertFalse(self.transaction.exists())

    def test_dry_run_plans_conflict_check_without_querying_packages(self):
        self.env.update(AUR="1", DRY_RUN="1")
        result = self.run_wrapper()
        self.assertEqual(result.returncode, 0)
        self.assertIn("Would check the signed OpenAI repository", result.stdout)
        self.assertFalse(self.transaction.exists())

    def test_package_without_repository_is_reconciled(self):
        self.state.touch()
        self.env["CONFIGURED"] = "0"
        result = self.run_wrapper()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.transaction.read_text(), f"bash\n{self.vendor}\n")

    def test_disabled_signatures_are_not_accepted_as_configured(self):
        self.state.touch()
        self.env["SIGNATURES"] = "0"
        result = self.run_wrapper()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.transaction.read_text(), f"bash\n{self.vendor}\n")

    def run_vendor_failure(self, failure):
        # Even a regression past signature checks cannot touch the real /etc.
        etc = self.root / "etc"
        (etc / "pacman.d").mkdir(parents=True)
        (etc / "pacman.conf").write_text("[options]\n")
        text = self.vendor.read_text().replace("if [[ $EUID != 0 ]]; then", "if false; then")
        self.vendor.write_text(text.replace("/etc/", str(etc) + "/"))
        self.env["FAILURE"] = failure
        self.script("curl", '''while [ "$#" -gt 0 ]; do
  if [ "$1" = -o ]; then shift; touch "$1"; fi
  shift
done
printf 200''')
        self.script("gpg", '''case " $* " in
  *' --show-keys '*)
    echo 'pub:::::::::'
    if [ "$FAILURE" = key ]; then echo 'fpr:::::::::BAD:'
    else echo 'fpr:::::::::3BFA0E4AE8B8CC16A2D9BA684A3B4A566C4660E4:'; fi;;
  *' --verify '*)
    case "$*" in
      *openai-chatgpt.db.sig*) [ "$FAILURE" != database ];;
      *) [ "$FAILURE" != package ];;
    esac;;
esac''')
        self.script("omarchy", 'echo unexpected-update > "$TRANSACTION"; exit 1')
        self.script("pacman-key", 'echo unsafe-key-import > "$TRANSACTION"; exit 1')
        return subprocess.run(["bash", str(self.vendor)], env=self.env, capture_output=True, text=True)

    def test_vendor_rejects_wrong_signing_key_before_system_mutations(self):
        result = self.run_vendor_failure("key")
        self.assertEqual(result.returncode, 1)
        self.assertIn("fingerprint mismatch; not falling back", result.stderr)
        self.assertFalse(self.transaction.exists())

    def test_vendor_rejects_database_signature_before_system_mutations(self):
        result = self.run_vendor_failure("database")
        self.assertEqual(result.returncode, 1)
        self.assertIn("signature verification failed; not falling back", result.stderr)
        self.assertFalse(self.transaction.exists())

    def test_registration_has_no_package_transaction_after_verified_database(self):
        # Build the same isolated environment, then permit only key registration.
        self.run_vendor_failure("database")
        self.env["FAILURE"] = "none"
        self.script("pacman-key", 'exit 0')
        result = subprocess.run(["bash", str(self.vendor)], env=self.env, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("No packages installed or upgraded", result.stdout)
        self.assertEqual((self.root / "etc/pacman.d/openai-chatgpt.conf").read_text(),
                         '### THIS FILE IS AUTOMATICALLY CONFIGURED ###\n'
                         '# Remove it and its Include line to opt out of automatic package updates.\n'
                         '[openai-chatgpt]\nSigLevel = Required DatabaseRequired TrustedOnly\n'
                         'Server = https://persistent.oaistatic.com/codex-app-prod/linux/arch/$arch\n')
        self.assertFalse(self.transaction.exists())

    def test_registered_repository_without_app_never_runs_update_or_installer(self):
        self.script("omarchy", 'echo unexpected-update > "$TRANSACTION"; exit 0')
        result = self.run_wrapper()
        self.assertEqual(result.returncode, 1)
        self.assertIn("do not chain installation with &&", result.stdout)
        self.assertFalse(self.transaction.exists())

    def legacy_launcher(self):
        target = self.root / ".local/bin/codex-linux"
        target.parent.mkdir(parents=True)
        target.write_text('#!/usr/bin/env bash\nset -euo pipefail\n'
                          f'export CODEX_LINUX_RUNTIME_DIR="{self.root}/.local/state/codex-app-in-linux/runtime"\n'
                          f'exec "{self.root}/.local/opt/codex-app-in-linux/run-codex-linux.sh" "$@"\n')
        target.chmod(0o755)
        return target

    def test_existing_legacy_launcher_is_backed_up_and_migrated_once(self):
        target = self.legacy_launcher()
        original = target.read_bytes()
        preexisting = target.with_name("codex-linux.before-official.saved")
        preexisting.write_text("preserve prior backup")
        self.state.touch()
        result = self.run_wrapper()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(target.readlink(), self.repo / "configs/chatgpt-desktop/codex-linux")
        backups = sorted(target.parent.glob("codex-linux.before-official.*"))
        new_backup = next(path for path in backups if path != preexisting)
        self.assertEqual(new_backup.read_bytes(), original)
        self.assertEqual(new_backup.stat().st_mode & 0o777, 0o755)
        self.assertEqual(preexisting.read_text(), "preserve prior backup")
        result = self.run_wrapper()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Codex compatibility launcher: already configured", result.stdout)
        self.assertEqual(sorted(target.parent.glob("codex-linux.before-official.*")), backups)

    def test_fresh_host_does_not_gain_compatibility_launcher(self):
        self.state.touch()
        result = self.run_wrapper()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("official package and signed repository already configured", result.stdout)
        self.assertFalse((self.root / ".local/bin").exists())

    def test_missing_official_package_preserves_legacy_launcher(self):
        target = self.legacy_launcher()
        original = target.read_bytes()
        result = self.run_wrapper()
        self.assertEqual(result.returncode, 1)
        self.assertIn("ACTION REQUIRED", result.stdout)
        self.assertEqual(target.read_bytes(), original)
        self.assertEqual(list(target.parent.iterdir()), [target])

    def test_unrecognized_launcher_is_not_overwritten(self):
        target = self.legacy_launcher()
        target.write_text("#!/bin/sh\necho custom launcher\n")
        self.state.touch()
        result = self.run_wrapper()
        self.assertEqual(result.returncode, 1)
        self.assertIn("unrecognized Codex launcher", result.stdout)
        self.assertEqual(target.read_text(), "#!/bin/sh\necho custom launcher\n")
        self.assertEqual(list(target.parent.iterdir()), [target])

    def test_launcher_directory_is_not_modified(self):
        target = self.root / ".local/bin/codex-linux"
        target.mkdir(parents=True)
        (target / "keep").write_text("user data")
        self.state.touch()
        result = self.run_wrapper()
        self.assertEqual(result.returncode, 1)
        self.assertIn("unrecognized Codex launcher", result.stdout)
        self.assertEqual((target / "keep").read_text(), "user data")
        self.assertEqual(list(target.parent.iterdir()), [target])

    def test_unrecognized_symlink_is_not_followed_or_overwritten(self):
        target = self.legacy_launcher()
        original = target.read_bytes()
        other = target.with_name("other-launcher")
        target.rename(other)
        target.symlink_to(other)
        self.state.touch()
        result = self.run_wrapper()
        self.assertEqual(result.returncode, 1)
        self.assertIn("unrecognized Codex launcher", result.stdout)
        self.assertEqual(target.readlink(), other)
        self.assertEqual(other.read_bytes(), original)

    def test_compatibility_launcher_forwards_exact_program_and_arguments(self):
        # Replace only the shell exec boundary; never launch the real GUI.
        boundary = self.root / "exec-boundary.sh"
        boundary.write_text('exec() { printf "%s\\n" "$@" > "$TRANSACTION"; }\n')
        self.env["BASH_ENV"] = str(boundary)
        result = subprocess.run(["bash", str(self.repo / "configs/chatgpt-desktop/codex-linux"),
                                 "--example", "value with spaces"], env=self.env,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.transaction.read_text(), "/usr/bin/chatgpt\n--example\nvalue with spaces\n")

    def test_execution_paths_do_not_reference_vendor_upgrade_or_bypass(self):
        # Security policy across executable integration, not the unchanged reference.
        executable = (ROOT / "install/chatgpt-desktop.sh").read_text() + self.vendor.read_text()
        self.assertNotIn("OMARCHY_ALLOW_DIRECT_PACMAN", executable)
        self.assertNotIn("OMARCHY_UPDATE_PACMAN", executable)
        self.assertNotIn("-Syu", executable)
        self.assertNotIn('sudo bash "$vendor"', executable)


if __name__ == "__main__":
    unittest.main()
