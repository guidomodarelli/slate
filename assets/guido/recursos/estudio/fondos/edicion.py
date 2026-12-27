"""A small colour-grading suite, built around a real illuminated edit timeline."""

from taller import box, cylinder, globe, grain, lamp, mat, pi, plant, rng, scene_for


def monitor(x, y, z, width, height):
    edge = mat("0a0c15", 0.51)
    box("Monitor", (x, y, z), (width + 0.028, 0.071, height + 0.032), edge, 0.013)
    box("Pantalla", (x, y - 0.036, z), (width, 0.004, height), mat("192642", energy=0.412), 0.002)
    box("Cuello", (x, y + 0.014, z * 0.55), (0.099, 0.09, z), edge, 0.011)
    box("Soporte", (x, y, 0.021), (0.34, 0.26, 0.024), edge, 0.009)
    return y - 0.04


def timeline():
    depth = monitor(0, 0.495, 0.452, 1.261, 0.572)
    colors = [
        mat(code, energy=1.07) for code in ("659ae4", "a678d4", "3bbac6", "d5599a", "e8a24b", "4298ce", "5da187")
    ]
    for index in range(4):
        box("Pista de edición", (0, depth - 0.001, 0.193 + index * 0.043), (1.234, 0.002, 0.037), "1b1f29")
        left = -0.6
        while left < 0.565:
            length = min(0.611 - left, rng.uniform(0.055, 0.24))
            fill = rng.choice(colors[:4]) if index > 1 else colors[6 - index]
            box(
                "Corte",
                (left + length / 2, depth - 0.005, 0.193 + index * 0.043),
                (length - 0.011, 0.002, rng.uniform(0.024, 0.034)),
                fill,
            )
            left += length
    for index in range(96):
        box(
            "Onda de voz",
            (-0.582 + index * 0.012, depth - 0.007, 0.192),
            (0.007, 0.001, rng.uniform(0.002, 0.019)),
            mat("91e6c5", energy=1.16),
        )
    box("Cabezal", (-0.076, depth - 0.009, 0.27), (0.004, 0.001, 0.167), mat("ffd5a1", energy=1.65))
    for row in range(6):
        box(
            "Clip",
            (-0.462, depth - 0.005, 0.412 + row * 0.053),
            (0.158, 0.002, 0.031),
            mat("35496d", energy=0.641),
        )
        box("Muestra de color", (-0.569, depth - 0.005, 0.412 + row * 0.053), (0.034, 0.002, 0.031), colors[row])
    for row in range(3):
        for column in range(8):
            box(
                "Nivel",
                (0.387 + column * 0.03, depth - 0.003, 0.412 + 0.099 * row),
                (0.018, 0.002, rng.uniform(0.016, 0.079)),
                colors[(column + row) % 6],
            )
    for position in (-0.38, 0.4):
        box(
            "Línea superior", (position, depth - 0.002, 0.711), (0.395, 0.002, 0.009), mat("94a1b5", energy=0.61)
        )


def monitors():
    for side in (-1, 1):
        x = side * 0.761
        box("Monitor de escucha", (x, 0.422, 0.239), (0.223, 0.256, 0.455), "191a26", 0.021)
        for z, radius in [(0.18, 0.091), (0.359, 0.043)]:
            for offset, scale, color in [(0, 1, "41404b"), (-0.009, 0.83, "080913"), (-0.016, 0.42, "2b2934")]:
                driver = cylinder("Altavoz", (x, 0.292 + offset, z), radius * scale, 0.014, color)
                driver.rotation_euler.x = pi / 2
        globe("Encendido", (x - 0.063, 0.29, 0.051), 0.004, mat("98ddff", energy=3))


