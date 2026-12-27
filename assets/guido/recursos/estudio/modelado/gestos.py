"""Controles rígidos de brazos, manos y botas. El gesto se puede cambiar por articulación."""

from taller import Vector, disk, link, pi, pivot, roundform
from acabados import black_gum, bronze, champagne, midnight, onyx, ruby, silk, titanium
from personaje import carbon, cream, dark, gasket, gold, metal, white
from trajes import engine, jacket
from mathutils import Matrix


def palette(kind):
    return {
        "B": (carbon, gold, carbon, white),
        "B1": (onyx, silk, carbon, white),
        "B2": (carbon, champagne, titanium, titanium),
        "B3": (midnight, bronze, ruby, cream),
    }[kind]


def hand(parent, kind, side, mode):
    sleeve, trim, armor, palm = palette(kind)
    if mode == "saludo":
        pose = (0.16, -0.25, 0.313)
    elif mode == "presenta":
        pose = (1.284, -0.739, 1.435)
    elif mode == "idea":
        pose = (0.225, 0.21, -0.58)
    elif mode == "adelante":
        pose = (1.53, -1.039, -0.49)
    else:
        pose = (pi + 0.214, side * -0.207, side * 0.949)
    control = pivot("Muñeca", parent=parent, rotation=pose)
    if mode in ("adelante", "presenta", "reposo"):
        aim, normal = {
            "adelante": ((0.684, -0.464, 0.596), (0.179, -0.293, 1)),
            "presenta": ((0.722, -0.458, 0.31), (0.0, -0.25, 1)),
            "reposo": ((-0.053 * side, -0.384, -0.915), (-0.959 * side, 0.112, 0.05)),
        }[mode]
        direction = Vector(aim).normalized()
        across = (-Vector(normal)).cross(direction).normalized()
        outward = direction.cross(across)
        control.rotation_euler = Matrix((across, outward, direction)).transposed().to_euler()
    roundform("Guante · palma", (0, 0, 0.127), (0.425, 0.254, 0.338), palm, control, 0.65)
    roundform("Guante · refuerzo", (0, 0.119, 0.15), (0.306, 0.051, 0.204), armor, control, 0.588)
    disk("Emblema del guante", (0, 0.146, 0.159), 0.064, 0.017, trim, control, (0, 1, 0), 0.007)
    disk("Interior del emblema", (0, 0.156, 0.159), 0.032, 0.017, armor, control, (0, 1, 0), 0.007)
    open_hand = mode in ("saludo", "presenta", "adelante")
    for index in (-1, 0, 1):
        x = index * 0.139
        raised = mode == "idea" and index == -1
        finger = pivot(
            "Nudillo",
            (x, -0.004, 0.239),
            control,
            (
                (0.121 if open_hand else -0.04) if open_hand or raised else 1.216,
                index * (0.166 if open_hand else 0.058),
                0,
            ),
        )
        extent = 0.241 if raised else (0.176 - 0.036 * abs(index))
        roundform(
            "Guante · primera falange",
            (0, 0, extent * 0.487),
            (0.131, 0.156, extent + 0.031),
            palm,
            finger,
            0.727,
            segments=28,
        )
        link("Junta distal", (0, 0, extent - 0.049), (0, 0, extent + 0.033), 0.057, black_gum, finger, 0.51)
        tip = pivot(
            "Falange distal",
            (0, 0, extent + 0.021),
            finger,
            (0.179 if open_hand else 0.061 if raised else 1.111, 0, 0),
        )
        roundform(
            "Yema", (0, 0, 0.075), (0.123, 0.149, 0.154 if not raised else 0.212), palm, tip, 0.814, segments=26
        )
    thumb = pivot(
        "Pulgar",
        (-side * 0.16, -0.047, 0.105),
        control,
        (0.589, (-side * 0.891 if open_hand else -side * 0.429), 0),
    )
    roundform("Pulgar · base", (0, 0, 0.065), (0.151, 0.174, 0.234), palm, thumb, 0.831, segments=26)
    roundform(
        "Pulgar · falange",
        (0, -0.041, 0.223),
        (0.141, 0.163, 0.192),
        palm,
        thumb,
        0.767,
        (0.505, 0, 0),
        segments=28,
    )
    return control


