"""Animated decisions with the same buyer, producer and folded request across shots."""

from math import radians
import bpy
from mathutils import Vector

from actors import Actor, hand, sleeve, oval
from actuacion import child
from direccion import view, wheels, size_at
from escena import LIBRARY, key, stage, selected
from proyeccion import handset
from puesta import block, disk, finish, lens, line, mount, place, prop, set_up, studio, type_line
from showroom import desk


def staged_lens(scene, poses):
    """Maintain the actors' screen direction while pushing closer to the active prop."""
    first, target, width, yaw, tilt = poses[0]
    lens(scene, target, width, yaw, tilt, 58)
    view(scene, poses)
    studio(scene)
    return scene


def speaker(buyer, x, gaze, speech, blinks, lifts, turns):
    """Turn the eyes first, then the face. Only the character asking moves their lips."""
    actor = Actor(buyer, (x, 0.12, 0))
    actor.act(turns, gaze, blinks, speech, lifts)
    stage(
        actor.torso,
        [
            (
                frame,
                (0, 0, 1.135 + height * 0.24),
                (2 + 26 * height, actor.side * height * 43, actor.side * 8),
                1,
            )
            for frame, height in lifts
        ],
    )
    return actor


def in_hand(actor, device, poses, duration, tap=None):
    """Fix the holding fingers to the casing and solve both arms to the wrists."""
    side = actor.side
    handset(device)
    support = mount("Teléfono en mano")
    stage(support, poses)
    place(device, (0, 0, 0), (-10, 2 * side, -side * 153), 0.276, support)
    # Three lenses on the back of P1 identify the face turned to the audience.
    metal, glass = finish("536c88", 0.02), finish("090f20")
    block("Módulo de cámara", (0.355, 0.168, 1.123), (0.68, 0.114, 0.69), metal, device, edge=0.08)
    for x, z in [(0.5, 1.275), (0.233, 1.147), (0.509, 0.986)]:
        disk("Óptica", (x, 0.251, z), 0.127, 0.066, glass, device)
        disk("Luz de lente", (x - 0.028, 0.288, z + 0.033), 0.038, 0.015, metal, device)
    grip = mount("Agarre del celular", (side * 0.204, 0.039, -0.261), parent=support)
    oval("Base del pulgar", (0, 0, 0), (0.141, 0.151, 0.172), actor.skin, grip)
    for index in range(4):
        oval(
            "Dedo sobre la funda",
            (-side * (0.051 + index * 0.013), -0.111, 0.141 - 0.074 * index),
            (0.112, 0.062, 0.047),
            actor.skin,
            grip,
            (0, 8 * side, 7 * side),
        )
    oval(
        "Pulgar en el lateral",
        (-side * 0.069, 0.103, 0.097),
        (0.071, 0.066, 0.15),
        actor.skin,
        grip,
        (4, 27 * -side, -8),
    )
    sleeve(actor, side, grip, duration)
    if tap:
        fingertip = hand("Índice de envío", actor.skin, True, side)
        fingertip.parent = support
        stage(
            fingertip,
            [
                (frame, (side * (-0.453 - extension), 0.137, -0.161), (0, -21, 0 if side > 0 else 180), 0.825)
                for frame, extension in tap
            ],
        )
        sleeve(actor, -side, fingertip, duration)
    else:
        rest = hand("Mano de apoyo", actor.skin, False, side)
        place(rest, (actor.base.location.x - side * 0.461, -0.798, 1.449), (0, 1, -38 if side > 0 else -142), 1)
        sleeve(actor, -side, rest, duration)
    return support


