"""Dos autos de estudio originales. Carrocería por secciones y cuatro ruedas articuladas."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from taller import box, cos, disk, link, material, mesh, pi, pivot, power, radians, ring, roundform, sin, tube
from acabados import black_gum, onyx
from personaje import carbon, chrome, cream, gasket, gold, metal, rubber
from biblioteca import expose, product_stage
from piezas import gilt_material, red_body, sun, tungsten, white_light

tread = material("Neumático", "11121a", 0.019, 0.534, 0.015, texture=97)
window = material("Cristal ahumado", "0b1b2b", 0.582, 0.143, 0.62)
turn_light = material("Intermitente", "ff610c", 0.123, 0.21, 0.18, 1.275)
stripe = material("Marfil de carreras", "fff1c6", 0.119, 0.233, 0.43)
signal_red = material("Luz trasera", "ee1011", 0.21, 0.188, 0.32, 0.625)
clearcoat = material("Rojo granate tricapa", "b20823", 0.49, 0.188, 0.687)


def coach(parent, name, sections, mat, exponent=0.54):
    # Cada sección define ancho inferior y superior, base y coronamiento.
    shape = []
    faces = []
    count = 48
    for x, bottom, top, hem, roof in sections:
        for index in range(count):
            theta = index * 2 * pi / count
            ratio = (power(sin(theta), exponent) + 1) / 2
            z = bottom + (top - bottom) * ratio
            y = (hem + ratio * (roof - hem)) * power(cos(theta), exponent)
            shape.append((x, y, z))
    for index in range(len(sections) - 1):
        for j in range(count):
            here = index * count + j
            after = index * count + (j + 1) % count
            faces.append((here, after, after + count, here + count))
    faces.append(tuple(reversed(range(count))))
    faces.append(tuple(range(len(shape) - count, len(shape))))
    obj = mesh(name, shape, faces, mat, parent)
    smooth = obj.modifiers.new("Fluidez de la chapa", "SUBSURF")
    smooth.levels = 2
    smooth.render_levels = 2
    return obj


def wheels(root, side, front, retro, paint):
    x = (1.246 if retro else 1.336) * front
    y = 0.904 * side
    z = 0.441 if retro else 0.461
    wheel = pivot(
        ("Rueda delantera" if front == 1 else "Rueda trasera") + (" derecha" if side == 1 else " izquierda"),
        (x, y, z),
        root,
    )

    def face(name, offset, radius, depth, mat, edge=0.012):
        return disk(name, (0, offset * side, 0), radius, depth, mat, wheel, (0, side, 0), edge)

    def bezel(name, offset, radius, thick, mat):
        return ring(name, (0, offset * side, 0), radius, thick, mat, wheel, (0, 1, 0))

    radius = z + 0.007
    face("Cubierta", 0.009, radius, 0.328, tread, 0.074)
    face("Flanco", 0.157, radius * 0.876, 0.043, tread)
    for offset in (-0.075, 0, 0.075):
        bezel("Canal", offset, radius - 0.002, 0.008, gasket)
    bezel("Tira perimetral", 0.172, radius * 0.825, 0.019, cream if retro else rubber)
    bezel("Labio de llanta", 0.179, radius * 0.69, 0.041, chrome)
    face("Fondo de rueda", 0.162, radius * 0.657, 0.058, onyx)
    face("Freno", 0.187, 0.198, 0.041, tungsten)
    for item in range(10 if not retro else 12):
        angle = item * 2 * pi / (10 if not retro else 12)
        px, pz = sin(angle), cos(angle)
        if retro:
            link(
                "Radio",
                (px * 0.135, side * 0.198, pz * 0.135),
                (px * 0.299, 0.191 * side, pz * 0.299),
                0.031,
                gold,
                wheel,
                0.417,
            )
        else:
            for delta in (-0.046, 0.046):
                link(
                    "Radio tallado",
                    (px * 0.065, side * 0.211, pz * 0.065),
                    (sin(angle + delta) * 0.324, 0.195 * side, cos(angle + delta) * 0.324),
                    0.021,
                    chrome if item % 2 == 0 else metal,
                    wheel,
                    0.498,
                )
    if retro:
        roundform("Taza cromada", (0, 0.191 * side, 0), (0.427, 0.141, 0.427), chrome, wheel, 1)
    face("Centro", 0.243 if retro else 0.209, 0.096, 0.063, paint if retro else black_gum, 0.021)
    face("Punto de eje", 0.286 if retro else 0.247, 0.039, 0.018, gilt_material)
    for index in range(5):
        angle = index * 2 * pi / 5
        disk(
            "Tuerca",
            (0.069 * sin(angle), (0.279 if retro else 0.243) * side, 0.069 * cos(angle)),
            0.011,
            0.019,
            chrome,
            wheel,
            (0, 1, 0),
            segments=6,
        )
    # El paso de rueda deja ver las ruedas al girar la cámara.
    points = [
        (x + (radius + 0.028) * cos(radians(degree)), side * 0.988, z + (radius + 0.022) * sin(radians(degree)))
        for degree in range(-11, 194, 12)
    ]
    tube("Guardabarros", points, 0.041, paint if retro else black_gum, root)
    tube(
        "Pestaña de rueda",
        [(px, py + 0.014 * side, pz + 0.024) for px, py, pz in points],
        0.011,
        chrome if retro else paint,
        root,
    )


def coupe(root, retro):
    paint = sun if retro else clearcoat
    detail = chrome if retro else onyx
    if retro:
        sections = [
            (-2.004, 0.437, 0.983, 0.649, 0.693),
            (-1.946, 0.347, 1.057, 0.824, 0.813),
            (-1.766, 0.295, 1.106, 0.954, 0.914),
            (-1.49, 0.268, 1.121, 0.985, 0.935),
            (-0.92, 0.259, 1.082, 0.982, 0.923),
            (0.232, 0.247, 1.063, 0.965, 0.932),
            (1.213, 0.267, 1.038, 0.985, 0.918),
            (1.681, 0.321, 1.026, 0.939, 0.882),
            (1.874, 0.391, 0.986, 0.85, 0.792),
            (1.969, 0.452, 0.931, 0.744, 0.697),
        ]
        cab = [
            (-1.73, 0.988, 1.105, 0.773, 0.73),
            (-1.634, 1.014, 1.289, 0.827, 0.753),
            (-1.305, 1.04, 1.782, 0.864, 0.716),
            (-0.965, 1.059, 1.927, 0.87, 0.735),
            (-0.432, 1.041, 1.964, 0.888, 0.764),
            (0.039, 1.01, 1.893, 0.876, 0.734),
            (0.347, 1.012, 1.758, 0.861, 0.735),
            (0.853, 1.006, 1.12, 0.844, 0.757),
            (0.938, 1.012, 1.055, 0.793, 0.749),
        ]
        roof = [
            (-1.456, 1.651, 1.688, 0.69, 0.637),
            (-1.271, 1.755, 1.87, 0.76, 0.694),
            (-0.957, 1.827, 1.948, 0.776, 0.723),
            (-0.399, 1.835, 1.98, 0.781, 0.728),
            (0.112, 1.752, 1.901, 0.779, 0.727),
            (0.41, 1.655, 1.726, 0.694, 0.658),
        ]
    else:
        sections = [
            (-2.267, 0.429, 0.979, 0.727, 0.717),
            (-2.207, 0.322, 1.085, 0.911, 0.873),
            (-1.947, 0.237, 1.146, 0.99, 0.939),
            (-1.338, 0.26, 1.153, 1.0, 0.954),
            (-0.744, 0.212, 1.109, 0.954, 0.914),
            (0.137, 0.223, 1.028, 0.96, 0.921),
            (1.256, 0.239, 0.987, 0.982, 0.961),
            (1.886, 0.258, 0.914, 0.96, 0.881),
            (2.133, 0.289, 0.834, 0.874, 0.825),
            (2.211, 0.323, 0.74, 0.799, 0.715),
        ]
        cab = [
            (-1.956, 1.094, 1.15, 0.799, 0.684),
            (-1.462, 1.026, 1.372, 0.857, 0.701),
            (-0.897, 1.037, 1.666, 0.866, 0.706),
            (-0.439, 1.012, 1.766, 0.897, 0.742),
            (0.091, 1.018, 1.721, 0.892, 0.737),
            (0.357, 0.956, 1.644, 0.861, 0.739),
            (1.21, 0.934, 1.059, 0.855, 0.733),
            (1.319, 0.898, 0.958, 0.812, 0.723),
        ]
        roof = [
            (-1.584, 1.262, 1.347, 0.683, 0.617),
            (-0.916, 1.594, 1.699, 0.723, 0.672),
            (-0.437, 1.677, 1.798, 0.738, 0.69),
            (0.032, 1.637, 1.777, 0.726, 0.681),
            (0.404, 1.563, 1.647, 0.697, 0.650),
        ]
    coach(root, "Carrocería", sections, paint, 0.514)
    coach(root, "Cristal panorámico", cab, window, 0.407)
    coach(root, "Techo", roof, stripe if retro else paint, 0.59)
    box("Fondo plano", (0, 0, 0.269), (3.81, 1.769, 0.09), black_gum, root, 0.042)
    for side in (-1, 1):
        for front in (-1, 1):
            wheels(root, side, front, retro, paint)

        def rail(name, positions, thickness, mat):
            tube(name, [(x, side * y, z) for x, y, z in positions], thickness, mat, root)

        if retro:
            rail(
                "Pilar delantero",
                [(0.856, 0.785, 1.025), (0.566, 0.746, 1.39), (0.181, 0.679, 1.839)],
                0.069,
                cream,
            )
            rail(
                "Pilar central",
                [(-0.623, 0.858, 1.047), (-0.626, 0.825, 1.472), (-0.638, 0.738, 1.874)],
                0.057,
                carbon,
            )
            rail(
                "Pilar trasero",
                [(-1.599, 0.767, 1.04), (-1.445, 0.738, 1.384), (-1.135, 0.683, 1.787)],
                0.086,
                cream,
            )
            rail(
                "Zócalo de ventanilla",
                [(-1.723, 0.784, 1.079), (-0.782, 0.899, 1.092), (0.453, 0.902, 1.043), (0.871, 0.838, 1.027)],
                0.028,
                chrome,
            )
        else:
            rail(
                "Parante delantero",
                [(1.181, 0.774, 0.939), (0.786, 0.714, 1.286), (0.172, 0.626, 1.663)],
                0.069,
                paint,
            )
            rail(
                "Viga de techo",
                [(-1.917, 0.737, 1.06), (-1.24, 0.686, 1.411), (-0.742, 0.638, 1.661)],
                0.092,
                paint,
            )
            rail(
                "Parante central",
                [(-0.629, 0.849, 1.097), (-0.682, 0.833, 1.395), (-0.803, 0.71, 1.616)],
                0.045,
                onyx,
            )
            rail(
                "Línea de cintura",
                [(-1.841, 0.787, 1.127), (-0.344, 0.925, 1.077), (0.968, 0.9, 0.987), (1.274, 0.814, 0.922)],
                0.023,
                onyx,
            )
        rail(
            "Moldura inferior",
            [(-0.762, 0.947, 0.365), (-0.06, 0.991, 0.338), (0.766, 0.962, 0.366)],
            0.048,
            detail,
        )
        rail(
            "Puerta",
            [
                (-0.623, 0.926, 1.032),
                (-0.674, 0.97, 0.749),
                (-0.647, 0.967, 0.403),
                (0.459, 0.977, 0.41),
                (0.604, 0.979, 0.666),
                (0.615, 0.943, 0.99),
            ],
            0.009,
            carbon,
        )
        box("Manija", (-0.424, 0.975 * side, 0.874), (0.259, 0.059, 0.059), chrome, root, 0.029)
        link(
            "Retrovisor · vástago",
            (0.492, 0.867 * side, 1.054),
            (0.493, 1.039 * side, 1.209),
            0.037,
            detail,
            root,
        )
        roundform(
            "Retrovisor",
            (0.498, side * 1.083, 1.218),
            (0.271, 0.317, 0.193),
            stripe if retro else paint,
            root,
            0.707,
        )
        roundform("Espejo", (0.405, side * 1.086, 1.221), (0.087, 0.264, 0.151), tungsten, root, 0.761)
        if retro:
            for x, radius, mat in (
                (1.842, 0.251, paint),
                (1.915, 0.202, chrome),
                (1.954, 0.169, gasket),
                (1.989, 0.14, white_light),
            ):
                disk("Óptica", (x, side * 0.628, 0.829), radius, 0.12, mat, root, (1, side * 0.102, 0.046), 0.04)
            ring("Aro de faro", (2.043, side * 0.635, 0.832), 0.117, 0.012, gilt_material, root, (1, 0, 0))
            roundform(
                "Intermitente", (1.979, side * 0.674, 0.529), (0.093, 0.173, 0.081), turn_light, root, 0.692
            )
        else:
            roundform(
                "Óptica",
                (2.106, side * 0.638, 0.704),
                (0.211, 0.553, 0.199),
                onyx,
                root,
                0.667,
                (side * 0.133, -0.221, side * -0.479),
            )
            rail(
                "Óptica · base",
                [(2.274, 0.414, 0.684), (2.18, 0.681, 0.704), (2.051, 0.826, 0.756), (1.901, 0.862, 0.783)],
                0.085,
                onyx,
            )
            rail(
                "Led frontal",
                [(2.358, 0.428, 0.724), (2.27, 0.711, 0.755), (2.117, 0.903, 0.79), (1.92, 0.951, 0.821)],
                0.026,
                white_light,
            )
            rail("Luz de giro", [(2.244, 0.744, 0.683), (2.132, 0.881, 0.714)], 0.019, turn_light)
        back = -1.999 if retro else -2.264
        roundform("Piloto trasero", (back, side * 0.619, 0.802), (0.142, 0.39, 0.187), signal_red, root, 0.564)
        disk("Escape", (back, side * 0.579, 0.354), 0.092, 0.266, chrome, root, (1, 0, 0))
        disk("Interior de escape", (back - 0.131, side * 0.579, 0.354), 0.071, 0.009, gasket, root, (1, 0, 0))
    nose = 1.978 if retro else 2.199
    if retro:
        box("Paragolpes delantero", (1.93, 0, 0.418), (0.232, 1.807, 0.13), chrome, root, 0.061)
        box("Paragolpes trasero", (-1.959, 0, 0.442), (0.202, 1.802, 0.117), chrome, root, 0.055)
        roundform("Radiador", (nose, 0, 0.687), (0.135, 0.836, 0.399), gasket, root, 0.62)
        for index in range(5):
            link(
                "Lama",
                (nose + 0.067, -0.357, 0.558 + 0.061 * index),
                (nose + 0.067, 0.357, 0.558 + 0.061 * index),
                0.012,
                chrome,
                root,
            )
        disk("Emblema", (nose + 0.088, 0, 0.735), 0.076, 0.044, red_body, root, (1, 0, 0))
    else:
        roundform("Entrada de aire", (2.187, 0, 0.47), (0.164, 1.707, 0.446), gasket, root, 0.446)
        for index in range(-10, 11):
            box(
                "Rejilla",
                (2.275, 0.073 * index, 0.456),
                (0.041, 0.021, 0.229 if abs(index) < 9 else 0.168),
                metal,
                root,
                0.009,
            )
        roundform("Spoiler", (2.133, 0, 0.262), (0.367, 1.958, 0.091), onyx, root, 0.411)
        for side in (-1, 1):
            tube(
                "Nervio de capó",
                [(1.209, 0.491 * side, 0.987), (1.678, 0.536 * side, 0.943), (2.061, 0.473 * side, 0.825)],
                0.014,
                paint,
                root,
            )
    return root


def present(option, draft):
    retro = option == "A1"
    title = "Compacto · ámbar" if retro else "Coupé · granate"
    root = pivot(title)
    coupe(root, retro)
    product_stage(
        root,
        0.913,
        0.779 if retro else 0.802,
        9.632 if retro else 10.176,
        62,
        "gris" if retro else "carbon",
        2.104,
    )
    if draft:
        expose(root, option, title, "objetos", 536, 356, 11, False)
    else:
        expose(root, option, title, "objetos", 978, 648, 29)


if __name__ == "__main__":
    present(sys.argv[-1], sys.argv[-2] == "vista")
