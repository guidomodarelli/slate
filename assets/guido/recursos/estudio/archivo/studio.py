"""Small set of physical lighting and geometry primitives for the original movie shots."""

import bpy
from mathutils import Vector
from pathlib import Path
from math import pi as pi, sin as sin, cos as cos

ROOT = Path(__file__).resolve().parent
WORK = ROOT / "pruebas"
ART = ROOT.parents[2] / "fondos/archivo"
TEXTURES = ROOT.parents[1] / "escenas/archivo/texturas"


def studio(name, samples=6, width=720):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 3
    scene.cycles.diffuse_bounces = 1
    scene.cycles.glossy_bounces = 2
    scene.render.resolution_x = width
    scene.render.resolution_y = round(width * 16 / 9)
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.compression = 15
    scene.render.fps = 25
    scene.world = bpy.data.worlds.new("Studio")
    scene.world.color = (0.24, 0.25, 0.3)
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    (WORK / name).mkdir(exist_ok=True, parents=True)
    scene.render.filepath = "//cuadros/"
    return scene


def parented(obj, parent=None, material=None, bevel=0.0):
    obj.parent = parent
    if material:
        obj.data.materials.append(material)
    if bevel:
        edge = obj.modifiers.new("Edge radius", "BEVEL")
        edge.width = bevel
        edge.segments = 4
        edge.harden_normals = True
        obj.modifiers.new("Weighted normals", "WEIGHTED_NORMAL")
    return obj


def surface(name, color, metal=0.0, rough=0.4, emit=0):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    node = material.node_tree.nodes.get("Principled BSDF")
    for key, value in [
        ("Base Color", (*color, 1)),
        ("Metallic", metal),
        ("Roughness", rough),
        ("Emission Color", (*color, 1)),
        ("Emission Strength", emit),
    ]:
        node.inputs[key].default_value = value
    return material


def prop(name, points, faces, material=None, parent=None, bevel=0):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return parented(obj, parent, material, bevel)


def block(name, center, dims, material, parent=None, bevel=0.02):
    bpy.ops.mesh.primitive_cube_add(size=1, location=center)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = dims
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    return parented(obj, parent, material, bevel)


def aim(obj, target=(0, 0, 0)):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def lamp(pos, power, size, color, target=(0, 0, 0), parent=None):
    bpy.ops.object.light_add(type="AREA", location=pos)
    light = bpy.context.object
    light.parent = parent
    light.data.energy = power
    light.data.size = size
    light.data.color = color
    aim(light, target)
    return light


def anchor(name, center=(0, 0, 0), parent=None):
    bpy.ops.object.empty_add(location=center)
    obj = bpy.context.object
    obj.name = name
    obj.parent = parent
    return obj


def move(obj, frame):
    for attr in ("location", "rotation_euler"):
        obj.keyframe_insert(attr, frame=frame)


def finish(scene, name, end):
    scene.frame_start = 1
    scene.frame_end = end
    for image in bpy.data.images:
        if image.source in ("MOVIE", "FILE"):
            image.filepath = bpy.path.relpath(image.filepath, start=str(WORK / name))
    bpy.ops.wm.save_as_mainfile(
        filepath=str(WORK / name / (name + ".blend")), relative_remap=False, compress=True
    )
