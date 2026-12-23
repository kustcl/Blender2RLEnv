from __future__ import annotations

import argparse
import json
import tempfile
from pathlib import Path

from .blender_runner import find_blender, run_blender
from .harbor import export_task
from .scene_parser import parse_scene
from .task_scripts import inspect_script, solve_script
from .task_templates import make_tasks
from .vision import RENDER, visual_score


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="blender2rlenv")
    sub = parser.add_subparsers(dest="command", required=True)
    inspect = sub.add_parser("inspect", help="Describe a Blender scene")
    inspect.add_argument("blend", type=Path)
    inspect.add_argument("--output", type=Path)
    generate = sub.add_parser("generate", help="Export and check Harbor tasks")
    generate.add_argument("blend", type=Path)
    generate.add_argument("--output", type=Path, default=Path("generated_tasks"))
    generate.add_argument("--count", type=int, default=3)
    validate = sub.add_parser("validate", help="Check a submission or run the reference solution")
    validate.add_argument("task", type=Path)
    validate.add_argument("--answer", type=Path, help="Existing submission (default runs the oracle)")
    preview = sub.add_parser("preview", help="Render reference and candidate locally")
    preview.add_argument("task", type=Path)
    preview.add_argument("--answer", type=Path, help="Defaults to the unchanged input")
    preview.add_argument("--output", type=Path, required=True)
    score = sub.add_parser("visual-score", help="Send reviewed PNGs and instruction to a VLM")
    score.add_argument("task", type=Path)
    score.add_argument("--images", type=Path, required=True)
    score.add_argument("--send", required=True, action="store_true", help="Allow this API request")
    for command in (inspect, generate, validate, preview):
        command.add_argument("--blender", help="Path to Blender executable")
    return parser


def _run_job(blender: str, source: Path, script: str, output: Path) -> None:
    if not source.is_file():
        raise FileNotFoundError(source)
    result = run_blender(blender, source, script, [str(output.resolve())])
    if result.returncode or not output.is_file():
        raise RuntimeError(f"Blender job failed\n{result.stdout}\n{result.stderr}")


def validate_task(task_dir: Path, blender: str | None = None, answer: Path | None = None) -> dict:
    spec = json.loads((task_dir / "tests/target_spec.json").read_text(encoding="utf-8"))
    binary = find_blender(blender)
    with tempfile.TemporaryDirectory() as temp:
        if answer is None:
            answer = Path(temp) / "answer.blend"
            _run_job(binary, task_dir / "environment/input.blend", solve_script(spec), answer)
        output = Path(temp) / "result.json"
        _run_job(binary, answer, inspect_script(spec), output)
        return json.loads(output.read_text(encoding="utf-8"))


def preview_task(task: Path, blender: str, answer: Path | None, output: Path) -> None:
    source = task / "environment/input.blend"
    spec = json.loads((task / "tests/target_spec.json").read_text(encoding="utf-8"))
    output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as temp:
        reference = Path(temp) / "reference.blend"
        _run_job(blender, source, solve_script(spec), reference)
        _run_job(blender, reference, RENDER, output / "reference.png")
        _run_job(blender, answer or source, RENDER, output / "candidate.png")


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.command == "inspect":
        print(json.dumps(parse_scene(args.blend, args.output, args.blender), indent=2))
    elif args.command == "generate":
        if args.count < 1:
            parser.error("--count must be positive")
        if args.output.exists() and any(args.output.iterdir()):
            parser.error("Choose an empty output directory to avoid mixing task sets")
        manifest = parse_scene(args.blend, args.output / "scene_manifest.json", args.blender)
        tasks = make_tasks(manifest, args.count)
        if not tasks:
            parser.error("No compatible tasks for this scene")
        for spec in tasks:
            task = export_task(args.blend, manifest, spec, args.output)
            oracle = validate_task(task, args.blender)
            unchanged = validate_task(task, args.blender, task / "environment/input.blend")
            print(json.dumps({"task": spec.task_id, "oracle": oracle, "unchanged": unchanged["reward"]}))
            if not oracle["passed"] or unchanged["reward"] != 0:
                raise RuntimeError(f"Task calibration failed for {task}")
    elif args.command == "preview":
        preview_task(args.task, find_blender(args.blender), args.answer, args.output)
        print(args.output)
    elif args.command == "visual-score":
        result = visual_score(args.task, args.images)
        (args.images / "visual.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(json.dumps(result, indent=2))
    elif args.command == "validate":
        result = validate_task(args.task, args.blender, args.answer)
        print(json.dumps(result, indent=2))
        return 0 if result["passed"] else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
