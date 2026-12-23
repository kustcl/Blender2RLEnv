from __future__ import annotations

import json


def solve_script(spec: dict) -> str:
    return f'''import bpy, json, sys
from pathlib import Path
spec = json.loads({json.dumps(json.dumps(spec))})
output_path = Path(sys.argv[sys.argv.index("--") + 1])
target = spec["target"]
if spec["task_type"] == "object_transform":
    obj = bpy.data.objects[target["object_name"]]
    obj.location = target["location"]
elif spec["task_type"] == "material_parameter":
    material = bpy.data.materials[target["material_name"]]
    node = next(n for n in material.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled")
    node.inputs["Base Color"].default_value = target["base_color"]
    node.inputs["Roughness"].default_value = target["roughness"]
elif spec["task_type"] == "camera_framing":
    obj = bpy.data.objects[target["camera_object"]]
    obj.location = target["location"]
    bpy.data.cameras[target["camera_data"]].lens = target["lens"]
bpy.ops.wm.save_as_mainfile(filepath=str(output_path))
'''


def inspect_script(spec: dict) -> str:
    return f'''import bpy, json, sys
from pathlib import Path
spec = json.loads({json.dumps(json.dumps(spec))})
out = Path(sys.argv[sys.argv.index("--") + 1])
target = spec["target"]
def err(a, b): return max(abs(float(x)-float(y)) for x,y in zip(a,b))
result = {{"task_type": spec["task_type"], "checks": {{}}, "passed": False}}
tol = float(target.get("tolerance", 1e-4))
if spec["task_type"] == "object_transform":
    obj = bpy.data.objects.get(target["object_name"])
    if obj and obj.type != "MESH":
        obj = None
    result["checks"]["location"] = err(obj.location, target["location"]) <= tol if obj else False
    if "orientation" in target:
        # The Euler fields can be stale when the active mode uses a quaternion.
        result["checks"]["orientation"] = obj is not None and all(
            err(row, expected) <= tol for row, expected in
            zip(obj.matrix_basis.to_3x3().normalized(), target["orientation"])
        )
    else:
        result["checks"]["rotation_euler"] = err(obj.rotation_euler, target["rotation_euler"]) <= tol if obj else False
elif spec["task_type"] == "material_parameter":
    mat = bpy.data.materials.get(target["material_name"])
    node = next((n for n in mat.node_tree.nodes if n.bl_idname == "ShaderNodeBsdfPrincipled"), None) if mat and mat.node_tree else None
    if node and any(node.inputs[k].is_linked for k in ("Base Color", "Roughness")):
        node = None
    result["checks"]["base_color"] = err(node.inputs["Base Color"].default_value, target["base_color"]) <= tol if node else False
    result["checks"]["roughness"] = abs(float(node.inputs["Roughness"].default_value)-float(target["roughness"])) <= tol if node else False
elif spec["task_type"] == "camera_framing":
    obj = bpy.data.objects.get(target["camera_object"])
    cam = obj.data if obj and obj.type == "CAMERA" and obj.data.name == target["camera_data"] else None
    result["checks"]["location"] = err(obj.location, target["location"]) <= tol if cam else False
    result["checks"]["lens"] = abs(float(cam.lens)-float(target["lens"])) <= tol if cam else False
result["passed"] = bool(result["checks"]) and all(result["checks"].values())
result["reward"] = sum(1 for value in result["checks"].values() if value) / max(1, len(result["checks"]))
if spec["task_type"] == "object_transform" and not result["checks"]["location"]:
    result["reward"] = 0.0
out.write_text(json.dumps(result, indent=2), encoding="utf-8")
'''
