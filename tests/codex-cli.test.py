#!/usr/bin/env python3
"""Installer/launcher integration: real shells, Node and isolated filesystem; fake npm only."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
INSTALL = ROOT / "install/codex-cli.sh"
REFERENCE = ROOT / "configs/codex-cli/omarchy-npm-launcher.reference"
NODE = subprocess.check_output(["node", "-p", "process.execPath"], text=True).strip()


class CodexCliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="codex-cli-test-")
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name) / "home with spaces"
        self.bin = Path(self.temp.name) / "bin"
        self.bin.mkdir()
        self.target = self.home / ".local/bin/codex"
        self.target.parent.mkdir(parents=True)
        self.base = self.home / ".local/share/codex-cli"
        self.current = self.base / "current"
        (self.bin / "node").symlink_to(NODE)
        npm = self.bin / "npm"
        npm.write_text('''#!/usr/bin/env python3
import json, os, pathlib, sys
args = sys.argv[1:]
with pathlib.Path(os.environ['NPM_LOG']).open('a') as log:
    log.write(json.dumps(args) + '\\n')
if args == ['view', '--prefer-online', '@openai/codex@latest', 'version']:
    if os.environ.get('FAIL_LOOKUP'):
        sys.exit(9)
    print(os.environ.get('LATEST_VERSION', '0.200.0'))
    sys.exit(0)
prefix = pathlib.Path(args[args.index('--prefix') + 1])
entry = prefix / 'lib/node_modules/@openai/codex/bin/codex.js'
entry.parent.mkdir(parents=True, exist_ok=True)
version = os.environ.get('FIXTURE_VERSION', args[-1].rsplit('@', 1)[1])
entry.write_text('if (process.argv[2] === "--version") { console.log("codex-cli ' + version + '"); } else { console.log(JSON.stringify({args: process.argv.slice(2), home: process.env.HOME, codexHome: process.env.CODEX_HOME, node: process.execPath})); process.exitCode = 23; }')
if os.environ.get('FAIL_INSTALL'):
    sys.exit(8)
''')
        npm.chmod(0o755)
        self.env = dict(os.environ, HOME=str(self.home), PATH=f"{self.bin}:/usr/bin:/bin",
                        NPM_LOG=str(Path(self.temp.name) / "npm.jsonl"),
                        CODEX_HOME=str(self.home / "account other"))
        self.env.pop("DRY_RUN", None)

    def install(self, **extra):
        return subprocess.run(["bash", str(INSTALL)], env=dict(self.env, **extra),
                              text=True, capture_output=True, timeout=20)

    def launch(self, *args):
        return subprocess.run([str(self.target), *args], env=self.env, text=True,
                              capture_output=True, timeout=20)

    def npm_calls(self):
        return [json.loads(line) for line in Path(self.env["NPM_LOG"]).read_text().splitlines()]

    def test_install_forwards_arguments_and_account_environment_without_package_tools(self):
        installed = self.install()
        self.assertEqual(installed.returncode, 0, installed.stderr)
        self.assertEqual(self.npm_calls(), [
            ["view", "--prefer-online", "@openai/codex@latest", "version"],
            ["install", "--global", "--prefix", str(self.base / self.current.readlink()),
             "--no-audit", "--no-fund", "@openai/codex@0.200.0"]])
        (self.bin / "npm").unlink()
        (self.bin / "node").unlink()
        args = ["--dangerously-bypass-approvals-and-sandbox", "a b", "", "*", "--config", "x=false"]
        result = self.launch(*args)
        self.assertEqual(result.returncode, 23)
        self.assertEqual(json.loads(result.stdout), dict(args=args, home=str(self.home),
                         codexHome=self.env["CODEX_HOME"], node=NODE))

    def test_recognized_wrapper_backup_and_rerun_preserve_account_dispatcher(self):
        shutil.copyfile(REFERENCE, self.target)
        dispatcher = self.home / ".local/state/omarchy/agent-accounts/bin/codex"
        dispatcher.parent.mkdir(parents=True)
        dispatch_script = '#!/bin/bash\nexport CODEX_HOME="$HOME/account selected"\nexec "$HOME/.local/bin/codex" "$@"\n'
        dispatcher.write_text(dispatch_script)
        dispatcher.chmod(0o755)
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(Path(str(self.target) + ".bak").read_bytes(), REFERENCE.read_bytes())
        selected = self.current.readlink()
        rerun = self.install()
        self.assertEqual(rerun.returncode, 0, rerun.stderr)
        self.assertEqual(self.current.readlink(), selected)
        self.assertEqual(len(self.npm_calls()), 3)
        self.assertEqual(self.npm_calls()[-1], ["view", "--prefer-online", "@openai/codex@latest", "version"])
        self.assertEqual(dispatcher.read_text(), dispatch_script)
        forwarded = subprocess.run([str(dispatcher), "resume", "a b"], env=self.env, text=True, capture_output=True)
        self.assertEqual(forwarded.returncode, 23)
        self.assertEqual(json.loads(forwarded.stdout), dict(args=["resume", "a b"], home=str(self.home),
                         codexHome=str(self.home / "account selected"), node=NODE))
        self.assertEqual(list(self.target.parent.glob("codex.bak*")), [Path(str(self.target) + ".bak")])

    def test_rerun_updates_to_new_latest_and_keeps_previous_runtime(self):
        self.assertEqual(self.install().returncode, 0)
        previous = self.current.resolve()
        result = self.install(LATEST_VERSION="0.201.0")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.launch("--version").stdout, "codex-cli 0.201.0\n")
        old = subprocess.run([str(previous / "node"), str(previous / "lib/node_modules/@openai/codex/bin/codex.js"),
                              "--version"], text=True, capture_output=True)
        self.assertEqual(old.stdout, "codex-cli 0.200.0\n")

    def test_lookup_failure_preserves_working_runtime(self):
        self.assertEqual(self.install().returncode, 0)
        previous = self.current.readlink()
        result = self.install(FAIL_LOOKUP="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.current.readlink(), previous)
        self.assertEqual(self.launch("--version").stdout, "codex-cli 0.200.0\n")

    def test_partial_install_failure_preserves_working_runtime_and_cleans_stage(self):
        self.assertEqual(self.install().returncode, 0)
        previous = self.current.readlink()
        result = self.install(LATEST_VERSION="0.201.0", FAIL_INSTALL="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.current.readlink(), previous)
        self.assertEqual(self.launch("--version").stdout, "codex-cli 0.200.0\n")
        self.assertEqual(sorted(p.name for p in self.base.iterdir()), sorted([str(previous), "current"]))

    def test_wrong_version_preserves_working_runtime(self):
        self.assertEqual(self.install().returncode, 0)
        previous = self.current.readlink()
        result = self.install(LATEST_VERSION="0.201.0", FIXTURE_VERSION="0.199.0")
        self.assertEqual(result.returncode, 1)
        self.assertIn("expected Codex 0.201.0, got codex-cli 0.199.0", result.stderr)
        self.assertEqual(self.current.readlink(), previous)
        self.assertEqual(self.launch("--version").stdout, "codex-cli 0.200.0\n")

    def test_unstable_or_malformed_registry_versions_are_refused(self):
        self.assertEqual(self.install().returncode, 0)
        for version in ["0.201.0-beta.1", "latest", "../escape", "0.201.0\n0.202.0", "", "01.2.3"]:
            with self.subTest(version=version):
                result = self.install(LATEST_VERSION=version)
                self.assertEqual(result.returncode, 1)
                self.assertIn("invalid stable Codex version", result.stderr)
                self.assertEqual(self.launch("--version").stdout, "codex-cli 0.200.0\n")
        self.assertEqual(len([call for call in self.npm_calls() if call[0] == "install"]), 1)

    def test_unknown_file_is_refused_before_install(self):
        self.target.write_text("user owned")
        result = self.install()
        self.assertEqual(result.returncode, 1)
        self.assertIn("refusing unknown Codex launcher", result.stderr)
        self.assertEqual(self.target.read_text(), "user owned")
        self.assertFalse(Path(self.env["NPM_LOG"]).exists())

    def test_unknown_symlink_is_refused(self):
        self.target.symlink_to("/missing/user-owned-codex")
        result = self.install()
        self.assertEqual(result.returncode, 1)
        self.assertIn("refusing unknown Codex launcher symlink", result.stderr)
        self.assertEqual(os.readlink(self.target), "/missing/user-owned-codex")

    def test_wrong_version_does_not_replace_wrapper(self):
        shutil.copyfile(REFERENCE, self.target)
        result = self.install(FIXTURE_VERSION="0.172.0")
        self.assertEqual(result.returncode, 1)
        self.assertIn("expected Codex 0.200.0, got codex-cli 0.172.0", result.stderr)
        self.assertEqual(self.target.read_bytes(), REFERENCE.read_bytes())
        self.assertFalse(Path(str(self.target) + ".bak").exists())
        self.assertFalse(self.current.exists())

    def test_existing_pinned_runtime_works_before_migration_and_after_failed_update(self):
        self.assertEqual(self.install(LATEST_VERSION="0.177.1").returncode, 0)
        self.current.resolve().rename(self.base / "0.177.1")
        self.current.unlink()
        self.assertEqual(self.launch("--version").stdout, "codex-cli 0.177.1\n")
        result = self.install(FAIL_INSTALL="1")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(self.launch("--version").stdout, "codex-cli 0.177.1\n")

    def test_successful_update_migrates_legacy_pinned_runtime(self):
        self.assertEqual(self.install(LATEST_VERSION="0.177.1").returncode, 0)
        self.current.resolve().rename(self.base / "0.177.1")
        self.current.unlink()
        result = self.install()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.launch("--version").stdout, "codex-cli 0.200.0\n")
        self.assertTrue((self.base / "0.177.1/node").is_file())

    def test_unmanaged_selection_directory_is_preserved(self):
        self.current.mkdir(parents=True)
        (self.current / "user-data").write_text("preserve")
        result = self.install()
        self.assertEqual(result.returncode, 1)
        self.assertIn("refusing unmanaged Codex runtime selection", result.stderr)
        self.assertEqual((self.current / "user-data").read_text(), "preserve")
        self.assertFalse(Path(self.env["NPM_LOG"]).exists())

    def test_dangling_selected_runtime_fails_without_package_resolution(self):
        self.base.mkdir(parents=True)
        self.current.symlink_to("missing-version")
        self.target.symlink_to(ROOT / "configs/codex-cli/codex")
        result = self.launch("--version")
        self.assertEqual(result.returncode, 1)
        self.assertIn("selected Codex CLI runtime missing", result.stderr)
        self.assertFalse(Path(self.env["NPM_LOG"]).exists())

    def test_dry_run_has_no_mutations_or_npm_execution(self):
        result = self.install(DRY_RUN="1", SETUP_HOST="macbook")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("@openai/codex@latest", result.stdout)
        self.assertFalse(self.target.exists())
        self.assertFalse(Path(self.env["NPM_LOG"]).exists())
        self.assertFalse((self.home / ".local/share").exists())

    def test_missing_runtime_fails_without_fallback(self):
        self.target.symlink_to(ROOT / "configs/codex-cli/codex")
        result = self.launch("--version")
        self.assertEqual(result.returncode, 1)
        self.assertIn("selected Codex CLI runtime missing", result.stderr)
        self.assertFalse(Path(self.env["NPM_LOG"]).exists())


if __name__ == "__main__":
    unittest.main()
