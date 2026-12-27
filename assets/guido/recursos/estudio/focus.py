"""Author one change of state at a time, with still marks for each information-bearing prop."""

import sys
from pathlib import Path
from math import radians

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from escena import LIBRARY, key, stage

SCENES = LIBRARY / "escenas"
CLOCK = "Hora de publicación · H2"
INSTAGRAM = "Instagram · Esmalte"
FACEBOOK = "Facebook · Esmalte"
WHATSAPP = "WhatsApp · Esmalte"
PHONE = "Reproducción · P1"
ACTOR = "Medianoche"
FOCUS = "Foco de la toma"


def lock(scene, item, frame):
    """Capture the property's real local transform before detaching its animation."""
    scene.frame_set(frame)
    transform = item.matrix_basis.copy()
    item.animation_data_clear()
    item.matrix_basis = transform


def fixed_camera(scene, frame):
    for item in (scene.camera, scene.objects[FOCUS]):
        lock(scene, item, frame)


def place(scene, name, *poses):
    item = scene.objects[name]
    item.animation_data_clear()
    stage(item, poses)
    # A stop must have zero velocity and no overshoot, including between subframes.
    for curve in item.animation_data.action.fcurves:
        for point in curve.keyframe_points:
            point.handle_left_type = point.handle_right_type = "AUTO_CLAMPED"


def publication(scene):
    """The body of the clock never travels. Only a leaf flip marks the publication."""
    fixed_camera(scene, 55)
    place(scene, CLOCK, (1, (0, -0.04, 1.47), (-5, 0, 0), 0.742))
    for name, sign in ((INSTAGRAM, -1), (FACEBOOK, 1)):
        place(
            scene,
            name,
            (1, (0, 0.91, 1.49), (0, 0, 0), 0.001),
            (13, (0, 0.91, 1.49), (0, 0, 0), 0.001),
            (19, (sign * 0.25, 0.86, 1.72), (0, 12 * sign, 42 * sign), 0.34),
            (29, (sign * 0.765, 0.61, 3.32), (-5, 7 * sign, 21 * sign), 0.49),
            (40, (sign * 0.978, 0.01, 3.965), (-4, 0, 3 * sign), 0.525),
        )
    for name in ("Minutos · 58", "Minutos · 59"):
        leaf = scene.objects[name]
        leaf.animation_data_clear()
        leaf.hide_render = leaf.hide_viewport = name.endswith("58")
        if not leaf.hide_render:
            key(leaf, "hide_render", 1, False)
            key(leaf, "hide_render", 67, True)
            key(leaf, "rotation_euler", 64, (radians(90), 0, 0))
            key(leaf, "rotation_euler", 66, (radians(155), 0, 0))


def networks(scene):
    """First identify Instagram and then open space for the second account."""
    scene.frame_end = 49
    fixed_camera(scene, 34)
    place(
        scene,
        INSTAGRAM,
        (1, (0.06, 0.03, 2.23), (-5, -12, -34), 0.73),
        (8, (0, 0, 2.19), (-4, 0, 0), 0.93),
        (13, (0, 0, 2.19), (-4, 0, 0), 0.93),
        (31, (-1.063, 0, 2.18), (-5, 0, 4), 0.634),
    )
    place(
        scene,
        FACEBOOK,
        (1, (0.05, 0.89, 2.19), (0, 0, -55), 0.001),
        (14, (0.05, 0.89, 2.19), (0, 0, -55), 0.001),
        (23, (0.684, 0.47, 2.18), (-2, 4, -25), 0.48),
        (33, (1.033, 0, 2.18), (-5, 0, -4), 0.648),
    )


