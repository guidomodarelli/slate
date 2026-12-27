"""Emblemas volumétricos de los canales, basados en los contornos de Font Awesome Brands."""

from pathlib import Path
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from taller import SOURCE, bpy, disk, finish, linear, material, pi, pivot, ring, roundform
from acabados import bronze, midnight, onyx, sapphire
from personaje import dark, red
from biblioteca import expose, product_stage

traces = json.loads((SOURCE / "trazados.json").read_text())
emerald = material("Esmalte esmeralda", "05c95d", 0.26, 0.196, 0.48, 0.069)
facebook_blue = material("Azul eléctrico", "0852f7", 0.24, 0.207, 0.52, 0.087)
jade = material("Verde profundo", "016b47", 0.73, 0.214, 0.45)
sapphire_blue = material("Zafiro azul", "073bcb", 0.721, 0.22, 0.43)
alabaster = material("Porcelana", "fffafa", 0.12, 0.205, 0.51, 0.14)
crystal = material("Cristal óptico", "a8d4e9", 0.074, 0.126, 0.4)
crystal.node_tree.nodes.get("Principled BSDF").inputs["Transmission Weight"].default_value = 0.8
contour = material("Aluminio claro", "ccd7ed", 0.912, 0.202, 0.29)
gilt = material("Oro champán", "fed69a", 0.868, 0.21, 0.287)


def spectrum(metal, roughness, light, curves=False):
    result = material("Esmalte degradado", "ed2066", metal, roughness, 0.48, light)
    tree = result.node_tree
    shader = tree.nodes.get("Principled BSDF")
    coords = tree.nodes.new("ShaderNodeTexCoord")
    coords.location = (-905, 330)
    distance = tree.nodes.new("ShaderNodeVectorMath")
    distance.location = (-637, 330)
    distance.operation = "DISTANCE"
    distance.inputs[1].default_value = (0.19, -0.051, 0) if curves else (0.19, 0, -0.051)
    project = tree.nodes.new("ShaderNodeVectorMath")
    project.operation = "MULTIPLY"
    project.inputs[1].default_value = (0.833, 0.927, 0) if curves else (0.833, 0, 0.927)
    project.location = (-765, 120)
    tree.links.new(coords.outputs["Generated"], project.inputs[0])
    tree.links.new(project.outputs["Vector"], distance.inputs[0])
    ramp = tree.nodes.new("ShaderNodeValToRGB")
    ramp.location = (-426, 330)
    colors = ramp.color_ramp
    colors.interpolation = "EASE"
    colors.elements[0].color = (*linear("ffdf47"), 1)
    colors.elements[1].color = (*linear("6931ef"), 1)
    for position, rgb in ((0.266, "ff8518"), (0.486, "ff3245"), (0.674, "eb086d"), (0.873, "ac13c1")):
        colors.elements.new(position).color = (*linear(rgb), 1)
    tree.links.new(distance.outputs["Value"], ramp.inputs["Fac"])
    for name in ("Base Color", "Emission Color"):
        tree.links.new(ramp.outputs["Color"], shader.inputs[name])
    return result


def split_paths(name):
    paths = []
    for command, values in traces[name]:
        if command == "moveTo":
            paths.append([[values[0], values[0], values[0]]])
        elif command == "lineTo":
            paths[-1].append([values[0], values[0], values[0]])
        elif command == "curveTo":
            paths[-1][-1][2] = values[0]
            paths[-1].append([values[2], values[1], values[2]])
        elif command == "closePath" and paths[-1][0][0] == paths[-1][-1][0]:
            paths[-1][0][1] = paths[-1].pop()[1]
    return paths


def symbol(root, title, brand, indices, width, y, depth, edge, mat, z=0):
    # Curvas editables con controles Bézier originales. La escala es común a todos los contornos.
    paths = split_paths(brand)
    values = [point[0] for path in paths for point in path]
    min_x, max_x = min(point[0] for point in values), max(point[0] for point in values)
    min_z, max_z = min(point[1] for point in values), max(point[1] for point in values)
    scale = width / max(max_x - min_x, max_z - min_z)

    def local(pair):
        return ((pair[0] - (max_x + min_x) * 0.5) * scale, (pair[1] - (max_z + min_z) * 0.5) * scale, 0)

    data = bpy.data.curves.new(title, "CURVE")
    data.dimensions = "2D"
    data.resolution_u = 22
    data.fill_mode = "BOTH"
    data.extrude = depth * 0.5
    data.bevel_depth = edge
    data.bevel_resolution = 6
    for index in indices:
        path = paths[index]
        spline = data.splines.new("BEZIER")
        spline.bezier_points.add(len(path) - 1)
        spline.use_cyclic_u = True
        for point, (where, left, right) in zip(spline.bezier_points, path):
            point.co = local(where)
            point.handle_left_type = point.handle_right_type = "FREE"
            point.handle_left = local(left)
            point.handle_right = local(right)
    obj = bpy.data.objects.new(title, data)
    bpy.context.collection.objects.link(obj)
    obj.location = (0, y, z)
    obj.rotation_euler.x = pi * 0.5
    return finish(obj, title, mat, root)


