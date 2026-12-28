"""A car unlocks and the requested data are marked on a sheet rising out of the envelope."""

from math import sin, cos, pi, radians
import bpy
from puesta import (
    block,
    child,
    disk,
    finish,
    lens,
    line,
    mount,
    place,
    prop,
    set_up,
    solid,
    studio,
    surface,
    type_line,
)


def question():
    scene, car = set_up("A2", "salon")
    place(car, (0.105, 0.06, 0.241), (0, 0, -35), 1.015)
    gold = finish("ffbd20", 0.47)
    bone = finish("fff8e5", 0.47)
    disk("Base del salón", (0, 0.06, 0.115), 2.665, 0.204, finish("15243a"), angles=(0, 0, 0), edge=0.083)
    line(
        "Luz de apertura",
        [(2.67 * cos(i * pi / 30), 0.06 + 2.67 * sin(i * pi / 30), 0.115) for i in range(60)],
        0.016,
        gold,
        loop=True,
    )
    remote = prop("L2", (-1.204, -2.288, -0.686), 0.683, (-6, 6, -8))
    lamp = child(remote, "Diodo")
    lamp.data.materials[0] = finish("ff3920", 1)
    signal = mount("Pulso del control", (0.044, -0.447, 1.155), (0, 10, 0), child(remote, "Mando de auto"))
    for index, radius in enumerate((0.271, 0.489, 0.717)):
        line(
            "Señal de apertura",
            [(radius * sin(radians(angle)), 0, radius * cos(radians(angle))) for angle in range(-46, 47, 4)],
            0.043,
            gold if index == 0 else bone,
            signal,
        )
    for part in car.children_recursive:
        if part.name.startswith("Led frontal"):
            part.data.materials[0] = finish("cef9ff", 1)
    title = mount("Pregunta del comprador", (0, 0.14, 4.688), (-9, 0, -2))
    type_line("¿Qué te mando", (0, 0, 0.367), 4.179, bone, title)
    type_line("para cotizar?", (0, 0, -0.294), 3.817, gold, title)
    lens(scene, (0, -0.16, 1.17), 5.971, 2, 12, 59)
    studio(scene)
    return scene


def sheet(holder):
    # The lip of the page rolls toward the back. Its lower edge slips into E2.
    rows = [(-0.055, -0.993), (-0.108, 0.185), (-0.118, 2.061)]
    for index in range(1, 31):
        angle = index * pi * 1.42 / 30
        rows.append((-0.118 + 0.24 * (1 - cos(angle)), 2.061 + 0.24 * sin(angle)))
    verts = [(side * 1.281, y, z) for y, z in rows for side in (-1, 1)]
    faces = [(left, left + 1, left + 3, left + 2) for left in range(0, len(verts) - 2, 2)]
    paper = solid("Hoja con borde curvado", verts, faces, finish("fff5d9"), (0, 0, 0), holder)
    for polygon in paper.data.polygons:
        polygon.use_smooth = True
    modifier = paper.modifiers.new("Papel de algodón", "SOLIDIFY")
    modifier.thickness = 0.018
    bevel = paper.modifiers.new("Borde del papel", "BEVEL")
    bevel.width = 0.008
    bevel.segments = 3
    return paper


def pencil(point, holder):
    instrument = mount("Lápiz del productor", point, (-22, 47, -12), holder)
    gold = finish("ffab0d", 0.11)
    graphite = finish("101529")

    def nib(label, origin, length, start, stop, pigment):
        bpy.ops.mesh.primitive_cone_add(vertices=12, radius1=start, radius2=stop, depth=length)
        surface(bpy.context.object, label, pigment, (0, 0, origin + length / 2), instrument, (0, 0, 0), 0.005)

    nib("Grafito", 0, 0.111, 0.007, 0.045, graphite)
    nib("Cedro", 0.102, 0.254, 0.038, 0.133, finish("f5c196"))
    nib("Laca amarilla", 0.347, 1.752, 0.133, 0.133, gold)
    for offset, length, material in [
        (1.79, 0.067, "111929"),
        (1.86, 0.226, "a1b0c4"),
        (1.881, 0.02, "4b566d"),
        (1.951, 0.018, "4b566d"),
        (2.038, 0.018, "4b566d"),
        (2.082, 0.195, "fc6252"),
    ]:
        disk(
            "Goma y casquillo",
            (0, 0, offset + length / 2),
            0.14 if offset < 2.05 else 0.131,
            length,
            finish(material),
            instrument,
            (0, 0, 0),
            min(0.022, length / 3),
        )
    return instrument


# Three consecutive actions share this paper, from the blank guides to B3's script.
FIELD_SIZES = {"MARCA": 1.051, "MODELO": 1.256, "AÑO": 0.599}
TRACE_FRAMES = ((1, 12), (18, 29), (35, 46))
GUIDE_COLOR = "a5a9aa"
GUIDE_NAME = "Espacio de respuesta"
INK_NAME = "Renglón del productor"


def field_height(index):
    return 1.835 - index * 0.566


def stroke_path(index, *, reverse=True):
    """The pencil alternates direction. The script is always read from left to right."""
    start, end = -0.928, 0.483
    if reverse and index % 2 == 0:
        start, end = end, start
    return start, end, field_height(index) - 0.272


def field_stroke(sheet, index, *, guide=False, reverse=True):
    start, end, height = stroke_path(index, reverse=reverse)
    depth = -0.143 if guide else -0.144
    return line(
        GUIDE_NAME if guide else INK_NAME,
        [(start, depth, height), (end, depth, height)],
        0.012 if guide else 0.018,
        finish(GUIDE_COLOR) if guide else finish("264465", 0.023),
        sheet,
        smooth=False,
    )


def hide_separators(scene):
    """Remove the printed dividers when the actor draws the lines instead."""
    for item in scene.objects:
        if item.name.startswith("Pauta de escritura"):
            item.hide_render = True


def details():
    scene, envelope = set_up("E2", "oficina")
    place(envelope, (-0.235, 0, 0.359), (-4, -3, 10), 1.255)
    note = child(envelope, "Mensaje recibido")
    for part in note.children_recursive:
        part.hide_render = True
    holder = mount("Respuesta del productor", (0, -0.019, 0.345), (0, 0, 0), child(envelope, "Mensaje"))
    sheet(holder)
    ink = finish("102342")
    mint = finish("008951", 0.02)
    for index, (word, width) in enumerate(FIELD_SIZES.items()):
        baseline = field_height(index)
        type_line(word, (-0.907 + width / 2, -0.151, baseline), width, ink, holder, "anton", 0.01, 0.0015)
        line(
            "Dato elegido",
            [
                (0.618, -0.155, baseline),
                (0.745, -0.16, baseline - 0.128),
                (0.825, -0.16, baseline - 0.026),
                (0.975, -0.16, baseline + 0.151),
            ],
            0.047,
            mint,
            holder,
            smooth=False,
        )
        if index < len(FIELD_SIZES) - 1:
            block(
                "Pauta de escritura",
                (0, -0.153, baseline - 0.28),
                (1.931, 0.007, 0.009),
                finish("bec3b7"),
                holder,
                edge=0.002,
            )
    pencil((0.97, -0.213, 0.852), holder)
    lens(scene, (0.053, -0.14, 1.337), 5.371, 4, 6, 62)
    studio(scene)
    return scene
