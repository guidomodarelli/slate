"""Zoom out through a real curved display glass, from the film into the viewer's space."""

import sys
import bpy
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from studio import (
    ART,
    ROOT,
    TEXTURES,
    Vector,
    WORK,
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

scene = studio("cinema", 6, 720)
(WORK / "cinema").mkdir(exist_ok=True)
scene.view_settings.view_transform = "Standard"
scene.view_settings.look = "None"
scene.world.color = (0.03, 0.02, 0.03)
scene.cycles.max_bounces = 1
scene.cycles.use_denoising = False
scene.cycles.use_adaptive_sampling = False


def texture(name, path, animated=False):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    photo = nodes.new("ShaderNodeTexImage")
    photo.image = bpy.data.images.load(str(path))
    if animated:
        photo.image.source = "MOVIE"
        photo.image_user.frame_duration = 79
        photo.image_user.frame_offset = 5
        photo.image_user.use_auto_refresh = True
    source = nodes.new("ShaderNodeEmission")
    material.node_tree.links.new(photo.outputs[0], source.inputs[0])
    material.node_tree.links.new(source.outputs[0], nodes.get("Material Output").inputs[0])
    return material


def mapped(name, vertices, coords, faces, material):
    geometry = prop(name, vertices, faces, material)
    texture_coords = geometry.data.uv_layers.new()
    for index, loop in enumerate(geometry.data.loops):
        texture_coords.data[index].uv = coords[loop.vertex_index]
    return geometry


distance = 4.0


def location(x, y, z):
    factor = (distance - z) / distance
    return ((x - 470.5) / 418 * factor, (836 - y) / 418 * factor, z)


# Front plane for the grip and display. Separate perspectives in the shoulder and distant café.
background = texture("Window light", ART / "viewer.png")
vertices = []
coords = []
faces = []
columns = 66
rows = 114


def smooth(value):
    phase = max(0, min(1, value))
    return phase * phase * (3 - 2 * phase)


for row in range(rows + 1):
    for col in range(columns + 1):
        x = col / columns * 941
        y = row / rows * 1672
        head = 1 - smooth((x - 176) / 95)
        back = smooth((x - 708) / 140) * smooth((1050 - y) / 310) + smooth((342 - y) / 158) * smooth(
            (x - 300) / 158
        )
        depth = 0.17 * head - 0.36 * back
        vertices.append(location(x, y, depth))
        coords.append((x / 941, 1 - y / 1672))
        if row < rows and col < columns:
            start = row * (columns + 1) + col
            faces.append([start, start + columns + 1, start + columns + 2, start + 1])
mapped("Café", vertices, coords, faces, background)
# Bevelled pocket display. UVs use a centre crop that preserves the original aspect ratio.
display = texture("Playing on the phone", TEXTURES / "arc.mp4", True)
points = []
coords = []
radius = 31
for quarter, (x, y) in enumerate(((633, 398), (633, 1089), (310, 1089), (310, 398))):
    for step in range(10):
        angle = (quarter - 1 + step / 9) * pi / 2
        corner_x = x + radius * cos(angle)
        corner_y = y + radius * sin(angle)
        points.append(location(corner_x, corner_y, 0.008))
        coords.append((0.5 + (corner_x - 471.5) / (753 * 9 / 16), 0.5 - (corner_y - 743.5) / 753))
screen = mapped("Display", points, coords, [list(reversed(range(len(points))))], display)
# Narrow glints on physical glass. The grazing reflection appears with the change of focus.
nodes = display.node_tree.nodes
shader = nodes.get("Principled BSDF")
shader.inputs["Base Color"].default_value = (0.005, 0.005, 0.008, 1)
shader.inputs["Coat Weight"].default_value = 0.24
shader.inputs["Roughness"].default_value = 0.14
shine = nodes.new("ShaderNodeAddShader")
display.node_tree.links.new(nodes.get("Emission").outputs[0], shine.inputs[0])
display.node_tree.links.new(shader.outputs[0], shine.inputs[1])
display.node_tree.links.new(shine.outputs[0], nodes.get("Material Output").inputs[0])
phone = anchor("Phone cradle", (0, 0, 0.142))
screen.parent = phone
edge = surface("Amber alloy", (0.86, 0.44, 0.128), 0.78, 0.18)
rim = surface("Obsidian", (0.014, 0.012, 0.019), 0.69, 0.16)


# Side walls are visible as the lens sweeps away from the display.
def surround(name, width, depth, z, material):
    outline = [(x * width, 0.221 + (y - 0.221) * width, z) for x, y, _ in points]
    total = len(outline)
    floor = [(x, y, z - depth) for x, y, z in outline]
    faces = [list(reversed(range(total))), list(range(total, 2 * total))]
    for i in range(total):
        j = (i + 1) % total
        faces.append((i, j, j + total, i + total))
    return prop(name, outline + floor, faces, material, phone, 0.008)


surround("Frame", 1.055, 0.079, -0.006, edge)
surround("Inset", 1.038, 0.022, 0.006, rim)
block("Volume key", (-0.49, 0.591, -0.032), (0.019, 0.145, 0.038), edge, phone, 0.008)
block("Lock", (0.49, 0.51, -0.037), (0.019, 0.194, 0.031), edge, phone, 0.007)
lamp((-1.8, 1.7, 2.4), 50, 1.24, (1, 0.63, 0.22))
lamp((1.5, 1.7, 1.4), 39, 1.52, (0.27, 0.54, 0.94))
# Moving motes catch the warm shaft of light between the lens and the window.
gold = surface("Backlit dust", (1, 0.55, 0.17), 0.12, 0.36, 1.12)
dust = []
for i in range(24):
    x = (72 + 83 * i) % 901
    y = 95 + (i * 279) % 1300
    if 208 < x < 717 and 318 < y < 1180:
        continue
    point = location(x, y, 0.19 + 0.46 * (i % 4) / 4)
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=1, radius=0.002 + 0.0011 * (i % 4), location=point)
    particle = parented(bpy.context.object, None, gold)
    dust.append((particle, point))