def buyer_opens():
    """The red car comes to rest while the buyer sends the first question."""
    scene, car = set_up("A2", "salon")
    scene.frame_end = 40
    desk()
    buyer = speaker(
        True,
        -0.496,
        [(1, 0.038, -0.05), (10, 0.054, -0.047), (23, 0.069, 0.012), (34, 0.065, 0.036)],
        [(1, 0.24), (13, 0.29), (17, 1.1), (20, 0.43), (24, 1.32), (29, 0.28)],
        [10],
        [(1, 0), (15, 0.024), (24, 0.105), (40, 0.036)],
        [(1, 15, 3, 16), (13, 10, 2, 22), (25, 5, -4, 26), (38, -7, 1, 33)],
    )
    stage(
        car,
        [
            (1, (-0.507, -1.722, 1.312), (0, 0, -27), 0.408),
            (12, (-0.151, -1.722, 1.312), (0, 0, -27), 0.408),
            (25, (-0.047, -1.722, 1.312), (0, 0, -27), 0.408),
        ],
    )
    wheels(car, [(1, 0), (12, 1.00), (25, 1.31)])
    phone = selected("P1")
    in_hand(
        buyer,
        phone,
        [
            (1, (0.274, -0.837, 1.954), (-14, 11, -18), 1),
            (13, (0.311, -0.931, 2.334), (-9, 5, 3), 1),
            (20, (0.355, -0.901, 2.315), (-11, 6, 7), 1),
            (36, (0.246, -0.951, 2.253), (-6, 3, -11), 1),
        ],
        40,
        [(1, 0.192), (12, 0.118), (16, 0), (18, 0), (24, 0.171), (40, 0.233)],
    )
    question = selected("Q1")
    stage(
        question,
        [
            (1, (0.304, -0.893, 2.34), (5, 9, -51), 0.001),
            (16, (0.309, -0.883, 2.41), (2, -19, -54), 0.001),
            (23, (0.669, -0.84, 2.914), (-2, 8, 9), 0.26),
            (29, (0.688, -0.786, 3.151), (0, 5, 9), 0.304),
            (34, (0.731, -0.913, 3.166), (4, -4, -8), 0.31),
            (40, (1.722, -1.136, 3.334), (3, 23, -61), 0.24),
        ],
    )
    return staged_lens(
        scene,
        [
            (1, (-0.298, -1.13, 2.526), 3.27, -14, 12),
            (13, (0.029, -0.82, 2.546), 3.654, -6, 9),
            (25, (0.035, -0.714, 2.489), 3.66, -2, 7),
            (40, (0.179, -0.567, 2.49), 3.54, 5, 5),
        ],
    )


def producer_notice():
    """The same yellow question stops at the producer's phone. The eyes follow its path."""
    scene, phone = set_up("P1", "oficina")
    scene.frame_end = 43
    desk()
    actor = speaker(
        False,
        0.539,
        [(1, 0.067, 0.042), (10, 0.055, -0.024), (18, 0.051, -0.056), (26, 0.055, -0.044), (35, 0.062, 0.035)],
        [(1, 0.23), (21, 0.71), (27, 0.23)],
        [25],
        [(1, 0.033), (14, 0.083), (26, 0.027), (34, 0.091), (43, 0.055)],
        [(1, -3, 1, 32), (14, 8, 2, 22), (21, 13, 0, 26), (35, -6, -3, 31), (43, -4, 0, 20)],
    )
    in_hand(
        actor,
        phone,
        [
            (1, (-0.324, -0.82, 1.863), (-19, -16, 3), 1),
            (13, (-0.39, -0.94, 2.12), (-7, -6, 5), 1),
            (21, (-0.413, -0.95, 2.097), (-5, -9, 4), 1),
            (35, (-0.361, -1.09, 2.203), (-3, -6, 17), 1),
            (43, (-0.351, -1.09, 2.203), (-3, -7, 17), 1),
        ],
        43,
    )
    whatsapp = selected("W1")
    stage(
        whatsapp,
        [
            (1, (-0.42, -1.09, 2.456), (0, 0, -7), 0.001),
            (11, (-0.418, -1.112, 2.418), (0, 0, -7), 0.001),
            (17, (-0.647, -1.149, 2.666), (0, -11, 8), 0.198),
            (25, (-0.629, -1.135, 2.719), (2, -3, -6), 0.18),
            (31, (-0.47, -1.18, 2.563), (6, 11, -14), 0.001),
        ],
    )
    question = selected("Q1")
    stage(
        question,
        [
            (1, (-1.876, -0.85, 3.186), (1, 20, -43), 0.276),
            (7, (-0.76, -0.944, 2.921), (4, 13, -19), 0.28),
            (13, (-0.402, -0.936, 2.201), (4, -11, 67), 0.01),
            (28, (-0.4, -0.933, 2.191), (6, -9, -35), 0.001),
            (37, (-0.718, -1.22, 2.803), (4, -8, 11), 0.377),
            (43, (-0.566, -1.64, 2.85), (5, 2, 6), 0.481),
        ],
    )
    return staged_lens(
        scene,
        [
            (1, (-0.033, -0.657, 2.47), 3.62, -2, 7),
            (14, (0.017, -0.783, 2.463), 3.518, 1, 6),
            (28, (0.012, -0.798, 2.459), 3.467, 2, 7),
            (37, (0.026, -1.053, 2.421), 3.477, 4, 8),
            (43, (-0.088, -1.261, 2.595), 3.197, 6, 5),
        ],
    )


