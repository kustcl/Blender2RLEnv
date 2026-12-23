import contextlib
import io
import json
import os
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

from blender2rlenv.blender_runner import find_blender, run_blender
from blender2rlenv.cli import main, validate_task
from blender2rlenv.harbor import export_task
from blender2rlenv.scene_parser import parse_scene
from blender2rlenv.task_templates import make_tasks
from blender2rlenv.vision import parse_score, visual_score

ROOT = Path(__file__).resolve().parents[1]
MESH = {"name": "Box", "type": "MESH", "location": [0, 0, 0], "rotation_euler": [0, 0, 0]}


class Tasks(unittest.TestCase):
    def test_protect_scene_from_manifest_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            scene = Path(temp) / "input.blend"
            scene.write_bytes(b"preserve this input")
            with self.assertRaises(ValueError):
                parse_scene(scene, scene)
            self.assertEqual(scene.read_bytes(), b"preserve this input")

    def test_no_unrelated_camera_fallback(self):
        manifest = {"objects": [{"name": "A", "type": "CAMERA", "data_name": "Missing"}],
                    "cameras": [{"name": "B", "lens": 50}]}
        self.assertEqual(make_tasks(manifest, 3), [])

    def test_runtime_matches_generator(self):
        docker = (ROOT / "docker/Dockerfile").read_text()
        runtime = (ROOT / "src/blender2rlenv/runtime.Dockerfile").read_text()
        self.assertTrue(docker.startswith(runtime))

    def test_unique_tasks(self):
        objects = [dict(MESH, name=str(i)) for i in range(4)]
        manifest = {"objects": objects}
        tasks = make_tasks(manifest, 15)
        self.assertEqual(len(tasks), 4)
        self.assertEqual(len({t.instruction for t in tasks}), 4)
        self.assertEqual(make_tasks(manifest, 1), tasks[:1])
        self.assertEqual(make_tasks({"objects": []}, 3), [])

    def test_avoid_noop_and_linked_material(self):
        node = {"type": "ShaderNodeBsdfPrincipled", "base_color": [.5, .5, .5, 1], "roughness": 1.0}
        manifest = {"objects": [dict(MESH, materials=["Mat"])],
                    "materials": [{"name": "Mat", "nodes": [node]}]}
        target = make_tasks(manifest, 3)[1].target
        self.assertNotEqual(target["base_color"], node["base_color"])
        self.assertNotEqual(target["roughness"], node["roughness"])
        node["linked"] = True
        self.assertEqual(len(make_tasks(manifest, 3)), 1)

    def test_task_export(self):
        manifest = {"objects": [MESH]}
        with tempfile.TemporaryDirectory() as temp:
            task = export_task(ROOT / "examples/sample.blend", manifest, make_tasks(manifest, 1)[0], Path(temp))
            self.assertFalse((task / "answer.blend").exists())
            self.assertEqual({p.name for p in (task / "environment").iterdir()},
                             {"scene_manifest.json", "Dockerfile", "input.blend", "docker-compose.yaml"})
            for name in ("tests/test.sh", "solution/solve.sh"):
                self.assertNotIn(b"\r", (task / name).read_bytes())


class BlenderIntegration(unittest.TestCase):
    def test_wrong_orientation_and_camera_substitution(self):
        try:
            blender = find_blender()
        except FileNotFoundError:
            self.skipTest("Requires a local Blender installation")
        sample = ROOT / "examples/sample.blend"
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            scene = parse_scene(sample, root / "manifest.json", blender)
            tasks = {s.task_type: export_task(sample, scene, s, root) for s in make_tasks(scene, 3)}
            answer = root / "answer.blend"
            edit = """import bpy, sys
cube = bpy.data.objects['HeroCube']
cube.location = (1, 0, 0)
cube.rotation_mode = 'QUATERNION'
cube.rotation_quaternion = (0.7071, 0, 0, 0.7071)
bpy.data.objects.remove(bpy.data.objects['MainCamera'], do_unlink=True)
bpy.ops.mesh.primitive_cube_add(location=(4, -8, 5))
bpy.context.object.name = 'MainCamera'
bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])
"""
            result = run_blender(blender, sample, edit, [str(answer)])
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            move = validate_task(tasks["object_transform"], blender, answer)
            self.assertEqual(move["checks"], {"location": True, "orientation": False})
            self.assertEqual(move["reward"], 0.5)
            camera = validate_task(tasks["camera_framing"], blender, answer)
            self.assertEqual(camera["reward"], 0)


class Vision(unittest.TestCase):
    def test_bad_response(self):
        for value in ("true", "NaN", "-0.1", "1.1", '"0.5"', "null"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_score('{"score":' + value + ',"reason":"test"}')

    def test_reject_remote_http(self):
        with patch.dict(os.environ, VLM_BASE_URL="http://example.com/v1", VLM_MODEL="mock"):
            with self.assertRaises(ValueError):
                visual_score(ROOT, ROOT)

    def test_requires_explicit_send(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(["visual-score", ".", "--images", "."])

    def test_local_endpoint(self):
        received = {}

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                received["path"] = self.path
                received["auth"] = self.headers.get("Authorization")
                received["payload"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                self.send_response(200)
                self.end_headers()
                content = json.dumps({"score": 0.75, "reason": "mock"})
                self.wfile.write(json.dumps({"choices": [{"message": {"content": content}}]}).encode())

        with tempfile.TemporaryDirectory() as temp, HTTPServer(("127.0.0.1", 0), Handler) as server:
            path = Path(temp)
            (path / "instruction.md").write_text("Edit the material")
            for target, source in (("reference", "target"), ("candidate", "input")):
                (path / f"{target}.png").write_bytes((ROOT / f"docs/assets/material-{source}.png").read_bytes())
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            self.addCleanup(thread.join, 2)
            try:
                env = {"VLM_BASE_URL": f"http://127.0.0.1:{server.server_port}/v1",
                       "VLM_MODEL": "mock", "VLM_API_KEY": "dummy-key", "NO_PROXY": "*"}
                with patch.dict(os.environ, env, clear=True), contextlib.redirect_stdout(io.StringIO()):
                    self.assertEqual(main(["visual-score", temp, "--images", temp, "--send"]), 0)
            finally:
                server.shutdown()
            self.assertEqual(received["path"], "/v1/chat/completions")
            self.assertEqual(received["auth"], "Bearer dummy-key")
            content = received["payload"]["messages"][1]["content"]
            self.assertEqual([part["type"] for part in content], ["text", "image_url", "image_url"])
            self.assertEqual(content[0]["text"], "Edit the material")
            output = (path / "visual.json").read_text()
            self.assertNotIn("dummy-key", output)
            self.assertEqual(json.loads(output)["score"], 0.75)
