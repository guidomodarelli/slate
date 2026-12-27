"""Procedural set construction in metres, using a separate camera and physical lights for each room."""

import bpy
import math as math
from math import pi, sin, cos, radians
from mathutils import Vector
from random import Random
from functools import lru_cache

rng = Random(992)
PITCH = pi / 2


def rgb(code):
    return tuple(
        (channel / 255 / 12.92) if channel <= 10 else ((channel / 255 + 0.055) / 1.055) ** 2.4
        for channel in bytes.fromhex(code)
    )


def scene_for(eye, target, lens, focus, stop):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mat.cache_clear()
    rng.seed(992)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.world = bpy.data.worlds.new("Azul hora mágica")
    scene.world.color = (0.043, 0.057, 0.097)
    scene.render.resolution_x = 1080
    scene.render.resolution_y = 1920
    scene.render.resolution_percentage = 100
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.compression = 15
    scene.render.filepath = "//cuadros/"
    scene.render.fps = 25
    scene.cycles.samples = 20
    scene.cycles.max_bounces = 3
    scene.cycles.diffuse_bounces = 1
    scene.cycles.glossy_bounces = 1
    scene.cycles.use_denoising = True
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.11
    scene.cycles.adaptive_min_samples = 4
    scene.cycles.sample_clamp_indirect = 1.8
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"
    scene.view_settings.exposure = -0.33
    bpy.ops.object.camera_add(location=eye)
    camera = scene.camera = bpy.context.object
    aim(camera, target)
    camera.data.clip_end = 250
    camera.data.lens = lens
    camera.data.sensor_fit = "HORIZONTAL"
    camera.data.dof.use_dof = True
    camera.data.dof.focus_distance = focus
    camera.data.dof.aperture_fstop = stop
    camera.data.dof.aperture_blades = 9
    return scene


def aim(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


@lru_cache(None)
def mat(code, rough=0.67, metal=0, energy=0):
    material = bpy.data.materials.new("Interior · " + code)
    material.use_nodes = True
    shader = material.node_tree.nodes.get("Principled BSDF")
    color = (*rgb(code), 1)
    shader.inputs["Base Color"].default_value = color
    shader.inputs["Roughness"].default_value = rough
    shader.inputs["Metallic"].default_value = metal
    shader.inputs["Specular IOR Level"].default_value = 0.28
    shader.inputs["Emission Color"].default_value = color
    shader.inputs["Emission Strength"].default_value = energy
    material.diffuse_color = color
    if energy:
        material.cycles.emission_sampling = "NONE"
    return material


def grain(name, dark, light, scale=(1, 12, 2), rough=0.66):
    material = mat(dark, rough).copy()
    material.name = name
    tree = material.node_tree
    shader = tree.nodes.get("Principled BSDF")
    coords = tree.nodes.new("ShaderNodeTexCoord")
    mapping = tree.nodes.new("ShaderNodeVectorMath")
    mapping.operation = "MULTIPLY"
    mapping.inputs[1].default_value = scale
    noise = tree.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 4
    noise.inputs["Roughness"].default_value = 0.62
    noise.inputs["Detail"].default_value = 5
    ramp = tree.nodes.new("ShaderNodeValToRGB")
    for stop, position, color in zip(ramp.color_ramp.elements, (0.26, 0.74), (dark, light)):
        stop.position = position
        stop.color = (*rgb(color), 1)
    for node, x in zip((coords, mapping, noise, ramp), (-1100, -900, -700, -440)):
        node.location = (x, 200)
    tree.links.new(coords.outputs["Object"], mapping.inputs[0])
    tree.links.new(mapping.outputs[0], noise.inputs[0])
    tree.links.new(noise.outputs["Fac"], ramp.inputs[0])
    tree.links.new(ramp.outputs["Color"], shader.inputs["Base Color"])
    return material


def item(name, data, position, material=None, angle=0, edge=0):
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = position
    if angle:
        obj.rotation_euler = (0, 0, radians(angle))
    if material:
        obj.data.materials.append(mat(material) if isinstance(material, str) else material)
    if edge:
        bevel = obj.modifiers.new("Canto", "BEVEL")
        bevel.width = edge
        bevel.segments = 4
        bevel.harden_normals = True
        obj.modifiers.new("Normales", "WEIGHTED_NORMAL")
    return obj


def mesh(name, position, verts, faces, material, angle=0, edge=0, smooth=False):
    data = bpy.data.meshes.new(name)
    data.from_pydata(verts, [], faces)
    data.update()
    if smooth:
        for polygon in data.polygons:
            polygon.use_smooth = True
    return item(name, data, position, material, angle, edge)


def box(name, position, dims, material, edge=0, angle=0):
    x, y, z = [length * 0.5 for length in dims]
    verts = [(-x, -y, -z), (x, -y, -z), (x, y, -z), (-x, y, -z), (-x, -y, z), (x, -y, z), (x, y, z), (-x, y, z)]
    return mesh(
        name,
        position,
        verts,
        [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)],
        material,
        angle,
        edge,
    )


