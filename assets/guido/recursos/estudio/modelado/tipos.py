"""Pruebas tipográficas editables. La fuente queda empaquetada dentro del .blend."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from taller import SOURCE, bpy, finish, light, material, pi, pivot, scene
from biblioteca import expose, product_stage

warm = material("Marfil de lectura", "fff5e4", 0.092, 0.286, 0.315, 0.24)
yellow = material("Oro luminoso", "ffbd29", 0.32, 0.27, 0.41, 0.257)
emboss = material("Canto cobre", "a35b20", 0.64, 0.267, 0.301)
glass_blue = material("Noche azulada", "152541", 0.438, 0.175, 0.35)


def title_line(parent, name, content, font, width, base, depth, edge, mat, tracking=1.0, shift=0):
    data = bpy.data.curves.new(name, "FONT")
    data.body = content
    data.font = font
    data.align_x = "CENTER"
    data.align_y = "CENTER"
    data.size = 1
    data.resolution_u = 20
    data.space_character = tracking
    data.space_word = 1
    data.fill_mode = "BOTH"
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    finish(obj, name, mat, parent)
    bpy.context.view_layer.update()
    data.size *= width / obj.dimensions.x
    bpy.context.view_layer.update()
    minimum = min(point[1] for point in obj.bound_box)
    maximum = max(point[1] for point in obj.bound_box)
    data.bevel_depth = edge
    data.bevel_resolution = 4
    data.extrude = depth
    obj.rotation_euler.x = pi * 0.5
    obj.location = (0, shift, base - (minimum + maximum) / 2)
    return obj


def typography(look, test):
    family, title, phrase, tracking = {
        "T1": ("anton", "Anton", "¿ME COTIZÁS?", 1.069),
        "T2": ("archivo", "Archivo Black Italic", "¿ME COTIZÁS?", 1.068),
        "T3": ("bricolagegrotesque", "Bricolage Grotesque", "¿Me cotizás?", 1.091),
        "T4": ("fraunces", "Fraunces Italic", "¿Me cotizás?", 1.11),
    }[look]
    source = SOURCE.parents[1] / "fuentes" / (family + "-3d.ttf")
    font = bpy.data.fonts.load(str(source))
    font.pack()
    root = pivot(title, (0, 0, 1.849), rotation=(0, -0.034, 0.024))
    title_line(root, "Canto del titular", phrase, font, 7.17, 0.455, 0.136, 0.004, emboss, tracking, 0.124)
    title_line(root, "Titular", phrase, font, 7.17, 0.455, 0.055, 0.003, yellow, tracking, -0.075)
    title_line(root, "Énfasis", "MARCA MODELO AÑO", font, 6.323, -0.849, 0.052, 0.002, warm, tracking)
    product_stage(root, 1.849, 0.126, 14.55, 60, "oscuro", 0.752)
    for lamp in scene.objects:
        if lamp.type == "LIGHT" and lamp.name in (
            "Franja vertical · reflejo",
            "Borde posterior",
            "Luz de fondo",
            "Caja de luz · principal",
        ):
            lamp.data.energy *= 0.46 if lamp.name != "Luz de fondo" else 0.12
    scene.world.color = (0.054, 0.063, 0.102)
    extra = light("Luz de lectura", (-1, -5, 4), (0, 0, 2), "fff4eb", 460, 10.3, 3.4)
    extra.visible_glossy = False
    if test:
        expose(root, look, title, "letras", 568, 240, 9, False)
    else:
        expose(root, look, title, "letras", 1100, 472, 24)


if __name__ == "__main__":
    typography(sys.argv[-1], sys.argv[-2] == "vista")
