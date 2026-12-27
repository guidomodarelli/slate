"""Render a cut brass film reel in Blender background mode."""

from pathlib import Path
import bpy
from math import pi, cos, sin
from mathutils import Vector

folder = Path(__file__).resolve().parent / "pruebas/film"
folder.mkdir(exist_ok=True, parents=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.render.engine = "CYCLES"
scene.cycles.samples = 5
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 3
scene.render.resolution_x = scene.render.resolution_y = 430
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


gold = alloy("Amber", (1, 0.49, 0.018), 0.74, 0.21)
rim = alloy("Polished edge", (1, 0.78, 0.27), 0.86, 0.16)
black = alloy("Celluloid", (0.011, 0.014, 0.022), 0.23, 0.31)
bpy.ops.object.empty_add()
assembly = bpy.context.object


def disk(radius, depth, z, material):
    bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=radius, depth=depth, location=(0, 0, z))
    obj = bpy.context.object
    obj.parent = assembly
    obj.data.materials.append(material)
    return obj


def finish(obj):
    bevel = obj.modifiers.new("Bevel", "BEVEL")
    bevel.width = 0.021
    bevel.segments = 3
    obj.modifiers.new("Normals", "WEIGHTED_NORMAL")


finish(disk(0.94, 0.34, 0, black))
for side in (-1, 1):
    face = disk(1, 0.083, side * 0.209, gold)
    for index in range(6):
        angle = index * pi / 3
        bore = disk(0.218, 0.42, side * 0.209, black)
        bore.location.x = 0.607 * cos(angle)
        bore.location.y = 0.607 * sin(angle)
        cut = face.modifiers.new("Hole", "BOOLEAN")
        cut.operation = "DIFFERENCE"
        cut.object = bore
        bore.hide_render = True
        bore.hide_set(True)
    finish(face)
    for radius in (0.914, 0.267):
        bpy.ops.mesh.primitive_torus_add(
            major_radius=radius, minor_radius=0.023, major_segments=96, location=(0, 0, side * 0.25)
        )
        ring = bpy.context.object
        ring.parent = assembly
        ring.data.materials.append(rim)
finish(disk(0.224, 0.583, 0, rim))
finish(disk(0.115, 0.615, 0, black))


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
scene.camera.data.lens = 85
aim(scene.camera)
for frame in range(1, 51):
    progress = (frame - 1) / 49
    assembly.rotation_euler = (0.22 * sin(progress * pi), 1.36 * (1 - progress) ** 2 - 0.28, progress * 4.58)
    assembly.keyframe_insert("rotation_euler", frame=frame)
scene.frame_start = 1
scene.frame_end = 50
scene.render.filepath = "//cuadros/"
bpy.ops.wm.save_as_mainfile(filepath=str(folder / "film.blend"))