def lathe(name, position, profile, material, count=44):
    points = [
        (radius * cos(2 * pi * i / count), radius * sin(2 * pi * i / count), height)
        for radius, height in profile
        for i in range(count)
    ]
    faces = []
    for ring in range(len(profile) - 1):
        for i in range(count):
            index = ring * count + i
            following = ring * count + (i + 1) % count
            faces.append((index, following, following + count, index + count))
    return mesh(name, position, points, faces, material, smooth=True)


def cylinder(name, position, radius, height, material):
    half = height / 2
    return lathe(
        name,
        position,
        [
            (0, -half),
            (radius * 0.96, -half),
            (radius, -half * 0.97),
            (radius, half * 0.97),
            (radius * 0.96, half),
            (0, half),
        ],
        material,
    )


def rod(name, start, end, radius, material):
    delta = Vector(end) - Vector(start)
    obj = cylinder(name, (Vector(start) + Vector(end)) * 0.5, radius, delta.length, material)
    obj.rotation_euler = delta.to_track_quat("Z", "Y").to_euler()
    return obj


def globe(name, position, radius, material):
    return lathe(
        name,
        position,
        [(radius * cos(i * pi / 28), radius * sin(i * pi / 28)) for i in range(-14, 15)],
        material,
    )


def lamp(name, position, target, power, tint, size, height=None):
    data = bpy.data.lights.new(name, "AREA" if target else "POINT")
    data.energy = power
    data.color = rgb(tint)
    obj = item(name, data, position)
    if target:
        data.shape = "RECTANGLE"
        data.size = size
        data.size_y = height or size
        aim(obj, target)
    else:
        data.shadow_soft_size = size
    return obj


