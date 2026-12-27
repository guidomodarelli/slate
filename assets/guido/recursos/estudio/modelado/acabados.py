"""Variaciones de joyería, óptica y gesto para la serie Grafito."""

from taller import cos, disk, link, material, pi, pivot, radians, ring, roundform, sin, tube

onyx = material("Ónix negro satinado", "101117", 0.43, 0.246, 0.365, texture=188)
titanium = material("Titanio microgranallado", "606677", 0.775, 0.28, 0.26, texture=213)
champagne = material("Oro blanco pulido", "ffe4aa", 0.935, 0.182, 0.27)
midnight = material("Esmalte azul noche", "101e38", 0.646, 0.218, 0.55, texture=98)
ruby = material("Rubí metalizado", "ac1320", 0.64, 0.182, 0.5, texture=164)
bronze = material("Bronce tallado", "c87c3d", 0.91, 0.21, 0.26, texture=144)
silk = material("Latón pulido", "e7a747", 0.9, 0.151, 0.17)
brass_light = material("Diodo color miel", "ffb341", 0.08, 0.211, 0.1, 2.05)
lens = material("Cristal curvado", "050812", 0.398, 0.147, 0.349)
sapphire = material("Cristal de zafiro", "06172b", 0.54, 0.205, 0.292)
black_gum = material("Caucho mate", "10131d", 0.01, 0.63, 0.06)
signal = material("Indicador de audio", "ff2708", 0.08, 0.161, 0.26, 1.98)


def stroke(name, points, radius, mat, base):
    tube(name, points, radius, mat, base)
    for point in (points[0], points[-1]):
        roundform(name + " · borde redondeado", point, (2 * radius,) * 3, mat, base, 1, segments=24)


def visage(eyes, variant, glass):
    # Los ojos siguen la superficie convexa del visor y las cejas se pueden animar por separado.
    for side in (-1, 1):
        x = side * {"B1": 0.489, "B2": 0.55, "B3": 0.484}[variant]
        size = {"B1": (0.236, 0.421), "B2": (0.282, 0.319), "B3": (0.29, 0.41)}[variant]
        eye = pivot(
            "Ojo derecho" if side < 0 else "Ojo izquierdo",
            (x, glass(x, 0.085) - 0.008, 0.085),
            eyes,
            (0, 0, -0.058 * side),
        )
        roundform("Marco interior", (0, 0.013, 0), (size[0] + 0.048, 0.097, size[1] + 0.037), bronze, eye, 0.72)
        roundform(
            "Pupila de luz",
            (0, -0.021, 0),
            (size[0], 0.11, size[1]),
            brass_light,
            eye,
            0.785 if variant != "B2" else 0.548,
        )
        if variant == "B1":
            controls = (
                [(-0.121, 0.361), (0.022, 0.425), (0.158, 0.393)]
                if side == -1
                else [(-0.147, 0.34), (0.008, 0.368), (0.14, 0.346)]
            )
        elif variant == "B2":
            controls = (
                [(-0.152, 0.352), (-0.082, 0.359), (0.151, 0.344)]
                if side == -1
                else [(-0.145, 0.301), (0.119, 0.326), (0.152, 0.352)]
            )
        else:
            controls = (
                [(-0.155, 0.37), (0.012, 0.403), (0.168, 0.363)]
                if side == -1
                else [(-0.126, 0.407), (0.015, 0.476), (0.132, 0.481)]
            )
        stroke(
            "Ceja articulada",
            [(x + offset, glass(x + offset, z) - 0.037, z) for offset, z in controls],
            0.03 if variant != "B2" else 0.035,
            brass_light,
            eyes,
        )
    if variant == "B2":
        for index, height in enumerate((0.026, 0.051, 0.082, 0.044, 0.126, 0.084, 0.042, 0.063, 0.023)):
            x = (index - 4) * 0.061
            link(
                "Espectro de voz",
                (x, glass(x, -0.272) - 0.027, -0.272 - height),
                (x, glass(x, -0.272) - 0.027, -0.272 + height),
                0.018,
                brass_light,
                eyes,
                0.519,
            )
    else:
        points = []
        for index in range(-9, 10):
            amount = index / 9
            x = amount * (0.19 if variant == "B1" else 0.221)
            z = -0.288 + 0.091 * amount**2 + (0.048 if variant == "B1" else -0.011) * amount
            points.append((x, glass(x, z) - 0.032, z))
        stroke("Sonrisa", points, 0.026 if variant == "B1" else 0.031, brass_light, eyes)


def driver(mount, variant, side, trim):
    direction = (side, 0, 0)

    def band(shift, radius, pipe, mat):
        ring("Bisel de precisión", (side * shift, 0, 0), radius, pipe, mat, mount, direction)

    band(0.476, 0.262, 0.014, trim)
    band(0.485, 0.225, 0.009, ruby if variant == "B3" else bronze)
    if variant == "B1":
        disk("Difusor", (side * 0.484, 0, 0), 0.166, 0.024, onyx, mount, direction)
        for index in range(32):
            turn = index * pi / 16
            link(
                "Moleteado",
                (side * 0.49, 0.193 * sin(turn), 0.193 * cos(turn)),
                (side * 0.49, 0.231 * sin(turn), 0.231 * cos(turn)),
                0.008,
                champagne,
                mount,
            )
        for index, height in enumerate((0.035, 0.068, 0.114, 0.069, 0.044)):
            y = (index - 2) * 0.05
            link(
                "Ecualizador dorado",
                (side * 0.498, y, -height),
                (side * 0.498, y, height),
                0.013,
                trim,
                mount,
                0.63,
            )
    elif variant == "B2":
        for index in range(12):
            turn = index * pi / 6
            link(
                "Aleta acústica",
                (side * 0.49, 0.068 * sin(turn), 0.068 * cos(turn)),
                (side * 0.49, 0.205 * sin(turn + 0.32), 0.205 * cos(turn + 0.32)),
                0.022,
                titanium,
                mount,
                0.65,
            )
        disk("Diafragma", (side * 0.496, 0, 0), 0.088, 0.054, trim, mount, direction)
        band(0.524, 0.055, 0.012, onyx)
    else:
        disk("Núcleo de auricular", (side * 0.501, 0, 0), 0.193, 0.069, midnight, mount, direction, edge=0.025)
        for radius in (0.065, 0.127):
            band(0.535, radius, 0.014, trim)
        disk("Luz de estado", (side * 0.534, 0, 0), 0.039, 0.027, signal, mount, direction)
        band(0.316, 0.45, 0.022, ruby)
    for degree in (45, 135, 225, 315):
        turn = radians(degree)
        y, z = 0.371 * sin(turn), 0.371 * cos(turn)
        disk(
            "Tornillo de ajuste",
            (side * 0.442, y, z),
            0.024,
            0.02,
            trim,
            mount,
            direction,
            edge=0.005,
            segments=8,
        )
        disk("Centro del tornillo", (side * 0.452, y, z), 0.011, 0.009, black_gum, mount, direction, segments=6)
