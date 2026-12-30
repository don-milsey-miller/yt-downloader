"""Restore missing helper executables in installed copies only."""

import os
import subprocess
import sys
from pathlib import Path

from .errors import DependencyError


def repair_tools() -> bool:
    slot = Path(sys.prefix)
    script = slot / "repair-tools.ps1"
    if os.name != "nt" or not script.is_file():
        return False
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0"
    try:
        subprocess.run(
            [
                str(shell / "powershell.exe"),
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(script),
            ],
            creationflags=subprocess.CREATE_NO_WINDOW,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env={**os.environ, "PSModulePath": str(shell / "Modules")},
            check=True,
        )
        prefix = (slot / "tool-paths.txt").read_text("utf-8")
        os.environ["PATH"] = prefix + os.pathsep + os.environ.get("PATH", "")
    except (OSError, subprocess.SubprocessError) as exc:
        raise DependencyError(
            "Could not restore missing tools. Check your connection and click Check again. "
            "If this continues, close the app and run Setup.exe again."
        ) from exc
    return True
