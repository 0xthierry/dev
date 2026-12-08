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
        (self.bin / "node").symlink_to(NODE)
        npm = self.bin / "npm"
        npm.write_text("""#!/usr/bin/env python3
import json, os, pathlib, sys
args = sys.argv[1:]
pathlib.Path(os.environ['NPM_LOG']).write_text(json.dumps(args))
prefix = pathlib.Path(args[args.index('--prefix') + 1])
entry = prefix / 'lib/node_modules/@openai/codex/bin/codex.js'
entry.parent.mkdir(parents=True, exist_ok=True)
entry.write_text('if (process.argv[2] === "--version") { console.log("codex-cli ' + os.environ.get('FIXTURE_VERSION', '0.174.0') + '"); } else { console.log(JSON.stringify({args: process.argv.slice(2), home: process.env.HOME, codexHome: process.env.CODEX_HOME, node: process.execPath})); process.exitCode = 23; }')
""")
        npm.chmod(0o755)
        self.env = dict(os.environ, HOME=str(self.home), PATH=f"{self.bin}:/usr/bin:/bin",
                        NPM_LOG=str(Path(self.temp.name) / "npm.json"),
                        CODEX_HOME=str(self.home / "account other"))
        self.env.pop("DRY_RUN", None)

    def install(self, **extra):
        return subprocess.run(["bash", str(INSTALL)], env=dict(self.env, **extra),
                              text=True, capture_output=True, timeout=20)

    def test_install_forwards_arguments_and_account_environment_without_package_tools(self):
        installed = self.install()
        self.assertEqual(installed.returncode, 0, installed.stderr)
        self.assertEqual(json.loads(Path(self.env["NPM_LOG"]).read_text()), [
            "install", "--global", "--prefix", str(self.home / ".local/share/codex-cli/0.174.0"),
            "--no-audit", "--no-fund", "@openai/codex@0.174.0"])
        (self.bin / "npm").unlink()
        (self.bin / "node").unlink()
        args = ["--dangerously-bypass-approvals-and-sandbox", "a b", "", "*", "--config", "x=false"]
        result = subprocess.run([str(self.target), *args], env=self.env, text=True, capture_output=True)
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
        (self.bin / "npm").unlink()
        rerun = self.install()
        self.assertEqual(rerun.returncode, 0, rerun.stderr)
        self.assertEqual(dispatcher.read_text(), dispatch_script)
        forwarded = subprocess.run([str(dispatcher), "resume", "a b"], env=self.env, text=True, capture_output=True)
        self.assertEqual(forwarded.returncode, 23)
        self.assertEqual(json.loads(forwarded.stdout), dict(args=["resume", "a b"], home=str(self.home),
                         codexHome=str(self.home / "account selected"), node=NODE))
        self.assertEqual(list(self.target.parent.glob("codex.bak*")), [Path(str(self.target) + ".bak")])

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
        self.assertIn("expected Codex 0.174.0, got codex-cli 0.172.0", result.stderr)
        self.assertEqual(self.target.read_bytes(), REFERENCE.read_bytes())
        self.assertFalse(Path(str(self.target) + ".bak").exists())

    def test_dry_run_has_no_mutations_or_npm_execution(self):
        result = self.install(DRY_RUN="1", SETUP_HOST="macbook")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("@openai/codex@0.174.0", result.stdout)
        self.assertFalse(self.target.exists())
        self.assertFalse(Path(self.env["NPM_LOG"]).exists())
        self.assertFalse((self.home / ".local/share").exists())

    def test_missing_runtime_fails_without_fallback(self):
        self.target.symlink_to(ROOT / "configs/codex-cli/codex")
        result = subprocess.run([str(self.target), "--version"], env=self.env, text=True, capture_output=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("pinned Codex CLI runtime missing", result.stderr)
        self.assertFalse(Path(self.env["NPM_LOG"]).exists())


if __name__ == "__main__":
    unittest.main()
