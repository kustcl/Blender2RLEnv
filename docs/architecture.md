# Blender2RLEnv architecture

[English](../README.md) · [简体中文](../README.zh-CN.md)

![Generation and evaluation](assets/blender2rlenv-flow.svg)

## From scene to task

| Step | Source | Contract |
| --- | --- | --- |
| Parse | [scene_parser.parse_scene](../src/blender2rlenv/scene_parser.py) | Launch a fresh Blender process through [run_blender](../src/blender2rlenv/blender_runner.py). Produce a JSON manifest and SHA-256 of the source. |
| Plan | [task_templates.make_tasks](../src/blender2rlenv/task_templates.py) | Cycle through eligible meshes, materials and cameras. Return up to the requested number of distinct instructions as [TaskSpec](../src/blender2rlenv/models.py) instances. |
| Package | [harbor.export_task](../src/blender2rlenv/harbor.py) | Give each task a copy of the source and manifest, a Docker build context, instructions and separate solution and test directories. |
| Calibrate | [cli.validate_task](../src/blender2rlenv/cli.py) | Run the Oracle in a temporary directory, reopen the answer, then grade the unchanged input separately. Generation raises an error on a failed Oracle or nonzero baseline. Discard an incomplete output directory if generation fails. |
| Evaluate | [task_scripts.inspect_script](../src/blender2rlenv/task_scripts.py) | Compare the submitted scene against two target properties with absolute tolerance 0.0001. Preserve the individual checks for debugging. |

The manifest uses local transform values for editing and world-space origins for pairwise distances. Pair generation is quadratic in the number of mesh, light and camera objects. Lights and distances are currently descriptive data. The three builders select targets from existing object and material properties.

The mesh task compares the normalized local basis so that switching to quaternion rotation cannot hide a change in orientation. The material builder requires an assigned material with one Principled BSDF node and unlinked Base Color and Roughness inputs. The camera task requires the named camera and its original data block before checking location and lens. Visibility, framing quality, topology, animation, and preservation of unrelated objects are outside the current checks. Prefer standalone, editable scenes with packed assets.

## Execution boundaries

- [The generator image](../docker/Dockerfile) and [the task runtime](../src/blender2rlenv/runtime.Dockerfile) share the same pinned Blender archive. The exported task builds from its own environment directory. The generator Python package is unnecessary inside the task. The runtime prefix is checked by [the tests](../tests/test_project.py).
- Harbor 0.31.0 reads schema 1.4. The Docker Compose overlay sets `network_mode: none` for the main service at runtime. The build itself needs network access. Other providers need their own isolation settings.
- The agent reads `/workspace/input.blend` and produces `/workspace/answer.blend`. The Oracle gets `/solution/solve.sh` and its Blender script. The verifier gets `/tests/test.sh` and its Blender script after the agent phase. Both Python scripts embed the target at export time. Regenerate the package after changing a spec.
- The Harbor verifier writes a single scalar to `/logs/verifier/reward.txt`. Each successful check earns 0.5. Missing or unreadable submissions and mesh tasks with incorrect positions earn zero. All checks must pass for `passed=true` in `details.json`. The checks are intended for cooperative benchmarking. Running arbitrary agent code in the same mutable container as the verifier requires additional hardening for adversarial evaluations.

## Visual evaluation

[cli.preview_task](../src/blender2rlenv/cli.py) renders the Oracle and candidate independently from their respective active cameras. [vision.visual_score](../src/blender2rlenv/vision.py) runs on the host only when invoked through the explicit send command. It encodes the two reviewed PNG files and requests a numeric score and a reason. It does not modify the task reward. Keep the API token on the host and inspect the pictures and instruction before submitting them.

A future controlled comparison should use evaluator-owned cameras, multiple views and fixed lighting when appropriate for the task. Measure agreement against human ratings on held-out scenes before combining visual and state rewards. Split by source scene hash to keep variants of a single file together.

## Adding a task type

1. Add any missing scene fields in the parser and implement a deterministic builder returning a `TaskSpec` or `None`. Register it in `make_tasks`.
2. Implement the reference edit in `solve_script` and independent final-state checks in `inspect_script`. Keep the instruction precise enough to solve without accessing test files.
3. Test a correct submission, an unchanged scene, a partial edit and missing targets. Then run Harbor Oracle and NOP on the exported tasks.
