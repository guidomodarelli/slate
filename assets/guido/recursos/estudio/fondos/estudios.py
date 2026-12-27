"""Tres sets físicos de estudio. Generar una sola vez por cámara, con espacio para titulares."""

import bpy
from math import radians, sin, cos, pi
from mathutils import Vector


def surface(name, rgb):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    shader = material.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*rgb, 1)
    shader.inputs["Specular IOR Level"].default_value = 0
    shader.inputs["Roughness"].default_value = 1
    material.diffuse_color = (*rgb, 1)
    return material


def aim(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def light(name, location, target, color, watts, size, height=None):
    bpy.ops.object.light_add(type="AREA", location=location)
    lamp = bpy.context.object
    lamp.name = name
    lamp.data.shape = "RECTANGLE"
    lamp.data.color = color
    lamp.data.energy = watts
    lamp.data.size = size
    lamp.data.size_y = height or size
    aim(lamp, target)


def strip(name, profile, material, vertical=True):
    """Extrude a ruled surface through a curved profile without caps visible to the camera."""
    points = []
    for first, second in profile:
        if vertical:
            points.extend([(first, second, 0), (first, second, 16)])
        else:
            points.extend([(-18, first, second), (18, first, second)])
    faces = [(index, index + 2, index + 3, index + 1) for index in range(0, len(points) - 2, 2)]
    geometry = bpy.data.meshes.new(name)
    geometry.from_pydata(points, [], faces)
    geometry.materials.append(material)
    for polygon in geometry.polygons:
        polygon.use_smooth = True
    obj = bpy.data.objects.new(name, geometry)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def floor_cove(material, radius):
    steps = [index * pi / 96 for index in range(49)]
    bend = [(6 - radius + radius * sin(angle), radius * (1 - cos(angle))) for angle in steps]
    strip("Ciclorama sin juntas", [(-20, 0), *bend, (6, 17)], material, False)


def curtain():
    floor_cove(surface("Tinta", (0.032, 0.047, 0.065)), 0.63)
    velvet = surface("Terciopelo azul petróleo", (0.023, 0.059, 0.083))
    profile = []
    for index in range(1201):
        x = -8 + index / 75
        depth = 4.6 - max(0, -x - 1.25) ** 2 * 0.105
        amount = 0.10 + 0.043 * sin(x * 3.6)
        profile.append((x, depth + amount * cos(x * 7.44 + 1.22 * cos(1.44 * x))))
    strip("Paño plisado", profile, velvet)
    light("Luz rasante", (-4, 1.7, 4.4), (0, 4, 3), (0.61, 0.84, 1), 135, 2.2, 6)
    light("Rebote central", (2.5, 1, 3.5), (0.8, 4.5, 2.5), (0.63, 0.87, 1), 116, 4)
    light("Luz de escenario", (-1.5, -1, 4.6), (0.34, 0, 0), (0.67, 0.78, 1), 346, 5, 4)


def gallery():
    floor_cove(surface("Microcemento tostado", (0.103, 0.082, 0.066)), 1.82)
    bronze = surface("Listones de nogal", (0.078, 0.048, 0.033))
    strip("Pared lateral", [(2.1, 4.25), (5.7, 2.54)], bronze)
    for index in range(25):
        x = 2.1 + index * 0.129
        y = 4.22 - (x - 2.1) * 0.475
        strip(
            "Listón mate",
            [(x, y + 0.06), (x + 0.015, y - 0.13), (x + 0.064, y - 0.149), (x + 0.066, y + 0.04)],
            bronze,
        )
    light("Ventanal lateral", (-6, 0.45, 7.7), (0, 6, 4), (1, 0.807, 0.606), 970, 1.7, 4)
    light("Rebote de piso", (1, -1, 4), (-0.25, 0.6, 0), (0.87, 0.82, 0.79), 228, 5.2)
    for index, (height, width) in enumerate([(2.24, 2.94), (5.82, 0.49), (8.26, 2.67)]):
        bpy.ops.mesh.primitive_cube_add(location=(-2.83, 3.276, height))
        block = bpy.context.object
        block.name = "Bandera de ventana"
        block.scale = (5.28, 0.08, width * 0.51)
        block.rotation_euler = (0, radians(31), radians(-19))
        block.visible_camera = False
        block.data.materials.append(surface("Negro " + str(index), (0.006, 0.006, 0.008)))


def eclipse():
    floor_cove(surface("Gres grafito", (0.043, 0.043, 0.054)), 1.2)
    rim = surface("Hormigón satinado", (0.081, 0.081, 0.099))
    for index, (x, y, z, radius) in enumerate(
        [(-1.8, 5.19, 1.45, 6.35), (-1.8, 4.77, 1.45, 5.61), (-1.8, 4.35, 1.45, 4.85)]
    ):
        bpy.ops.mesh.primitive_cylinder_add(
            vertices=256, radius=radius, depth=0.22, location=(x, y, z), rotation=(pi * 0.5, 0, 0)
        )
        disk = bpy.context.object
        disk.name = "Bóveda " + str(index + 1)
        disk.data.materials.append(rim)
        bevel = disk.modifiers.new("Junta redondeada", "BEVEL")
        bevel.width = 0.061
        bevel.segments = 6
    light("Luz cenital", (-1.85, 0.7, 6.6), (0, 3, 1), (0.764, 0.816, 1), 288, 4.7, 2.5)
    light("Lateral de las bóvedas", (5.76, 3.46, 6.55), (1, 4.33, 3.9), (0.734, 0.667, 1), 508, 1.76, 4)
    light("Suelo", (-3, -2, 2.9), (0, 0, 0), (0.82, 0.80, 1), 169, 4.3)


SETS = {"A": curtain, "B": gallery, "C": eclipse}


def build(option):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.world = bpy.data.worlds.new("Ambiente tenue")
    scene.world.color = (0.038, 0.038, 0.047)
    scene.render.engine = "CYCLES"
    scene.render.resolution_x = 1080
    scene.render.resolution_y = 1920
    scene.render.resolution_percentage = 100
    scene.render.image_settings.color_mode = "RGB"
    scene.render.filepath = "//cuadros/"
    scene.cycles.samples = 8
    scene.cycles.max_bounces = 2
    scene.cycles.diffuse_bounces = 1
    scene.cycles.use_denoising = True
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    bpy.ops.object.camera_add(location=(0, -8.4, 2.49))
    scene.camera = bpy.context.object
    aim(scene.camera, (0, 0, 2.07))
    camera = scene.camera.data
    camera.sensor_fit = "HORIZONTAL"
    camera.lens = 54
    camera.dof.use_dof = True
    camera.dof.focus_distance = 8.4
    camera.dof.aperture_fstop = 0.60
    SETS[option]()
    return scene
