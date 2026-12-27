"""Vestuario y propulsión. Las piezas se mueven con el tórax."""

from taller import box, bulb, cos, disk, link, pi, pivot, radians, ribbon, ring, roundform, sin, tube
from acabados import bronze, champagne, midnight, onyx, silk, titanium
from personaje import (
    amber,
    carbon,
    chrome,
    coral,
    cream,
    dark,
    gasket,
    gold,
    lapel,
    metal,
    navy,
    red,
    teal,
    tie,
    white,
)


def jacket(root, kind):
    classic = kind in ("A", "B1", "B3")
    tux = kind in ("B", "B2")
    center = 1.584 if classic else 1.632
    torso = pivot("Traje · centro", (0, 0, center), root)
    fabric = navy if classic else carbon if tux else cream
    trim = chrome if classic else gold if tux else teal
    facing = lapel if classic else dark
    if kind == "B1":
        fabric, trim, facing = onyx, silk, carbon
    if kind == "B2":
        fabric, trim, facing = carbon, champagne, titanium
    if kind == "B3":
        fabric, trim, facing = midnight, bronze, lapel
    disk("Cuello · articulación", (0, 0, 0.73), 0.352, 0.47, gasket, torso)
    for level in (0.695, 0.777, 0.845):
        disk("Cuello · aro", (0, 0, level), 0.388, 0.044, trim, torso)
    roundform(
        "Saco" if not kind == "C" else "Mono de piloto",
        (0, 0, 0),
        (1.685 if classic else 1.757 if tux else 1.592, 1.213, 1.596),
        fabric,
        torso,
        (0.59 if tux else 0.704, 0.804),
        taper=0.076 if not kind == "C" else -0.07,
        segments=80,
    )
    # Cierre de servicio y costuras al dorso.
    roundform("Espalda · junta", (0, 0.568, -0.04), (0.968, 0.13, 0.813), gasket, torso, 0.44)
    roundform("Espalda · tapa", (0, 0.599, -0.04), (0.927, 0.109, 0.758), fabric, torso, 0.44)
    for index in range(3):
        box(
            "Rejilla posterior",
            (0, 0.654, 0.122 - 0.103 * index),
            (0.513 - index * 0.08, 0.034, 0.045),
            trim,
            torso,
            0.016,
        )
    for side in (-1, 1):
        for level in (-0.274, 0.198):
            disk("Perno posterior", (side * 0.32, 0.65, level), 0.022, 0.012, metal, torso, (0, 1, 0))
    if classic or tux:
        ribbon(
            "Camisa",
            [(0, -0.616, -0.212), (-0.444, -0.431, 0.625), (0.444, -0.431, 0.625)],
            0.11,
            white,
            torso,
            0.028,
        )
        for side in (-1, 1):

            def fold(name, coords, material, width=0.062):
                return ribbon(name, [(side * x, y, z) for x, y, z in coords], width, material, torso, 0.018)

            fold(
                "Solapa",
                [
                    (0.012, -0.704, -0.336),
                    (0.568, -0.569, 0.197),
                    (0.459, -0.605, 0.298),
                    (0.661, -0.494, 0.361),
                    (0.408, -0.586, 0.681),
                    (0.27, -0.668, 0.659),
                ],
                facing,
                0.104,
            )
            fold(
                "Cuello de camisa",
                [(0.05, -0.619, 0.516), (0.244, -0.709, 0.312), (0.366, -0.641, 0.653), (0.226, -0.612, 0.705)],
                white,
                0.103,
            )
            if tux:
                tube(
                    "Ribete de sastre",
                    [
                        (side * 0.033, -0.642, -0.29),
                        (side * 0.201, -0.635, 0.177),
                        (side * 0.319, -0.562, 0.552),
                    ],
                    0.012,
                    gold,
                    torso,
                )
                for level in (-0.312, -0.529):
                    disk(
                        "Broche cruzado",
                        (side * 0.231, -0.584 if level > -0.4 else -0.514, level),
                        0.05,
                        0.07,
                        gold,
                        torso,
                        (0, -1, 0),
                    )
        if classic:
            for side in (-1, 1):
                tube(
                    "Vivo de satén",
                    [
                        (side * 0.032, -0.711, -0.291),
                        (side * 0.17, -0.707, 0.156),
                        (side * 0.299, -0.668, 0.594),
                    ],
                    0.011,
                    bronze if kind == "B3" else silk,
                    torso,
                )
            ribbon(
                "Corbata · seda",
                [
                    (-0.092, -0.661, 0.341),
                    (-0.162, -0.742, -0.123),
                    (-0.019, -0.744, -0.257),
                    (0.157, -0.731, -0.131),
                    (0.083, -0.663, 0.355),
                ],
                0.085,
                tie,
                torso,
                0.023,
            )
            roundform("Nudo de corbata", (0, -0.642, 0.451), (0.284, 0.24, 0.251), tie, torso, 0.51, taper=0.211)
            box(
                "Traba de corbata",
                (0.061, -0.749, -0.034),
                (0.172, 0.031, 0.033),
                gold,
                torso,
                0.01,
                (0, -0.065, 0),
            )
            for level, depth in ((-0.404, -0.574), (-0.593, -0.502)):
                disk("Botón", (0, depth, level), 0.052, 0.099, gold, torso, (0, -1, 0))
            ribbon(
                "Pañuelo",
                [
                    (0.464, -0.568, 0.015),
                    (0.551, -0.559, 0.091),
                    (0.61, -0.505, 0.053),
                    (0.641, -0.472, 0.092),
                    (0.69, -0.449, -0.013),
                ],
                0.053,
                white,
                torso,
            )
            link("Bolsillo", (0.438, -0.575, -0.009), (0.716, -0.433, 0.005), 0.026, lapel, torso)
        elif kind == "B2":
            roundform("Nudo", (0, -0.622, 0.447), (0.219, 0.158, 0.224), onyx, torso, 0.5, taper=0.186)
            ribbon(
                "Corbata negra",
                [
                    (-0.061, -0.648, 0.425),
                    (-0.133, -0.707, -0.113),
                    (0, -0.727, -0.21),
                    (0.133, -0.707, -0.113),
                    (0.061, -0.648, 0.425),
                ],
                0.087,
                onyx,
                torso,
                0.023,
            )
            box("Traba de la corbata", (0.049, -0.723, 0.036), (0.172, 0.031, 0.041), champagne, torso, 0.01)
        else:
            for side in (-1, 1):
                roundform(
                    "Moño de gala",
                    (side * 0.162, -0.681, 0.435),
                    (0.329, 0.186, 0.286),
                    tie,
                    torso,
                    0.59,
                    (0, side * -0.193, side * 0.18),
                    taper=0.036,
                )
            roundform("Moño · centro", (0, -0.75, 0.429), (0.144, 0.164, 0.184), red, torso, 0.58)
            for level in (0.155, 0.013):
                disk("Botón de camisa", (0, -0.625, level), 0.037, 0.046, gold, torso, (0, -1, 0))
    else:
        ring("Pañuelo de aviador", (0, 0, 0.593), 0.428, 0.147, coral, torso)
        roundform("Nudo lateral", (-0.38, -0.41, 0.518), (0.321, 0.292, 0.306), coral, torso, 0.8)
        for index in range(2):
            ribbon(
                "Punta del pañuelo",
                [
                    (-0.34, -0.546, 0.55),
                    (-0.547, -0.467, 0.56),
                    (-0.825 - 0.148 * index, -0.29, 0.369 - 0.133 * index),
                    (-0.686, -0.398, 0.295 - 0.162 * index),
                ],
                0.074,
                coral,
                torso,
                0.033,
            )
        for level, mat, rad in ((-0.31, teal, 0.054), (-0.449, coral, 0.023)):
            line = [
                (0.779 * sin(radians(degree)), 0.614 * cos(radians(degree)), level)
                for degree in range(0, 360, 12)
            ]
            tube("Banda de carrera", line, rad, mat, torso, True)
        for index in (-1, 1):
            tube(
                "Cremallera",
                [(index * 0.02, -0.557, 0.45), (index * 0.02, -0.612, 0.02), (index * 0.02, -0.588, -0.245)],
                0.018,
                teal,
                torso,
            )
        box("Tirador", (0, -0.582, 0.347), (0.079, 0.073, 0.156), chrome, torso, 0.017)
        badge = pivot("Insignia de vuelo", (0.345, -0.569, 0.104), torso, (0, 0, 0.29))
        for shift, radius, mat in ((0, 0.197, teal), (-0.026, 0.158, cream), (-0.052, 0.101, coral)):
            disk("Insignia · anillo", (0, shift, 0), radius, 0.052, mat, badge, (0, -1, 0), 0.017)
        for side in (-1, 1):
            for index in range(2):
                link(
                    "Ala",
                    (side * 0.16, -0.015, 0.032 - index * 0.066),
                    (side * (0.278 - 0.063 * index), 0.022, 0.048 - index * 0.066),
                    0.021,
                    teal,
                    badge,
                )
    return torso


def engine(root):
    drive = pivot("Turbina", (0, 0, 0.709), root)
    for offset, radius, depth, mat in (
        (0.092, 0.531, 0.19, metal),
        (-0.003, 0.466, 0.092, gasket),
        (-0.08, 0.361, 0.075, chrome),
        (-0.16, 0.276, 0.153, dark),
        (-0.231, 0.302, 0.067, gold),
        (-0.267, 0.256, 0.045, gasket),
    ):
        disk("Motor · anillo", (0, 0, offset), radius, depth, mat, drive, edge=0.023)
    for index in range(18):
        turn = index * pi / 9
        box(
            "Aleta",
            (0.279 * cos(turn), 0.279 * sin(turn), -0.153),
            (0.035, 0.042, 0.115),
            metal,
            drive,
            0.013,
            (0, 0, turn),
        )
    ring("Anillo de impulso", (0, 0, -0.276), 0.217, 0.032, amber, drive)
    roundform("Plasma", (0, 0, -0.354), (0.274, 0.274, 0.31), amber, drive, 0.85, taper=0.43)
    bulb("Reflejo del motor", (0, 0, -0.444), "ff7c1b", 13, 0.258, drive)