def controls():
    graphite = mat("23222e", 0.57)
    box("Teclado", (0, -0.382, 0.017), (0.675, 0.232, 0.027), graphite, 0.012)
    for row in range(5):
        for column in range(16):
            length = 0.034
            x = (column - 7.5) * 0.04
            if row == 0 and 4 <= column <= 10:
                if column != 7:
                    continue
                length = 0.277
            box(
                "Tecla",
                (x, -0.457 + 0.039 * row, 0.042),
                (length, 0.033, 0.023),
                "373742" if column else "956f61",
                0.006,
            )
    box("Consola de color", (0, -0.088, 0.035), (0.81, 0.275, 0.068), graphite, 0.016)
    lights = [mat(code, energy=1.18) for code in ["4bd9e5", "c45ea4", "ffa759"]]
    for index in range(3):
        x = -0.24 + 0.24 * index
        cylinder("Aro de control", (x, -0.113, 0.069), 0.071, 0.015, "13151b")
        cylinder("Luz de bola", (x, -0.113, 0.078), 0.058, 0.004, lights[index])
        globe("Bola de color", (x, -0.113, 0.072), 0.048, "272733")
        for pad in range(5):
            box("Pulsador", (x + (pad - 2) * 0.035, -0.003, 0.073), (0.028, 0.021, 0.013), "474d53", 0.003)
            box("Indicador", (x + (pad - 2) * 0.035, -0.003, 0.08), (0.013, 0.003, 0.001), lights[index])


def edit_suite():
    scene = scene_for((0.219, -1.67, 0.924), (0.029, 0.083, 0.433), 40, 1.78, 1.68)
    scene.view_settings.exposure = -0.48
    box(
        "Mesa",
        (0, 0, -0.055),
        (3.2, 1.73, 0.111),
        grain("Roble ahumado", "281c1e", "684437", (1.5, 41, 1)),
        0.022,
    )
    box("Revestimiento acústico", (0, 1.705, 1.22), (6, 0.31, 3.3), "292638")
    for index in range(48):
        x = -2.35 + 0.099 * index
        box("Difusor acústico", (x, 1.502, 1.3), (0.064, rng.uniform(0.09, 0.16), 3.12), "302e40", 0.008)
    box("Estante flotante", (0, 1.29, 1.131), (3.31, 0.29, 0.052), "3b2824", 0.009)
    box("Difusor ámbar", (0, 1.23, 1.103), (2.94, 0.014, 0.009), mat("ff9961", energy=2.1))
    lamp("Rasante", (0, 1.189, 1.073), (0, 1.556, 0.877), 28, "ff9654", 2.21, 0.072)
    plant(0.873, 1.189, 1.161, 0.68)
    plant(-0.71, 1.197, 1.166, 0.473)
    for index in range(7):
        height = rng.uniform(0.132, 0.247)
        box(
            "Libro",
            (-0.53 + 0.036 * index, 1.21, height * 0.5 + 1.158),
            (0.033, 0.151, height),
            rng.choice(["e3ceb6", "726252", "526353", "784b35"]),
            0.003,
        )
    for index in range(3):
        box(
            "Libro apilado",
            (0.489, 1.218, 1.177 + 0.034 * index),
            (0.281, 0.185, 0.031),
            ["654133", "dddcc9", "47716b"][index],
            0.004,
            index * 8 - 4,
        )
    cylinder("Peana", (0.471, 1.216, 1.277), 0.072, 0.038, "4a3835")
    globe("Lámpara de sal", (0.471, 1.216, 1.39), 0.113, mat("ffc287", energy=2.8))
    lamp("Halo ámbar", (0.452, 1.333, 1.412), None, 3, "ff9145", 0.126)
    lamp("Resplandor izquierda", (-0.513, 0.767, 0.41), (-0.79, 1.5, 0.32), 19, "448eff", 0.773)
    lamp("Resplandor derecha", (0.588, 0.694, 0.449), (0.824, 1.5, 0.555), 24, "ab66f4", 0.678)
    lamp("Luz del monitor", (0, 0.375, 0.42), (0, -0.15, 0), 7.35, "8db7ff", 1, 0.432)
    lamp("Luz de trabajo", (-0.95, -0.47, 0.97), (-0.32, 0.21, 0.22), 18, "dda483", 0.733)
    lamp("Relleno suave lateral", (0.947, -0.43, 0.67), (0.013, -0.14, 0.12), 15, "947ccc", 0.582)
    plant(-1.03, 0.376, 0.003, 1.18)
    plant(1.069, 0.464, 0.004, 0.878)
    lamp("Luz rebotada", (-0.703, 1.11, 1.709), (-0.645, 1.51, 1.513), 4.6, "819ffd", 0.55)
    lamp("Ambiente cálido", (0.683, 1.121, 1.782), (0.66, 1.479, 1.629), 4.35, "ff9b5c", 0.85)
    timeline()
    monitors()
    controls()
    return scene
