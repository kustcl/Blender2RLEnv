from __future__ import annotations

import json
import shutil
from pathlib import Path

from .models import TaskSpec
from .task_scripts import inspect_script, solve_script

SOLVE = """#!/bin/bash
set -eu
blender -b --factory-startup --disable-autoexec /workspace/input.blend --python-exit-code 1 \\
    --python /solution/solve.py -- /workspace/answer.blend
"""

VERIFY = """#!/bin/bash
set -eu
cd /logs/verifier
if [ -s /workspace/answer.blend ] && \\
   blender -b --factory-startup --disable-autoexec /workspace/answer.blend --python-exit-code 1 \\
       --python /tests/verifier.py -- details.json && [ -s details.json ]; then
    python3 -c 'import json; print(json.load(open("details.json"))["reward"])' > reward.txt
else
    echo '{"passed":false,"reward":0.0,"error":"Missing or unreadable answer"}' > details.json
    echo 0 > reward.txt
fi
cat details.json
"""


def export_task(source_blend: Path, manifest: dict, spec: TaskSpec, output_root: Path) -> Path:
    task_dir = output_root / spec.task_id
    runtime = Path(__file__).with_name("runtime.Dockerfile").read_text(encoding="utf-8")
    files = {
        "environment/Dockerfile": runtime + "COPY input.blend scene_manifest.json /workspace/\n",
        "environment/docker-compose.yaml": "services:\n  main:\n    network_mode: none\n",
        "environment/scene_manifest.json": json.dumps(manifest, indent=2),
        "instruction.md": (
            f"# {spec.task_id}\n\nOpen `/workspace/input.blend` in Blender. "
            f"{spec.instruction}\n\nSave your result as `/workspace/answer.blend`. "
            "You may use Blender in background mode with Python (bpy).\n"
        ),
        "task.toml": _task_toml(spec),
        "tests/target_spec.json": json.dumps(spec.as_dict(), indent=2),
        "tests/verifier.py": inspect_script(spec.as_dict()),
        "tests/test.sh": VERIFY,
        "solution/solve.py": solve_script(spec.as_dict()),
        "solution/solve.sh": SOLVE,
    }
    for name, content in files.items():
        path = task_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
    shutil.copyfile(source_blend, task_dir / "environment/input.blend")
    return task_dir


def _task_toml(spec: TaskSpec) -> str:
    return f'''schema_version = "1.4"

[task]
name = "Blender2RLEnv/{spec.task_id}"
description = {json.dumps(spec.instruction, ensure_ascii=False)}

[metadata]
author_name = "Blender2RLEnv contributors"
difficulty = "{spec.difficulty}"
category = "blender"
keywords = ["blender", "rl", "{spec.task_type}"]

[metadata.blender2rlenv]
task_type = "{spec.task_type}"
oracle = "solution/solve.sh"

[environment]
build_timeout_sec = 1200.0
cpus = 2
memory_mb = 4096
storage_mb = 20480

[agent]
timeout_sec = 900.0

[verifier]
timeout_sec = 180.0
'''
