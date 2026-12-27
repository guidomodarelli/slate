"""A quiet showroom with a curved overhead luminaire, fluted oak and a lounge."""

from taller import box, cos, cylinder, globe, grain, lamp, lathe, mat, math, plant, rod, scene_for, sin, skyline


def ring(name, center, radius, width, height, material):
    profile = [(radius - width, 0), (radius, 0), (radius, height), (radius - width, height), (radius - width, 0)]
    return lathe(name, center, profile, material, 160)


def chair(x, y, angle):
    leather = mat("9a5634", 0.57)
    legs = mat("332b24", 0.45, 0.51)

    def place(dx, dy, dz):
        return (x + dx * cos(angle) - dy * sin(angle), y + dy * cos(angle) + dx * sin(angle), dz)

    for side in (-1, 1):
        for end in (-1, 1):
            rod(
                "Pata", place(0.32 * side, 0.33 * end, 0.01), place(0.266 * side, 0.28 * end, 0.326), 0.022, legs
            )
        box("Brazo", place(0.385 * side, 0, 0.53), (0.10, 0.79, 0.4), leather, 0.05, math.degrees(angle))
    box("Asiento", place(0, 0, 0.355), (0.739, 0.793, 0.173), leather, 0.075, math.degrees(angle))
    back = box("Cuero", place(0, 0.335, 0.724), (0.845, 0.182, 0.70), leather, 0.08, math.degrees(angle))
    back.rotation_euler.x = -0.21


def showroom():
    scene = scene_for((0, -8.6, 3.53), (0, 0, 1.91), 50, 8.8, 1.91)
    scene.view_settings.exposure = -1.21
    skyline(31, False)
    concrete = grain("Piedra caliza", "514a43", "958979", (1.7, 1.7, 2.5), 0.68)
    oak = grain("Roble", "4d2a16", "925538", (10, 5, 0.43))
    floor = grain("Basalto", "2a3039", "5b5e69", (2, 3, 1), 0.63)
    nickel = mat("a99576", 0.59, 0.45)
    matte = mat("181b22", 0.72)
    neutral = mat("ffe7cc", energy=1.73)
    box("Solera", (0, 0, -0.31), (23, 35, 0.25), matte)
    for i in range(-5, 6):
        for j in range(-4, 5):
            box("Losa", (1.735 * i + 0.47, 1.735 * j, -0.16), (1.728, 1.728, 0.07), floor, 0.006)
    # Thin, recessed edge of a real circular rotating platform.
    cylinder(
        "Escenario de entrega", (0, -0.56, -0.077), 3.28, 0.147, grain("Piedra", "46494f", "696a74", (3, 5, 1))
    )
    ring("Latón", (0, -0.56, -0.108), 3.283, 0.019, 0.061, nickel)
    ring("Luz bajo el borde", (0, -0.56, -0.115), 3.249, 0.034, 0.013, mat("ffba76", energy=1.74))
    for x in [-6.0, -3.85, -1.7, 0.45, 2.6]:
        box("Montante de fachada", (x, 7.13, 3.1), (0.074, 0.21, 7.15), matte, 0.012)
    for level in (0, 1.1, 4.34, 6.01):
        box("Perfil", (-3.41, 7.153, level), (11.62, 0.2, 0.067), matte)
    box("Cielorraso", (0, 0.11, 6.28), (20, 23, 0.2), "26262c")
    for level in (5.99, 6.05):
        box("Banda iluminada", (-2.72, 6.34, level), (9.8, 0.033, 0.04), neutral)
    for index in range(28):
        x = 1.22 + 0.147 * index
        y = 5.83 - 0.29 * (x - 1.22)
        box("Roble ranurado", (x, y, 3.03), (0.083, 0.203, 6.46), oak, 0.014, -16)
    box("Revestimiento", (3.37, 5.39, 3.03), (4.27, 0.23, 6.44), "25180f", 0.03, -16)
    for index in range(6):
        box("Pilar de piedra", (0.68, 5.65, index * 1.07 + 0.384), (1.093, 1, 1.059), concrete, 0.009)
    box("Garganta vertical", (1.257, 5.14, 3.03), (0.045, 0.043, 6.31), mat("ffd19d", energy=2))
    lamp("Baño de pared", (3.02, 3.6, 5.18), (2.91, 5.23, 2.38), 427, "ffbf81", 3.1, 1.3)
    lamp("Rasante en piedra", (0.51, 4.66, 5.91), (0.72, 5.18, 2.36), 134, "ffd7a9", 0.6, 0.43)
    lamp("Entrada de luz", (-3.1, 6.95, 3.63), (-0.66, -0.4, 0.47), 1007, "86b7ff", 6, 5)
    chair(-3.72, 4.01, -0.47)
    chair(-1.93, 4.25, 0.38)
    cylinder("Mesa baja", (-2.847, 3.53, 0.245), 0.312, 0.704, oak)
    cylinder("Piedra", (-2.847, 3.53, 0.618), 0.416, 0.049, concrete)
    plant(-2.847, 3.53, 0.65, 0.482)
    plant(2.99, 3.76, -0.133, 2.96)
    plant(-0.045, 4.5, -0.128, 2.42)
    for i, x in enumerate((-3.44, -2.90, -2.44)):
        z = [2.91, 3.48, 3.06][i]
        rod("Cable", (x, 4.99, z), (x, 4.99, 6.08), 0.008, matte)
        cylinder("Casquillo", (x, 4.99, z + 0.094), 0.074, 0.223, nickel)
        globe("Opalina", (x, 4.99, z - 0.16), 0.181, mat("ffbc77", energy=3.7))
        lamp("Acento", (x, 4.99, z - 0.391), (x, 4.01, 0.067), 55, "ffc98f", 0.35)
    for dx, dy in [(-2.1, -0.81), (2.1, -0.81), (0, 2.25)]:
        rod("Tensor", (dx, dy, 4.63), (dx, dy, 6.26), 0.013, matte)
    ring("Órbita de techo", (0, 0, 4.54), 2.305, 0.164, 0.168, matte)
    ring("Iluminación indirecta", (0, 0, 4.521), 2.27, 0.092, 0.022, neutral)
    ring("Canto del difusor", (0, 0, 4.52), 2.301, 0.013, 0.026, nickel)
    lamp("Difusión general", (-1, -0.42, 4.48), (0, -0.48, 0), 684, "d5e3fd", 4.7, 4.7)
    lamp("Luz del lateral", (3.74, -1.19, 2.09), (0.44, 0.12, 0), 245, "ffd1a7", 3.01, 2.04)
    return scene
