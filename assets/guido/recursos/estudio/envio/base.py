"""Una toma de tres segundos. Los objetos y la iluminación provienen del E2 elegido por Guido."""

from pathlib import Path
from math import radians, sin, cos
from mathutils import Vector
import bpy
import sys
import json
from hashlib import sha256

sys.path.insert(0, str(Path(__file__).resolve().parent))
from papel import build_sheet

studio = Path(__file__).resolve().parent
library = studio.parents[1]
record = json.loads((library / "catalogo.json").read_text())["assets"]["E2"]
path = library / record["model"]
assert record["status"] == "aprobado" and sha256(path.read_bytes()).hexdigest() == record["sha256"]
bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
scene = bpy.context.scene
scene.frame_start = 1
scene.frame_end = 75
scene.render.fps = 25
scene.render.fps_base = 1
scene.render.engine = "CYCLES"
scene.cycles.samples = 16
scene.cycles.max_bounces = 5
scene.cycles.use_denoising = True
scene.render.resolution_x = 720
scene.render.resolution_y = 1280
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.image_settings.color_mode = "RGB"
scene.render.use_motion_blur = True
scene.render.motion_blur_shutter = 0.31
scene.render.use_persistent_data = True
scene.render.filepath = "//cuadros/envio-"
(collection,) = [item for item in bpy.data.collections if item.asset_data]
collection.name = "De sobre a avión · E2"
collection.asset_data.description = (
    "Prueba del envío. El papel se dobla por las bisagras de la carta y toma vuelo."
)
collection.asset_data.tags.remove(collection.asset_data.tags["Elegido"])
collection.asset_data.tags.new("Prueba")
objects = bpy.data.objects
root = objects["Envío · E2"]
root["estado"] = "Prueba del plegado. El sobre E2 es el original aprobado."
body = objects["Mensaje"]


def pivot(name, parent=None, loc=(0, 0, 0)):
    obj = bpy.data.objects.new(name, None)
    collection.objects.link(obj)
    obj.parent = parent
    obj.location = loc
    obj.empty_display_size = 0.17
    return obj


def around(name, parent, point, parts):
    group = pivot(name, parent, point)
    for part in parts:
        part.parent = group
        part.location -= Vector(point)
    return group


def animate(obj, field, values):
    for frame, value in values:
        setattr(obj, field, value)
        obj.keyframe_insert(data_path=field, frame=frame)


def move(obj, poses):
    animate(obj, "location", [(frame, location) for frame, location, *_ in poses])
    animate(obj, "rotation_euler", [(frame, tuple(map(radians, angles))) for frame, _, angles in poses])


# Mantener el archivo original y su sello. La carta rígida se oculta en la copia para tener papel de una sola pieza.
old = objects["Mensaje recibido"]
for part in old.children_recursive:
    part.hide_render = True
    part.hide_set(True)
envelope = around("Bandeja de salida", body, (0, 0, 0), [part for part in body.children if part != old])
stamp = around(
    "Cierre · lacre",
    envelope,
    (0, -0.407, -0.482),
    [part for part in envelope.children if part.name.startswith(("Lacre", "Confirmación"))],
)
flap = around("Bisagra · solapa", envelope, (0, -0.328, -1.172), [objects["Solapa frontal"], stamp])
move(
    envelope,
    [
        (1, (0, 0, 0.025), (0, 1, 5)),
        (5, (-0.025, 0.022, -0.092), (2, -5, -8)),
        (11, (0.035, 0, 0.14), (-3, 3, 4)),
        (19, (-0.08, 0.06, -0.125), (-1, 0, -5)),
        (24, (-0.02, -1.05, -0.295), (-22, 0, -7)),
        (30, (0.15, -2.98, -0.84), (-67, 2, -12)),
        (36, (0.45, -3.76, -1.255), (-83, 2, -14)),
        (46, (0.75, -3.97, -1.28), (-87, 2, -14)),
    ],
)
animate(
    flap,
    "rotation_euler",
    [(frame, (radians(angle), 0, 0)) for frame, angle in [(1, 0), (7, 0), (15, 65), (20, 54), (32, 57)]],
)
animate(
    stamp,
    "location",
    [
        (frame, (0, -0.079 + offset, 0.69))
        for frame, offset in [(1, 0), (5, 0), (8, -0.23), (12, -0.027), (16, 0.0)]
    ],
)
animate(
    stamp,
    "rotation_euler",
    [(frame, (0, radians(angle), 0)) for frame, angle in [(1, 0), (5, -9), (10, 11), (14, 0)]],
)
for side, part in enumerate((objects["Pliegue lateral"], objects["Pliegue lateral.001"])):
    sign = 1 if side else -1
    hinge = around("Bisagra lateral", envelope, (1.385 * sign, -0.246, -0.334), [part])
    animate(
        hinge,
        "rotation_euler",
        [
            (frame, (0, 0, sign * radians(angle)))
            for frame, angle in [(1, 0), (8, 0), (16, 38), (21, 28), (32, 31)]
        ],
    )
