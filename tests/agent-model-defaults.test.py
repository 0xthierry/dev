#!/usr/bin/env python3
"""Exercise the narrow model-default refresh against isolated real config files."""
import json
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "configs/agents/sync-model-defaults.py"


class ModelDefaultsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="agent-model-defaults-test-")
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.codex = self.home / ".codex/config.toml"
        self.pi = self.home / ".pi/agent/settings.json"
        self.codex.parent.mkdir(parents=True)
        self.pi.parent.mkdir(parents=True)
        self.codex.write_text('''# Keep local preferences and comments.
model = "gpt-6.3-astra"
model_provider = "local-provider"
model_reasoning_effort = "xhigh"
personality = "pragmatic"

[projects."/fixture/project"]
trust_level = "trusted"

[plugins.fixture]
enabled = true

[mcp_servers.fixture]
command = "fixture-mcp"
args = ["--local"]
''')
        self.pi.write_text(json.dumps({
            "defaultProvider": "local-provider",
            "defaultModel": "local-model",
            "defaultThinkingLevel": "high",
            "theme": "local-theme",
            "hideThinkingBlock": True,
            "packages": ["local-package"],
            "extensions": ["/fixture/local-extension.ts"],
            "localPreference": {"nested": [1, False, "keep"]},
        }))
        self.codex.chmod(0o600)
        self.pi.chmod(0o640)

    def refresh(self):
        return subprocess.run(
            [sys.executable, str(SCRIPT), "--home", str(self.home)],
            capture_output=True, text=True, check=False,
        )

    def test_updates_only_defaults_preserving_local_settings_and_modes(self):
        expected_codex = tomllib.loads(self.codex.read_text())
        expected_codex.update(model="gpt-6.3-astra", model_provider="openai",
                              model_reasoning_effort="medium")
        expected_pi = json.loads(self.pi.read_text())
        expected_pi.update(defaultProvider="cliproxyapi", defaultModel="gpt-6.3-astra",
                           defaultThinkingLevel="medium")

        result = self.refresh()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(tomllib.loads(self.codex.read_text()), expected_codex)
        self.assertEqual(json.loads(self.pi.read_text()), expected_pi)
        self.assertTrue(self.codex.read_text().startswith("# Keep local preferences and comments.\n"))
        self.assertEqual(stat.S_IMODE(self.codex.stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(self.pi.stat().st_mode), 0o640)

    def test_repeat_refresh_does_not_rewrite_configs(self):
        initial = self.refresh()
        self.assertEqual(initial.returncode, 0, initial.stderr)
        before = (self.codex.read_bytes(), self.pi.read_bytes(),
                  self.codex.stat().st_ino, self.pi.stat().st_ino,
                  self.codex.stat().st_mtime_ns, self.pi.stat().st_mtime_ns)

        result = self.refresh()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            (self.codex.read_bytes(), self.pi.read_bytes(),
             self.codex.stat().st_ino, self.pi.stat().st_ino,
             self.codex.stat().st_mtime_ns, self.pi.stat().st_mtime_ns), before)

    def test_refuses_codex_symlink_without_changing_either_config(self):
        target = self.home / "user-codex.toml"
        self.codex.rename(target)
        self.codex.symlink_to(target)
        before = (target.read_bytes(), self.pi.read_bytes())

        result = self.refresh()

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Expected an existing regular config", result.stderr)
        self.assertTrue(self.codex.is_symlink())
        self.assertEqual((target.read_bytes(), self.pi.read_bytes()), before)

    def test_refuses_pi_symlink_before_updating_codex(self):
        target = self.home / "user-pi.json"
        self.pi.rename(target)
        self.pi.symlink_to(target)
        before = (self.codex.read_bytes(), target.read_bytes())

        result = self.refresh()

        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Expected an existing regular config", result.stderr)
        self.assertTrue(self.pi.is_symlink())
        self.assertEqual((self.codex.read_bytes(), target.read_bytes()), before)


if __name__ == "__main__":
    unittest.main()
