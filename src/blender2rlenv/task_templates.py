from __future__ import annotations

from dataclasses import replace
from typing import Any

from .models import TaskSpec


def _round(values: list[float]) -> list[float]:
    return [round(float(v), 4) for v in values]


def transform_task(manifest: dict[str, Any], index: int = 0) -> TaskSpec | None:
    objects = [o for o in manifest.get("objects", []) if o.get("type") == "MESH"]
    if not objects:
        return None
    obj = objects[index % len(objects)]
    location = _round(obj["location"])
    target = {"object_name": obj["name"], "location": _round([location[0] + 1.0, location[1], location[2]]),
              "rotation_euler": _round(obj["rotation_euler"]), "tolerance": 1e-4}
    if "orientation" in obj:
        target["orientation"] = obj["orientation"]
    return TaskSpec(f"task_{index:03d}_object_transform", "object_transform", "easy", target,
                    f"Move mesh object '{obj['name']}' to local coordinates {target['location']} and keep its rotation unchanged.")


def material_task(manifest: dict[str, Any], index: int = 0) -> TaskSpec | None:
    used = {name for o in manifest["objects"] for name in o.get("materials", [])}
    candidates = []
    for mat in manifest.get("materials", []):
        nodes = [n for n in mat["nodes"] if n["type"] == "ShaderNodeBsdfPrincipled"]
        if mat["name"] in used and len(nodes) == 1 and not nodes[0].get("linked"):
            candidates.append((mat["name"], nodes[0]))
    if not candidates:
        return None
    material_name, node = candidates[index % len(candidates)]
    color = _round(node["base_color"])
    red = 0.8 if color[0] < 0.5 else 0.2
    target_color = [red, *color[1:]]
    roughness = float(node["roughness"])
    target = {"material_name": material_name, "base_color": target_color,
              "roughness": round(roughness + (0.2 if roughness <= 0.8 else -0.2), 4),
              "tolerance": 1e-4}
    return TaskSpec(f"task_{index:03d}_material_parameter", "material_parameter", "medium", target,
                    f"For material '{material_name}', set Principled Base Color to {target_color} and Roughness to {target['roughness']}.")


def camera_task(manifest: dict[str, Any], index: int = 0) -> TaskSpec | None:
    objects = [o for o in manifest.get("objects", []) if o.get("type") == "CAMERA"]
    cameras = manifest.get("cameras", [])
    if not objects or not cameras:
        return None
    obj = objects[index % len(objects)]
    camera = next((c for c in cameras if c["name"] == obj.get("data_name")), None)
    if not camera:
        return None
    location = _round(obj["location"])
    lens = round(float(camera["lens"]) + 5.0, 4)
    target = {"camera_object": obj["name"], "camera_data": camera["name"],
              "location": _round([location[0], location[1], location[2] + 1.0]), "lens": lens, "tolerance": 1e-4}
    return TaskSpec(f"task_{index:03d}_camera_framing", "camera_framing", "medium", target,
                    f"Move camera '{obj['name']}' to local coordinates {target['location']} and set its lens to {lens} mm.")


def make_tasks(manifest: dict[str, Any], count: int) -> list[TaskSpec]:
    builders = [transform_task, material_task, camera_task]
    tasks: list[TaskSpec] = []
    seen = set()
    index = 0
    while builders and len(tasks) < count:
        for builder in builders.copy():
            task = builder(manifest, index)
            if not task or task.instruction in seen:
                builders.remove(builder)
                continue
            seen.add(task.instruction)
            tasks.append(replace(task, task_id=f"task_{len(tasks):03d}_{task.task_type}"))
            if len(tasks) == count:
                break
        index += 1
    return tasks
