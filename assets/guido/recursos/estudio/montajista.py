"""B3 works directly in the edit. Separate grips, blades, video cuts, playhead and audio track."""

from math import sin, cos, pi
from puesta import (
    arm,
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
    studio,
    type_line,
)


def scissors(parent):
    gold = finish("ffa414", 0.16)
    hardware = finish("12203e")
    steel = finish("d3e8ff", 0.09)
    tool = mount("Tijera de montaje", (-0.52, -1.453, 1.568), (0, -17, 1), parent)
    for side in [-1, 1]:
        lever = mount("Brazo de corte", (0, 0.035 * side, 0), (0, -side * 15, 0), tool)
        points = [(-0.101, 0.051), (-0.071, -0.86), (-0.009, -1.116), (0.019, -1.116), (0.102, 0.018)]
        prism("Hoja biselada", points, 0.065, steel, (0, 0, 0), lever, edge=0.016)
        line("Filo", [(0.078, -0.032, -0.028), (0.014, -0.036, -1.061)], 0.011, finish("ffffff", 0.46), lever)
        line(
            "Cuello de la tijera",
            [(0, 0, 0.02), (-side * 0.035, 0, 0.217), (-side * 0.093, 0, 0.302)],
            0.073,
            gold,
            lever,
        )
        for radius, pigment in ((0.086, gold), (0.024, finish("ffdb64", 0.18))):
            line(
                "Ojal del mango",
                [
                    (
                        -side * 0.115 + 0.164 * cos(i * pi / 12),
                        -0.066 if radius < 0.03 else 0,
                        0.497 + 0.219 * sin(i * pi / 12),
                    )
                    for i in range(24)
                ],
                radius,
                pigment,
                lever,
                True,
            )
    disk("Tornillo oscuro", (0, -0.108, 0), 0.123, 0.095, hardware, tool, edge=0.025)
    disk("Eje central", (0, -0.177, 0), 0.068, 0.055, gold, tool)
    block("Ranura", (0, -0.21, 0), (0.074, 0.009, 0.013), hardware, tool, (0, -17, 0), 0.002)
    return tool


def track(parent, center, width, spin, name, clip_color):
    """The thumbnails have actual volume so they cast contact shadows on the video strip."""
    reel = mount(name, center, (0, spin, 0), parent)
    frame = finish(clip_color, 0.04)
    ink = finish("061230")
    paper = finish("b4eaff", 0.3)
    block("Pista de video", (0, 0, 0), (width, 0.143, 0.783), frame, reel, edge=0.038)
    for side in (-1, 1):
        block("Banda de arrastre", (0, -0.066, 0.331 * side), (width - 0.02, 0.018, 0.122), ink, reel, edge=0.01)
        count = round(width / 0.167)
        for index in range(count):
            block(
                "Perforación",
                ((index + 0.5) * width / count - width / 2, -0.085, 0.332 * side),
                (0.101, 0.012, 0.056),
                paper,
                reel,
                edge=0.005,
            )
    for index in range(2):
        xpos = (index - 0.5) * width / 2
        prop("A2", (xpos, -0.152, -0.204), 0.224, (0, 0, -(index * 23 + 13)), reel)
    block("Junta de fotogramas", (0, -0.079, 0), (0.025, 0.021, 0.576), ink, reel, edge=0.004)
    return reel


def wave(parent, width):
    dark = finish("00565e", 0.075)
    foam = finish("47ffcf", 0.65)
    rail = mount("Pista de audio", (0, -1.102, -0.232), (0, 0, 0), parent)
    block("Audio continuo", (0, 0.009, 0), (width, 0.1, 0.493), dark, rail, edge=0.045)
    for i in range(132):
        x = (i / 132 - 0.5) * width
        amplitude = 0.07 + 0.29 * (0.62 + 0.34 * sin(4 * x) + 0.33 * cos(6.1 * x)) * (
            0.67 + 0.32 * sin(27 * x) + 0.23 * sin(51 * x)
        )
        block("Muestra de voz", (x, -0.06, 0), (0.024, 0.017, min(0.42, abs(amplitude))), foam, rail, edge=0.007)
    return rail


def montage():
    scene, actor = set_up("B3", "edicion")
    world = mount("Mesa de montaje")
    place(actor, (0, 0.05, 0.032), (0, 0, -4), 1, world)
    child(actor, "Cabeza").rotation_euler = (0.253, -0.094, -0.06)
    for name in ("Ojo derecho", "Ojo izquierdo"):
        eye = child(actor, name)
        eye.location.x -= 0.069
        eye.location.z -= 0.116
    arm(actor, -1, (-1.012, -1.263, 2.003), (84, -4, 25))
    arm(actor, 1, (1.119, -0.86, 1.472), (121, -8, -6))
    for index in range(3):
        child(actor, "Nudillo" + ("" if not index else f".{index:03d}")).rotation_euler.x = 0.250
        child(actor, "Falange distal" + ("" if not index else f".{index:03d}")).rotation_euler.x = 0.55
        child(actor, "Nudillo.00" + str(index + 3)).rotation_euler.x = 0.24
        child(actor, "Falange distal.00" + str(index + 3)).rotation_euler.x = 0.32
    scissors(world)
    track(world, (-1.551, -1.037, 0.625), 2.493, 2.2, "Toma de entrada", "359ff7")
    track(world, (1.132, -1.183, 0.764), 2.505, -6.5, "Toma que se encaja", "694ee8")
    wave(world, 5.425)
    gold = finish("ffb510", 0.65)
    white = finish("ecf9ff", 0.35)
    for index in range(49):
        xpos = (index - 24) * 0.109
        height = 0.08 if index % 4 == 0 else 0.045
        block("Regla de tiempo", (xpos, -1.198, 0.158), (0.012, 0.02, height), white, world, edge=0.002)
    block("Cabezal de reproducción", (-0.191, -1.43, 0.348), (0.043, 0.039, 1.612), gold, world, edge=0.011)
    prism(
        "Aguja",
        [(-0.114, 0.076), (0, -0.077), (0.114, 0.076)],
        0.061,
        gold,
        (-0.191, -1.46, 1.188),
        world,
        edge=0.014,
    )
    for index, code in enumerate(("00:01", "00:02", "00:03")):
        type_line(
            code, ((index - 1) * 1.85, -1.168, -0.677), 0.546, white, world, "bricolagegrotesque", 0.006, 0.001
        )
    lens(scene, (0, -0.74, 1.924), 5.92, 6, 3, 57)
    studio(scene)
    return scene
