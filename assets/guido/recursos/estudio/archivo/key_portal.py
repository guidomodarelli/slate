"""The tracking camera accelerates through the opening in a bevel-cut key."""

import bpy
import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from studio import Vector, WORK, anchor, block, cos, finish, lamp, move, pi, prop, sin, studio, surface
from bpy_extras.object_utils import world_to_camera_view

scene = studio("key", 7, 720)
assembly = anchor("Key")
metal = surface("Champagne steel", (1, 0.55, 0.04), 0.8, 0.22)
glint = surface("Polished rim", (1, 0.83, 0.42), 0.86, 0.13)
graphite = surface("Graphite polymer", (0.025, 0.023, 0.031), 0.24, 0.27)
accent = surface("Amber core", (1, 0.37, 0.006), 0.32, 0.28, 0.28)


def annulus(outer, inner, depth, center, material):
    count = 96
    points = [
        (radius * cos(2 * pi * i / count), radius * sin(2 * pi * i / count), z + center)
        for radius, z in [(outer, depth / 2), (inner, depth / 2), (inner, -depth / 2), (outer, -depth / 2)]
        for i in range(count)
    ]
    faces = []
    for start in range(4):
        for i in range(count):
            near = start * count
            far = (start + 1) % 4 * count
            nxt = (i + 1) % count
            faces.append((near + i, near + nxt, far + nxt, far + i))
    prop("Key bow", points, faces, material, assembly, min(0.043, depth * 0.33))


annulus(0.89, 0.44, 0.27, 0, graphite)
annulus(0.935, 0.818, 0.223, 0, metal)
annulus(0.522, 0.403, 0.304, 0, glint)
for side in (-1, 1):
    annulus(0.745, 0.710, 0.025, 0.138 * side, accent)
    annulus(0.665, 0.65, 0.02, 0.138 * side, metal)
outline = [
    (-0.22, -1.06),
    (-0.22, -3.19),
    (-0.073, -3.37),
    (0.15, -3.37),
    (0.219, -3.28),
    (0.219, -3.09),
    (0.04, -2.94),
    (0.189, -2.79),
    (0.22, -2.72),
    (0.07, -2.55),
    (0.22, -2.37),
    (0.22, -2.21),
    (0.128, -2.11),
    (0.22, -2),
    (0.22, -1.06),
]
count = len(outline)
prop(
    "Milled blade",
    [(x, y, z) for z in [-0.073, 0.073] for x, y in outline],
    [list(reversed(range(count))), list(range(count, 2 * count))]
    + [(i, (i + 1) % count, (i + 1) % count + count, i + count) for i in range(count)],
    metal,
    assembly,
    0.024,
)
for z in (-0.076, 0.076):
    block("Shaft groove", (-0.107, -2.15, z), (0.038, 2.01, 0.01), glint, assembly, 0.004)
block("Key shoulder", (0, -0.96, 0), (0.79, 0.49, 0.35), graphite, assembly, 0.092)
block("Shoulder band", (0, -1.158, 0), (0.706, 0.09, 0.34), metal, assembly, 0.021)
for pos, power, size, color in [
    ((-3, 4, 4), 650, 4, (1, 0.84, 0.64)),
    ((4, -1, 1), 650, 3, (0.5, 0.7, 1)),
    ((0, 2, -3), 930, 3, (1, 0.45, 0.13)),
    ((0, -4, 3), 450, 2, (1, 0.95, 0.81)),
]:
    lamp(pos, power, size, color)
bpy.ops.object.camera_add(location=(0, 0, 8.7))
camera = scene.camera = bpy.context.object
camera.data.lens = 42
camera.data.clip_start = 0.018
camera.rotation_euler = (0, 0, 0)
scene.render.use_motion_blur = True
scene.render.motion_blur_shutter = 0.28


def smooth(value):
    return max(0, min(1, value)) ** 2 * (3 - 2 * max(0, min(1, value)))


for frame in range(1, 33):
    catch = smooth((frame - 1) / 10)
    turn = smooth((frame - 1) / 19)
    approach = smooth((frame - 12) / 20)
    zoom = 0.6 * approach**1.55 + 0.4 * approach**3
    assembly.location = (0.28 * (1 - catch) - 0.16, 3.7 - 2.47 * catch - 0.19 * turn, 0)
    assembly.rotation_euler = (0.16 * (1 - turn), 2.28 * (1 - turn), -1.15 + 1.78 * turn)
    camera.location = (-0.16 * approach, 1.04 * approach, 8.13 - 7.92 * zoom)
    move(assembly, frame)
    move(camera, frame)
mask = []
for frame in range(1, 33):
    scene.frame_set(frame)
    edge = []
    for i in range(72):
        angle = 2 * pi * i / 72
        local = Vector((0.47 * cos(angle), 0.47 * sin(angle), 0))
        point = world_to_camera_view(scene, camera, assembly.matrix_world @ local)
        edge.append([round(point.x * 1080), round(1920 * (1 - point.y))])
    mask.append(edge)
(WORK / "key/aperture.json").write_text(json.dumps(mask))
finish(scene, "key", 32)
