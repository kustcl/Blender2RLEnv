from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path


def find_blender(explicit: str | None = None) -> str:
    candidates = [explicit, os.environ.get("BLENDER_BIN"), shutil.which("blender")]
    if os.name == "nt":
        candidates.extend([
            r"D:\Blender\blender.exe",
            r"C:\Program Files\Blender Foundation\Blender\blender.exe",
        ])
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return str(Path(candidate))
    raise FileNotFoundError("Blender executable not found. Pass --blender or set BLENDER_BIN.")


def run_blender(blender: str, blend_file: Path, script: str, args: list[str] | None = None) -> subprocess.CompletedProcess[str]:
    """Run a short script in a fresh background Blender process."""
    with tempfile.TemporaryDirectory(prefix="blender2rlenv_") as temp_dir:
        script_path = Path(temp_dir) / "job.py"
        script_path.write_text(script, encoding="utf-8")
        command = [blender, "--background", "--factory-startup", "--disable-autoexec",
                   str(blend_file.resolve()), "--python-exit-code", "1", "--python", str(script_path), "--"]
        command.extend(args or [])
        return subprocess.run(command, encoding="utf-8", errors="replace", capture_output=True, check=False)
