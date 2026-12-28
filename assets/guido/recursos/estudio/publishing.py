"""B3 builds a script, prepares a social post, steps aside, and receives a buyer's request."""

from mathutils import Vector
from puesta import mount, finish, block, disk, line, type_line, prism, prop, lens, set_up, studio, child, arm
from escena import stage, key
from direccion import obj, view, size_at, relative, show, wheels
from actuacion import performance, pose
from consulta import FIELD_SIZES, details, field_height, field_stroke, hide_separators
from proyeccion import handset, film
from respuesta import enquiry
from actors import hand, oval


def robot_arm(actor, side, frames):
    shoulder = "Hombro derecho" if side < 0 else "Hombro izquierdo"
    suffix = "" if side < 0 else ".001"
    for frame, point, angles in frames:
        arm(actor, side, point, angles)
        for name in (shoulder, "Codo" + suffix, "Muñeca" + suffix):
            child(actor, name).keyframe_insert(data_path="rotation_euler", frame=frame)


def left_anchored(name, parent, point, width, thickness, material, start, end):
    """Reveal a physical stroke from left to right without moving its leading margin."""
    stroke = block(name, point, (width, 0.016, thickness), material, parent, edge=min(0.007, thickness / 3))
    x, y, z = point
    for frame, amount in [(1, 0.0001), (start, 0.0001), (end, 1)]:
        key(stroke, "scale", frame, (amount, 1, 1))
        key(stroke, "location", frame, (x + amount * width / 2, y, z))
    show(stroke, start + 1)
    return stroke


def reading():
    """Replace each field with two lines of the script while keeping its check mark."""
    scene = details()
    scene.frame_end = 38
    envelope = obj("Envío · E2")
    holder = obj("Respuesta del productor")
    pencil = obj("Lápiz del productor")
    hide_separators(scene)
    stage(
        pencil,
        [(1, (2.66, -0.733, 1.598), (18, 58, -11), 0.48), (6, (3.29, -0.21, 2.6), (24, 55, 13), 0.001)],
    )
    stage(
        envelope,
        [
            (1, (-0.349, -0.351, 0.548), (0, -6, 16), 1.359),
            (8, (0.657, -0.382, 0.716), (0, -6, -2), 1.058),
            (15, (1.087, -0.26, 0.765), (-3, -3, -9), 0.919),
            (24, (1.097, -0.356, 0.725), (1, 1, -11), 0.922),
            (32, (1.082, -0.399, 0.744), (1, 3, -12), 0.94),
            (38, (1.071, -0.433, 0.706), (2, 3, -11), 0.946),
        ],
    )
    actor = prop("B3", (-1.317, 0.1, 0))
    stage(
        actor,
        [
            (1, (-4.337, 0.362, 0.32), (1, 1, 28), 0.665),
            (11, (-1.557, -0.479, 0.185), (1, 1, 9), 0.721),
            (20, (-1.505, -0.521, 0.162), (5, 4, 12), 0.724),
            (27, (-1.526, -0.598, 0.133), (8, 4, 13), 0.712),
            (38, (-1.668, -0.656, 0.161), (1, 1, 11), 0.753),
        ],
    )
    performance(
        actor,
        [
            (1, 0.134, 0.062),
            (10, 0.105, 0.051),
            (15, 0.116, 0.033),
            (21, 0.103, -0.017),
            (27, 0.117, -0.092),
            (32, 0.052, -0.081),
            (38, 0.061, -0.103),
        ],
        [9, 31],
        [(1, 0.023), (11, 0.069), (18, 0.004), (32, 0.058)],
    )
    pose(
        child(actor, "Cabeza"),
        [
            (1, (-5, 7, 12)),
            (10, (-6, 4, 14)),
            (16, (1, 2, 9)),
            (23, (7, 0, 11)),
            (29, (12, 4, 13)),
            (38, (7, -3, 12)),
        ],
    )
    robot_arm(
        actor,
        1,
        [
            (1, (1.33, -0.559, 1.737), (32, 15, 11)),
            (10, (1.589, -0.436, 2.59), (49, 46, 12)),
            (15, (1.633, -0.402, 2.552), (44, 68, 7)),
            (21, (1.721, -0.471, 2.043), (50, 75, 9)),
            (27, (1.732, -0.422, 1.609), (79, 87, 21)),
            (33, (1.662, -0.462, 1.486), (90, 61, 27)),
            (38, (1.534, -0.57, 1.456), (83, 45, 20)),
        ],
    )
    child(actor, "Guante · palma.001").name = "Palma de lectura"
    robot_arm(
        actor,
        -1,
        [
            (1, (-1.24, -0.47, 1.056), (165, -12, 2)),
            (15, (-1.344, -0.44, 1.117), (118, -19, 13)),
            (28, (-1.101, -0.639, 1.143), (84, -21, 22)),
            (38, (-1.069, -0.959, 1.687), (84, -4, 25)),
        ],
    )
    blue = finish("1a3560", 0.095)
    teal = finish("00806e", 0.09)
    for index, word in enumerate(FIELD_SIZES):
        start = 11 + index * 6
        label = obj(word)
        z = field_height(index)
        underline = field_stroke(holder, index, reverse=False)
        for frame, amount in [(1, 1), (start, 1), (start + 4, 0)]:
            key(underline.data, "bevel_factor_end", frame, amount)
        size_at(label, [(1, 1), (start, 1), (start + 4, 0)])
        show(label, 1, start + 4)
        for row, width in enumerate([(1.292, 1.07), (0.809, 1.39), (1.166, 0.764)][index]):
            left_anchored(
                "Guion en proceso",
                holder,
                (-0.926, -0.158, z + 0.073 - 0.157 * row),
                width,
                0.067,
                teal if row == 0 and index == 0 else blue,
                start + 2 + row,
                start + 8 + row,
            )
    ribbon = mount("El guion pasa al montaje")
    film(
        "Salida al montaje",
        ribbon,
        lambda ratio: (-3.12 + 6.24 * ratio, -1.68 - 0.581 * ratio, 0.51 + 0.47 * ratio**2),
        lambda ratio: 0.336 + 0.077 * ratio,
        (0, -1, 0),
        "1e5087",
        22,
    )
    stage(
        ribbon,
        [
            (1, (-4.5, 0, -1), (0, 0, 0), 0.001),
            (29, (-3.72, 0, -0.29), (0, 3, 2), 0.035),
            (35, (-1.62, 0, -0.11), (0, 9, 0), 0.79),
            (38, (0, 0, -0.061), (0, 4, 0), 1),
        ],
    )
    view(
        scene,
        [
            (1, (-0.11, -0.117, 1.615), 6.35, 8, 5),
            (12, (-0.146, -0.23, 2.01), 6.699, -3, 6),
            (24, (-0.133, -0.379, 2.025), 6.672, -5, 4),
            (33, (-0.132, -0.313, 1.921), 6.687, -5, 3),
            (38, (-0.131, -0.371, 1.806), 6.736, -4, 7),
        ],
    )
    studio(scene)
    return scene