def _follow_paper(scene, root, flight):
    """Scale the original E2 rig as a whole. Keep all of the paper's creases and hinge timing."""
    holder = mount("Impulso de envío")
    root.parent = holder
    stamp = bpy.data.objects["Lacre"]
    paper = bpy.data.objects["Carta · avión"]
    for frame, target, scale in flight:
        scene.frame_set(frame)
        # The crease rig is animated in the local coordinates of the launch assembly.
        point = holder.matrix_world.inverted() @ (stamp if frame < 14 else paper).matrix_world.translation
        key(holder, "scale", frame, (scale,) * 3)
        key(holder, "location", frame, Vector(target) - point * scale)
    return holder


def send_details():
    """The customer chooses the data and launches E2 from the same phone used to ask."""
    bpy.ops.wm.open_mainfile(
        filepath=str(LIBRARY / "escenas/envio/lectura.blend"), load_ui=False, use_scripts=False
    )
    scene = bpy.context.scene
    scene.frame_end = 71
    scene.render.frame_map_old = scene.render.frame_map_new = 100
    scene.render.fps = 25
    scene.camera.data.animation_data_clear()
    scene.camera.data.sensor_fit = "HORIZONTAL"
    desk()
    actor = speaker(
        True,
        -0.731,
        [
            (1, 0.062, -0.05),
            (11, 0.053, -0.036),
            (18, 0.068, 0.01),
            (33, 0.055, 0.014),
            (44, 0.062, 0.004),
            (65, 0.071, 0.036),
        ],
        [(1, 0.21), (24, 0.53), (42, 0.19)],
        [42],
        [(1, 0.024), (13, 0.062), (29, 0.018), (59, 0.07), (71, 0.034)],
        [(1, 15, 2, 31), (13, 10, 3, 30), (29, 4, 1, 36), (54, -6, 0, 41), (71, -4, 1, 52)],
    )
    phone = selected("P1")
    in_hand(
        actor,
        phone,
        [
            (1, (0.057, -0.957, 2.018), (-17, 11, -13), 1),
            (10, (0.026, -0.926, 2.14), (-10, 2, -2), 1),
            (32, (-0.124, -0.876, 2.097), (-14, 3, -9), 1),
            (64, (-0.137, -0.799, 1.915), (-8, 14, -21), 1),
        ],
        71,
        [(1, 0.014), (4, 0), (7, 0), (13, 0.292), (47, 0.267), (71, 0.298)],
    )
    # Once the letter is free, withdraw the emptied envelope above the tabletop.
    size_at(bpy.data.objects["Bandeja de salida"], [(1, 1), (11, 1), (16, 0.388), (20, 0.0001)])
    _follow_paper(
        scene,
        bpy.data.objects["Envío · E2"],
        [
            (1, (0.15, -1.034, 2.175), 0.026),
            (6, (0.497, -1.215, 2.284), 0.268),
            (11, (0.621, -1.306, 2.007), 0.334),
            (16, (0.706, -1.208, 3.041), 0.351),
            (21, (0.722, -1.174, 3.158), 0.438),
            (31, (0.829, -1.111, 3.282), 0.5),
            (40, (1.022, -1.268, 3.131), 0.456),
            (49, (1.239, -1.48, 2.952), 0.382),
            (56, (1.211, -1.572, 2.829), 0.427),
            (61, (1.157, -1.66, 2.684), 0.43),
            (66, (1.59, -1.828, 3.17), 0.452),
            (71, (3.85, -2.1, 3.493), 0.54),
        ],
    )
    staged_lens(
        scene,
        [
            (1, (-0.188, -0.965, 2.426), 3.349, -4, 5),
            (12, (0.058, -0.886, 2.434), 3.81, -7, 8),
            (28, (0.174, -0.751, 2.504), 3.978, -6, 5),
            (48, (0.291, -1.019, 2.44), 3.94, -3, 8),
            (61, (0.486, -1.246, 2.385), 3.766, 2, 5),
            (71, (0.921, -1.803, 2.663), 3.021, 7, 4),
        ],
    )
    scene.camera.data.shift_x = 0.052
    # Preserve the fold poses and reach the handoff framing on the last frame.
    scene.render.frame_map_old = scene.frame_end
    scene.render.frame_map_new = scene.frame_end = 58
    return scene