def arm(root, kind, side, elbow, wrist, gesture):
    sleeve, trim, armor, glove = palette(kind)
    anchor = Vector((side * 0.81, 0.016, 1.967))
    lower = Vector(elbow) - anchor
    extremity = Vector(wrist) - Vector(elbow)
    upper = pivot("Hombro " + ("derecho" if side < 0 else "izquierdo"), anchor, root)
    joint = pivot("Codo", lower, upper)
    end = pivot("Puño", extremity, joint)
    roundform("Rótula", (0, 0, 0), (0.411,) * 3, gasket, upper, 1, segments=36)
    link("Americana · manga alta", lower * -0.058, lower * 0.91, 0.229, sleeve, upper, 0.589, -0.106)
    for percent, rad, depth, mat in (
        (0.142, 0.207, 0.059, trim),
        (0.764, 0.198, 0.04, trim),
        (0.91, 0.165, 0.109, metal),
    ):
        disk("Articulación del brazo", lower * percent, rad, depth, mat, upper, lower, 0.009)
    roundform("Rótula · eje", (0, 0, 0), (0.332,) * 3, black_gum, joint, 1.0, segments=32)
    for distance, radius, depth, mat in (
        (0.103, 0.131, 0.084, armor),
        (0.153, 0.083, 0.014, trim),
        (0.165, 0.053, 0.019, dark),
    ):
        disk("Eje lateral", (side * distance, 0, 0), radius, depth, mat, joint, (1, 0, 0), 0.009)
    link(
        "Antebrazo",
        extremity * 0.12,
        extremity * 0.861,
        0.195,
        armor if kind == "B2" else sleeve,
        joint,
        0.508,
        0.064,
    )
    for percent, rad, depth, mat in (
        (0.712, 0.207, 0.033, trim),
        (0.802, 0.207, 0.061, armor),
        (0.887, 0.182, 0.071, white if kind != "B2" else metal),
        (0.946, 0.149, 0.079, gasket),
    ):
        disk("Puño · anillo", extremity * percent, rad, depth, mat, joint, extremity, 0.013)
    roundform("Guante · rótula", (0, 0, 0), (0.261,) * 3, gasket, end, 1, segments=32)
    hand(end, kind, side, gesture)


def shoe(root, kind, side, step=0):
    fabric, trim, armor, glove = palette(kind)
    hip = Vector((0.347 * side, 0, 0.98))
    knee = Vector((side * 0.431, -0.057 - 0.146 * step, 0.623 + 0.059 * step))
    ankle = Vector((side * 0.485, 0.01 - 0.369 * step, 0.344 + 0.092 * step))
    pelvis = pivot("Cadera " + ("derecha" if side < 0 else "izquierda"), hip, root)
    joint = pivot("Rodilla", knee - hip, pelvis)
    foot = pivot("Botín", ankle - knee, joint, (-0.182 * step, -side * 0.012, side * 0.202))
    link("Muslo", (0, 0, 0.015), (knee - hip) * 1.09, 0.251, fabric, pelvis, 0.535)
    roundform("Rodilla · rótula", (0, 0, 0), (0.403,) * 3, gasket, joint, 1, segments=32)
    link("Tobillo", (0, 0, 0), ankle - knee, 0.218, armor, joint, 0.414)
    disk("Anillo del tobillo", (ankle - knee) * 0.366, 0.225, 0.035, trim, joint, ankle - knee)
    for offset, sizing, mat in (
        (-0.274, (0.675, 0.978, 0.142), gasket),
        (-0.201, (0.675, 0.981, 0.051), trim),
        (-0.167, (0.682, 0.991, 0.104), armor),
    ):
        roundform("Suela", (0, -0.126, offset), sizing, mat, foot, (0.434, 0.759))
    roundform("Botín · empeine", (0, -0.128, -0.053), (0.68, 0.965, 0.464), fabric, foot, 0.708, taper=-0.122)
    roundform("Puntera", (0, -0.385, -0.06), (0.623, 0.513, 0.315), onyx if kind != "B3" else ruby, foot, 0.74)
    for index in range(2):
        link(
            "Presilla",
            (-0.157, -0.262 + 0.102 * index, 0.129 + 0.023 * index),
            (0.157, -0.262 + 0.102 * index, 0.129 + 0.023 * index),
            0.027,
            trim if not index else armor,
            foot,
        )
    disk("Talón", (side * 0.307, -0.014, -0.014), 0.094, 0.056, trim, foot, (1, 0, 0), 0.018)
    disk("Talón · centro", (side * 0.334, -0.014, -0.014), 0.054, 0.019, fabric, foot, (1, 0, 0))


def body(root, kind):
    jacket(root, kind)
    if kind == "B1":
        engine(root)
    else:
        for side in (-1, 1):
            shoe(root, kind, side, 1 if kind == "B3" and side == 1 else 0)
    gestures = {
        "B": [
            ((-1.187, -0.128, 1.487), (-1.123, -0.655, 1.469), "reposo"),
            ((1.249, -0.128, 1.494), (1.674, -0.739, 1.641), "idea"),
        ],
        "B1": [
            ((-1.189, -0.23, 1.569), (-1.627, -0.579, 1.962), "saludo"),
            ((1.156, -0.119, 1.465), (0.991, -0.55, 1.222), "reposo"),
        ],
        "B2": [
            ((-1.172, -0.053, 1.427), (-1.177, -0.263, 0.891), "reposo"),
            ((1.221, -0.162, 1.481), (1.582, -0.566, 1.637), "presenta"),
        ],
        "B3": [
            ((-1.228, -0.18, 1.54), (-1.612, -0.64, 1.955), "saludo"),
            ((1.178, -0.089, 1.52), (1.038, -0.453, 1.142), "reposo"),
        ],
    }
    for side, params in zip((-1, 1), gestures[kind]):
        arm(root, kind, side, *params)
