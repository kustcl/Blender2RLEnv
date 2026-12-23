# Blender2RLEnv

**把一个 Blender 场景变成一组可执行的 Harbor 任务。** 提供一个 `.blend` 文件，生成器会为每个任务单独复制初始场景，生成英文指令、参考解法（Oracle）和独立验证器，再根据提交的场景给出奖励。

[English](README.md) · **简体中文** · [架构说明](docs/architecture.md) · [MIT 许可证](LICENSE)

![从场景解析、任务生成、Harbor 导出到 Agent 执行和评分](docs/assets/blender2rlenv-flow.zh-CN.svg)

## 为什么开源 Blender2RLEnv？

我认为，到了 2027 年，构建高质量的强化学习（RL）环境可能会成为模型后训练的一项重点工作。我想从 3D 建模做起。**如果你已经在 Blender 里搭好了一个场景，能不能让它成为 Agent 反复练习、从反馈中学习的环境？**

Hugging Face 团队在 PyTorch Day Japan 2026 的演讲 [Where Do RL Environments Come From?](https://huggingface.co/spaces/FineEnvs/pytorch-day-japan-2026-slides) 给了我启发。构建环境时，先从真实数据中找到能验证结果的任务。挑选训练任务时，尤其值得关注那些模型反复尝试后有时成功、有时失败的题目。还要持续检查 Agent 能否钻评分规则的空子（Reward Hacking）。

拿移动物体来说，如果 Agent 什么都没做，只因保持了原来的旋转角度就能拿到一半分数，这个奖励就有问题。Blender2RLEnv 因此先检查物体有没有移到指定位置，位置不对就得零分。

我开源这个项目，是希望创作者能把日常建模中遇到的问题变成可复用的练习，也让研究者能在同一个场景里比较不同 Agent 的解法。

**这只是我对 3D 建模强化学习环境的一次初步尝试，写出来供大家参考，也想借此抛砖引玉。** 目前只试了几类简单的编辑任务。哪些操作最值得练习、怎样才算真正做好了一次编辑，我也还在摸索。

欢迎在本仓库的 **Issues** 里分享想法、指出问题，或聊聊你希望 Agent 学会的 Blender 操作。我尤其想看到那些「分数很高，结果却不对」的例子。哪怕只描述一下你期望的效果和实际看到的差别，也很有帮助。

## 一个场景能生成什么任务？

[示例场景](examples/sample.blend)里有一个立方体、一种用于立方体的材质、一盏区域灯和一台相机。换成自己的场景后，生成器会根据其中已有的对象与参数出题。任务生成在本地完成，无需模型或 GPU。

| 任务类型 | 难度 | 示例目标 | 验证依据 |
| --- | --- | --- | --- |
| `object_transform` | 简单 | 将 HeroCube 移至 (1, 0, 0) | 局部坐标与保持不变的局部朝向 |
| `material_parameter` | 中等 | 将 HeroMaterial 的 RGBA 改为 (0.8, 0.4, 0.8, 1)，粗糙度设为 0.55 | 原理化 BSDF 节点的输入值 |
| `camera_framing` | 中等 | 将 MainCamera 移至 (4, −8, 5)，焦距改为 55 mm | 局部坐标与焦距 |

| 初始场景 | 材质任务的参考结果 |
| :---: | :---: |
| ![初始蓝色立方体](docs/assets/material-input.png) | ![修改基础色和粗糙度后的立方体](docs/assets/material-target.png) |

两张图均由 Cycles 实际渲染。验证器重新打开提交的场景读取参数，Agent 可以通过不同的 Blender API 调用顺序获得满分。

## 快速开始

在项目根目录打开 PowerShell，选择本机或 Docker 方式生成任务。每次生成请使用**新目录或空目录**。`--count` 是数量上限，可用目标不足时会少生成一些任务。

### 方式一 · 本机安装

需要 Python 3.10 及以上版本，以及能打开输入文件的 Blender。下方命令使用 `uv` 和 Python 3.11。请按实际安装位置设置 `BLENDER_BIN`，如果 PATH 中已有 Blender，可以省略这一步。虚拟环境只需创建一次。

```powershell
uv venv --python 3.11 .venv
uv pip install --python .\.venv\Scripts\python.exe -e .
$env:BLENDER_BIN = "D:\Blender\blender.exe"
$b2r = ".\.venv\Scripts\blender2rlenv.exe"

& $b2r inspect .\examples\sample.blend --output manifest.json
& $b2r generate .\examples\sample.blend --output generated --count 3
& $b2r validate .\generated\task_000_object_transform
```

`validate` 默认在临时目录运行参考解法。要评测自己的提交，在命令末尾加上 `--answer .\answer.blend`。未通过时退出码为 1。运行自动化测试可执行 `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`。

### 方式二 · Docker 生成

使用 Docker Desktop 的 **Linux/amd64** 容器和 BuildKit。首次构建需要访问 Docker Hub、Ubuntu 软件源和 Blender 官方下载站。[Dockerfile](docker/Dockerfile) 固定 Blender 5.3.0 并校验安装包的 SHA-256。这种方式无需在宿主机安装 Blender 或 Python。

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

输入目录以只读方式挂载。镜像构建完成后，生成和验证均可断网运行。替换样例时，把自己的文件所在目录挂载到 `/data:ro`，再修改命令中的文件名即可。

## 用 Harbor 执行评测

需要 Docker Compose。为 Harbor 0.31.0 单独创建 Python 3.12 环境。下方默认使用 Docker 的生成结果，如果选择了本机生成，请把路径改为 `$tasks = ".\generated"`。

```powershell
uv venv --python 3.12 .harbor312
uv pip install --python .\.harbor312\Scripts\python.exe harbor==0.31.0
$env:PYTHONUTF8 = "1"
$harbor = ".\.harbor312\Scripts\harbor.exe"
$tasks = ".\generated-container"
& $harbor run -p $tasks -a oracle -n 1
& $harbor run -p $tasks -a nop -n 1
```

**2026 年 12 月 23 日 Windows 本机实测**使用 Blender 5.3.0、Python 3.11.7、Docker Engine 29.9.2（Linux/amd64）、Compose 5.6.1，以及 Python 3.12.7 环境中的 Harbor 0.31.0。

| 示例评测 | 任务数 | 平均奖励 | 异常数 |
| --- | ---: | ---: | ---: |
| Harbor Oracle，执行参考解法 | 3 | 1.0 | 0 |
| Harbor NOP，不提交文件 | 3 | 0.0 | 0 |
| 生成时直接提交未改动的初始文件 | 3 | 0.0 | 0 |

另在 Docker 中测试了两个边界情况。只改对粗糙度的提交得 0.5 分，损坏的文件得 0 分。

### Agent 如何执行任务？

```text
task_001_material_parameter/
├── instruction.md
├── task.toml
├── environment/  Dockerfile, docker-compose.yaml, input.blend, scene_manifest.json
├── solution/     solve.sh, solve.py
└── tests/        test.sh, verifier.py, target_spec.json
```

Harbor 向 Agent 提供指令和初始环境。Agent 可用 `blender -b --disable-autoexec /workspace/input.blend -P edit.py` 编辑场景，将结果保存为 `/workspace/answer.blend`。任务镜像不包含参考解法与验证脚本。Docker Compose 禁用了任务容器的网络，Agent 需要的工具应提前备好。

每个任务有两项检查，每项占 0.5 分。物体移动任务还要求位置必须正确，单纯保持旋转不变得 0 分。所有检查都通过才算成功，数值绝对容差为 `1e-4`。Harbor 从 `/logs/verifier/reward.txt` 读取奖励，同目录的 `details.json` 记录逐项结果。每次生成都会同时检查参考解法和原样提交的得分。

## 可选功能 · 多模态视觉评分（实验性）

**第一步，在本地渲染。** 使用前面的本机安装环境。以下命令在新目录中生成参考解法的 `reference.png` 和初始场景的 `candidate.png`。若要评测 Agent 的答案，请在命令末尾加上 `--answer .\answer.blend`。每个场景都需要活动相机，渲染使用 CPU Cycles、512 × 384 分辨率和 12 个采样。

```powershell
$task = ".\generated\task_001_material_parameter"
& $b2r preview $task --output preview
```

**第二步，检查两张图片和任务指令，再决定是否发送。** 需要支持 Chat Completions 双图输入的多模态服务，图片以 base64 PNG 传输。下面的示例假设已有本地模型服务在运行。若服务需要认证，请在宿主机环境变量中设置 `VLM_API_KEY`。远程地址必须使用 HTTPS。请勿将密钥写入任务包或镜像。

```powershell
$env:VLM_BASE_URL = "http://127.0.0.1:8000/v1"
$env:VLM_MODEL = "your-vision-model"
& $b2r visual-score $task --images preview --send
```

只有显式执行带 `--send` 的命令，才会发送评分提示词、任务指令和两张图。`.blend` 文件保留在本机。模型应返回类似 `{"score":0.75,"reason":"颜色吻合，构图有偏差"}` 的 JSON。结果写入 `preview/visual.json`，包含分数、理由、配置的模型名、提示词版本和输入哈希。**视觉分独立保存，不影响 Harbor 奖励。** 已在本机模拟服务上验证请求格式和返回值校验，真实模型的评分质量尚未评测。

## 当前边界与后续方向

- 场景清单记录物体、材质、灯光、相机、集合、父子关系，以及网格、灯光和相机原点间的相对位移与距离。当前使用三类确定性模板，后续可扩展灯光和多步编辑。
- 建议使用可信场景，导出前先打包外部资源。程序会记录外部引用，但不会复制依赖文件。公开数据前请检查路径及素材。后台 Blender 已禁用脚本自动执行。
- 当前验证器检查指定属性，无法保证无关对象或整个画面未被改动。视觉版本下一步计划加入受控多视角对比，并用人工评分校准模型。
- 项目输出可供 Agent 执行、评测和 RL 训练使用的任务集。训练策略需要另接训练框架。

源码入口与扩展方式见[架构说明](docs/architecture.md)。
