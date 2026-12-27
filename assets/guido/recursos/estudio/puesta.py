"""Editable Blender props for the project library. Distances are in B3's modelling units."""

from math import cos, radians, sin
from pathlib import Path
import sys

import bpy
from mathutils import Euler, Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from escena import LIBRARY, prepare, selected
from actuacion import child
from mate.acabado import apply_matte


def color(code):
    def linear(value):
        channel = value / 255
        return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4

    return tuple(linear(int(code[index : index + 2], 16)) for index in (0, 2, 4)) + (1,)


def finish(code, glow=0):
    name = f"Mate {code} · {glow}"
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    pigment = bpy.data.materials.new(name)
    pigment.diffuse_color = color(code)
    pigment.use_nodes = True
    shader = pigment.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = pigment.diffuse_color
    shader.inputs["Specular IOR Level"].default_value = 0.045
    shader.inputs["Roughness"].default_value = 0.76
    if glow:
        shader.inputs["Emission Color"].default_value = pigment.diffuse_color
        shader.inputs["Emission Strength"].default_value = glow
    return pigment


def rotate(angles):
    return Euler([radians(value) for value in angles], "XYZ")


def place(obj, point, angles=(0, 0, 0), size=1, parent=None):
    obj.parent = parent
    obj.location = point
    obj.rotation_euler = rotate(angles)
    obj.scale = (size,) * 3
    return obj


def mount(name, point=(0, 0, 0), angles=(0, 0, 0), parent=None):
    anchor = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(anchor)
    anchor.empty_display_size = 0.125
    return place(anchor, point, angles, parent=parent)


def prop(code, point, size=1, angles=(0, 0, 0), parent=None):
    return place(selected(code), point, angles, size, parent)


def surface(obj, name, pigment, point, parent, angles, edge=0):
    obj.name = name
    obj.data.materials.append(pigment)
    place(obj, point, angles, parent=parent)
    if edge:
        bevel = obj.modifiers.new("Bisel de fabricación", "BEVEL")
        bevel.width = edge
        bevel.segments = 4
        bevel.harden_normals = True
        obj.modifiers.new("Normales de superficie", "WEIGHTED_NORMAL")
    return obj


def solid(name, vertices, faces, pigment, point, parent=None, angles=(0, 0, 0), edge=0):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return surface(obj, name, pigment, point, parent, angles, edge)


def prism(name, outline, thickness, pigment, point, parent=None, angles=(0, 0, 0), edge=0.008):
    """Extrude an x,z profile toward the camera. The front outline goes counterclockwise."""
    count = len(outline)
    vertices = [(x, y, z) for y in (-thickness / 2, thickness / 2) for x, z in outline]
    faces = [tuple(range(count)), tuple(reversed(range(count, 2 * count)))]
    for index in range(count):
        after = (index + 1) % count
        faces.append((index, index + count, after + count, after))
    return solid(name, vertices, faces, pigment, point, parent, angles, edge)


def block(name, point, dimensions, pigment, parent=None, angles=(0, 0, 0), edge=0.012):
    width, depth, height = (value / 2 for value in dimensions)
    return prism(
        name,
        [(-width, -height), (width, -height), (width, height), (-width, height)],
        depth * 2,
        pigment,
        point,
        parent,
        angles,
        edge,
    )


def line(name, points, radius, pigment, parent=None, loop=False, smooth=True):
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.resolution_u = 16
    curve.bevel_depth = radius
    curve.bevel_resolution = 4
    curve.use_fill_caps = True
    spline = curve.splines.new("BEZIER" if smooth else "POLY")
    if smooth:
        spline.bezier_points.add(len(points) - 1)
        for handle, point in zip(spline.bezier_points, points):
            handle.co = point
            handle.handle_left_type = handle.handle_right_type = "AUTO"
    else:
        spline.points.add(len(points) - 1)
        for handle, point in zip(spline.points, points):
            handle.co = (*point, 1)
    spline.use_cyclic_u = loop
    obj = bpy.data.objects.new(name, curve)
    bpy.context.scene.collection.objects.link(obj)
    return surface(obj, name, pigment, (0, 0, 0), parent, (0, 0, 0))


def disk(name, point, radius, depth, pigment, parent=None, angles=(90, 0, 0), edge=0.008):
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=radius, depth=depth)
    return surface(bpy.context.object, name, pigment, point, parent, angles, edge)


