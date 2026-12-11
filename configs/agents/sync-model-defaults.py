#!/usr/bin/env python3
"""Apply repo model defaults without replacing other Codex/Pi preferences."""
import argparse
import json
import os
from pathlib import Path
import re
import tempfile
import tomllib


def render_codex(text, defaults):
    current = tomllib.loads(text)
    expected = dict(current)
    for key in ("model", "model_provider", "model_reasoning_effort"):
        value = defaults[key]
        pattern = rf"(?m)^{key}\s*=.*$"
        matches = list(re.finditer(pattern, text))
        if key in current:
            if len(matches) != 1:
                raise ValueError(f"Ambiguous Codex setting: {key}")
            text = re.sub(pattern, f"{key} = {json.dumps(value)}", text)
        else:
            if matches:
                raise ValueError(f"Non-root Codex setting: {key}")
            text = f"{key} = {json.dumps(value)}\n" + text
        expected[key] = value
    if tomllib.loads(text) != expected:
        raise ValueError("Codex update would change unrelated settings")
    return text


def render_pi(text, defaults):
    current = json.loads(text)
    for key in ("defaultProvider", "defaultModel", "defaultThinkingLevel"):
        current[key] = defaults[key]
    return json.dumps(current, indent=2) + "\n"


def replace(path, before, after):
    if before == after:
        return
    if path.is_symlink() or path.read_text() != before:
        raise ValueError(f"Config changed during update or is a symlink: {path}")
    fd, name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            os.fchmod(stream.fileno(), path.stat().st_mode & 0o777)
            stream.write(after)
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=Path.home())
    args = parser.parse_args()
    source = Path(__file__).resolve().parent
    paths = [args.home / ".codex/config.toml", args.home / ".pi/agent/settings.json"]
    for path in paths:
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Expected an existing regular config: {path}")
    before = [path.read_text() for path in paths]
    after = [
        render_codex(before[0], tomllib.loads((source / "codex-config.toml").read_text())),
        render_pi(before[1], json.loads((source / "pi-settings.json").read_text())),
    ]
    for path, old, new in zip(paths, before, after):
        replace(path, old, new)
        print(f"Model defaults synchronized: {path}")


if __name__ == "__main__":
    main()