def play_button(parent, point, material):
    return prism(
        "Reproducir el post",
        [(-0.085, -0.108), (0.119, 0), (-0.085, 0.108)],
        0.029,
        material,
        point,
        parent,
        edge=0.009,
    )


def post():
    """Reveal the caption below the player before entering the example video."""
    scene, phone = set_up("P1", "edicion")
    scene.frame_end = 37
    screen = handset(phone)
    gold = finish("ffbf29", 0.74)
    chalk = finish("fff3d9", 0.67)
    stage(
        phone,
        [
            (1, (0.429, 0.508, 2.431), (4, 11, -9), 1.247),
            (6, (0.012, -0.036, 2.412), (-4, -3, -6), 1.562),
            (19, (-0.039, -0.113, 2.39), (-7, -6, 5), 1.616),
            (30, (-0.031, -0.104, 2.361), (-4, 1, 13), 1.604),
            (37, (0.024, -0.079, 2.401), (2, 4, 17), 1.634),
        ],
    )
    # The same 3D coupé runs to the end of the playback line. The caption is physically below it.
    clip = mount("Contenido del post", parent=screen)
    car = prop("A2", (0, 0, 0), parent=clip)
    stage(
        car,
        [
            (1, (-1.334, -0.602, 0.374), (0, 0, -19), 0.28),
            (8, (-0.038, -0.522, 0.377), (18, 0, -18), 0.246),
            (21, (0.016, -0.527, 0.382), (21, 0, -25), 0.237),
            (32, (0.027, -0.525, 0.389), (17, 0, -30), 0.231),
        ],
    )
    wheels(car, [(1, 0), (9, 5.92), (32, 6.56)])
    play = play_button(screen, (0, -0.244, 0.075), gold)
    size_at(play, [(1, 0.21), (7, 1.039), (12, 1), (31, 1), (37, 2.77)])
    block("Duración del reel", (0, -0.22, -0.151), (1.10, 0.016, 0.024), finish("52728f"), clip, edge=0.006)
    left_anchored("Posición del reel", clip, (-0.55, -0.239, -0.151), 1.09, 0.024, gold, 1, 29)
    disk("Control de la posición", (-0.55, -0.258, -0.151), 0.041, 0.019, gold, clip)
    key(obj("Control de la posición"), "location", 1, (-0.55, -0.258, -0.151))
    key(obj("Control de la posición"), "location", 29, (0.54, -0.258, -0.151))
    text = mount("Pie de la publicación", parent=screen)
    for label, z, width, start in [("¿Retirás", -0.438, 1.136, 3), ("un usado?", -0.768, 1.206, 7)]:
        letters = type_line(label, (-0.008, -0.233, z), width, chalk, text, depth=0.006, edge=0.001)
        size_at(letters, [(1, 0), (start, 0.03), (start + 4, 1.012), (start + 6, 1)])
        show(letters, start + 1)
    caret = block(
        "Cursor de escritura", (-0.526, -0.257, -0.436), (0.026, 0.021, 0.217), gold, text, edge=0.005
    )
    for frame, x, z in [
        (1, -0.54, -0.436),
        (3, -0.54, -0.436),
        (7, 0.594, -0.436),
        (8, -0.572, -0.757),
        (12, 0.632, -0.757),
        (28, 0.632, -0.757),
    ]:
        key(caret, "location", frame, (x, -0.257, z))
    show(caret, 12, 24)
    for root in (clip, text):
        size_at(root, [(1, 1), (31, 1), (37, 0.001)])
    lens(scene, (0, 0, 2.39), 4.5, 4, 4, 60)
    view(
        scene,
        [
            (1, (0.106, -0.235, 2.412), 5.926, -12, 5),
            (8, (0.074, -0.26, 2.315), 4.58, -6, 5),
            (22, (0.084, -0.243, 2.213), 4.483, 3, 4),
            (31, (0.068, -0.178, 2.307), 4.439, 8, 6),
            (37, (0.011, -0.11, 2.376), 4.055, 11, 8),
        ],
    )
    studio(scene)
    return scene


