"""Piezas para la programación, la pantalla y la respuesta personal."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from taller import box, cos, disk, link, material, mesh, pi, pivot, ribbon, roundform, sin
from acabados import black_gum, bronze, midnight, onyx, ruby, sapphire, stroke
from personaje import carbon, chrome, cream, gasket, gold, metal
from biblioteca import expose, product_stage
from piezas import (
    blue_body,
    front_disc,
    front_ring,
    gilt_material,
    ice,
    marker,
    red_body,
    sun,
    title_line,
    tungsten,
    typeface,
    white_light,
)

turquoise = material("Esmalte verde agua", "0dbea3", 0.231, 0.199, 0.43)
paper = material("Papel · fibra satinada", "fffbe5", 0.019, 0.388, 0.115, texture=145)
tan = material("Papel · cara interior", "eab668", 0.211, 0.357, 0.181, texture=169)
ocean = material("Azul tinta", "163c74", 0.443, 0.232, 0.342)
green = material("Luz de confirmación", "39e6a4", 0.214, 0.189, 0.312, 0.267)
cyan = material("Vítreo · azul", "05a2fc", 0.28, 0.187, 0.5)


def clock(root, option):
    body = pivot("Hora de salida", (0, 0, -0.028), root, (-0.047, 0.091, 0))
    if option == 1:
        for name, y, radius, depth, mat, edge in [
            ("Caja", 0.059, 1.415, 0.715, blue_body, 0.184),
            ("Bisel", -0.181, 1.341, 0.308, gilt_material, 0.091),
            ("Cuadrante", -0.296, 1.213, 0.118, ice, 0.026),
        ]:
            front_disc(name, (0, y, 0), radius, depth, mat, body, edge)
        front_ring("Aro interior", (0, -0.36, 0), 1.155, 0.021, onyx, body)
        for index in range(60):
            turn = index * 2 * pi / 60
            major = index % 5 == 0
            x, z = sin(turn), cos(turn)
            first = 0.899 if major else 1.064
            link(
                "Índice horario" if major else "Marca de minuto",
                (x * first, -0.379, z * first),
                (x * 1.103, -0.379, z * 1.103),
                0.045 if major else 0.011,
                midnight if major else carbon,
                body,
                0.455,
            )
        for name, angle, depth, reach, radius, mat in [
            ("Minutero", 0, -0.414, 0.892, 0.054, midnight),
            ("Horario", -pi / 3, -0.481, 0.642, 0.074, ruby),
            ("Segundero", 2.56, -0.552, 0.942, 0.018, red_body),
        ]:
            arm = pivot(name, (0, depth, 0), body, (0, angle, 0))
            link("Aguja", (0, 0, -0.173), (0, 0, reach), radius, mat, arm, 0.453)
        front_disc("Centro", (0, -0.571, 0), 0.117, 0.135, midnight, body)
        front_disc("Pasador", (0, -0.662, 0), 0.063, 0.07, gold, body)
        disk("Corona", (0, 0, 1.443), 0.174, 0.142, gold, body)
        for index in range(18):
            angle = 2 * pi * index / 18
            link(
                "Agarre",
                (0.17 * cos(angle), 0.17 * sin(angle), 1.396),
                (0.17 * cos(angle), 0.17 * sin(angle), 1.486),
                0.009,
                bronze,
                body,
            )
    else:
        body.rotation_euler.y = -0.044
        for name, y, size, mat in [
            ("Reloj de mesa", 0, (3.383, 0.98, 1.864), red_body),
            ("Bisel", -0.231, (3.326, 0.641, 1.791), bronze),
            ("Pantalla", -0.347, (3.184, 0.536, 1.658), gasket),
        ]:
            roundform(name, (0, y, 0.047), size, mat, body, 0.412, segments=88)
        for side in (-1, 1):
            panel = pivot(
                "Tambor de hora" if side == -1 else "Tambor de minutos", (side * 0.709, -0.618, 0.05), body
            )
            roundform("Solapa", (0, 0, 0), (1.317, 0.127, 1.201), carbon, panel, 0.241)
            title_line(
                panel,
                "Hojas de cifras",
                "10" if side == -1 else "00",
                typeface("anton"),
                0.972,
                0,
                0.023,
                0.003,
                ice,
                1.037,
                -0.08,
            )
            box("Corte del tambor", (0, -0.124, 0), (1.266, 0.028, 0.034), onyx, panel, 0.009)
            for edge in (-1, 1):
                disk("Eje de las hojas", (edge * 0.59, -0.092, 0), 0.054, 0.078, chrome, panel, (1, 0, 0))
            roundform("Pata", (side * 1.033, 0, -0.861), (0.386, 0.627, 0.252), gasket, body, 0.531)
        for level in (-0.114, 0.188):
            front_disc("Dos puntos", (0, -0.647, level), 0.037, 0.062, marker, body)
        box("Pulsador", (0.867, 0, 1.013), (0.726, 0.49, 0.144), gilt_material, body, 0.061)
    return 7.281 if option == 2 else 6.982, 0.384, 1.61


def airplane(parent, mat, under):
    wing = pivot("Pliegues", parent=parent)
    # Un doblez longitudinal y dos alas por separado para animar el despliegue.
    tip = (1.471, -0.145, 0.832)
    vertices = [
        tip,
        (-1.586, -0.868, 0.344),
        (-1.224, -0.042, -0.198),
        (-1.179, 0.036, -0.857),
        (-1.124, 0.145, -0.139),
        (-1.466, 1.107, 0.445),
    ]
    for index, (first, second) in enumerate(((1, 2), (2, 3), (3, 4), (4, 5))):
        panel = mesh(
            "Pliegue",
            [vertices[0], vertices[first], vertices[second]],
            [(0, 1, 2)],
            mat if index in (0, 3) else under,
            wing,
            smooth=False,
        )
        shell = panel.modifiers.new("Grosor del papel", "SOLIDIFY")
        shell.thickness = 0.051
        rim = panel.modifiers.new("Pliegue suave", "BEVEL")
        rim.width = 0.019
        rim.segments = 3
    return wing


def message(root, option):
    if option == 1:
        plane = airplane(root, paper, tan)
        plane.rotation_euler = (0.054, -0.217, 0.692)
        plane.location = (0.106, 0, -0.062)
        return 6.683, 0.222, 1.718
    container = pivot("Mensaje", (0, 0, 0), root, (-0.072, -0.084, 0.012))
    # Cada paño del sobre es una pieza con su propia bisagra.
    box("Sobre", (0, 0.124, -0.336), (2.84, 0.37, 1.778), ocean, container, 0.146)
    ribbon(
        "Tapa",
        [(-1.347, 0.167, 0.459), (0, 0.219, 1.473), (1.347, 0.167, 0.459)],
        0.127,
        blue_body,
        container,
        0.046,
    )
    note = pivot("Mensaje recibido", (0, -0.102, 0.334), container, (0, 0.084, 0))
    box("Hoja", (0, 0, -0.024), (2.141, 0.122, 1.557), paper, note, 0.052)
    for index, width in enumerate((1.385, 0.954)):
        link(
            "Texto",
            (-0.766, -0.091, 0.05 - 0.204 * index),
            (-0.766 + width, -0.091, 0.05 - 0.204 * index),
            0.032,
            midnight,
            note,
        )
    for index, x in enumerate((-0.57, -0.31, -0.05)):
        front_disc("Punto", (x, -0.091, 0.366), 0.083, 0.068, (red_body, sun, turquoise)[index], note)
    for side in (-1, 1):
        ribbon(
            "Pliegue lateral",
            [(1.386 * side, -0.247, 0.474), (side * 0.017, -0.27, -0.343), (1.386 * side, -0.247, -1.166)],
            0.169,
            blue_body,
            container,
            0.055,
        )
    ribbon(
        "Solapa frontal",
        [
            (-1.39, -0.336, -1.181),
            (-1.39, -0.336, -1.022),
            (0, -0.366, -0.173),
            (1.39, -0.336, -1.022),
            (1.39, -0.336, -1.181),
        ],
        0.146,
        ocean,
        container,
        0.05,
    )
    front_disc("Lacre", (0, -0.395, -0.482), 0.316, 0.147, red_body, container, 0.044)
    front_ring("Lacre · borde", (0, -0.465, -0.482), 0.251, 0.024, gilt_material, container)
    stroke(
        "Confirmación",
        [(-0.126, -0.48, -0.481), (-0.038, -0.51, -0.574), (0.146, -0.491, -0.389)],
        0.035,
        cream,
        container,
    )
    return 6.893, 0.425, 1.617


def cell(root, option):
    if option == 1:
        phone = pivot("Teléfono", parent=root, rotation=(-0.101, -0.137, 0.023))
        for name, lev, dimensions, mat in [
            ("Marco", 0.018, (1.68, 0.267, 3.278), chrome),
            ("Junta", -0.039, (1.649, 0.246, 3.237), gasket),
            ("Cristal", -0.089, (1.558, 0.192, 3.152), midnight),
        ]:
            roundform(name, (0, lev, 0), dimensions, mat, phone, (0.273, 0.719), segments=108)
        # Módulo de cámara física dentro del vidrio.
        roundform("Sensores", (0, -0.188, 1.386), (0.447, 0.036, 0.117), onyx, phone, 0.672)
        front_disc("Lente", (0.151, -0.212, 1.387), 0.035, 0.012, sapphire, phone)
        for level in (0.611, 0.252):
            box("Volumen", (0.844, 0.016, level), (0.039, 0.128, 0.298), metal, phone, 0.019)
        link("Inicio", (-0.237, -0.191, -1.379), (0.237, -0.191, -1.379), 0.012, ice, phone)
        center = pivot("Reproducción", (0, -0.215, 0), phone)
        front_disc("Aro", (0, 0, 0), 0.555, 0.089, onyx, center)
        front_ring("Progreso", (0, -0.039, 0), 0.516, 0.032, sun, center)
        ribbon(
            "Reproducir",
            [(-0.154, -0.179, 0.301), (0.309, -0.179, 0), (-0.154, -0.179, -0.301)],
            0.128,
            cream,
            center,
            0.049,
        )
        return 7.194, 0.441, 1.649
    player = pivot("Proyector portátil", parent=root, rotation=(0, -0.021, 0))
    roundform("Chasis", (-0.157, 0, -0.278), (2.597, 1.459, 1.536), blue_body, player, 0.491)
    for x in (-0.778, 0.496):
        disc = pivot("Arrastre", (x, 0.077, 0.818), player)
        front_disc("Carrete", (0, 0, 0), 0.626, 0.324, gold, disc)
        for index in range(5):
            phase = index * 2 * pi / 5
            px, pz = 0.388 * cos(phase), 0.388 * sin(phase)
            front_disc("Aligerado", (px, -0.158, pz), 0.134, 0.022, gasket, disc)
        front_disc("Eje", (0, -0.19, 0), 0.15, 0.111, tungsten, disc)
        front_disc("Racor", (0, -0.25, 0), 0.077, 0.074, gold, disc)
    lens = pivot("Óptica", (0.494, -0.693, -0.23), player, rotation=(0, 0, 0.224))
    for level, radius, depth, mat in (
        (0, 0.583, 0.335, black_gum),
        (-0.202, 0.537, 0.269, bronze),
        (-0.456, 0.527, 0.328, onyx),
        (-0.629, 0.55, 0.077, gold),
        (-0.664, 0.471, 0.04, black_gum),
    ):
        front_disc("Objetivo", (0, level, 0), radius, depth, mat, lens)
    roundform("Óptica convexa", (0, -0.667, 0), (0.824, 0.25, 0.824), sapphire, lens, 1)
    front_ring("Enfoque", (0, -0.704, 0), 0.369, 0.026, cyan, lens)
    front_disc("Destello", (0, -0.794, 0), 0.148, 0.025, white_light, lens, 0.009)
    for index in range(5):
        link(
            "Refrigeración",
            (-1.008, -0.734, 0.017 - 0.115 * index),
            (-0.336, -0.734, 0.017 - 0.115 * index),
            0.029,
            onyx,
            player,
        )
    for side in (-1, 1):
        for rear in (-1, 1):
            link(
                "Pata",
                (side * 0.904 - 0.134, 0.413 * rear, -0.849),
                (side * 1.096 - 0.134, 0.529 * rear, -1.334),
                0.096,
                tungsten,
                player,
            )
    return 7.144, 0.484, 1.579


def publish(key, test):
    title, design = {"H": ("Hora de publicación", clock), "P": ("Reproducción", cell), "E": ("Envío", message)}[
        key[0]
    ]
    name = title + " · " + key
    root = pivot(name, (0, 0, 1.694))
    distance, angle, focus = design(root, int(key[-1]))
    product_stage(
        root,
        focus,
        angle,
        distance,
        60,
        "gris" if key.endswith("1") else "carbon",
        1.343 if key != "E1" else 2.455,
    )
    if test:
        expose(root, key, name, "objetos", 363, 363, 9, False)
    else:
        expose(root, key, name, "objetos", 633, 633, 23)


if __name__ == "__main__":
    publish(sys.argv[-1], sys.argv[-2] == "vista")
