"""Two connective beats. B3 follows the shot and a producer prepares the example quotation."""

from math import radians
from actuacion import performance
from consulta import pencil, sheet
from direccion import key, relative, show, view, wheels
from escena import stage
from puesta import finish, line, mount, place, prop, set_up, studio, type_line


def distribution():
    scene, face = set_up("B3-cara", "edicion")
    scene.frame_end = 85
    stage(
        face,
        [
            (1, (0.244, 0.034, 2.731), (-6, 13, -39), 0.951),
            (16, (0.071, 0.054, 2.909), (4, -7, -4), 0.951),
            (28, (-0.131, 0.047, 3.078), (12, -3, -18), 0.836),
            (44, (-0.071, 0.184, 3.387), (16, 2, -6), 0.812),
            (56, (0.096, 0.24, 3.529), (9, 8, 16), 0.759),
            (68, (0.079, 0.385, 3.21), (6, -3, -4), 0.688),
            (85, (0, 0.559, 3.105), (0, 1, 6), 0.707),
        ],
    )
    performance(
        face,
        [
            (1, -0.084, 0.017),
            (18, -0.097, -0.063),
            (37, -0.029, -0.049),
            (53, 0.118, -0.106),
            (72, -0.03, -0.019),
            (85, 0, 0.018),
        ],
        [12, 59],
        [(1, 0.012), (32, -0.038), (54, 0.044), (79, 0.066)],
    )
    from film_track import first_run

    first_run()
    for side, code, offset in [(-1, "I1", 0), (1, "F1", 9)]:
        logo = prop(code, (0, 0, 0))
        stage(
            logo,
            [
                (1, (0, 0.04, 1.307), (0, 0, 0), 0.0001),
                (39 + offset, (0.068, -0.233, 1.613), (0, 0, -67 * side), 0.001),
                (47 + offset, (0.966 * side, -0.750, 1.923), (13, 21 * side, -17 * side), 0.298),
                (56 + offset, (1.488 * side, -1.132, 2.083), (3, -7 * side, 13 * side), 0.459),
                (68 + offset, (1.487 * side, -1.165, 2.172), (0, 4 * side, -11 * side), 0.471),
                (85, (1.497 * side, -1.218, 2.205), (-3, -4 * side, -15 * side), 0.46),
            ],
        )
    view(
        scene,
        [
            (1, (0.059, -0.166, 2.55), 5.859, -22, 8),
            (17, (0.007, -0.347, 2.474), 5.654, -5, 4),
            (38, (-0.034, -0.414, 2.521), 6.265, 3, 8),
            (55, (-0.054, -0.7, 2.488), 6.492, 6, 7),
            (73, (0.139, -0.916, 2.3), 6.674, 2, 7),
            (85, (0.164, -0.965, 2.2), 6.731, -3, 6),
        ],
    )
    studio(scene)
    return scene


def quotation():
    scene, car = set_up("A2", "oficina")
    scene.frame_end = 47
    paper = mount("Presupuesto en preparación", (-0.056, 0.354, 1.86), (-26, 8, -6))
    paper.scale = (1.508,) * 3
    sheet(paper)
    ink = finish("102849")
    type_line("COTIZACIÓN", (0, -0.154, 1.899), 1.887, ink, paper, "anton", 0.008, 0.0018)
    type_line("EJEMPLO", (0, -0.149, 0.49), 0.677, finish("506988"), paper, "anton", 0.008, 0.001)
    place(car, (0, -0.69, 0.692), (14, 0, -26), 0.245, paper)
    wheels(car, [(1, 0), (9, 1.977), (19, 3.449)])
    relative(
        car,
        [
            (1, (-1.034, -0.059, 0.061), (3, -14, -32), 0.021),
            (7, (-0.21, 0, 0), (0, -6, -16), 0.89),
            (16, (0, 0, 0), (0, 0, 0), 1),
            (47, (0.058, -0.045, 0.032), (0, 0, 16), 1.018),
        ],
    )
    for index, width in enumerate((1.85, 1.322, 1.511)):
        start = 3 + index * 3
        rule = line(
            "Línea del presupuesto",
            [(-0.952, -0.14, 0.291 - index * 0.11), (-0.952 + width, -0.14, 0.291 - index * 0.11)],
            0.025,
            finish("99a5ad"),
            paper,
        )
        for frame, amount in [(1, 0), (start, 0), (start + 7, 1)]:
            key(rule.data, "bevel_factor_end", frame, amount)
    points = [
        (-0.832, -0.148, -0.216),
        (-0.738, -0.148, 0.011),
        (-0.779, -0.148, -0.332),
        (-0.562, -0.148, -0.119),
        (-0.531, -0.148, -0.342),
        (-0.317, -0.148, -0.171),
        (-0.264, -0.148, -0.27),
        (-0.178, -0.148, -0.159),
        (0.023, -0.148, -0.265),
        (0.594, -0.148, -0.115),
        (0.943, -0.148, -0.161),
    ]
    points = [(x, y, z - 0.274) for x, y, z in points]
    signature = line("Trazo del asesor", points, 0.025, finish("0346ba"), paper)
    pen = pencil(points[0], paper)
    pen.scale = (0.9,) * 3
    show(signature, 13)
    for frame, position in [
        (1, (2.109, -1.108, 1.367)),
        (7, (0.632, -0.808, 0.316)),
        (12, points[0]),
        (41, (1.003, -0.407, -0.335)),
        (47, (1.675, -0.972, 0.558)),
    ]:
        key(pen, "location", frame, position)
    for index, position in enumerate(points):
        frame = 13 + index * 2.4
        key(signature.data, "bevel_factor_end", frame, index / (len(points) - 1))
        key(pen, "location", frame, (position[0], -0.196, position[2]))
        key(
            pen, "rotation_euler", frame, (radians(23), radians(62 - index * 1.3), radians(-8 + index * 0.52))
        )
    relative(
        paper,
        [
            (1, (0.164, 0.19, -0.378), (-7, 8, -15), 0.939),
            (13, (0.094, 0.1, -0.217), (0, -2, -4), 1.02),
            (32, (0, 0, -0.159), (2, -4, 3), 1),
            (47, (-0.109, 0.038, -0.029), (6, -10, 12), 1.04),
        ],
    )
    view(
        scene,
        [
            (1, (-0.128, -0.015, 2.917), 6.806, -13, 13),
            (19, (0.136, -0.071, 2.91), 6.302, -3, 11),
            (35, (0.145, -0.051, 2.785), 6.389, 5, 8),
            (47, (0.016, -0.098, 2.926), 6.323, 8, 6),
        ],
    )
    studio(scene)
    return scene