def another():
    """Move a second film into the phone while both hands stay visibly free."""
    scene, actor = set_up("B3", "edicion")
    scene.frame_end = 58
    phone = prop("P1", (1.78, 0.077, 2.153), 1.281, (1, 7, -16))
    screen = handset(phone)
    stage(
        actor,
        [
            (1, (-0.151, 0.116, 0.085), (0, 2, 1), 1.048),
            (9, (-0.548, 0.422, 0.136), (-5, -4, 2), 0.958),
            (21, (-1.084, 0.678, 0.194), (-3, 1, 9), 0.874),
            (33, (-1.896, 0.709, 0.313), (3, 6, 23), 0.826),
            (49, (-3.037, 0.868, 0.379), (1, 2, 30), 0.755),
            (58, (-4.804, 0.983, 0.216), (0, 1, 42), 0.743),
        ],
    )
    performance(
        actor,
        [
            (1, -0.126, -0.084),
            (9, -0.113, -0.074),
            (21, -0.043, -0.111),
            (27, 0.074, -0.094),
            (34, 0.129, -0.058),
            (45, 0.11, 0.005),
        ],
        [7, 32],
        [(1, -0.014), (9, 0.078), (27, 0.035), (38, 0.075)],
    )
    pose(
        child(actor, "Cabeza"),
        [
            (1, (13, -6, -16)),
            (9, (8, -9, -13)),
            (22, (13, 3, -6)),
            (32, (10, 8, 8)),
            (40, (-1, 1, 14)),
            (54, (-4, 3, 17)),
        ],
    )
    for side in (-1, 1):
        lag = 0 if side < 0 else 3
        robot_arm(
            actor,
            side,
            [
                (1, (side * 1.174, -0.826, 1.434), (113, side * 12, side * 13)),
                (6 + lag, (side * 1.421, -0.683, 1.802), (71, side * 7, side * 13)),
                (14 + lag, (side * 1.692, -0.426, 2.404), (10, side * 11, side * 5)),
                (26 + lag, (side * 1.596, -0.43, 2.556), (10, side * 9, side * 7)),
                (39 + lag, (side * 1.548, -0.412, 2.415), (21, side * 17, side * 8)),
                (55, (side * 1.507, -0.362, 1.86), (39, side * 20, side * 13)),
            ],
        )
        if side == 1:
            child(actor, "Guante · palma.001").name = "Palma en reposo"
    stage(
        phone,
        [
            (1, (3.466, 1.817, 2.23), (1, 3, -56), 0.734),
            (15, (2.409, 0.789, 2.064), (-6, -9, -34), 1.16),
            (30, (1.572, 0.215, 2.099), (-7, -7, -21), 1.26),
            (44, (0.819, 0.151, 2.274), (-4, 3, -12), 1.392),
            (58, (0.353, -0.07, 2.256), (-2, 5, -6), 1.553),
        ],
    )
    disk("Lente del celular", (0, -0.225, 1.281), 0.041, 0.011, finish("293749"), screen)
    # One travelling strip carries the next video in front of the open palms, then into the phone.
    from film_track import next_run

    next_run(scene, screen, phone)
    gold = finish("ffca34", 0.6)
    bar = mount("Control de publicación", parent=screen)
    block("Guía de salida", (0, -0.221, -0.152), (1.117, 0.019, 0.038), finish("395881"), bar, edge=0.009)
    left_anchored("Segundo envío", bar, (-0.558, -0.239, -0.152), 1.117, 0.038, gold, 31, 48)
    button = play_button(bar, (0, -0.242, 0.132), gold)
    size_at(button, [(1, 0.001), (34, 0.001), (42, 1), (48, 1)])
    check = line(
        "Confirmación del envío",
        [(-0.208, -0.232, -0.597), (-0.082, -0.232, -0.732), (0.193, -0.232, -0.391)],
        0.036,
        finish("58ffc4", 0.52),
        bar,
        smooth=False,
    )
    show(check, 46)
    for frame, extent in [(45, 0), (48, 0.326), (52, 1)]:
        key(check.data, "bevel_factor_end", frame, extent)
    size_at(bar, [(1, 1), (53, 1), (58, 0.001)])
    lens(scene, (0, 0, 2.067), 6.1, 0, 5, 60)
    view(
        scene,
        [
            (1, (-0.064, -0.176, 2.119), 6.163, 4, 6),
            (14, (-0.408, -0.278, 2.022), 6.704, 2, 7),
            (24, (-0.22, -0.295, 1.904), 6.869, -6, 8),
            (34, (-0.136, -0.367, 1.844), 6.661, -9, 8),
            (46, (0.234, -0.277, 2.188), 5.49, -7, 5),
            (58, (0.109, -0.268, 2.292), 4.967, -4, 4),
        ],
    )
    studio(scene)
    return scene


