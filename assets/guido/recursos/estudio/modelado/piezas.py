"""Create independently controlled physical props for the insurance reel."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from taller import (
    SOURCE,
    Vector,
    box,
    bpy,
    cos,
    disk,
    link,
    material,
    mesh,
    pi,
    pivot,
    ribbon,
    ring,
    roundform,
    sin,
    tube,
)
from acabados import bronze, champagne, midnight, onyx, signal, stroke
from personaje import carbon, chrome, cream, gasket, gold
from biblioteca import expose, product_stage
from tipos import title_line

sun = material("Laca · yema", "ffad10", 0.263, 0.169, 0.54)
red_body = material("Laca · bermellón", "cd1825", 0.342, 0.21, 0.56)
blue_body = material("Laca · ultramar", "17376a", 0.5, 0.199, 0.373)
ice = material("Porcelana · hielo", "e9f3ff", 0.175, 0.204, 0.441)
tungsten = material("Acero al tungsteno", "545969", 0.879, 0.188, 0.279)
marker = material("Luz ámbar", "ffc52d", 0.114, 0.17, 0.299, 1.71)
white_light = material("Luz marfil", "fff4c6", 0.17, 0.212, 0.18, 2.2)
green_light = material("Luz jade", "0cdb9f", 0.183, 0.195, 0.251, 1.3)
playback = material("Vidrio de pantalla", "030716", 0.478, 0.26, 0.313)


def typeface(name="bricolagegrotesque"):
    path = str(SOURCE.parents[1] / "fuentes" / (name + "-3d.ttf"))
    font = bpy.data.fonts.load(path, check_existing=True)
    if not font.packed_file:
        font.pack()
    return font


def front_disc(name, center, radius, length, material, parent, edge=0.018):
    return disk(name, center, radius, length, material, parent, (0, -1, 0), edge)


def front_ring(name, center, radius, pipe, material, parent):
    return ring(name, center, radius, pipe, material, parent, (0, -1, 0))


def cutout(object_, name, center, radius, depth):
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=64, radius=radius, depth=depth, location=center, rotation=(pi / 2, 0, 0)
    )
    cutter = bpy.context.object
    cutter.name = "Corte · " + name
    cutter.parent = object_.parent
    cut = object_.modifiers.new(name, "BOOLEAN")
    cut.operation = "DIFFERENCE"
    cut.solver = "EXACT"
    cut.object = cutter
    cutter.hide_render = True
    cutter.hide_set(True)
    object_.modifiers.move(len(object_.modifiers) - 1, 0)


def inquiry(root, option):
    if option == 1:
        mark = pivot("Pregunta", parent=root, rotation=(0, 0.122, 0))
        points = [
            (-0.791, -0.022, 0.528),
            (-0.715, 0, 0.851),
            (-0.466, 0, 1.106),
            (0.084, 0, 1.238),
            (0.643, 0, 1.019),
            (0.767, 0, 0.575),
            (0.516, 0, 0.233),
            (0.092, 0, -0.09),
            (0.007, 0, -0.462),
        ]
        stroke("Cristal de caramelo", points, 0.266, sun, mark)
        ring("Extremo de luz", (0, 0, -0.499), 0.259, 0.012, gilt_material, mark)
        for level, radius, mat in ((-0.579, 0.259, gold), (-0.635, 0.215, midnight), (-0.677, 0.197, marker)):
            disk("Rosca", (0, 0, level), radius, 0.061, mat, mark)
        roundform("Punto", (0, 0, -1.088), (0.642, 0.642, 0.642), red_body, mark, 1)
        ring("Línea de luz", (0, 0, -1.09), 0.315, 0.015, gilt_material, mark, (0, 0, 1))
    else:
        bubble = pivot("Diálogo", (0.044, 0, 0.124), root, (0, -0.118, 0))
        roundform("Globo de pregunta", (0, 0, 0), (3.271, 0.957, 2.379), blue_body, bubble, 0.768, segments=96)
        ribbon(
            "Cola de viñeta",
            [(-1.19, -0.251, -0.611), (-1.271, -0.231, -1.483), (-0.158, -0.266, -0.87)],
            0.402,
            blue_body,
            bubble,
            0.079,
        )
        title_line(bubble, "Pregunta", "?", typeface(), 0.872, 0.055, 0.099, 0.013, sun, 1, -0.488)
        for side in (-1, 1):
            for index in range(2):
                front_disc(
                    "Indicador",
                    (side * (0.941 + index * 0.165), -0.404 if not index else -0.36, 0.02),
                    0.043 - 0.011 * index,
                    0.048,
                    champagne,
                    bubble,
                )
    return 6.94, 0.416, 1.63


gilt_material = material("Latón claro", "ffce74", 0.82, 0.187, 0.22)


def spool(root):
    disc = pivot("Bobina", (-0.181, 0.048, 0.091), root, (-0.084, 0.136, -0.071))
    front_disc("Película", (0, 0, 0), 1.255, 0.516, onyx, disc, 0.041)
    for side in (-1, 1):
        plate = front_disc("Plato de bronce", (0, side * 0.294, 0), 1.334, 0.095, gold, disc, 0.037)
        for index in range(6):
            angle = index * pi / 3
            x, z = 0.809 * cos(angle), 0.809 * sin(angle)
            cutout(plate, "Vano de película", (x, side * 0.294, z), 0.295, 0.232)
            front_ring("Bisel", (x, side * 0.341, z), 0.305, 0.016, gilt_material, disc)
        for radius, pipe in ((1.246, 0.031), (1.185, 0.011), (0.406, 0.031), (0.324, 0.013)):
            front_ring("Grabado circular", (0, 0.337 * side, 0), radius, pipe, gilt_material, disc)
        for index in range(6):
            angle = index * pi / 3 + pi / 6
            x, z = 0.668 * cos(angle), 0.668 * sin(angle)
            front_disc("Rivet", (x, 0.342 * side, z), 0.033, 0.018, tungsten, disc)
    front_disc("Eje", (0, 0, 0), 0.284, 0.795, tungsten, disc)
    front_disc("Centro", (0, 0, 0), 0.169, 0.817, gilt_material, disc)
    front_disc("Huso", (0, 0, 0), 0.097, 0.826, onyx, disc)
    # The end of the film strip moves along all three axes.
    frames = 36

    def point(index):
        phase = index / frames
        return Vector(
            (0.448 + 1.34 * phase, 0.136 - 1.018 * phase, -1.145 + 0.373 * phase - 0.158 * sin(2 * pi * phase))
        )

    coords = [
        tuple(point(index) + Vector((0, side * 0.228, 0.054 * side)))
        for index in range(frames + 1)
        for side in (-1, 1)
    ]
    surface = mesh(
        "Cola de película", coords, [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(frames)], onyx, disc
    )
    surface.modifiers.new("Espesor", "SOLIDIFY").thickness = 0.024
    for side in (-1, 1):
        for index in range(1, frames, 3):
            shift = Vector((0, side * 0.187, 0.054 * side + 0.011))
            link("Perforación", point(index) + shift, point(index + 1.5) + shift, 0.022, champagne, disc, 0.38)
    return 7.04, 0.399, 1.604


def filming(root, option):
    if option == 1:
        return spool(root)
    clapper = pivot("Claqueta", (0, 0, -0.197), root, (0, -0.053, 0))
    box("Cuerpo", (0, 0, -0.072), (2.971, 0.432, 1.998), midnight, clapper, 0.165)
    box("Junta", (0, -0.001, 0.68), (3.012, 0.451, 0.054), bronze, clapper, 0.023)
    hinge = pivot("Bisagra", (-1.322, 0, 1.046), clapper, (0, -0.286, 0))
    for arm, offset, level in ((clapper, 0, 0.899), (hinge, 1.322, 0.201)):
        box("Listón", (offset, 0, level), (3.028, 0.476, 0.393), onyx, arm, 0.06)
        for index in range(-2, 3):
            x = offset + index * 0.559
            ribbon(
                "Marca diagonal",
                [
                    (x - 0.068, -0.247, level + 0.184),
                    (x + 0.199, -0.247, level + 0.184),
                    (x + 0.068, -0.247, level - 0.184),
                    (x - 0.199, -0.247, level - 0.184),
                ],
                0.025,
                ice,
                arm,
                0.009,
            )
    front_disc("Bisagra", (-1.322, -0.251, 1.046), 0.203, 0.122, gilt_material, clapper)
    front_disc("Eje", (-1.322, -0.324, 1.046), 0.109, 0.044, carbon, clapper)
    front_disc("Tornillo", (-1.322, -0.362, 1.046), 0.046, 0.027, gilt_material, clapper)
    ribbon(
        "Reproducir",
        [(-0.349, -0.409, 0.439), (0.561, -0.409, -0.143), (-0.349, -0.409, -0.721)],
        0.229,
        sun,
        clapper,
        0.084,
    )
    return 7.601, 0.422, 1.824


def keys(root, option):
    if option == 1:
        key = pivot("Llave mecánica", parent=root, rotation=(0.062, -0.605, 0))
        bow = front_disc("Cabezal", (0, 0, 0.826), 0.736, 0.461, sun, key, 0.093)
        cutout(bow, "Ojo de la llave", (0, 0, 0.904), 0.3, 1.11)
        for side in (-1, 1):
            front_ring("Alma de metal", (0, 0.231 * side, 0.904), 0.334, 0.04, gilt_material, key)
            front_ring("Borde exterior", (0, 0.231 * side, 0.826), 0.629, 0.016, gilt_material, key)
        box("Anclaje", (0, 0, 0.146), (0.628, 0.421, 0.299), midnight, key, 0.089)
        ribbon(
            "Dientes",
            [
                (-0.219, -0.104, 0.157),
                (-0.219, -0.104, -1.342),
                (-0.069, -0.104, -1.604),
                (0.248, -0.104, -1.456),
                (0.088, -0.104, -1.234),
                (0.248, -0.104, -1.047),
                (0.128, -0.104, -0.887),
                (0.268, -0.104, -0.739),
                (0.132, -0.104, -0.584),
                (0.227, -0.104, -0.398),
                (0.227, -0.104, 0.124),
            ],
            0.217,
            chrome,
            key,
            0.031,
        )
        box("Nervio", (-0.084, -0.124, -0.762), (0.054, 0.029, 1.27), tungsten, key, 0.012)
    else:
        key = pivot("Mando de auto", (0, 0, 0.33), root, (0.072, 0.438, -0.09))
        for mat, depth, width, height, y in [
            (midnight, 0.669, 1.364, 2.293, 0.079),
            (chrome, 0.556, 1.383, 2.251, -0.016),
            (onyx, 0.441, 1.297, 2.187, -0.137),
            (midnight, 0.227, 1.17, 2.076, -0.284),
        ]:
            roundform("Carcasa", (0, y, 0), (width, depth, height), mat, key, (0.498, 0.815), taper=0.052)
        for level in (-0.343, 0.399):
            roundform("Botón", (0, -0.377, level), (0.906, 0.187, 0.691), gasket, key, 0.512)
            box("Cierre", (0, -0.518, level - 0.066), (0.319, 0.073, 0.222), cream, key, 0.035)
            tube(
                "Candado",
                [
                    (x, -0.501, level + z)
                    for x, z in [
                        (-0.115, 0.023),
                        (-0.115, 0.138),
                        (0, 0.226),
                        (0.117, 0.138),
                        (0.117, 0.023 if level > 0 else 0.112),
                    ]
                ],
                0.027,
                cream,
                key,
            )
            front_disc("Bocallave", (0, -0.56, level - 0.058), 0.036, 0.015, gasket, key)
        link("Diodo", (-0.084, -0.403, 0.863), (0.084, -0.403, 0.863), 0.027, signal, key)
        front_ring("Anclaje", (0, 0, -1.114), 0.166, 0.066, chrome, key)
        ring("Llavero", (0, -0.093, -1.411), 0.451, 0.056, gilt_material, key, (0.53, 1, 0))
        ring("Llavero interior", (0, -0.063, -1.424), 0.412, 0.029, chrome, key, (0.53, 1, 0))
    return 7.21, 0.393, 1.638


def sample(key, test):
    option = int(key[-1])
    category = key[:-1]
    title, design = {
        "Q": ("Pregunta", inquiry),
        "R": ("Producción del reel", filming),
        "L": ("Llave del auto", keys),
    }[category]
    name = title + " · " + key
    root = pivot(name, (0, 0, 1.592), rotation=(0, 0, -0.045))
    distance, angle, target = design(root, option)
    product_stage(root, target, angle, distance, 60, "gris" if option == 1 else "carbon", 1.275)
    if test:
        expose(root, key, name, "objetos", 351, 351, 8, False)
    else:
        expose(root, key, name, "objetos", 640, 640, 21)


if __name__ == "__main__":
    sample(sys.argv[-1], sys.argv[-2] == "vista")