def local_check(name, points, radius, material, parent):
    """Each check mark grows around its own center within its row."""
    center = sum((Vector(point) for point in points), Vector()) / len(points)
    part = line(name, [Vector(point) - center for point in points], radius, material, parent, smooth=False)
    part.location = center
    return part


def delivered():
    """Match the paper's travel direction with a change to a close-up of the recipient's desk."""
    from respuesta import airplane

    scene, device = set_up("P1", "oficina")
    desk()
    phone = handset(device)
    place(device, (0, -1.439, 1.379), (-90, 0, -13), 0.574)
    plane = airplane(scene, (0, 0, 0), 0.247)
    scene.frame_end = 25
    for curve in plane.animation_data.action.fcurves:
        for point in curve.keyframe_points:
            point.co.x -= 60
            point.handle_left.x -= 60
            point.handle_right.x -= 60
    initial = plane.rotation_euler.copy()
    for frame, position, factor in [
        (1, (-1.135, -1.44, 2.434), 0.40),
        (5, (-0.337, -1.498, 2.041), 0.325),
        (8, (0.067, -1.31, 1.56), 0.14),
        (10, (0.12, -1.247, 1.485), 0.001),
    ]:
        key(plane, "location", frame, position)
        key(plane, "scale", frame, (factor,) * 3)
        key(plane, "rotation_euler", frame, (initial.x, initial.y + radians(frame * 2), initial.z))
    whatsapp = prop("W1", (0, -0.381, 0.626), 0.346, parent=phone)
    size_at(whatsapp, [(1, 0.001), (7, 0.001), (11, 1.04), (15, 1), (25, 1)])
    rows = [(0.027, 0.775), (-0.337, 0.984), (-0.703, 0.646)]
    for index, (height, length) in enumerate(rows):
        begin = 7 + index
        row = block(
            "Línea de la consulta",
            (-0.13, -0.215, height - 0.34),
            (length, 0.04, 0.098),
            finish("f0eee0", 0.4),
            phone,
            edge=0.019,
        )
        size_at(row, [(1, 0.001), (begin, 0.001), (begin + 3, 1)])
        tick = local_check(
            "Recepción doble",
            [(0.53, -0.232, height - 0.37), (0.602, -0.232, height - 0.45), (0.736, -0.232, height - 0.261)],
            0.042,
            finish("2deb8f", 0.46),
            phone,
        )
        size_at(tick, [(1, 0.001), (begin + 1, 0.001), (begin + 4, 1)])
    actor = Actor(False, (0.872, 0.023, 0))
    wrist = hand("Mano que recibe", actor.skin, True, -1)
    stage(
        wrist,
        [
            (1, (0.997, -0.883, 1.503), (0, 2, -135), 0.971),
            (11, (0.936, -0.922, 1.552), (0, 6, -139), 0.971),
            (21, (0.748, -1.023, 1.559), (0, 5, -141), 0.971),
            (25, (0.729, -1.03, 1.477), (0, -1, -141), 0.971),
        ],
    )
    sleeve(actor, 1, wrist, 25)
    other = hand("Mano en la mesa", actor.skin)
    place(other, (-0.843, -0.63, 1.451), (0, 0, -43))
    sleeve(actor, -1, other, 25)
    return staged_lens(
        scene,
        [
            (1, (-0.174, -1.334, 1.568), 2.787, -11, 58),
            (10, (-0.074, -1.401, 1.52), 2.616, -7, 64),
            (25, (0.009, -1.48, 1.427), 2.432, 2, 67),
        ],
    )