def connect(scene):
    """A physical line completes the connection while both accounts stay in place."""
    fixed_camera(scene, 19)
    for name, sign in ((INSTAGRAM, -1), (FACEBOOK, 1)):
        place(scene, name, (1, (sign * 1.018, 0.05, 2.19), (-6, 0, -sign * 5), 0.542))
    path = bpy.data.curves.new("Conexión entre las cuentas", "CURVE")
    path.dimensions = "3D"
    path.bevel_depth = 0.042
    path.bevel_resolution = 5
    path.resolution_u = 24
    spline = path.splines.new("BEZIER")
    spline.bezier_points.add(3)
    for point, coord in zip(
        spline.bezier_points,
        [(-0.675, 0.045, 2.19), (-0.3, -0.12, 1.78), (0.29, -0.12, 1.78), (0.675, 0.05, 2.19)],
    ):
        point.co = coord
        point.handle_left_type = point.handle_right_type = "AUTO"
    cable = bpy.data.objects.new(path.name, path)
    scene.collection.objects.link(cable)
    paint = bpy.data.materials.new("Conexión · ámbar")
    paint.use_nodes = True
    shader = paint.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (1, 0.61, 0.04, 1)
    shader.inputs["Emission Color"].default_value = (1, 0.54, 0.02, 1)
    shader.inputs["Emission Strength"].default_value = 0.43
    path.materials.append(paint)
    key(path, "bevel_factor_end", 1, 0.0)
    key(path, "bevel_factor_end", 22, 1.0)


def incoming(scene):
    fixed_camera(scene, 30)
    place(
        scene,
        INSTAGRAM,
        (1, (-0.24, 0, 2.28), (-7, 0, -8), 0.874),
        (9, (-0.24, 0, 2.28), (-7, 0, -8), 0.874),
        (22, (-1.13, 0.3, 2.54), (-5, 0, -30), 0.347),
        (29, (-1.33, 0.55, 2.62), (-3, 0, -55), 0.001),
    )
    place(
        scene,
        WHATSAPP,
        (1, (0, 1, 2.24), (0, 0, 38), 0.001),
        (9, (0, 1, 2.24), (0, 0, 38), 0.001),
        (19, (0.671, -0.11, 2.03), (-4, -8, 20), 0.651),
        (28, (-0.086, -0.125, 2.191), (-5, 0, 3), 0.817),
    )


def message(scene):
    fixed_camera(scene, 14)
    place(
        scene,
        WHATSAPP,
        (1, (0.84, 0.49, 2.71), (-8, -10, 41), 0.19),
        (7, (0.076, -0.11, 2.275), (-7, -2, 8), 0.73),
        (11, (-0.06, -0.05, 2.194), (-5, 0, 0), 0.85),
    )


def feedback(scene):
    fixed_camera(scene, 38)
    place(
        scene,
        PHONE,
        (1, (0, 0, 2.33), (-8, 0, 5), 0.95),
        (12, (0, 0, 2.33), (-8, 0, 5), 0.95),
        (30, (-0.846, 0.07, 2.365), (-5, -3, -5), 0.877),
    )
    place(
        scene,
        WHATSAPP,
        (1, (0, -0.58, 2.328), (0, 0, 0), 0.001),
        (12, (0, -0.58, 2.328), (-5, 0, 0), 0.37),
        (17, (0, -0.58, 2.328), (-5, 0, 0), 0.37),
        (32, (0.917, -0.627, 2.354), (-5, 0, 7), 0.711),
    )


def automatic(scene):
    """B3 checks the time and acknowledges it. The clock is the fixed point of reference."""
    fixed_camera(scene, 41)
    place(scene, CLOCK, (1, (-1.287, -0.587, 2.088), (-5, 0, -11), 0.565))
    place(scene, ACTOR, (1, (0.908, 0.126, 0.025), (0, 0, -19), 0.956))


