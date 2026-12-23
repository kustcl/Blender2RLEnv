from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

from .blender_runner import find_blender, run_blender


PARSER_SCRIPT = r'''
import bpy, hashlib, json, os, sys
from pathlib import Path

out = Path(sys.argv[sys.argv.index("--") + 1])

def stable_id(kind, name, index):
    return hashlib.sha1(f"{kind}:{name}:{index}".encode()).hexdigest()[:16]

def vec(value):
    return [round(float(v), 8) for v in value]

objects = []
for index, obj in enumerate(sorted(bpy.data.objects, key=lambda x: x.name)):
    objects.append({
        "id": stable_id("object", obj.name, index), "name": obj.name, "type": obj.type,
        "location": vec(obj.location), "rotation_euler": vec(obj.rotation_euler),
        "orientation": [vec(row) for row in obj.matrix_basis.to_3x3().normalized()],
        "world_location": vec(obj.matrix_world.translation),
        "scale": vec(obj.scale), "dimensions": vec(obj.dimensions),
        "parent": obj.parent.name if obj.parent else None,
        "collections": sorted(c.name for c in obj.users_collection),
        "materials": [slot.material.name for slot in obj.material_slots if slot.material],
        "data_name": getattr(obj.data, "name", None),
    })

materials = []
for index, material in enumerate(sorted(bpy.data.materials, key=lambda x: x.name)):
    item = {"id": stable_id("material", material.name, index), "name": material.name,
            "use_nodes": bool(material.use_nodes), "diffuse_color": vec(material.diffuse_color),
            "nodes": []}
    if material.use_nodes:
        for node in material.node_tree.nodes:
            node_data = {"type": node.bl_idname, "name": node.name}
            if node.bl_idname == "ShaderNodeBsdfPrincipled":
                node_data["base_color"] = vec(node.inputs["Base Color"].default_value)
                node_data["roughness"] = float(node.inputs["Roughness"].default_value)
                node_data["linked"] = any(node.inputs[k].is_linked for k in ("Base Color", "Roughness"))
            item["nodes"].append(node_data)
    materials.append(item)

lights = []
for index, light in enumerate(sorted(bpy.data.lights, key=lambda x: x.name)):
    lights.append({"id": stable_id("light", light.name, index), "name": light.name,
                   "type": light.type, "energy": float(light.energy), "color": vec(light.color)})

cameras = []
for index, camera in enumerate(sorted(bpy.data.cameras, key=lambda x: x.name)):
    cameras.append({"id": stable_id("camera", camera.name, index), "name": camera.name,
                    "lens": float(camera.lens), "sensor_width": float(camera.sensor_width)})

collections = [{"name": c.name, "objects": sorted(o.name for o in c.objects)}
               for c in sorted(bpy.data.collections, key=lambda x: x.name)]

spatial_relations = []
for left_index, left in enumerate(objects):
    if left["type"] not in {"MESH", "CAMERA", "LIGHT"}:
        continue
    for right in objects[left_index + 1:]:
        if right["type"] not in {"MESH", "CAMERA", "LIGHT"}:
            continue
        delta = [round(right["world_location"][i] - left["world_location"][i], 8) for i in range(3)]
        distance = round(sum(value * value for value in delta) ** 0.5, 8)
        spatial_relations.append({"left": left["name"], "right": right["name"],
                                  "delta": delta, "distance": distance})

external = []
for image in bpy.data.images:
    if image.filepath:
        external.append({"kind": "image", "name": image.name, "path": bpy.path.abspath(image.filepath)})
for lib in bpy.data.libraries:
    external.append({"kind": "library", "name": lib.name, "path": bpy.path.abspath(lib.filepath)})

manifest = {"schema_version": 1, "blender_version": list(bpy.app.version),
            "objects": objects, "materials": materials, "lights": lights,
            "cameras": cameras, "collections": collections, "external_files": external,
            "spatial_relations": spatial_relations,
            "active_camera": bpy.context.scene.camera.name if bpy.context.scene.camera else None}
out.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
'''


def parse_scene(blend_file: str | Path, output: str | Path | None = None, blender: str | None = None) -> dict:
    blend_path = Path(blend_file).resolve()
    if not blend_path.is_file():
        raise FileNotFoundError(blend_path)
    destination = Path(output) if output else blend_path.with_suffix(".scene_manifest.json")
    if destination.suffix.lower() == ".blend" or (destination.exists() and destination.samefile(blend_path)):
        raise ValueError("Choose a separate manifest file. Blender scenes cannot be used as output.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        raw = Path(temp) / "manifest.json"
        result = run_blender(find_blender(blender), blend_path, PARSER_SCRIPT, [str(raw)])
        if result.returncode != 0 or not raw.is_file():
            raise RuntimeError(f"Blender scene parsing failed\n{result.stdout}\n{result.stderr}")
        manifest = json.loads(raw.read_text(encoding="utf-8"))
    manifest["source_file"] = blend_path.name
    digest = hashlib.sha256()
    with blend_path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    manifest["source_sha256"] = digest.hexdigest()
    destination.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest
