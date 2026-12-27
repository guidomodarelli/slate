"""Render a folded gold message in Blender background mode."""

from pathlib import Path
import bpy
from mathutils import Vector

folder = Path(__file__).resolve().parent / "pruebas/folded_message"
folder.mkdir(exist_ok=True, parents=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 10
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 3
scene.render.resolution_x = scene.render.resolution_y = 600
scene.render.resolution_percentage = 100
scene.render.film_transparent = True
scene.render.image_settings.color_mode = "RGBA"
scene.render.fps = 25
scene.world = bpy.data.worlds.new("Studio")
scene.world.color = (0.24, 0.25, 0.3)
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"


def alloy(name, color, metal, rough):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    shader = material.node_tree.nodes.get("Principled BSDF")
    for key, value in [("Base Color", (*color, 1)), ("Metallic", metal), ("Roughness", rough)]:
        shader.inputs[key].default_value = value
    return material


materials = [
    alloy("Champagne", (1, 0.67, 0.15), 0.39, 0.27),
    alloy("Fold", (0.61, 0.16, 0.006), 0.64, 0.26),
    alloy("Inner shadow", (0.34, 0.057, 0.004), 0.75, 0.22),
    alloy("Sunlit wing", (1, 0.54, 0.025), 0.39, 0.27),
]
# The seams meet at the nose. As the keel folds underneath the wings keep their span.
mesh = bpy.data.meshes.new("Folded paper")
mesh.from_pydata(
    [(1.12, 0, 0), (-0.91, 0.74, 0), (-0.65, 0.24, 0), (-0.69, 0, 0), (-0.65, -0.24, 0), (-0.91, -0.74, 0)],
    [],
    [(0, 1, 2), (0, 2, 3), (0, 3, 4), (0, 4, 5)],
)
assembly = bpy.data.objects.new("Message", mesh)
scene.collection.objects.link(assembly)
for index, material in enumerate(materials):
    mesh.materials.append(material)
    mesh.polygons[index].material_index = index
assembly.shape_key_add(name="Unfolded")
fold = assembly.shape_key_add(name="Crease")
for index, position in enumerate(
    [
        (1.12, 0, 0),
        (-0.89, 0.85, 0.19),
        (-0.49, 0.082, 0),
        (-0.78, 0, -0.64),
        (-0.49, -0.082, 0),
        (-0.89, -0.85, 0.19),
    ]
):
    fold.data[index].co = position
for frame, value in ((1, 0), (9, 0.92), (12, 1.0)):
    fold.value = value
    fold.keyframe_insert("value", frame=frame)
thickness = assembly.modifiers.new("Paper thickness", "SOLIDIFY")
thickness.thickness = 0.032
edge = assembly.modifiers.new("Highlight", "BEVEL")
edge.width = 0.013
edge.segments = 4
assembly.modifiers.new("Normals", "WEIGHTED_NORMAL")


def aim(obj):
    obj.rotation_euler = (-Vector(obj.location)).to_track_quat("-Z", "Y").to_euler()


for pos, power, size, color in [
    ((-3, 4, 4), 620, 4, (1, 0.84, 0.64)),
    ((4, -1, 1), 480, 3, (0.58, 0.78, 1)),
    ((0, 2, -3), 680, 3, (1, 0.38, 0.07)),
    ((0, -4, 3), 310, 2, (1, 0.9, 0.68)),
]:
    bpy.ops.object.light_add(type="AREA", location=pos)
    lamp = bpy.context.object
    lamp.data.energy = power
    lamp.data.size = size
    lamp.data.color = color
    aim(lamp)
bpy.ops.object.camera_add(location=(0, 0, 5.7))
scene.camera = bpy.context.object
scene.camera.data.lens = 74
aim(scene.camera)

for frame, angles in [
    (1, (0.26, 0.99, -0.08)),
    (9, (-0.69, 0.05, 0.35)),
    (17, (-0.88, -0.09, 0.47)),
    (27, (-0.79, 0.15, 0.64)),
    (35, (-1.21, 0.27, 0.91)),
]:
    assembly.rotation_euler = angles
    assembly.keyframe_insert("rotation_euler", frame=frame)
scene.frame_start = 1
scene.frame_end = 35
scene.render.filepath = "//cuadros/"
bpy.ops.wm.save_as_mainfile(filepath=str(folder / "send.blend"))
