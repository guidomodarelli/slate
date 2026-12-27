"""Hands cut, remove the excess film and close a gap before playback. Nothing is baked into a sprite."""

from math import radians
from mathutils import Vector
from montajista import montage
from actuacion import performance, pose
from escena import key
from direccion import obj, relative, view, size_at, show
from puesta import arm, block, child, finish, mount, type_line


def trim():
    scene = montage()
    scene.frame_end = 95
    actor = obj("Medianoche")
    table = obj("Mesa de montaje")
    tool = obj("Tijera de montaje")
    incoming = obj("Toma de entrada")
    outgoing = obj("Toma que se encaja")
    playhead = obj("Cabezal de reproducción")
    needle = obj("Aguja")
    offcut = mount("Tramo descartado", (-0.089, -1.084, 0.581), (0, 2, 0), table)
    block("Cola vacía", (0, 0, 0), (0.426, 0.138, 0.778), finish("283655"), offcut, edge=0.022)
    for index in range(4):
        block(
            "Marca de descarte",
            (0, -0.074, -0.255 + 0.172 * index),
            (0.381, 0.018, 0.059),
            finish("ffc125"),
            offcut,
            (0, -13, 0),
            0.008,
        )
    relative(
        incoming,
        [
            (1, (-1.1, 0.015, -0.084), (0, 8, 0), 1),
            (22, (0, 0, 0), (0, 0, 0), 1),
            (38, (0, 0, 0), (0, 0, 0), 1),
            (56, (0.31, -0.093, 0.082), (0, -2.2, 0), 1),
            (75, (0.314, -0.093, 0.082), (0, -2.2, 0), 1),
            (95, (-0.09, -0.101, 0.082), (0, -2.2, 0), 1),
        ],
    )
    relative(
        outgoing,
        [
            (1, (1.056, 0.005, 0.17), (0, -8, 0), 1),
            (22, (0.52, 0, 0.045), (0, -2.5, 0), 1),
            (39, (0.414, 0, -0.02), (0, -1.5, 0), 1),
            (56, (0.129, 0.053, -0.057), (0, 6.5, 0), 1),
            (75, (0.125, 0.053, -0.057), (0, 6.5, 0), 1),
            (95, (-0.279, 0.053, -0.057), (0, 6.5, 0), 1),
        ],
    )
    relative(
        offcut,
        [
            (1, (-1.1, 0, -0.084), (0, 8, 0), 1),
            (22, (0, 0, 0), (0, 0, 0), 1),
            (36, (0, 0, 0), (0, 0, 0), 1),
            (40, (0.093, -0.367, -0.152), (8, 26, 8), 1.01),
            (48, (0.411, -0.938, -1.974), (113, 90, 127), 0.761),
            (57, (0.937, -1.618, -6.42), (264, 148, 237), 0.45),
        ],
    )
    relative(
        tool,
        [
            (1, (-0.271, 0.073, 0.23), (0, -23, 0), 1),
            (14, (-0.091, 0.007, 0.122), (0, -10, 0), 1),
            (25, (0, 0, 0), (0, 0, 0), 1),
            (32, (0.014, 0, 0.045), (0, 5, 0), 1),
            (36, (-0.062, 0.103, -0.018), (0, 4, 1), 1),
            (44, (-0.163, 0.182, 0.055), (3, -28, 3), 1),
            (58, (-0.663, 0.42, 0.252), (4, -77, 4), 0.92),
            (76, (-0.819, 0.65, 0.16), (5, -99, -7), 0.8),
            (95, (-0.906, 0.746, 0.13), (9, -108, -13), 0.8),
        ],
    )
    for side, suffix in [(-1, ""), (1, ".001")]:
        for frame, factor in [
            (1, 0.43),
            (13, 1.2),
            (25, 1),
            (31, 1.29),
            (36, 0.014),
            (41, 0.02),
            (50, 0.43),
            (60, 0.32),
        ]:
            key(obj("Brazo de corte" + suffix), "rotation_euler", frame, (0, radians(-side * 15 * factor), 0))
    for part in (playhead, needle):
        relative(
            part,
            [
                (1, (-1.647, 0, 0), (0, 0, 0), 1),
                (26, (-0.139, 0, 0), (0, 0, 0), 1),
                (36, (-0.129, 0, 0), (0, 0, 0), 1),
                (56, (0.197, 0, 0), (0, 0, 0), 1),
                (67, (0.729, 0, 0), (0, 0, 0), 1),
                (95, (1.727, 0, 0), (0, 0, 0), 1),
            ],
        )
    performance(
        actor,
        [
            (1, -0.082, 0.009),
            (22, -0.059, -0.025),
            (40, 0.022, -0.013),
            (52, 0.143, -0.02),
            (66, 0.112, 0.042),
            (89, 0.062, 0.133),
        ],
        [37, 70],
        [(1, 0), (32, -0.04), (39, 0.05), (55, -0.035), (71, 0.07), (93, 0.02)],
    )
    pose(
        child(actor, "Cabeza"),
        [
            (1, (3, -8, -9)),
            (21, (12, -5, -4)),
            (36, (16, -4, -4)),
            (42, (11, 4, 2)),
            (55, (14, 7, 12)),
            (68, (9, 4, 7)),
            (80, (1, 2, 5)),
            (95, (-3, 0, 1)),
        ],
    )
    # Follow the handles and the upper edge of the second clip with the physical wrist joints.
    grips = [obj("Ojal del mango.002"), outgoing]
    markers = [Vector((-0.115, 0, 0.497)), Vector((-0.194, -0.066, 0.403))]
    scene.frame_set(25)

    def positions():
        return [actor.matrix_world.inverted() @ item.matrix_world @ point for item, point in zip(grips, markers)]

    anchors = positions()
    for frame in range(1, 96):
        scene.frame_set(frame)
        left, right = positions()
        left = Vector((-1.012, -1.263, 2.003)) + left - anchors[0]
        right = Vector((1.177, -0.86, 1.472)) + right - anchors[1]
        if frame > 57:
            weight = min(1, (frame - 57) / 18)
            right += Vector((0.182 * weight, 0.234 * weight, 0.183 * weight))
        for side, wrist, hand, arm_name, suffix in [
            (-1, left, (84, -4, 25), "Hombro derecho", ""),
            (1, right, (121, -8, -6), "Hombro izquierdo", ".001"),
        ]:
            origin = child(actor, arm_name).location.copy()
            reach = (
                child(actor, "Codo" + suffix).location.length
                + child(actor, "Puño" + suffix).location.length
                - 0.002
            )
            direction = wrist - origin
            if direction.length > reach:
                wrist = origin + direction.normalized() * reach
            arm(actor, side, wrist, hand)
            for name in (arm_name, "Codo" + suffix, "Muñeca" + suffix):
                child(actor, name).keyframe_insert(data_path="rotation_euler", frame=frame)
    typed = mount("Pista de título", (0, -1.478, -0.755), (0, 0, 0), table)
    for index, (word, x, width) in enumerate(
        [("¿Retirás", -1.036, 1.051), ("un", -0.247, 0.337), ("usado?", 0.532, 0.95)]
    ):
        obj_text = type_line(word, (x, 0, 0), width, finish("ffce45", 0.61), typed, depth=0.014)
        obj_text.name = "Frase escrita " + str(index + 1)
        start = 59 + index * 5
        size_at(obj_text, [(1, 0), (start, 0), (start + 4, 1.05), (start + 6, 1)])
        show(obj_text, start + 1)
    for part in scene.objects:
        if part.name.startswith("00:0"):
            relative(
                part,
                [
                    (1, (0, 0, 0), (0, 0, 0), 1),
                    (52, (0, 0, 0), (0, 0, 0), 1),
                    (60, (0, 0, 0.08), (0, 0, 0), 0.0001),
                ],
            )
    view(
        scene,
        [
            (1, (-0.237, -0.94, 2.431), 6.467, -11, 4),
            (22, (-0.036, -0.734, 2.145), 6.187, 4, 4),
            (32, (-0.036, -0.77, 1.75), 5.787, 6, 5),
            (36, (-0.129, -0.846, 1.651), 5.661, 7, 5),
            (48, (0.047, -0.85, 1.853), 6.12, 5, 4),
            (60, (0.094, -0.85, 1.78), 6.206, 1, 4),
            (76, (0.019, -0.99, 1.114), 5.915, -3, 5),
            (95, (-0.018, -1.13, 0.745), 5.446, -7, 6),
        ],
    )
    return scene
