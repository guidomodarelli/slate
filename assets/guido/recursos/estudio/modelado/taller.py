"""Modelado de figuras por componente, con materiales de estudio y jerarquía editable."""

import bpy
import bmesh
from pathlib import Path
from math import pi, sin, cos, radians as radians, copysign
from mathutils import Vector

SOURCE = Path(__file__).resolve().parent
if not bpy.app.background:
    raise RuntimeError("Modelado · Usá un proceso de Blender en segundo plano para conservar la escena abierta.")
ROOT = SOURCE / "pruebas"
for folder in ("modelos", "vistas", "marcas", "objetos", "letras", "bocetos", "giros"):
    (ROOT / folder).mkdir(exist_ok=True, parents=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.world = bpy.data.worlds.new("Luz ambiente")
scene.world.color = (0.085, 0.105, 0.16)
scene.render.engine = "CYCLES"
scene.cycles.max_bounces = 6
scene.cycles.glossy_bounces = 4
scene.cycles.transmission_bounces = 5
scene.cycles.use_denoising = True
scene.cycles.use_adaptive_sampling = True
scene.cycles.adaptive_threshold = 0.026
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGB"
scene.render.fps = 25
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Medium High Contrast"
scene.view_settings.exposure = -0.09
scene.render.film_transparent = False


def linear(code):
    color = bytes.fromhex(code.strip("#"))
    return tuple((byte / 255 / 12.92) if byte <= 10 else ((byte / 255 + 0.055) / 1.055) ** 2.4 for byte in color)


def material(name, code, metal=0, rough=0.27, coat=0.15, glow=0, texture=0):
    result = bpy.data.materials.new(name)
    result.use_nodes = True
    rgb = (*linear(code), 1.0)
    result.diffuse_color = rgb
    nodes = result.node_tree.nodes
    shader = nodes.get("Principled BSDF")
    properties = {
        "Base Color": rgb,
        "Roughness": rough,
        "Metallic": metal,
        "Coat Weight": coat,
        "Coat Roughness": 0.115 if coat > 0.3 else 0.22,
        "Emission Color": rgb,
        "Emission Strength": glow,
    }
    for label, value in properties.items():
        shader.inputs[label].default_value = value
    if texture:
        noise = nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = texture
        noise.inputs["Detail"].default_value = 2.2
        bump = nodes.new("ShaderNodeBump")
        bump.inputs["Distance"].default_value = 0.002
        bump.inputs["Strength"].default_value = 0.34
        noise.location = (-480, -230)
        bump.location = (-180, -300)
        result.node_tree.links.new(noise.outputs["Fac"], bump.inputs["Height"])
        result.node_tree.links.new(bump.outputs[0], shader.inputs["Normal"])
    return result


def pivot(name, position=(0, 0, 0), parent=None, rotation=(0, 0, 0)):
    obj = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(obj)
    obj.parent = parent
    obj.empty_display_type = "PLAIN_AXES"
    obj.empty_display_size = 0.17
    obj.location = position
    obj.rotation_euler = rotation
    return obj


def finish(obj, name, mat, parent=None, edge=0, smooth=True):
    obj.name = name
    obj.parent = parent
    if mat:
        obj.data.materials.append(mat)
    if obj.type == "MESH" and smooth:
        for polygon in obj.data.polygons:
            polygon.use_smooth = True
    if edge:
        modifier = obj.modifiers.new("Canto mecanizado", "BEVEL")
        modifier.width = edge
        modifier.segments = 5
        modifier.harden_normals = True
        modifier.limit_method = "ANGLE"
        obj.modifiers.new("Normales", "WEIGHTED_NORMAL").keep_sharp = True
    return obj


def mesh(name, points, faces, mat, parent=None, edge=0, smooth=True):
    data = bpy.data.meshes.new(name)
    data.from_pydata(points, [], faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    return finish(obj, name, mat, parent, edge, smooth)


def power(value, exponent):
    return copysign(abs(value) ** exponent, value)


def roundform(name, point, size, mat, parent=None, exponent=0.72, rotation=(0, 0, 0), taper=0, segments=56):
    # Three dimensional superellipsoid with independent meridians and polished curvature.
    width, depth, height = [dimension / 2 for dimension in size]
    roundness, belt = (exponent, exponent) if isinstance(exponent, (float, int)) else exponent
    vertices = [(0, 0, -height)]
    faces = []
    parallels = segments // 2
    for row in range(1, parallels):
        lat = pi * (row / parallels - 0.5)
        level = power(sin(lat), roundness)
        radius = power(cos(lat), roundness) * (1 + taper * level)
        for index in range(segments):
            turn = 2 * pi * index / segments
            vertices.append(
                (
                    radius * width * power(cos(turn), belt),
                    radius * depth * power(sin(turn), belt),
                    height * level,
                )
            )
    top = len(vertices)
    vertices.append((0, 0, height))
    for index in range(segments):
        front = 1 + index
        back = 1 + (index + 1) % segments
        faces.append((0, back, front))
        for row in range(parallels - 2):
            faces.append((front, back, back + segments, front + segments))
            front += segments
            back += segments
        faces.append((front, back, top))
    body = mesh(name, vertices, faces, mat, parent)
    body.location = point
    body.rotation_euler = rotation
    return body


def box(name, point, size, mat, parent=None, edge=0.03, rotation=(0, 0, 0)):
    width, depth, height = [dimension / 2 for dimension in size]
    points = [
        (side * width, distance * depth, level * height)
        for level in (-1, 1)
        for distance in (-1, 1)
        for side in (-1, 1)
    ]
    faces = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (1, 3, 7, 5), (3, 2, 6, 7), (2, 0, 4, 6)]
    result = mesh(name, points, faces, mat, parent, edge)
    result.location = point
    result.rotation_euler = rotation
    return result


def axis(start, end):
    return (Vector(end) - Vector(start)).to_track_quat("Z", "Y").to_euler()


def disk(
    name, center, radius, length, mat, parent=None, direction=(0, 0, 1), edge=0.015, other=None, segments=68
):
    bpy.ops.mesh.primitive_cone_add(
        vertices=segments,
        radius1=radius,
        radius2=radius if other is None else other,
        depth=length,
        location=center,
    )
    result = finish(bpy.context.object, name, mat, parent, min(edge, length * 0.45, radius * 0.45), True)
    result.rotation_euler = Vector(direction).to_track_quat("Z", "Y").to_euler()
    return result


def ring(name, point, radius, tube, mat, parent=None, direction=(0, 0, 1)):
    bpy.ops.mesh.primitive_torus_add(
        major_radius=radius, minor_radius=tube, major_segments=80, minor_segments=16, location=point
    )
    result = finish(bpy.context.object, name, mat, parent)
    result.rotation_euler = Vector(direction).to_track_quat("Z", "Y").to_euler()
    return result


def link(name, start, end, radius, mat, parent=None, style=0.73, tip=0):
    obj = roundform(
        name,
        (Vector(start) + Vector(end)) / 2,
        (radius * 2, radius * 2, (Vector(end) - Vector(start)).length),
        mat,
        parent,
        (style, 1),
        taper=tip,
        segments=36,
    )
    obj.rotation_euler = axis(start, end)
    return obj


def tube(name, points, width, mat, parent=None, closed=False):
    data = bpy.data.curves.new(name, "CURVE")
    data.dimensions = "3D"
    data.bevel_depth = width
    data.bevel_resolution = 5
    data.resolution_u = 12
    data.use_fill_caps = True
    spline = data.splines.new("BEZIER")
    spline.bezier_points.add(len(points) - 1)
    for control, point in zip(spline.bezier_points, points):
        control.co = point
        control.handle_left_type = "AUTO"
        control.handle_right_type = "AUTO"
    spline.use_cyclic_u = closed
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    return finish(obj, name, mat, parent)


def ribbon(name, outline, depth, mat, parent=None, edge=0.015):
    count = len(outline)
    faces = [tuple(range(count)), tuple(reversed(range(count, 2 * count)))]
    for index in range(count):
        other = (index + 1) % count
        faces.append((index, index + count, other + count, other))
    obj = mesh(name, outline + [(x, y + depth, z) for x, y, z in outline], faces, mat, parent, edge)
    model = bmesh.new()
    model.from_mesh(obj.data)
    bmesh.ops.recalc_face_normals(model, faces=list(model.faces))
    model.to_mesh(obj.data)
    model.free()
    return obj


def light(name, point, target, color, watts, width, height=None):
    bpy.ops.object.light_add(type="AREA", location=point)
    source = bpy.context.object
    source.name = name
    source.data.color = linear(color)
    source.data.energy = watts
    source.data.shape = "RECTANGLE" if height else "DISK"
    source.data.size = width
    if height:
        source.data.size_y = height
    source.rotation_euler = (Vector(target) - Vector(point)).to_track_quat("-Z", "Y").to_euler()
    return source


def bulb(name, point, color, watts, radius=0.24, parent=None):
    bpy.ops.object.light_add(type="POINT", location=point)
    source = bpy.context.object
    source.name = name
    source.data.color = linear(color)
    source.data.energy = watts
    source.data.shadow_soft_size = radius
    source.parent = parent
    return source


def studio(colors, hero, distance=11.8, angle=0.37, elevation=4.18, focus=2.22, lens=59):
    floor, wall, edge, accent = colors
    scene.world.color = tuple(0.26 * value + 0.008 for value in linear(wall))
    # Seamless studio sweep. The shadows, falloff and colored reflections come from area lamps.
    path = (
        [(-28, -0.02), (3, -0.02)]
        + [(3 + 3 * sin(i * pi / 36), 2.98 - 3 * cos(i * pi / 36)) for i in range(1, 19)]
        + [(6, 20)]
    )
    surface = material("Ciclorama", floor, 0.19, 0.325, 0)
    vertices = [(x, y, z) for y, z in path for x in (-23, 23)]
    mesh(
        "Ciclorama continuo",
        vertices,
        [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(path) - 1)],
        surface,
    )
    light("Caja de luz · principal", (-4.2, -4.8, 8.1), (0, 0, 2.35), "ffeedb", 680, 4.2, 2.05)
    light("Franja vertical · reflejo", (4.7, -2.55, 4.55), (0, 0, 2.76), "dfecff", 409, 1.03, 4.55)
    light("Luz de recorte", (-4.6, 1.6, 4.75), (0, 0, 2.4), edge, 960, 1.0, 3.95)
    light("Borde posterior", (1.4, 3, 6), (0, 0, 2.7), accent, 1230, 3.2, 1.35)
    light("Softbox superior", (0.25, 0, 7.65), (0, 0, 2.7), "ffffff", 370, 2.6, 1.1)
    light("Rebote de frente", (0, -5.3, 1.13), (0, 0, 1.9), "dae6ff", 75, 2.3, 0.76).visible_glossy = False
    light("Luz de fondo", (-1.12, 2.8, 1.96), (-1.24, 5.98, 2.31), wall, 680, 3.9, 3.5)
    bpy.ops.object.camera_add(location=(distance * sin(angle), -distance * cos(angle), elevation))
    camera = scene.camera = bpy.context.object
    camera.data.lens = lens
    camera.data.dof.use_dof = True
    camera.data.dof.aperture_fstop = 4.3
    camera.data.dof.focus_object = hero
    camera.rotation_euler = (Vector((0, 0, focus)) - camera.location).to_track_quat("-Z", "Y").to_euler()
    return camera


def draw(slug, width=520, samples=10, folder="bocetos", save=False):
    output = ROOT / folder / (slug + ".png")
    scene.cycles.samples = samples
    scene.render.resolution_x = width
    scene.render.resolution_y = round(width * 1.22)
    scene.render.filepath = str(output)
    if save:
        scene.render.image_settings.color_mode = "RGBA"
        scene.render.filepath = "//../vistas/" + slug + ".png"
        bpy.context.preferences.filepaths.save_version = 0
        bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / "modelos" / (slug + ".blend")))
        scene.render.filepath = str(output)
    bpy.ops.render.render(write_still=True)
