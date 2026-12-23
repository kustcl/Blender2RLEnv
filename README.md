# Blender2RLEnv

**Turn one Blender scene into a set of runnable Harbor tasks.** Give the generator a `.blend` file. Each task gets a fresh copy of the scene, an English instruction, an Oracle solution and a verifier that scores the saved result.

**English** · [简体中文](README.zh-CN.md) · [Architecture](docs/architecture.md) · [MIT](LICENSE)

![From a Blender file to three tasks, an agent submission and a reward](docs/assets/blender2rlenv-flow.svg)

## Why I open-sourced Blender2RLEnv

I think building high-quality reinforcement learning (RL) environments could become a major focus of model post-training in 2027. I wanted to start with 3D modeling. **Could a scene you’ve already built in Blender give an agent a place to practice, get feedback and try again?**

The Hugging Face team’s PyTorch Day Japan 2026 talk, [Where Do RL Environments Come From?](https://huggingface.co/spaces/FineEnvs/pytorch-day-japan-2026-slides), helped shape this project. Three ideas stood out to me. Start with real data whose outcomes you can verify. Look for tasks a model solves on some attempts and misses on others. Keep testing whether the agent can earn rewards without doing the work.

Consider a simple move. If an agent leaves the object untouched and gets half credit for preserving its rotation, the scoring rule rewards inaction. That’s why Blender2RLEnv gives zero credit for a move unless the object reaches its target position.

I open-sourced Blender2RLEnv so artists can turn everyday modeling problems into reusable exercises and researchers can compare how different agents solve them in the same scene.

**This is an early experiment in building RL environments for 3D modeling. I’m sharing it as a starting point for others to try and improve.** So far I’ve explored a few simple edits. I’m still learning which skills are worth practicing and how to tell when an edit is genuinely good.

Please **open an issue** to suggest a Blender task, report a bug or question a scoring rule. I’d especially like to hear about cases where an agent scores well but the edit looks wrong. Even a short description of what you expected and what you saw would help.

## Try it on a real scene

[The sample](examples/sample.blend) contains a cube, a material, an area light and a camera. Replace the sample with your own scene to generate tasks using its existing objects and parameters. Generation runs locally without a model or GPU.

| Task | Difficulty | Example target | Checks |
| --- | --- | --- | --- |
| `object_transform` | Easy | Move HeroCube to (1, 0, 0) | Local position and unchanged local orientation |
| `material_parameter` | Medium | Set HeroMaterial to RGBA (0.8, 0.4, 0.8, 1), roughness 0.55 | Principled BSDF socket values |
| `camera_framing` | Medium | Move MainCamera to (4, −8, 5) and set 55 mm | Local position and lens |

| Original scene | Material task · Oracle result |
| :---: | :---: |
| ![Original blue cube](docs/assets/material-input.png) | ![Cube after changing base color and roughness](docs/assets/material-target.png) |

Both views are real Cycles renders. The verifier reads the exact values from the saved scene. A different sequence of Blender API calls can earn full credit.

## Quick start

Run these PowerShell commands from the project root. Choose either the local CLI or Docker for generation. Use a **new or empty output directory** for each run. `--count` is an upper bound. A scene with fewer eligible targets produces fewer tasks.

### Local CLI

Requires Python 3.10+ and a Blender executable compatible with your file. The commands use `uv` and Python 3.11. Adjust the executable path or omit `BLENDER_BIN` if Blender is on PATH. Install once, then reuse the virtual environment.

```powershell
uv venv --python 3.11 .venv
uv pip install --python .\.venv\Scripts\python.exe -e .
$env:BLENDER_BIN = "D:\Blender\blender.exe"
$b2r = ".\.venv\Scripts\blender2rlenv.exe"

& $b2r inspect .\examples\sample.blend --output manifest.json
& $b2r generate .\examples\sample.blend --output generated --count 3
& $b2r validate .\generated\task_000_object_transform
```

`validate` runs the Oracle in a temporary directory by default. To grade a submitted file, append `--answer .\answer.blend`. A failed submission returns exit code 1. The local test suite runs with `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`.

### Docker generation

Use Docker Desktop with **Linux/amd64** containers and BuildKit. The first build needs access to Docker Hub, Ubuntu packages and the official Blender archive. The [Dockerfile](docker/Dockerfile) checks the SHA-256 of Blender 5.3.0. No host Blender or Python installation is required for this path.

```powershell
docker version --format '{{.Server.Version}} {{.Server.Os}} {{.Server.Arch}}'
docker compose version
docker build -f docker\Dockerfile -t blender2rlenv:5.3 .
docker run --rm --network none --entrypoint blender blender2rlenv:5.3 --version

New-Item -ItemType Directory -Force generated-container | Out-Null
docker run --rm --network none `
  -v "${PWD}\examples:/data:ro" -v "${PWD}\generated-container:/out" `
  blender2rlenv:5.3 generate /data/sample.blend --output /out --count 3
docker run --rm --network none -v "${PWD}\generated-container:/out:ro" `
  blender2rlenv:5.3 validate /out/task_000_object_transform
```

The input mount is read-only. The generator and validator can run offline once the image is built. To use your own file, mount its directory at `/data:ro` and change the filename in the command.

## Run Harbor

Use Docker with Compose and a separate Python 3.12 environment for Harbor 0.31.0. The commands below use the Docker output. For the local CLI output, set `$tasks = ".\generated"` instead.

```powershell
uv venv --python 3.12 .harbor312
uv pip install --python .\.harbor312\Scripts\python.exe harbor==0.31.0
$env:PYTHONUTF8 = "1"
$harbor = ".\.harbor312\Scripts\harbor.exe"
$tasks = ".\generated-container"
& $harbor run -p $tasks -a oracle -n 1
& $harbor run -p $tasks -a nop -n 1
```

**Tested on Windows on 2026-12-23** with Blender 5.3.0, Python 3.11.7, Docker Engine 29.9.2 (Linux/amd64), Compose 5.6.1 and Harbor 0.31.0 on Python 3.12.7.

| Sample run | Tasks | Mean reward | Exceptions |
| --- | ---: | ---: | ---: |
| Harbor Oracle | 3 | 1.0 | 0 |
| Harbor NOP, no submission | 3 | 0.0 | 0 |
| Unchanged input submitted during generation | 3 | 0.0 | 0 |

In a separate Docker check, editing only roughness earned 0.5. A corrupt submission earned 0.0.

### What the agent sees

```text
task_001_material_parameter/
├── instruction.md
├── task.toml
├── environment/  Dockerfile, docker-compose.yaml, input.blend, scene_manifest.json
├── solution/     solve.sh, solve.py
└── tests/        test.sh, verifier.py, target_spec.json
```

Harbor starts the agent with the instruction and the environment. The agent can use `blender -b --disable-autoexec /workspace/input.blend -P edit.py` and save to `/workspace/answer.blend`. The image excludes solutions and tests. Docker Compose disables networking on the task container. Tools needed by the agent must be available offline.

Each check is worth 0.5, with one constraint for mesh tasks. An incorrect position scores zero even if rotation is preserved. All checks must pass for full credit, with an absolute tolerance of `1e-4`. Harbor reads `/logs/verifier/reward.txt` and the check breakdown goes to `details.json` alongside it. Generation checks both the Oracle and the unchanged input before reporting success.

## Optional visual scoring · experimental

**1. Render locally.** Use the local CLI setup above. This writes `reference.png` from the Oracle and `candidate.png` from the unchanged input into a new directory. Add `--answer .\answer.blend` to preview an actual submission. Each scene needs an active camera. Both renders use CPU Cycles at 512 × 384 with 12 samples.

```powershell
$task = ".\generated\task_001_material_parameter"
& $b2r preview $task --output preview
```

**2. Review both images and the instruction before sending.** Configure a vision endpoint that accepts Chat Completions with two base64 PNGs. The address below is an example for a separately running local server. Set `VLM_API_KEY` in the host environment if authentication is required. Use HTTPS for remote servers. Keep credentials outside the task and image.

```powershell
$env:VLM_BASE_URL = "http://127.0.0.1:8000/v1"
$env:VLM_MODEL = "your-vision-model"
& $b2r visual-score $task --images preview --send
```

Only the explicit `--send` step sends the prompt, task instruction and the two images. The scene file stays local. The model should return JSON such as `{"score":0.75,"reason":"Color matches, framing differs."}`. The CLI writes `preview/visual.json` with the score, reason, configured model, prompt version and input hashes. **This score is independent of the Harbor reward.** Request formatting and response validation were tested against a local mock. Real model quality has not been evaluated.

## Scope and next steps

- The manifest includes objects, materials, lights, cameras, collections, parents and pairwise offsets and distances between mesh, light and camera origins. Generation currently uses three deterministic templates. Lighting and multi-step tasks are future work.
- For portable tasks, pack assets first and use trusted scenes. External references are recorded without copying their files. Review paths and assets before publishing. Blender runs with automatic script execution disabled.
- Checks cover selected properties. They cannot guarantee that unrelated objects or rendered appearance are preserved. The next visual milestone is a controlled multi-view comparison calibrated against human ratings.
- The output is a dataset for agents, evaluation and RL pipelines. Training a policy requires a separate trainer.

See [architecture and extension points](docs/architecture.md) for the source map.