paper_root = pivot("Trayectoria de la carta", body)
paper_root.rotation_mode = "ZXY"
rig, paper = build_sheet(collection, paper_root)
move(
    paper_root,
    [
        (1, (0, -0.156, 0.01), (0, 4.9, 0)),
        (5, (-0.025, -0.142, -0.097), (1, 3, -3)),
        (10, (0.02, -0.164, 0.12), (0, 5, 3)),
        (13, (0.038, -0.188, 0.35), (0, 7, 4)),
        (19, (0.03, -0.46, 1.87), (-3, 8, -14)),
        (24, (-0.068, -0.68, 2.66), (2, 2, -24)),
        (31, (0.02, -0.91, 3.12), (12, -6, 2)),
        (39, (0.218, -1.04, 3.41), (9, 13, 32)),
        (45, (0.196, -1.06, 3.52), (-18, 30, 87)),
        (52, (0.008, -1.15, 3.61), (-33, 51, 148)),
        (57, (-0.082, -1.18, 3.66), (-19, 60, 130)),
        (64, (-0.20, -1.25, 3.655), (2, 70, 110)),
        (67, (-0.315, -1.27, 3.615), (7, 68, 117)),
        (71, (0.185, -1.59, 3.88), (12, 55, 152)),
        (75, (3.58, -2.64, 6.68), (19, 43, 184)),
    ],
)
for frame, size in [(1, 1), (19, 1), (32, 1.035), (42, 1.15), (53, 1.28), (67, 1.306), (75, 1.36)]:
    paper_root.scale = (size,) * 3
    paper_root.keyframe_insert(data_path="scale", frame=frame)
# Travelling sobre el mismo eje de la hoja. En el lanzamiento la cámara queda atrás.
camera = scene.camera
camera.data.sensor_fit = "HORIZONTAL"
camera.data.lens = 58
camera.data.dof.aperture_fstop = 4.2
focus = pivot("Foco del travelling")
camera.data.dof.focus_object = focus
camera.rotation_euler = (0, 0, 0)
aim = camera.constraints.new("TRACK_TO")
aim.target = focus
aim.track_axis = "TRACK_NEGATIVE_Z"
aim.up_axis = "UP_Y"
rails = [
    (1, (0, 0, 1.67), 6.49, 26, 1.59),
    (6, (0, -0.12, 1.54), 5.71, 11, 1.09),
    (11, (0, -0.12, 1.77), 6.17, 0, 0.72),
    (15, (0, -0.2, 2.09), 6.81, -4, 0.52),
    (20, (0, -0.38, 3.36), 6.48, -11, 0.43),
    (25, (-0.14, -0.54, 4.17), 5.70, -13, 0.52),
    (32, (-0.225, -0.78, 4.74), 5.11, -5, 0.62),
    (40, (-0.305, -0.95, 5.11), 4.73, 5, 0.66),
    (46, (-0.505, -0.99, 5.21), 5.39, 9, 0.61),
    (53, (-0.498, -1.03, 5.16), 5.94, 11, 0.65),
    (60, (-0.58, -1.15, 5.31), 6.33, 3, 1.03),
    (67, (-0.56, -1.19, 5.43), 6.43, -10, 1.32),
    (72, (-0.24, -1.34, 5.56), 5.86, -13, 1.30),
    (75, (0.06, -1.5, 5.86), 5.16, -16, 0.86),
]
for frame, target, distance, angle, elevation in rails:
    focus.location = target
    focus.keyframe_insert(data_path="location", frame=frame)
    camera.location = Vector(target) + Vector(
        (distance * sin(radians(angle)), -distance * cos(radians(angle)), elevation)
    )
    camera.keyframe_insert(data_path="location", frame=frame)


# La luz recorre la fibra sin quemar los blancos. La paleta de salida se enfría gradualmente.
def light_at(name, position, target, energy, width, height, hex_color):
    data = bpy.data.lights.new(name, "AREA")
    data.energy = energy
    data.shape = "RECTANGLE"
    data.size = width
    data.size_y = height
    data.color = tuple((value / 255) ** 2.2 for value in bytes.fromhex(hex_color))
    obj = bpy.data.objects.new(name, data)
    scene.collection.objects.link(obj)
    obj.location = position
    obj.rotation_euler = (Vector(target) - Vector(position)).to_track_quat("-Z", "Y").to_euler()
    return obj


for obj in list(scene.objects):
    if obj.type != "LIGHT":
        continue
    intensity = obj.data.energy
    falloff = (
        0.35
        if obj.name
        in ("Softbox superior", "Caja de luz · principal", "Franja vertical · reflejo", "Luz de recorte")
        else 0.57
    )
    animate(
        obj.data,
        "energy",
        [(1, intensity), (12, intensity), (30, intensity * falloff), (47, intensity * falloff * 0.7)],
    )
light_at("Luz · cielo", (-1.11, 2.6, 5.85), (1.14, 5.99, 5.14), 538, 3.2, 2.18, "4169a8")
light_at("Luz · horizonte", (3.19, 3.4, 4.4), (3.73, 6, 4.51), 304, 1.96, 3.8, "ff976b")
light_at("Luz · canto", (-3, 0, 6.9), (0, -1, 5.25), 278, 2.2, 0.48, "fff6d5")
light_at("Luz · papel", (2.94, -3.59, 7.42), (0, -1, 5.18), 162, 2.84, 1.62, "e3efff")
scene.frame_set(1)
bpy.context.preferences.filepaths.save_version = 0
for obj in bpy.context.selected_objects:
    obj.select_set(False)
bpy.context.view_layer.objects.active = paper_root
paper_root.select_set(True)
output = studio / "pruebas" / "envio-base.blend"
output.parent.mkdir(exist_ok=True)
assert "FINISHED" in bpy.ops.wm.save_as_mainfile(filepath=str(output), compress=True, relative_remap=False)