def skyline(y=16, twilight=True):
    """A distant gradient sky, buildings and individual, variably lit windows beyond the mullions."""
    sky = mat("7899b4", energy=0.64).copy()
    tree = sky.node_tree
    shader = tree.nodes["Principled BSDF"]
    tex = tree.nodes.new("ShaderNodeTexCoord")
    separate = tree.nodes.new("ShaderNodeSeparateXYZ")
    ramp = tree.nodes.new("ShaderNodeValToRGB")
    colors = [
        (0, "f7a774"),
        (0.34, "f3ac79"),
        (0.44, "b88986"),
        (0.54, "6282aa"),
        (0.72, "223f61"),
        (1, "101c36"),
    ]
    if not twilight:
        colors = [(0, "8194ac"), (0.41, "809cb6"), (0.63, "254672"), (1, "091934")]
    for index, (offset, tint) in enumerate(colors):
        stop = ramp.color_ramp.elements[index] if index < 2 else ramp.color_ramp.elements.new(offset)
        stop.position = offset
        stop.color = (*rgb(tint), 1)
    tree.links.new(tex.outputs["Generated"], separate.inputs[0])
    tree.links.new(separate.outputs["Z"], ramp.inputs[0])
    tree.links.new(ramp.outputs[0], shader.inputs["Emission Color"])
    tree.links.new(ramp.outputs[0], shader.inputs["Base Color"])
    box("Cielo al anochecer", (0, y * 2, 2), (y * 5, 0.03, y * 2.6), sky)
    windows = [
        mat(code, energy=power)
        for code, power in [("ffd19c", 3.6), ("ffbc68", 2.3), ("a5dcff", 2.6), ("ffe4a6", 1.23), ("7694b7", 1.1)]
    ]
    groups = [([], []) for _ in windows]
    for layer in range(2):
        x = -y
        while x < y:
            width = rng.uniform(0.052, 0.165) * y
            depth = y * (1.5 - 0.66 * layer) + rng.uniform(-0.7, 0.7)
            top = rng.uniform(-0.028, 0.323) * y + (0.1 if layer else 0.6)
            shade = rng.choice(["253753", "374f6b", "324d66"] if layer == 0 else ["142539", "112032", "26354b"])
            box("Torre", (x, depth, (top - y) / 2), (width, 1, top + y), mat(shade, energy=0.69))
            columns = rng.randrange(4, 10)
            step = width / (columns + 1)
            for column in range(columns):
                for row in range(24):
                    if rng.random() < 0.68:
                        continue
                    left = x - width / 2 + step * (column + 0.83)
                    bottom = top - (row + 1) * y * 0.013
                    points, faces = rng.choice(groups)
                    start = len(points)
                    points.extend(
                        [
                            (left + dx, depth - 0.504, bottom + dz)
                            for dx, dz in ((0, 0), (step * 0.49, 0), (step * 0.49, y * 0.004), (0, y * 0.004))
                        ]
                    )
                    faces.append(tuple(range(start, start + 4)))
            x += width + rng.uniform(0.01, 0.041) * y
    for (points, faces), material in zip(groups, windows):
        mesh("Ventanas iluminadas", (0, 0, 0), points, faces, material)


def plant(x, y, z, scale):
    """Sculpted leaves with folded midribs and slightly drooping tips."""
    lathe(
        "Maceta",
        (x, y, z),
        [
            (0, 0),
            (0.085 * scale, 0),
            (0.13 * scale, 0.216 * scale),
            (0.113 * scale, 0.224 * scale),
            (0.111 * scale, 0.193 * scale),
            (0, 0.193 * scale),
        ],
        "302e28",
    )
    base = Vector((x, y, z + 0.19 * scale))
    greens = ["315539", "38573c", "243e30", "465d35", "526644", "42533a"]
    for index in range(32):
        angle = index * 2.4
        out = Vector((sin(angle), cos(angle), 0))
        side = Vector((cos(angle), -sin(angle), 0))
        distance = rng.uniform(0.11, 0.42)
        height = (0.75 - distance) * rng.uniform(0.55, 1.3)
        start = base + out * (distance * 0.32 * scale) + Vector((0, 0, height * 0.52 * scale))
        rod("Tallo", base, start, 0.004 * scale, "35412b")
        points = []
        for step in range(11):
            amount = step / 10
            center = start + scale * (
                out * (distance * 0.85 * amount)
                + Vector((0, 0, height * 0.56 * (1.5 * amount - 0.68 * amount**3)))
            )
            for edge in (-1, 0, 1):
                width = 0.066 * sin(pi * amount) ** 0.73 * scale
                points.append(tuple(center + side * width * edge + Vector((0, 0, width * 0.42 * abs(edge)))))
        faces = [(index, index + 1, index + 4, index + 3) for index in range(30) if index % 3 != 2]
        mesh("Hoja", (0, 0, 0), points, faces, rng.choice(greens), smooth=True)
