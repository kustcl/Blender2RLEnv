import bpy
from pathlib import Path
out = Path(__file__).with_name("sample.blend")
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.object.select_all(action='SELECT')
bpy.ops.object.delete(use_global=False)
bpy.ops.mesh.primitive_cube_add(location=(0, 0, 0))
obj = bpy.context.object
obj.name = 'HeroCube'
mat = bpy.data.materials.new('HeroMaterial')
mat.use_nodes = True
node = next(n for n in mat.node_tree.nodes if n.bl_idname == 'ShaderNodeBsdfPrincipled')
node.inputs['Base Color'].default_value = (0.2, 0.4, 0.8, 1.0)
node.inputs['Roughness'].default_value = 0.35
obj.data.materials.append(mat)
bpy.ops.object.camera_add(location=(4, -8, 4))
cam = bpy.context.object
cam.name = 'MainCamera'
cam.rotation_euler = (-cam.location).to_track_quat('-Z', 'Y').to_euler()
bpy.context.scene.camera = cam
bpy.ops.object.light_add(type='AREA', location=(2, -3, 4))
light = bpy.context.object
light.name = 'KeyLight'
light.rotation_euler = (-light.location).to_track_quat('-Z', 'Y').to_euler()
light.data.energy = 800
bpy.ops.wm.save_as_mainfile(filepath=str(out))