def _hands_at_counter(buyer, advisor, message):
    """Carry the request on the same axis as the buyer's pointing hand."""
    index = hand("Indicación de la persona de verde", buyer.skin, True)
    stage(
        index,
        [
            (1, (-0.67, -0.997, 1.457), (1, 3, -29), 1),
            (9, (-0.489, -1.207, 1.702), (-12, 9, -59), 1),
            (16, (-0.488, -1.222, 1.757), (-9, 15, -59), 1),
            (27, (-0.424, -1.128, 1.978), (-11, -17, -37), 1),
            (35, (-0.454, -1.087, 1.871), (-17, -3, -39), 1),
            (52, (-0.704, -1.104, 1.46), (-2, 0, -27), 1),
        ],
    )
    support = hand("Apoyo del comprador", buyer.skin)
    place(support, (-1.637, -0.944, 1.448), (-2, 1, -32))
    receive = hand("Palma que recibe la consulta", advisor.skin, False, -1)
    stage(
        receive,
        [
            (1, (0.67, -1.009, 1.459), (0, 1, -155), 1),
            (18, (0.625, -1.052, 1.524), (15, 0, -151), 1),
            (30, (0.52, -1.098, 1.811), (139, 0, -153), 1),
            (41, (0.498, -1.039, 1.711), (164, 0, -151), 1),
            (51, (0.483, -1.042, 1.809), (169, 1, -143), 1),
            (59, (0.306, -1.119, 1.945), (156, 2, -127), 1),
        ],
    )
    free = hand("Apoyo del productor", advisor.skin, False, -1)
    place(free, (1.692, -0.95, 1.458), (3, 2, -126))
    for owner, side, wrist in [
        (buyer, 1, index),
        (buyer, -1, support),
        (advisor, -1, receive),
        (advisor, 1, free),
    ]:
        sleeve(owner, side, wrist, 59)
    stage(
        message,
        [
            (1, (0.434, -1.144, 1.909), (5, -12, 1), 0.0001),
            (26, (0.367, -1.19, 1.89), (9, 3, -7), 0.0001),
            (35, (0.36, -1.215, 2.124), (4, -9, 14), 0.249),
            (44, (0.386, -1.231, 2.02), (7, -4, -8), 0.282),
            (50, (0.341, -1.235, 2.112), (6, 6, -11), 0.336),
            (55, (0.259, -1.417, 2.216), (11, -9, -35), 0.369),
            (59, (0.065, -2.389, 2.324), (1, 6, 1), 0.611),
        ],
    )


def spoken_question():
    """The buyer's mouth, gaze and hand identify the origin before the question crosses to the producer."""
    scene, car = set_up("A2", "oficina")
    scene.frame_end = 59
    desk()
    place(car, (-0.414, -1.758, 1.31), (0, 0, -23), 0.255)
    buyer = speaker(
        True,
        -1.096,
        [
            (1, 0.033, -0.05),
            (10, 0.052, -0.044),
            (14, 0.079, 0.021),
            (37, 0.059, 0.017),
            (40, 0.056, -0.031),
            (58, 0.04, -0.02),
        ],
        [
            (1, 0.21),
            (7, 0.441),
            (10, 1.64),
            (15, 0.44),
            (19, 1.41),
            (22, 0.346),
            (26, 1.36),
            (29, 0.25),
            (33, 0.81),
            (35, 0.17),
        ],
        [37],
        [(1, 0), (9, 0.084), (19, 0.052), (24, 0.101), (32, 0.046), (47, 0.015)],
        [(1, 12, 0, 19), (9, 9, 1, 23), (17, -4, -3, 37), (31, -6, 3, 42), (41, 5, 1, 35), (55, 8, -3, 32)],
    )
    advisor = speaker(
        False,
        1.075,
        [(1, 0.031, -0.035), (11, 0.052, 0.038), (29, 0.06, 0.027), (38, 0.048, -0.052), (51, 0.047, -0.046)],
        [(1, 0.192), (38, 0.21), (44, 0.39), (49, 0.14)],
        [9, 43],
        [(1, 0), (12, 0.061), (24, 0.013), (36, 0.081), (48, 0.025), (57, 0.086)],
        [
            (1, 9, 0, 18),
            (15, -1, 3, 33),
            (31, -6, 0, 38),
            (41, 8, -1, 25),
            (45, 16, -2, 22),
            (51, 7, 0, 23),
            (59, 1, 1, 21),
        ],
    )
    envelope = selected("E2")
    _hands_at_counter(buyer, advisor, envelope)
    question = selected("Q1")
    stage(
        question,
        [
            (1, (-0.365, -0.719, 2.279), (7, 26, -59), 0.0001),
            (10, (-0.339, -0.723, 2.332), (7, 26, -58), 0.0001),
            (15, (-0.219, -0.815, 2.519), (6, 5, 16), 0.143),
            (21, (-0.108, -0.86, 2.752), (0, -6, 19), 0.194),
            (25, (-0.057, -0.889, 2.922), (3, 3, -13), 0.212),
            (31, (0.017, -0.947, 2.979), (6, 8, -17), 0.223),
            (37, (0.107, -1.13, 2.716), (7, -7, -5), 0.177),
            (44, (0.399, -1.188, 2.123), (4, 42, 34), 0.038),
            (46, (0.394, -1.192, 2.082), (4, 61, 58), 0.0001),
        ],
    )
    return staged_lens(
        scene,
        [
            (1, (-0.092, -0.422, 2.191), 4.34, -10, 11),
            (11, (-0.169, -0.603, 2.242), 4.47, -6, 10),
            (22, (-0.137, -0.49, 2.487), 4.601, -4, 9),
            (35, (0.093, -0.58, 2.541), 4.575, 1, 8),
            (47, (0.278, -0.716, 2.354), 4.12, 4, 7),
            (59, (0.149, -1.216, 2.378), 3.33, 9, 4),
        ],
    )


