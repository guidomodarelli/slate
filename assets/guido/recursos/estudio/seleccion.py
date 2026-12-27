"""The car responds to the remote. The pencil draws every check in contact with its sheet."""

import bpy
from mathutils import Vector
from math import radians
from consulta import question, details
from puesta import finish
from escena import key
from direccion import obj, relative, size_at, view, show, wheels


def unlock():
    scene = question()
    scene.frame_end = 142
    remote = obj("Llave del auto · L2")
    car = obj("Coupé · granate")
    relative(
        car,
        [
            (1, (-0.33, 0.23, 0), (0, 0, -38), 1),
            (35, (-0.23, 0.109, 0), (0, 0, -21), 1),
            (75, (-0.143, 0.083, 0), (0, 0, -3), 1),
            (83, (-0.136, 0.082, 0), (0, 0, -2), 1),
            (116, (0.004, -0.054, 0), (0, 0, 9), 1),
            (142, (0.21, -0.212, 0), (0, 0, 16), 1),
        ],
    )
    wheels(car, [(1, -0.34), (75, 0), (85, 0), (142, 0.472)])
    relative(
        remote,
        [
            (1, (2.477, -0.418, -0.013), (26, 42, -32), 1.449),
            (11, (1.417, -0.407, 0.055), (-6, 8, 6), 1.25),
            (27, (0.446, -0.023, 0.153), (4, -3, -15), 1.046),
            (54, (0.157, -0.104, 0.21), (-4, -5, -5), 0.938),
            (72, (0.092, 0.035, -0.315), (-5, 1, 5), 0.953),
            (81, (0.164, 0.122, -0.24), (-7, 6, -2), 0.984),
            (84, (0.218, 0.164, -0.213), (-13, 7, -2), 0.956),
            (91, (0.127, 0.036, -0.193), (-6, 0, 4), 0.92),
            (105, (-2.317, 0.611, -2.25), (1, -43, 19), 0.47),
            (142, (-3, 0.7, -7), (1, -43, 19), 0.3),
        ],
    )
    title = obj("Pregunta del comprador")
    relative(
        title,
        [
            (1, (0, 0, -0.38), (0, 0, -19), 0.275),
            (9, (0, 0, -0.166), (0, 0, 3), 1.015),
            (20, (0, 0, -0.083), (0, 0, 0), 1),
            (57, (0, 0, -0.105), (0, 0, 0), 1),
            (65, (0, 0.45, 0.02), (-63, 0, 4), 0.0001),
        ],
    )
    for part in title.children_recursive:
        show(part, 1, 64)
    for index, arc in enumerate(obj("Pulso del control").children):
        start = 71 + index * 4
        size_at(arc, [(1, 0), (start, 0), (start + 4, 1), (start + 9, 1.15), (start + 13, 0)])
        show(arc, start, start + 12)
    # Just the headlamps acknowledge the remote, without a reflective finish on the body.
    for side in (-1, 1):
        lamp = bpy.data.lights.new("Haz sobre el piso", type="SPOT")
        lamp.color = (1, 0.733, 0.357)
        lamp.spot_size = radians(64)
        lamp.spot_blend = 0.82
        lamp.shadow_soft_size = 0.061
        beam = bpy.data.objects.new("Señal de desbloqueo", lamp)
        scene.collection.objects.link(beam)
        beam.parent = car
        beam.location = (2.352, side * 0.664, 0.741)
        beam.rotation_euler = Vector((0.177, side * 0.029, -0.866)).to_track_quat("-Z", "Y").to_euler()
        for frame, energy in [(1, 0), (81, 0), (84, 29), (87, 19), (91, 33), (99, 0)]:
            key(lamp, "energy", frame, energy)
    for part in car.children_recursive:
        if part.name.startswith(("Óptica · base", "Luz de giro")):
            part.data.materials[0] = finish("ffb228", 0.6)
            shader = part.active_material.node_tree.nodes.get("Principled BSDF")
            for frame, level in [(1, 0), (81, 0), (83, 3.4), (87, 1.2), (90, 3.6), (97, 0)]:
                key(shader.inputs["Emission Strength"], "default_value", frame, level)
                key(
                    shader.inputs["Base Color"],
                    "default_value",
                    frame,
                    (0.015, 0.018, 0.021, 1) if level == 0 else (1, 0.45, 0.05, 1),
                )
    for part in bpy.context.scene.objects:
        if part.name.startswith("Led frontal") or part.name == "Luz de apertura":
            material = part.active_material
            shader = material.node_tree.nodes.get("Principled BSDF")
            for frame, intensity in ((1, 0.01), (81, 0.02), (83, 2.68), (87, 0.55), (90, 1.85), (96, 0.82)):
                key(shader.inputs["Emission Strength"], "default_value", frame, intensity)
        if part.name.startswith("Botón") and part.location.z < 0:
            base = part.location.copy()
            for frame, travel in [(77, 0), (82, 0.045), (86, 0)]:
                key(part, "location", frame, base + Vector((0, travel, 0)))
    view(
        scene,
        [
            (1, (0.216, -0.73, 1.62), 7.866, -8, 9),
            (11, (0.119, -0.612, 1.39), 7.45, -5, 11),
            (36, (0.057, -0.36, 1.4), 7.021, 3, 12),
            (61, (0.054, -0.47, 1.4), 7.1, 7, 11),
            (78, (0.044, -1.16, 0.71), 6.74, 7, 15),
            (87, (0.137, -1, 0.739), 6.813, 3, 16),
            (112, (0.216, -0.28, 1.281), 6.99, -7, 12),
            (142, (0.426, -0.39, 1.3), 6.96, -16, 7),
        ],
    )
    return scene


