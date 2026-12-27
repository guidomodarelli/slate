"""The cut turns into a road and the red coupé leaves the phone. Follow that clip to both accounts."""

from math import sin, cos, pi
from mathutils import Vector
from puesta import (
    block,
    child,
    disk,
    finish,
    lens,
    line,
    mount,
    place,
    prism,
    prop,
    set_up,
    solid,
    studio,
    type_line,
)


def film(name, root, path, width, normal, color, holes=27):
    """Sweep a strip with real thickness along an editable path. Its perforations follow the bank."""
    steel = finish("9cd9ff", 0.26)
    border = finish("061127")

    def coordinates(t, side, lift=0):
        middle = Vector(path(t))
        tangent = Vector(path(min(1, t + 0.0001))) - Vector(path(max(0, t - 0.0001)))
        across = Vector(normal).cross(tangent).normalized()
        return middle + across * side * width(t) / 2 + Vector(normal) * lift

    def patch(label, low, high, start, end, pigment, steps, lift):
        vertices = [
            coordinates(start + (end - start) * index / steps, side, lift)
            for index in range(steps + 1)
            for side in (low, high)
        ]
        faces = [(left, left + 1, left + 3, left + 2) for left in range(0, len(vertices) - 2, 2)]
        item = solid(label, vertices, faces, pigment, (0, 0, 0), root)
        for poly in item.data.polygons:
            poly.use_smooth = True
        if label == name:
            wall = item.modifiers.new("Espesor del soporte", "SOLIDIFY")
            wall.thickness = 0.014
            wall.offset = 0
        return item

    main = patch(name, -1, 1, 0, 1, finish(color), 74, 0)
    for side in (-1, 1):
        patch("Canto del negativo", 0.771 * side, side, 0, 1, border, 71, 0.009)
        for index in range(holes):
            patch(
                "Perforación de guía",
                0.836 * side,
                0.938 * side,
                (index + 0.13) / holes,
                (index + 0.702) / holes,
                steel,
                3,
                0.023,
            )
    return main


def handset(device):
    body = child(device, "Teléfono")
    body.rotation_euler = (0, 0, 0)
    for item in child(device, "Reproducción").children_recursive:
        item.hide_render = True
    return body


def playback():
    scene, phone = set_up("P1", "salon")
    place(phone, (-0.702, 0.257, 2.611), (-7, -8, 5), 1.594)
    screen = handset(phone)
    chalk = finish("fff9ea", 0.66)
    yellow = finish("ffbd18", 0.91)
    type_line("¿Retirás", (0, -0.211, 1.006), 1.087, chalk, screen, "bricolagegrotesque", 0.012, 0.002)
    type_line("un usado", (0, -0.211, 0.741), 1.178, chalk, screen, "bricolagegrotesque", 0.012, 0.002)
    type_line("el viernes?", (0, -0.212, 0.421), 1.251, yellow, screen, "bricolagegrotesque", 0.011, 0.002)
    prism(
        "Reproducción",
        [(-0.092, -0.112), (0.124, 0), (-0.092, 0.112)],
        0.038,
        yellow,
        (0, -0.223, 0.068),
        screen,
        edge=0.009,
    )
    for position, length, material in [(0.034, 1.131, finish("8294a4")), (-0.226, 0.617, yellow)]:
        block(
            "Progreso del ejemplo",
            (position, -0.231 if position < 0 else -0.213, -1.108),
            (length, 0.025, 0.031),
            material,
            screen,
            edge=0.012,
        )
    disk("Lectura del reel", (0.077, -0.247, -1.108), 0.047, 0.021, yellow, screen)
    strip = mount("Proyección en el espacio")

    def route(t):
        return (-0.56 + 0.33 * t + 2.866 * t * t, -0.135 - 5.46 * t, 1.523 - 0.797 * (1 - (1 - t) ** 3))

    film("La cinta se vuelve ruta", strip, route, lambda t: 1.624 + t * 1.432, (0, 0, 1), "184079", 22)
    for index in range(14):
        line("Divisoria de carril", [route(index / 14), route((index + 0.484) / 14)], 0.023, chalk, strip)
    location = Vector(route(0.511))
    place_car = prop("A2", location, 0.612, (0, -1, -56), strip)
    for wheel in place_car.children_recursive:
        if wheel.name.startswith("Rueda") and wheel.type == "EMPTY":
            wheel.rotation_euler.y = 0.165
    lens(scene, (0, -1.72, 2.49), 5.079, -7, 18, 62)
    studio(scene)
    return scene


def to_clock(progress):
    """Centre of the single original strip up to the flip clock."""
    return (-2.846 * (1 - progress) ** 2.94, 0.18 - 1.776 * (1 - progress), -1.321 + 3.036 * progress)


def to_network(progress, side):
    """A branch starts behind the clock and meets the lower edge of its emblem."""
    return (
        side * (0.026 + 1.411 * sin(progress * pi / 2)),
        0.174 + 0.343 * cos(pi * progress),
        1.66 + 2.297 * progress,
    )


def publishing():
    scene, clock = set_up("H2", "edicion")
    place(clock, (0, -0.404, 1.782), (0, 0, 0), 0.835)
    child(clock, "Hora de salida").rotation_euler = (0, 0, 0)
    for sign, code, color in [(-1, "I1", "a22263"), (1, "F1", "1b64ca")]:
        network = mount("Destino " + code)
        prop(code, (sign * 1.293, -0.021, 4.65), 0.691, (-1, sign * 5, -sign * 12), network)

        def route(t):
            return to_network(t, sign)

        film("Copia compartida " + code, network, route, lambda t: 0.635 + 0.417 * t, (0, -1, 0), color, 10)
        prop("A2", (sign * 1.28, -0.59, 2.947), 0.305, (0, 0, -26), network)
    film("Un solo original", None, to_clock, lambda t: 1.525 - 0.325 * t, (0, -1, 0), "1462a0", 14)
    prop("A2", (-0.117, -0.823, 0.133), 0.465, (0, 0, -26))
    lens(scene, (0, -0.465, 2.348), 5.474, 0, 7, 60)
    studio(scene)
    return scene
