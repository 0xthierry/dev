#!/usr/bin/env python3
"""Real zsh startup and Bash dispatch, isolated from installed agent runtimes."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
# Relevant algorithm from Omarchy's omarchy-agent-account-exec: preserve explicit
# homes, resolve past all dispatchers, restore dispatch for agent subprocesses.
DISPATCH = r'''#!/bin/bash
set -euo pipefail
provider=$1
shift
account_env=CODEX_HOME
if [[ -z ${!account_env:-} ]]; then
  account_home=$(omarchy-agent-account-home "$provider")
  export "OMARCHY_AGENT_${provider^^}_HOME=$account_home"
  if [[ -n $account_home ]]; then export "$account_env=$account_home"; fi
fi
dispatchers="$HOME/.local/state/omarchy/agent-accounts/bin"
cli_path=""
IFS=: read -r -a dirs <<<"$PATH"
for dir in "${dirs[@]}"; do
  [[ $dir == "$dispatchers" ]] || cli_path+="${cli_path:+:}$dir"
done
if ! read -r agent_binary < <(type -aP "$provider" | grep -vF /omarchy/agent-accounts/bin/); then
  exit 127
fi
export PATH="$dispatchers:$cli_path"
exec "$agent_binary" "$@"
'''


class CodexShellTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="codex-shell-")
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name) / "home with spaces"
        self.local = self.home / ".local/bin"
        self.dispatch = self.home / ".local/state/omarchy/agent-accounts/bin"
        self.project = self.home / "project node/bin"
        self.tools = self.home / "tools"
        for directory in (self.local, self.dispatch, self.project, self.tools):
            directory.mkdir(parents=True)
        self.script(self.tools / "mise", "#!/bin/bash\nexit 0\n")
        self.script(self.tools / "zoxide", "#!/bin/bash\nexit 0\n")
        self.script(self.tools / "omarchy-agent-account-exec", DISPATCH)
        self.script(self.tools / "omarchy-agent-account-home", '#!/bin/bash\nprintf "%s\\n" "$HOME/account selected"\n')
        self.script(self.dispatch / "codex", '#!/bin/bash\nexec omarchy-agent-account-exec codex "$@"\n')
        self.script(self.project / "codex", '#!/bin/bash\nprintf "stale-project-codex\\n"\n')
        self.script(self.local / "codex", '''#!/usr/bin/python3
import json, os, subprocess, sys
if sys.argv[1:] == ['spawn-child']:
    raise SystemExit(subprocess.run(['codex', 'child', 'a b']).returncode)
print(json.dumps(dict(args=sys.argv[1:], home=os.environ['HOME'], codexHome=os.environ.get('CODEX_HOME'), path=os.environ['PATH'])))
sys.exit(23)
''')
        self.path = f"{self.dispatch}:{self.project}:{self.tools}:{self.local}:/usr/bin:/bin"
        self.env = dict(os.environ, HOME=str(self.home), ZDOTDIR=str(self.home / "zdot"),
                        PATH=self.path, TERM="xterm-256color")
        for name in ("CODEX_HOME", "OMARCHY_PATH", "OMARCHY_AGENT_CODEX_HOME"):
            self.env.pop(name, None)

    def script(self, path, body):
        path.write_text(body)
        path.chmod(0o755)

    def run_codex(self, *args, **env):
        return subprocess.run([
            "/usr/bin/zsh", "-fc", 'source "$1"; shift; codex "$@"', "--",
            str(ROOT / "configs/shell/zshrc"), *args,
        ], env=dict(self.env, **env), text=True, capture_output=True, timeout=15)

    def test_dispatcher_selects_pinned_launcher_not_project_global_and_forwards_arguments(self):
        result = self.run_codex("--dangerously-bypass-approvals-and-sandbox", "a b", "", "*")
        self.assertEqual(result.returncode, 23, result.stderr)
        self.assertEqual(json.loads(result.stdout), dict(
            args=["--dangerously-bypass-approvals-and-sandbox", "a b", "", "*"],
            home=str(self.home), codexHome=str(self.home / "account selected"),
            path=f"{self.dispatch}:{self.local}:{self.project}:{self.tools}:{self.local}:/usr/bin:/bin"))

    def test_explicit_account_home_is_preserved(self):
        result = self.run_codex("resume", CODEX_HOME="/explicit account")
        self.assertEqual(result.returncode, 23, result.stderr)
        self.assertEqual(json.loads(result.stdout)["codexHome"], "/explicit account")

    def test_noninteractive_child_keeps_account_and_pinned_resolution(self):
        result = self.run_codex("spawn-child")
        self.assertEqual(result.returncode, 23, result.stderr)
        self.assertEqual(json.loads(result.stdout), dict(
            args=["child", "a b"], home=str(self.home), codexHome=str(self.home / "account selected"),
            path=f"{self.dispatch}:{self.local}:{self.project}:{self.tools}:{self.local}:/usr/bin:/bin"))

    def test_without_dispatcher_calls_local_launcher(self):
        (self.dispatch / "codex").unlink()
        result = self.run_codex("--version", CODEX_HOME="/mac account")
        self.assertEqual(result.returncode, 23, result.stderr)
        self.assertEqual(json.loads(result.stdout), dict(args=["--version"], home=str(self.home),
                         codexHome="/mac account", path=self.path))

    def test_fresh_host_without_local_launcher_defers_to_existing_command(self):
        (self.local / "codex").unlink()
        result = self.run_codex("--version")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "stale-project-codex\n")

    def test_function_does_not_change_calling_shell_path(self):
        result = subprocess.run(["/usr/bin/zsh", "-fc",
            'source "$1"; codex --version >/dev/null; print -r -- "$PATH"', "--",
            str(ROOT / "configs/shell/zshrc")], env=self.env, text=True, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, self.path + "\n")


if __name__ == "__main__":
    unittest.main()