bpy.ops.object.camera_add()
camera = scene.camera = bpy.context.object
camera.data.lens = 36
camera.rotation_euler = (0, 0, 0)
camera.data.clip_start = 0.03
for frame in range(1, 59):
    recoil = smooth((frame - 3) / 33)
    final = smooth((frame - 38) / 20)
    # The first full-bleed frame is already inside the phone.
    phone.location.z = 0.168 + 0.225 * sin(recoil * pi)
    phone.rotation_euler = (0.065 * sin(pi * recoil), 0.266 * sin(pi * recoil), -0.014 * sin(pi * recoil))
    move(phone, frame)
    camera.location = (
        0.003 - 0.006 * sin(recoil * pi),
        0.222 * (1 - recoil) + 0.017 * final,
        2.033 + 1.904 * recoil + 0.062 * final,
    )
    camera.rotation_euler = (0, -0.017 * sin(pi * recoil), -0.022 * sin(pi * recoil))
    move(camera, frame)
    for index, (particle, origin) in enumerate(dust):
        particle.location = (
            origin[0] + 0.026 * sin(index + frame * 0.058),
            origin[1] + 0.0019 * frame,
            origin[2],
        )
        move(particle, frame)
bounds = []
focus = []
vehicles = json.loads((ROOT / "arc-bounds.json").read_text())
for frame in range(1, 59):
    scene.frame_set(frame)
    left, top, right, bottom = vehicles[frame + 4]
    vehicle = [
        location(471.5 + (x / 1080 - 0.5) * 753 * 9 / 16, 743.5 + (y / 1920 - 0.5) * 753, 0.008)
        for x in (left, right)
        for y in (top, bottom)
    ]
    projected = [world_to_camera_view(scene, camera, phone.matrix_world @ Vector(point)) for point in vehicle]
    focus.append(
        [
            round(1080 * min(point.x for point in projected)),
            round(1920 * (1 - max(point.y for point in projected))),
            round(1080 * max(point.x for point in projected)),
            round(1920 * (1 - min(point.y for point in projected))),
        ]
    )
    projected = [world_to_camera_view(scene, camera, phone.matrix_world @ Vector(point)) for point in points]
    bounds.append(
        [
            round(1080 * min(point.x for point in projected)),
            round(1920 * (1 - max(point.y for point in projected))),
            round(1080 * max(point.x for point in projected)),
            round(1920 * (1 - min(point.y for point in projected))),
        ]
    )
(WORK / "cinema/bounds.json").write_text(json.dumps(bounds))
(WORK / "cinema/focus.json").write_text(json.dumps(focus))
finish(scene, "cinema", 58)