def type_line(
    content,
    point,
    width,
    pigment,
    parent=None,
    family="bricolagegrotesque",
    depth=0.02,
    edge=0.003,
    angles=(90, 0, 0),
):
    """Center the actual ink, including opening punctuation and descenders."""
    path = LIBRARY / "fuentes" / (family + "-3d.ttf")
    font = bpy.data.fonts.get("Estudio · " + family)
    if not font:
        font = bpy.data.fonts.load(str(path))
        font.name = "Estudio · " + family
        font.pack()
    letters = bpy.data.curves.new(content, "FONT")
    letters.body = content
    letters.font = font
    letters.align_x = "CENTER"
    letters.resolution_u = 12
    letters.space_character = 1.035
    obj = bpy.data.objects.new(content, letters)
    bpy.context.scene.collection.objects.link(obj)
    bpy.context.view_layer.update()
    letters.size *= width / obj.dimensions.x
    bpy.context.view_layer.update()
    offset = Vector(
        [
            (min(vertex[axis] for vertex in obj.bound_box) + max(vertex[axis] for vertex in obj.bound_box)) / 2
            for axis in range(3)
        ]
    )
    letters.extrude = depth
    letters.bevel_depth = edge
    letters.bevel_resolution = 3
    return surface(obj, content, pigment, Vector(point) - rotate(angles).to_matrix() @ offset, parent, angles)


def arm(actor, side, wrist, hand_angles):
    """Solve the two joints without stretching sleeves. Pin the wrist in local actor coordinates."""
    suffix = "" if side < 0 else ".001"
    shoulder = child(actor, "Hombro derecho" if side < 0 else "Hombro izquierdo")
    elbow = child(actor, "Codo" + suffix)
    fist = child(actor, "Puño" + suffix)
    glove = child(actor, "Muñeca" + suffix)
    target = Vector(wrist) - shoulder.location
    distance = target.length
    upper, lower = elbow.location.length, fist.location.length
    if distance > upper + lower or distance < abs(upper - lower):
        raise ValueError(
            f"La mano {side} no llega a {wrist}. Distancia {distance:.2f}, alcance {upper + lower:.2f}."
        )
    direction = target.normalized()
    bend = Vector((side * 0.92, 0.18, -0.64))
    bend = (bend - direction * bend.dot(direction)).normalized()
    along = (upper * upper - lower * lower + distance * distance) / (2 * distance)
    middle = direction * along + bend * (upper * upper - along * along) ** 0.5
    start = elbow.location.rotation_difference(middle)
    stop = fist.location.rotation_difference(target - middle)
    shoulder.rotation_euler = start.to_euler()
    elbow.rotation_euler = (start.inverted() @ stop).to_euler()
    glove.rotation_euler = (stop.inverted() @ rotate(hand_angles).to_quaternion()).to_euler()
    return glove


def lens(scene, target, width, yaw=0, elevation=0, focal=56):
    camera = scene.camera
    camera.constraints.clear()
    camera.animation_data_clear()
    camera.data.lens = focal
    camera.data.shift_x = camera.data.shift_y = 0
    distance = width * camera.data.lens / camera.data.sensor_width
    direction = Vector(
        (
            sin(radians(yaw)) * cos(radians(elevation)),
            -cos(radians(yaw)) * cos(radians(elevation)),
            sin(radians(elevation)),
        )
    )
    camera.location = Vector(target) + direction * distance
    camera.rotation_euler = (-direction).to_track_quat("-Z", "Y").to_euler()
    camera.data.dof.use_dof = False


def set_up(code, room):
    scene, hero = prepare(code, 1, True)
    scene["ambiente"] = room
    scene["uso"] = "Propuesta de puesta. Esperar elección antes de usar en montaje."
    return scene, hero


def studio(scene):
    apply_matte(scene)
    scene.render.film_transparent = True
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 16
    scene.cycles.use_denoising = True
    scene.cycles.diffuse_bounces = 2
    scene.cycles.max_bounces = 3
    scene.render.resolution_x = 1080
    scene.render.resolution_y = 1920
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.compression = 7
    scene.render.filepath = "//cuadros/"
    bpy.context.view_layer.update()