def choose():
    scene = details()
    scene.frame_end = 113
    envelope = obj("Envío · E2")
    holder = obj("Respuesta del productor")
    pencil = obj("Lápiz del productor")
    relative(
        envelope,
        [
            (1, (0, 0.124, -0.48), (-17, 22, -31), 0.85),
            (20, (0.22, 0.056, 0.025), (1, 9, 7), 1),
            (47, (0.036, 0.21, 0.032), (-3, 5, -7), 0.98),
            (89, (0, 0, 0), (0, 0, 0), 1),
            (106, (-0.065, -0.113, 0.067), (2, -2, 4), 1.015),
            (113, (-0.114, -0.351, 0.189), (4, -3, 6), 1.083),
        ],
    )
    for frame, exposed, offset in [(1, 0.143, -0.201), (14, 0.256, -0.106), (33, 1, 0.064), (40, 1, 0)]:
        key(holder, "location", frame, (0, -0.019, 0.345 + offset))
        key(holder, "scale", frame, (1, 1, exposed))
    for index, word in enumerate(["MARCA", "MODELO", "AÑO"]):
        start = (63, 75, 88)[index]
        label = obj(word)
        size_at(label, [(1, 0), (start - 4, 0.001), (start + 1, 1.055), (start + 5, 1)])
        show(label, start - 3)
        check = obj("Dato elegido" + ("" if index == 0 else f".{index:03d}"))
        stroke = check.data
        points = [Vector(point.co[:3]) for point in stroke.splines[0].points]
        lengths = [0]
        for previous, current in zip(points, points[1:]):
            lengths.append(lengths[-1] + (current - previous).length)
        for frame, value in [
            (1, 0),
            (start, 0),
            (start + 2, lengths[1] / lengths[-1]),
            (start + 4, lengths[2] / lengths[-1]),
            (start + 6, 1),
        ]:
            key(stroke, "bevel_factor_end", frame, value)
        show(check, start + 1)
        for offset, position in zip((0, 2, 4, 6), points):
            key(pencil, "location", start + offset, position + Vector((0, -0.041, 0)))
        for offset, angle in [(0, 34), (2, 38), (6, 41)]:
            key(pencil, "rotation_euler", start + offset, (radians(19), radians(angle), radians(-13)))
        if index < 2:
            key(pencil, "location", start + 9, points[-1] + Vector((-0.044, -0.251, -0.16)))
    for frame, location in [
        (1, (2.065, -0.712, 3.81)),
        (25, (1.973, -0.6, 2.367)),
        (37, (0.724, -0.151, 2.01)),
        (46, (-0.936, -0.195, 2.058)),
        (54, (0.199, -0.19, 2.051)),
        (59, (0.569, -0.32, 1.92)),
        (101, (1.11, -0.247, 1.019)),
        (113, (2.66, -0.733, 1.598)),
    ]:
        key(pencil, "location", frame, location)
    for frame, angle in [(1, 77), (28, 34), (41, 40), (51, 32), (102, 42), (113, 58)]:
        key(pencil, "rotation_euler", frame, (radians(18), radians(angle), radians(-11)))
    for frame, amount in [(1, 0.001), (34, 0.46), (43, 0.43), (55, 0.76), (62, 0.76), (104, 0.76), (113, 0.48)]:
        key(pencil, "scale", frame, (amount,) * 3)
    view(
        scene,
        [
            (1, (0, -0.22, 0.825), 6.776, 13, 9),
            (22, (0.106, -0.169, 1.18), 6.464, 5, 4),
            (48, (0.139, -0.079, 1.779), 6.51, -8, 8),
            (60, (0.042, -0.109, 1.47), 6.108, -6, 6),
            (81, (0.067, -0.228, 1.445), 5.666, 1, 5),
            (100, (0.075, -0.15, 1.35), 5.92, 7, 6),
            (113, (-0.11, -0.117, 1.615), 6.35, 8, 5),
        ],
    )
    return scene