def data(scene):
    fixed_camera(scene, 31)
    for name, frame in (("MARCA", 4), ("MODELO", 16), ("Y AÑO", 27)):
        item = scene.objects["Renglón · " + name]
        lock(scene, item, frame + 8)
        origin = item.location.copy()
        for moment, offset, scale, tilt in [
            (1 if frame == 4 else frame - 3, -0.35, 0.41 if frame == 4 else 0.001, -22),
            (frame, -0.07, 0.85, -7),
            (frame + 4, 0, 1, 0),
        ]:
            key(item, "scale", moment, (scale,) * 3)
            key(item, "location", moment, (origin.x, origin.y, origin.z + offset))
            key(item, "rotation_euler", moment, (radians(tilt), 0, 0))


def example(scene):
    fixed_camera(scene, 20)
    for name, frame in (("¿Retirás", 3), ("un usado", 6), ("el viernes?", 9)):
        item = scene.objects["Renglón · " + name]
        lock(scene, item, frame + 8)
        origin = item.location.copy()
        for moment, offset, scale in [
            (max(1, frame - 3), -0.185, 0.26 if frame == 3 else 0.001),
            (frame + 3, 0, 1),
        ]:
            key(item, "scale", moment, (scale,) * 3)
            key(item, "location", moment, (origin.x, origin.y, origin.z + offset))


def exit_after(scene, name, frame):
    """Stop showing an object that has left the frame even if the camera returns."""
    for part in scene.objects[name].children_recursive:
        if part.type not in {"MESH", "FONT", "CURVE"} or part.hide_render:
            continue
        key(part, "hide_render", frame - 1, False)
        key(part, "hide_render", frame, True)


def production(scene):
    exit_after(scene, ACTOR, 49)


def flight(scene):
    exit_after(scene, "Bandeja de salida", 43)


def vehicle(scene):
    """Pull back to identify the entire vehicle. Its wheels stay attached."""
    car = scene.objects["Coupé · granate"]
    for wheel in car.children_recursive:
        if wheel.name.startswith("Rueda") and wheel.type == "EMPTY":
            lock(scene, wheel, 1)
    place(scene, car.name, (1, (-0.13, 0.08, 0.14), (0, 0, -33), 0.816))
    camera = scene.camera
    camera.animation_data_clear()
    focus = scene.objects[FOCUS]
    focus.animation_data_clear()
    for step, origin, aim in [
        (1, (0.84, -5.67, 3.47), (0.06, 0, 1.035)),
        (27, (0.25, -8.37, 3.242), (0.1, 0, 1.39)),
    ]:
        key(camera, "location", step, origin)
        key(focus, "location", step, aim)


def handover(scene):
    fixed_camera(scene, 25)
    place(scene, "Coupé · granate", (1, (-0.267, 0.36, 0.095), (0, 0, -19), 0.696))
    place(
        scene,
        "Llave del auto · L2",
        (1, (0.731, 0.97, 1.18), (4, 28, 51), 0.001),
        (9, (0.712, -0.116, 2.112), (3, 18, 12), 0.4),
        (18, (0.832, -0.42, 2.874), (-6, 12, 1), 0.59),
    )


DIRECTIONS = {
    "envio": flight,
    "produccion": production,
    "despiece": vehicle,
    "asesoria": handover,
    "publicacion": publication,
    "canales": networks,
    "conexion": connect,
    "consulta-inicial": incoming,
    "mensaje": message,
    "consulta": feedback,
    "automatico": automatic,
    "datos": data,
    "viernes": example,
}


def direct(slug):
    file = SCENES / slug / (slug + ".blend")
    bpy.ops.wm.open_mainfile(filepath=str(file), load_ui=False, use_scripts=False)
    scene = bpy.context.scene
    DIRECTIONS[slug](scene)
    scene.frame_set(1)
    return scene


def store(slug):
    destination = SCENES / slug / "lectura.blend"
    if destination.exists():
        raise FileExistsError(f"Ya existe la variante de lectura en {destination}.")
    direct(slug)
    bpy.ops.wm.save_as_mainfile(filepath=str(destination), compress=True, relative_remap=False)


if __name__ == "__main__":
    for slug in DIRECTIONS:
        if not (SCENES / slug / "lectura.blend").exists():
            store(slug)