def receipt():
    """Match cut on E2's wax seal, then reveal the same question in B3's hand."""
    from actions import invite

    scene = invite()
    letter = bpy.data.objects["Envío · E2"]
    letter.animation_data_clear()
    stage(
        letter,
        [
            (1, (0.084, -2.151, 2.339), (3, 8, 9), 0.897),
            (8, (0.903, -1.427, 2.163), (12, -8, -17), 0.655),
            (16, (1.173, -0.789, 2.173), (3, -5, -24), 0.509),
            (21, (1.119, -0.819, 2.106), (2, -7, -18), 0.488),
            (32, (1.041, -0.895, 2.101), (2, 4, -5), 0.436),
            (44, (1.071, -0.912, 2.116), (0, 3, -9), 0.454),
        ],
    )
    sign = selected("Q1")
    stage(
        sign,
        [
            (1, (1.11, -0.89, 2.2), (2, 16, -16), 0.0001),
            (19, (1.11, -0.89, 2.2), (2, 16, -16), 0.0001),
            (25, (1.124, -0.868, 2.936), (-12, -8, 8), 0.247),
            (32, (1.006, -0.715, 3.204), (-3, 5, -4), 0.332),
            (40, (1.017, -0.676, 3.227), (2, -4, -12), 0.327),
            (44, (1.002, -0.643, 3.299), (0, -7, -11), 0.33),
        ],
    )
    return staged_lens(
        scene,
        [
            (1, (0.049, -0.76, 2.311), 4.047, 10, 5),
            (10, (0.16, -0.48, 2.368), 5.245, 4, 5),
            (24, (0.003, -0.35, 2.462), 5.749, 1, 6),
            (44, (0.05, -0.337, 2.398), 5.322, -3, 4),
        ],
    )


def request_with_details():
    """Show the original message again with the customer's details."""
    from publishing import buyer_request
    from direccion import show

    scene = buyer_request()
    screen = child(bpy.data.objects["Reproducción · P1"], "Teléfono")
    chalk = finish("fff8de", 0.72)
    mint = finish("42ffbb", 0.54)
    for part in scene.objects:
        if part.name.startswith("Mensaje recibido"):
            part.animation_data_clear()
            part.hide_render = True
    for index, (word, width) in enumerate([("MARCA", 0.574), ("MODELO", 0.682), ("AÑO", 0.364)]):
        height = -0.418 - 0.244 * index
        entry = type_line(
            word, (-0.509 + width / 2, -0.238, height), width, chalk, screen, "anton", 0.005, 0.001
        )
        entry.name = "Campo confirmado " + word
        tick = local_check(
            "Dato enviado",
            [(0.329, -0.239, height - 0.009), (0.382, -0.239, height - 0.062), (0.499, -0.239, height + 0.063)],
            0.023,
            mint,
            screen,
        )
        appear = 2 + index * 2
        show(entry, appear)
        size_at(entry, [(1, 0.001), (appear, 0.04), (appear + 3, 1)])
        show(tick, appear + 2)
        size_at(tick, [(1, 0.001), (appear + 2, 0.02), (appear + 5, 1)])
    plane = bpy.data.objects["Bisagras · avión de papel"]
    for curve in plane.animation_data.action.fcurves:
        if curve.data_path == "location" and curve.array_index == 2:
            for point in curve.keyframe_points:
                if point.co.x <= 22:
                    point.co.y -= 0.352
            curve.update()
    return scene


EXCHANGES = {
    "consulta-completa": request_with_details,
    "cliente-auto": buyer_opens,
    "aviso-asesor": producer_notice,
    "envio-cliente": send_details,
    "llegada-datos": delivered,
    "pregunta-cliente": spoken_question,
    "recepcion-b3": receipt,
}
