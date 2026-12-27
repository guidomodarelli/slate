"""Hand-built coupé on a physical road, projected illustration behind the street, tracking camera."""

import sys
import bpy
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from studio import (
    ART,
    Vector,
    WORK,
    aim,
    anchor,
    block,
    cos,
    finish,
    lamp,
    move,
    parented,
    pi,
    prop,
    sin,
    studio,
    surface,
)
from bpy_extras.object_utils import world_to_camera_view

reverse = "reverse" in sys.argv
name = "reverse" if reverse else "arc"
scene = studio(name, 7 if reverse else 6, 720)
(WORK / name).mkdir(exist_ok=True)
scene.world.color = (0.31, 0.22, 0.32)
scene.view_settings.view_transform = "Khronos PBR Neutral" if bpy.app.version >= (4, 2, 0) else "Standard"
scene.view_settings.look = "None"
scene.render.use_motion_blur = True
scene.render.motion_blur_shutter = 0.39
car = anchor("Coupé")
chassis = anchor("Suspension", parent=car)
paint = surface("Saffron", (1, 0.42, 0.009), 0.42, 0.2)
paint.node_tree.nodes.get("Principled BSDF").inputs["Coat Weight"].default_value = 0.44
roof = surface("Custard", (1, 0.85, 0.48), 0.26, 0.19)
tire = surface("Tire", (0.017, 0.012, 0.021), 0.07, 0.49)
brake = surface("Brake", (0.1, 0.055, 0.06), 0.45, 0.42)
steel = surface("Brushed brass", (0.87, 0.72, 0.46), 0.79, 0.24)
alloy = surface("Chrome", (0.8, 0.76, 0.72), 0.87, 0.18)
carbon = surface("Black trim", (0.026, 0.015, 0.024), 0.29, 0.31)
glass = surface("Night glass", (0.021, 0.041, 0.071), 0.6, 0.17)
beam = surface("Headlight", (1, 0.8, 0.45), 0.16, 0.14, 5)
tail = surface("Tail lamp", (1, 0.024, 0.002), 0.2, 0.24, 1.8)
asphalt = surface("Asphalt", (0.083, 0.052, 0.075), 0.05, 0.4)
chalk = surface("Paint", (0.76, 0.58, 0.38), 0.03, 0.48)
charcoal = surface("Lamppost", (0.037, 0.016, 0.033), 0.19, 0.36)


# The painterly backdrop also appears in the reflections on the glass and body.
def projection():
    picture = bpy.data.materials.new("Jacarandas")
    picture.use_nodes = True
    nodes = picture.node_tree.nodes
    tex = nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(str(ART / "street.png"))
    shader = nodes.new("ShaderNodeEmission")
    shader.inputs["Strength"].default_value = 1.22
    picture.node_tree.links.new(tex.outputs[0], shader.inputs[0])
    picture.node_tree.links.new(shader.outputs[0], nodes.get("Material Output").inputs[0])
    return picture


left = -18.7
height = 22.8
right = left + height * 2021 / 778
image = projection()
backdrop = prop(
    "Buenos Aires",
    [(left, 12, -0.78), (right, 12, -0.78), (right, 12, height - 0.78), (left, 12, height - 0.78)],
    [(0, 1, 2, 3)],
    image,
)
uv = backdrop.data.uv_layers.new()
for index, coord in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
    uv.data[index].uv = coord
# A reflected strip of the opposite façades faces the windows.
reflected = backdrop.copy()
reflected.data = backdrop.data.copy()
bpy.context.collection.objects.link(reflected)
reflected.location.y = -25
reflected.visible_camera = False
reflected.visible_shadow = False
block("Road", (14, 1, -0.09), (85, 26, 0.18), asphalt, None, 0)
for lane in (-2.2, 3.1, 7.65):
    for i in range(-5, 15):
        block("Lane", (0.5 + i * 4.6, lane, 0.004), (2.32, 0.133, 0.005), chalk, None, 0)
for i in range(-1, 8):
    x = i * 6.9 - 1
    block("Pole", (x, 9, 2.75), (0.099, 0.099, 5.5), charcoal)
    block("Bracket", (x, 8.62, 5.45), (0.11, 0.83, 0.12), charcoal)
    block("Lamp", (x, 8.05, 5.37), (0.39, 0.68, 0.16), charcoal)
    block("Light", (x, 8.05, 5.28), (0.325, 0.59, 0.04), beam)
    block("Post", (x, 9, 0.44), (0.23, 0.23, 0.89), charcoal, bevel=0.064)
    for offset in (-2, 2):
        block("Guard", (x + offset, 9, 0.34), (0.111, 0.111, 0.72), charcoal)
        block("Reflector", (x + offset, 9, 0.59), (0.12, 0.12, 0.086), steel)
