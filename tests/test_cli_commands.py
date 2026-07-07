from __future__ import annotations

import subprocess
import sys


def _help(command: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "main.py", command, "--help"],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def test_main_commands_have_help() -> None:
    for command in ("clanker", "currencies", "currencies-image", "item", "item-hover", "diagnose"):
        result = _help(command)
        assert result.returncode == 0, result.stderr
        assert "usage:" in result.stdout.lower()


def test_legacy_commands_still_have_help() -> None:
    for command in ("scan-screen", "assistant-live", "scan-copied-item", "copy-hover-item", "debug-copied-item"):
        result = _help(command)
        assert result.returncode == 0, result.stderr
        assert "usage:" in result.stdout.lower()