def buyer_request():
    """Follow the tap on the car through to delivery of the buyer’s question."""
    scene = enquiry()
    scene.frame_end = 45
    plane = obj("Bisagras · avión de papel")
    phone = obj("Reproducción · P1")
    screen = child(phone, "Teléfono")
    mark = obj("WhatsApp · Esmalte")
    car = obj("Coupé · granate")
    for curve in plane.animation_data.action.fcurves:
        for point in curve.keyframe_points:
            point.co.x -= 56
            point.handle_left.x -= 56
            point.handle_right.x -= 56
    for part in plane.children:
        part.animation_data_clear()
        part.hide_render = False
    for part in scene.objects:
        if part.name.startswith("Trayectoria del papel"):
            part.hide_render = True
    stage(
        phone,
        [
            (1, (0.353, -0.07, 2.256), (-2, 5, -6), 1.553),
            (9, (0.365, -0.037, 2.251), (-1, 4, -3), 1.526),
            (15, (0.501, 0.014, 2.242), (-4, 5, -5), 1.488),
            (25, (0.662, 0.044, 2.26), (-7, 8, -11), 1.476),
            (35, (0.627, 0.037, 2.315), (-8, 7, -9), 1.522),
            (45, (0.395, -0.065, 2.367), (-6, 4, -6), 1.563),
        ],
    )
    stage(
        car,
        [
            (1, (0, -0.435, 0.499), (14, 0, -17), 0.228),
            (7, (0, -0.435, 0.499), (14, 0, -17), 0.228),
            (10, (0, -0.391, 0.501), (8, 0, -13), 0.185),
            (15, (0, -0.482, 0.524), (15, -2, -20), 0.242),
            (20, (0, -0.444, 0.539), (16, 0, -20), 0.221),
            (45, (0, -0.461, 0.541), (16, 0, -20), 0.221),
        ],
    )
    # Hold the index against the actual projected door instead of drawing a cursor on top.
    touch = hand("Mano del espectador", finish("ec9e72", 0.066), True, mirror=-1)
    touch.parent = screen
    next(part for part in touch.children if part.name.startswith("Índice")).name = "Yema que pulsa"
    oval("Puño verde", (-0.301, 0, 0), (0.211, 0.173, 0.17), finish("168683"), touch)
    oval("Manga del comprador", (-1.524, 0, 0), (1.365, 0.204, 0.218), finish("137c7b"), touch)
    stage(
        touch,
        [
            (1, (1.726, -0.991, -0.356), (-21, -31, 186), 0.902),
            (6, (0.756, -0.959, 0.185), (-11, -29, 211), 0.9),
            (9, (0.429, -0.836, 0.373), (-21, -30, 218), 0.9),
            (12, (0.446, -0.875, 0.339), (-19, -31, 215), 0.9),
            (16, (1.106, -1.061, -0.096), (-4, -21, 204), 0.944),
            (20, (2.167, -1.043, -0.403), (0, -17, 182), 0.918),
        ],
    )
    for part in touch.children:
        show(part, 1, 20)
    # The buyer's request appears only after the press. Keep it readable through delivery.
    for index, word in enumerate(("¿Me", "cotizás?")):
        letters = obj(word)
        show(letters, 11 + index)
        size_at(letters, [(1, 0.001), (10 + index, 0.001), (14 + index, 1.027), (16 + index, 1)])
    for index, part in enumerate(
        sorted(
            [item for item in scene.objects if item.name.startswith("Mensaje recibido")],
            key=lambda item: item.name,
        )
    ):
        start = 28 + index * 3
        show(part, start + 1)
        for frame, amount in [(start, 0), (start + 2, 0.35), (start + 5, 1)]:
            key(part.data, "bevel_factor_end", frame, amount)
    relative(
        mark,
        [
            (1, (-1.314, 0.295, 0.612), (1, -14, -48), 0.001),
            (9, (-1.103, 0.012, 0.524), (1, -9, -31), 0.0001),
            (19, (-0.231, 0.007, 0.091), (0, 3, -6), 0.728),
            (31, (-0.116, 0.01, 0.032), (0, -8, 2), 0.843),
            (37, (-0.123, -0.018, 0.026), (0, 3, 4), 0.863),
            (45, (-0.236, 0.014, -0.027), (0, 2, 3), 0.824),
        ],
    )
    # The folded E2 plane leaves the reply field and banks toward the receiving channel.
    path = [
        (0.498, -1.189, 1.377),
        (0.071, -1.227, 1.238),
        (-0.443, -1.287, 1.229),
        (-0.831, -1.289, 1.581),
        (-1.064, -1.207, 2.092),
        (-1.136, -1.091, 2.561),
        (-1.178, -0.957, 3.044),
        (-1.288, -0.592, 3.694),
    ]
    origin = Vector((0.315, -1.072, 1.337))
    poses = [
        (1, Vector(path[0]) - origin, (8, 4, 117), 0.0001),
        (14, Vector(path[0]) - origin, (8, 4, 117), 0.0001),
    ]
    for index, point in enumerate(path):
        poses.append(
            (
                16 + index * 2,
                Vector(point) - origin,
                (index * 2, 3 + index * 4, 132 - index * 12),
                [0.221, 0.48, 0.581, 0.618, 0.612, 0.561, 0.334, 0.001][index],
            )
        )
    relative(plane, poses)
    for index, (first, second) in enumerate(zip(path[:5], path[1:])):
        for offset in [0, 0.5]:
            position = Vector(first).lerp(Vector(second), offset)
            dash = disk("Vuelo hacia el asesor", position, 0.032, 0.016, finish("fff4e0", 0.614))
            show(dash, 18 + index * 2 + round(offset * 2), 25 + index * 2 + round(offset * 2))
    view(
        scene,
        [
            (1, (0.109, -0.268, 2.292), 4.967, -4, 4),
            (10, (0.116, -0.244, 2.274), 5.118, -2, 3),
            (22, (0.198, -0.331, 2.255), 6.135, 2, 3),
            (32, (0.191, -0.312, 2.287), 6.091, 2, 2),
            (45, (0.084, -0.24, 2.299), 5.805, -3, 3),
        ],
    )
    return scene