for i in range(2):
    x = 5.97 + i * 15.74
    block("Foreground pole", (x, -3.8, 2.62), (0.09, 0.09, 5.24), charcoal)


# Smooth polygonal sections keep the hood and roof legible during the tracking shot.
def loft(name, profiles, material, edge):
    sections = []
    for x, width, bottom, shoulder, high in profiles:
        sections.extend(
            [
                (x, -width * 0.94, bottom),
                (x, -width, shoulder),
                (x, -width * 0.91, high - 0.028),
                (x, -width * 0.7, high),
                (x, width * 0.7, high),
                (x, width * 0.91, high - 0.028),
                (x, width, shoulder),
                (x, width * 0.94, bottom),
            ]
        )
    faces = [list(range(8)), list(reversed(range(len(sections) - 8, len(sections))))]
    for station in range(len(profiles) - 1):
        for i in range(8):
            current = station * 8 + i
            following = station * 8 + (i + 1) % 8
            faces.append((current, current + 8, following + 8, following))
    return prop(name, sections, faces, material, chassis, edge)


loft(
    "Body",
    [
        (-2.02, 0.716, 0.38, 0.702, 0.78),
        (-1.86, 0.837, 0.28, 0.811, 0.918),
        (-1.32, 0.879, 0.28, 0.87, 0.978),
        (0.72, 0.882, 0.266, 0.853, 0.914),
        (1.67, 0.864, 0.294, 0.791, 0.858),
        (2.03, 0.732, 0.37, 0.735, 0.78),
    ],
    paint,
    0.062,
)
loft(
    "Glass",
    [
        (-1.47, 0.787, 0.88, 0.967, 1.014),
        (-0.815, 0.71, 0.91, 1.281, 1.402),
        (-0.58, 0.687, 0.91, 1.322, 1.451),
        (0.132, 0.709, 0.906, 1.318, 1.449),
        (0.365, 0.738, 0.876, 1.26, 1.367),
        (1.024, 0.774, 0.866, 0.901, 0.935),
    ],
    glass,
    0.037,
)
loft(
    "Ivory roof",
    [
        (-0.889, 0.677, 1.382, 1.39, 1.42),
        (-0.603, 0.699, 1.407, 1.434, 1.489),
        (0.132, 0.686, 1.399, 1.445, 1.486),
        (0.367, 0.675, 1.337, 1.359, 1.412),
    ],
    roof,
    0.018,
)


def trim(name, start, end, width, material, parent=chassis):
    delta = Vector(end) - Vector(start)
    obj = block(
        name, (Vector(end) + Vector(start)) / 2, (width, width, delta.length), material, parent, width * 0.24
    )
    obj.rotation_euler = delta.to_track_quat("Z", "Y").to_euler()


for side in (-1, 1):
    trim("C-pillar", (-1.44, side * 0.727, 0.97), (-0.743, side * 0.623, 1.408), 0.132, roof)
    trim("B-pillar", (-0.391, side * 0.79, 0.929), (-0.368, side * 0.683, 1.431), 0.076, carbon)
    trim("Windshield", (0.967, side * 0.735, 0.908), (0.273, side * 0.622, 1.399), 0.071, roof)
    trim("Belt", (-1.75, side * 0.847, 0.893), (0.967, side * 0.842, 0.872), 0.035, steel)
    trim("Door seam", (-0.372, side * 0.883, 0.841), (-0.396, side * 0.857, 0.387), 0.011, brake)
    trim("Door seam", (0.823, side * 0.882, 0.83), (0.8, side * 0.851, 0.37), 0.011, brake)
    block("Handle", (-0.186, side * 0.889, 0.762), (0.193, 0.034, 0.034), alloy, chassis, 0.014)
    block("Mirror", (0.689, side * 0.918, 0.992), (0.187, 0.175, 0.095), paint, chassis, 0.046)
    block("Trim", (0, side * 0.844, 0.321), (2.13, 0.057, 0.096), carbon, chassis, 0.02)
    block("Front bumper", (1.994, side * 0.424, 0.415), (0.141, 0.684, 0.112), alloy, chassis, 0.042)
    block("Rear bumper", (-1.982, side * 0.474, 0.409), (0.133, 0.52, 0.091), steel, chassis, 0.029)
    block("Rear light", (-1.978, side * 0.706, 0.702), (0.175, 0.18, 0.118), tail, chassis, 0.035)