def instagram(root, option):
    enamel = spectrum(0.265, 0.215, 0.136, option == 2)
    if option == 3:
        # Un aro de objetivo con óptica interior, sin placa de fondo.
        case = spectrum(0.479, 0.235, 0.19, True)
        symbol(root, "Cámara · aro exterior", "instagram", [3, 4], 2.736, 0, 0.308, 0.057, case)
        symbol(root, "Cámara · engaste", "instagram", [3, 4], 2.736, 0.127, 0.138, 0.063, gilt)
        symbol(root, "Óptica · montura", "instagram", [0, 1], 2.736, -0.033, 0.474, 0.051, case)
        symbol(root, "Óptica · canto", "instagram", [0, 1], 2.736, -0.133, 0.031, 0.061, gilt)
        symbol(root, "Flash", "instagram", [2], 2.736, -0.032, 0.389, 0.051, alabaster)
        disk("Óptica · base", (0, 0.133, 0), 0.514, 0.202, midnight, root, (0, 1, 0), 0.046)
        for radius in (0.245, 0.345, 0.416):
            ring(
                "Anillo del objetivo",
                (0, -0.081, 0),
                radius,
                0.019,
                bronze if radius == 0.416 else dark,
                root,
                (0, 1, 0),
            )
        roundform("Lente", (0, -0.122, 0), (0.824, 0.455, 0.824), sapphire, root, 1)
    else:
        side = 2.816
        frame = gilt if option == 2 else red
        roundform(
            "Carcasa",
            (0, 0.104, 0),
            (side, 0.587, side),
            midnight if option == 2 else enamel,
            root,
            (0.415, 0.453),
            segments=104,
        )
        if option == 2:
            roundform(
                "Bisel dorado",
                (0, -0.071, 0),
                (side * 0.997, 0.367, side * 0.997),
                frame,
                root,
                0.416,
                segments=108,
            )
            roundform("Inserto", (0, -0.184, 0), (2.73, 0.245, 2.73), onyx, root, 0.433, segments=106)
        size = 1.977 if option == 1 else 2.097
        lev = -0.231 if option == 1 else -0.341
        for name, indices in [("Marco de cámara", [3, 4]), ("Lente", [0, 1]), ("Punto de luz", [2])]:
            symbol(
                root, name, "instagram", indices, size, lev, 0.126, 0.027, alabaster if option == 1 else enamel
            )


def facebook(root, option):
    if option == 3:
        symbol(root, "Cuerpo", "facebook", [0], 2.72, 0.102, 0.521, 0.061, sapphire_blue)
        symbol(root, "Inserto de luz", "facebook", [0], 2.72, -0.168, 0.072, 0.066, contour)
        symbol(root, "Esmalte azul", "facebook", [0], 2.72, -0.234, 0.123, 0.041, facebook_blue)
        return
    line = (0, -1, 0)
    disk("Carcasa", (0, 0.059, 0), 1.407, 0.514, facebook_blue if option == 1 else midnight, root, line, 0.169)
    if option == 2:
        ring("Bisel", (0, -0.156, 0), 1.274, 0.052, gilt, root, line)
        disk("Esfera", (0, -0.144, 0), 1.254, 0.158, onyx, root, line, 0.062)
    symbol(
        root,
        "Inicial",
        "facebook",
        [0],
        2.153 if option == 1 else 1.897,
        -0.247 if option == 1 else -0.275,
        0.149,
        0.029,
        alabaster if option == 1 else facebook_blue,
        -0.23 if option == 1 else -0.13,
    )


def whatsapp(root, option):
    if option != 3:
        symbol(root, "Burbuja", "whatsapp", [0], 2.663, 0.06, 0.317, 0.114, emerald if option == 1 else midnight)
        if option == 2:
            symbol(root, "Aro de oro", "whatsapp", [0], 2.751, -0.068, 0.139, 0.067, gilt)
            symbol(root, "Frente de ónix", "whatsapp", [0], 2.675, -0.126, 0.092, 0.063, onyx)
        size = 2.291 if option == 1 else 2.199
        for name, indices in [("Contorno", [0, 1]), ("Teléfono", [2])]:
            symbol(
                root,
                name,
                "whatsapp",
                indices,
                size,
                -0.231 if option == 1 else -0.267,
                0.097,
                0.023,
                alabaster if option == 1 else emerald,
            )
    else:
        symbol(root, "Arco exterior", "whatsapp", [0, 1], 2.671, 0, 0.31, 0.057, jade)
        symbol(root, "Emblema verde", "whatsapp", [0, 1], 2.671, -0.148, 0.156, 0.035, emerald)
        symbol(root, "Borde del auricular", "whatsapp", [2], 2.795, 0.053, 0.326, 0.055, gilt)
        symbol(root, "Auricular de marfil", "whatsapp", [2], 2.795, -0.145, 0.183, 0.037, alabaster)


def logo_scene(key, quality):
    brand = key[:-1]
    option = int(key[-1])
    titles = {"whatsapp": "WhatsApp", "instagram": "Instagram", "facebook": "Facebook"}
    name = titles[brand] + " · " + ("Esmalte", "Ónix", "Escultura")[option - 1]
    root = pivot(name, (0, 0, 1.64), rotation=(-0.045, 0.063, -0.036))
    globals()[brand](root, option)
    product_stage(
        root,
        1.59,
        0.427 if brand != "facebook" else (-0.635 if option == 3 else -0.452),
        6.617,
        60,
        "gris" if option != 2 else "carbon",
        1.4,
    )
    if quality == "vista":
        expose(root, key, name, "marcas", 376, 376, 9, False)
    else:
        expose(root, key, name, "marcas", 608, 608, 20)


if __name__ == "__main__":
    logo_scene(sys.argv[-1], sys.argv[-2])