block("Grille", (2.029, 0, 0.555), (0.055, 1.17, 0.273), carbon, chassis, 0.023)
for i in range(4):
    block("Grille slat", (2.063, 0, 0.486 + i * 0.057), (0.019, 0.942, 0.015), steel, chassis, 0.004)


def disk(name, point, radius, depth, material, parent, axis=0):
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=48,
        radius=radius,
        depth=depth,
        location=point,
        rotation=(pi / 2, 0, 0) if axis == 0 else (0, pi / 2, 0),
    )
    return parented(bpy.context.object, parent, material, min(0.018, depth / 4))


wheels = []
for side in (-1, 1):
    for x, radius, material in [(2.018, 0.16, steel), (2.055, 0.121, beam)]:
        disk("Light", (x, side * 0.596, 0.671), radius, 0.068, material, chassis, 1)
    for x in (-1.304, 1.316):
        center = anchor("Wheel", (x, side * 0.841, 0.355), car)
        wheels.append(center)
        disk("Arch", (0, 0, 0), 0.396, 0.117, carbon, center)
        disk("Tire", (0, side * 0.023, 0), 0.36, 0.198, tire, center)
        disk("Wheel rim", (0, side * 0.123, 0), 0.247, 0.027, alloy, center)
        disk("Brakes", (0, side * 0.14, 0), 0.212, 0.018, brake, center)
        for spoke in range(5):
            angle = spoke * 2 * pi / 5
            arm = block(
                "Star",
                (0.131 * cos(angle), side * 0.16, 0.131 * sin(angle)),
                (0.185, 0.018, 0.055),
                alloy,
                center,
                0.01,
            )
            arm.rotation_euler.y = -angle
        disk("Hub", (0, side * 0.168, 0), 0.087, 0.03, steel, center)
lamp((-2, 5, 6), 810, 4.8, (1, 0.37, 0.105), parent=car)
lamp((2, -4, 5), 655, 5, (1, 0.76, 0.51), parent=car)
lamp((-4, -2, 3), 425, 3, (0.54, 0.58, 1), parent=car)
lamp((4, 2, 3), 442, 3, (1, 0.58, 0.15), parent=car)
bpy.ops.object.camera_add()
camera = scene.camera = bpy.context.object
camera.data.lens = 33
camera.data.dof.use_dof = True
camera.data.dof.aperture_fstop = 1.45
camera.data.dof.focus_object = chassis
camera.data.clip_start = 0.065
for frame in range(1, 80):
    progress = (frame - 1) / 78
    distance = progress * 22.8
    car.location.x = distance
    move(car, frame)
    chassis.location.z = 0.009 * sin(progress * 28) + 0.003 * cos(progress * 79)
    chassis.rotation_euler.y = 0.005 * sin(progress * 21)
    move(chassis, frame)
    for obj in wheels:
        obj.rotation_euler.y = distance / 0.355
        move(obj, frame)
    turn = progress * progress * (3 - 2 * progress)
    angle = 0.034 + 0.71 * turn
    radius = 11.42 + 0.85 * turn
    camera.location = (distance + 0.33 + radius * sin(angle), -radius * cos(angle), 3.55 - 2.32 * turn)
    aim(camera, (distance + 0.33 + 0.07 * turn, 0, 0.88 - 0.50 * turn))
    if reverse:
        angle = -0.76 + 0.83 * turn
        radius = 12.75 - 1.54 * turn
        camera.location = (distance + 0.29 + radius * sin(angle), -radius * cos(angle), 1.81 + 6.8 * turn)
        aim(camera, (distance + 0.27 + 0.07 * turn, 0, 1.02 + 0.55 * turn))
    move(camera, frame)
bounds = []
for frame in range(1, 80):
    scene.frame_set(frame)
    corners = [
        world_to_camera_view(scene, camera, Vector((car.location.x + x, y, z)))
        for x in (-2.12, 2.12)
        for y in (-0.94, 0.94)
        for z in (0, 1.49)
    ]
    bounds.append(
        [
            round(1080 * min(point.x for point in corners)),
            round(1920 * (1 - max(point.y for point in corners))),
            round(1080 * max(point.x for point in corners)),
            round(1920 * (1 - min(point.y for point in corners))),
        ]
    )
(WORK / name / "bounds.json").write_text(json.dumps(bounds))
finish(scene, name, 79)
