"""Two original miniature actors with articulated eyes, necks, sleeves and hands."""

from math import sin, cos, pi, sqrt, radians
from mathutils import Vector
import bpy

from escena import key
from puesta import mount, surface, line, finish, prism, solid


def oval(name, point, axes, material, parent=None, angles=(0, 0, 0)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=36, ring_count=22, radius=1)
    part = surface(bpy.context.object, name, material, point, parent, angles)
    part.scale = axes
    for face in part.data.polygons:
        face.use_smooth = True
    return part


def lathe(name, rings, pigment, parent, segments=56):
    """Build a continuous silhouette with independent front and side profiles at each height."""
    vertices = []
    faces = []
    for z, width, depth, front in rings:
        vertices.extend(
            (width * cos(2 * pi * step / segments), front + depth * sin(2 * pi * step / segments), z)
            for step in range(segments)
        )
    for row in range(len(rings) - 1):
        for position in range(segments):
            start = row * segments + position
            stop = row * segments + (position + 1) % segments
            faces.append((start, stop, stop + segments, start + segments))
    faces.extend((tuple(reversed(range(segments))), tuple(range(len(vertices) - segments, len(vertices)))))
    part = solid(name, vertices, faces, pigment, (0, 0, 0), parent)
    for face in part.data.polygons:
        face.use_smooth = True
    subdivision = part.modifiers.new("Superficie pulida", "SUBSURF")
    subdivision.levels = 1
    subdivision.render_levels = 2
    return part


def ring(name, center, radii, radius, pigment, parent):
    x, y, z = center
    horizontal, vertical = radii
    return line(
        name,
        [(x + horizontal * cos(i * pi / 9), y, z + vertical * sin(i * pi / 9)) for i in range(18)],
        radius,
        pigment,
        parent,
        loop=True,
    )


def hair_style(skull, buyer):
    base = finish("44231f" if buyer else "161626")
    colour = finish("623329" if buyer else "24243b")
    edge = finish("814434" if buyer else "414356")
    oval("Nuca", (0, 0.197, 0.252), (0.702, 0.59, 0.635), base, skull)
    oval("Cabello", (0, 0.042, 0.57), (0.712, 0.61, 0.42), base, skull)
    for side in (-1, 1):
        oval("Patilla", (side * 0.607, 0.018, 0.25), (0.098, 0.327, 0.354), base, skull, (10, 0, 0))
        if not buyer:
            for index in range(3):
                line(
                    "Canas sobre la sien",
                    [
                        (side * 0.679, -0.203 + 0.044 * index, 0.167),
                        (side * 0.702, -0.065 + 0.057 * index, 0.289),
                        (side * 0.674, 0.178 + 0.042 * index, 0.379),
                    ],
                    0.015,
                    edge,
                    skull,
                )
    if buyer:
        for index, (x, y, z, width, height, tilt) in enumerate(
            [
                (-0.523, -0.268, 0.571, 0.246, 0.278, -19),
                (-0.304, -0.407, 0.73, 0.398, 0.26, 8),
                (0.091, -0.431, 0.679, 0.438, 0.257, -18),
                (0.444, -0.322, 0.577, 0.277, 0.272, -20),
                (0.202, -0.219, 0.884, 0.346, 0.202, 23),
                (-0.317, -0.133, 0.855, 0.264, 0.211, -19),
            ]
        ):
            oval(
                "Mechón de rulos",
                (x, y, z),
                (width, 0.277, height),
                colour if index % 2 == 0 else base,
                skull,
                (20, tilt, 0),
            )
        line(
            "Rizo suelto",
            [(0.31, -0.537, 0.683), (0.297, -0.61, 0.491), (0.177, -0.632, 0.408)],
            0.042,
            base,
            skull,
        )
    else:
        oval("Peinado lateral", (-0.096, -0.385, 0.70), (0.57, 0.306, 0.281), colour, skull, (1, -16, -7))
        oval("Raya del pelo", (0.474, -0.251, 0.583), (0.24, 0.297, 0.20), base, skull, (8, 33, 0))
        for index in range(3):
            line(
                "Dirección del peinado",
                [
                    (0.402, -0.46, 0.703 + 0.052 * index),
                    (0.073, -0.643, 0.548 + 0.13 * index),
                    (-0.297, -0.605, 0.534 + 0.124 * index),
                    (-0.576, -0.456, 0.58 + 0.059 * index),
                ],
                0.012,
                colour if index < 2 else edge,
                skull,
            )


class Actor:
    """The buyer faces camera right, the producer camera left. Gaze changes precede head turns."""

    def __init__(self, buyer, station):
        self.buyer = buyer
        self.side = 1 if buyer else -1
        self.skin = finish("ec9e72" if buyer else "cb8058", 0.065)
        self.warm = finish("cc7057" if buyer else "aa5643")
        self.jacket = finish("1d8b88" if buyer else "203865", 0.012)
        self.trim = finish("105454" if buyer else "142449")
        hair = finish("341b20" if buyer else "171528")
        accent = finish("efae4a", 0.06)
        ivory = finish("fff5e0", 0.08)
        self.base = mount("Comprador" if buyer else "Productor", station)
        self.torso = mount(
            "Inclinación del comprador" if buyer else "Atención del productor",
            (0, 0, 1.135),
            (0, 0, 0),
            self.base,
        )
        chest = self.torso
        lathe(
            "Campera" if buyer else "Saco",
            [
                (-0.7, 0.491, 0.34, 0.04),
                (-0.08, 0.578, 0.372, 0),
                (0.381, 0.633, 0.41, 0),
                (0.705, 0.625, 0.356, 0),
                (0.828, 0.489, 0.287, 0),
                (0.97, 0.247, 0.212, 0),
            ],
            self.jacket,
            chest,
        )
        oval("Cuello", (0, 0.016, 0.981), (0.247, 0.249, 0.35), self.skin, chest)
        if buyer:
            oval("Capucha", (0, 0.147, 0.797), (0.636, 0.513, 0.254), self.trim, chest, (-8, 0, 0))
            line(
                "Ribete de cuello",
                [(-0.38, -0.13, 0.858), (0, -0.392, 0.726), (0.38, -0.13, 0.858)],
                0.06,
                self.trim,
                chest,
            )
            for side in (-1, 1):
                line(
                    "Cordón",
                    [
                        (side * 0.217, -0.423, 0.766),
                        (side * 0.182, -0.461, 0.585),
                        (side * 0.215, -0.447, 0.341),
                    ],
                    0.018,
                    ivory,
                    chest,
                )
                oval("Remate de cordón", (side * 0.215, -0.45, 0.323), (0.029, 0.027, 0.054), accent, chest)
        else:
            prism(
                "Camisa",
                [(-0.325, 0.867), (0, 0.096), (0.325, 0.867)],
                0.04,
                ivory,
                (0, -0.376, 0),
                chest,
                edge=0.007,
            )
            for side in (-1, 1):
                prism(
                    "Solapa del saco",
                    [
                        (0, 0.102),
                        (0.409 * side, 0.611),
                        (0.315 * side, 0.671),
                        (0.415 * side, 0.75),
                        (0.275 * side, 0.864),
                    ],
                    0.036,
                    self.trim,
                    (0, -0.409, 0),
                    chest,
                    edge=0.012,
                )
            prism(
                "Corbata",
                [(-0.093, 0.728), (-0.118, 0.41), (0, 0.146), (0.118, 0.41), (0.093, 0.728)],
                0.067,
                finish("ab2536"),
                (0, -0.437, 0),
                chest,
            )
            oval("Nudo", (0, -0.445, 0.72), (0.106, 0.081, 0.088), finish("d13b3e"), chest)
            oval("Distintivo de solapa", (0.309, -0.437, 0.68), (0.048, 0.024, 0.049), accent, chest)
        neck = mount(
            "Mirada del comprador" if buyer else "Mirada del productor", (0, -0.01, 1.04), parent=chest
        )
        self.head = neck
        skull = mount("Cráneo", (0, -0.021, 0.573), parent=neck)
        self.face = skull
        lathe(
            "Rostro del comprador" if buyer else "Rostro del productor",
            [
                (-0.672, 0.124, 0.136, -0.147),
                (-0.62, 0.349, 0.32, -0.106),
                (-0.501, 0.54, 0.469, -0.055),
                (-0.238, 0.668, 0.571, -0.018),
                (0.064, 0.682, 0.598, 0),
                (0.366, 0.681, 0.583, 0.024),
                (0.576, 0.604, 0.508, 0.024),
                (0.758, 0.374, 0.298, 0.02),
                (0.79, 0.136, 0.147, 0.02),
            ],
            self.skin,
            skull,
        )
        for side in (-1, 1):
            oval("Oreja", (side * 0.648, 0.018, -0.124), (0.146, 0.114, 0.175), self.skin, skull)
            oval("Interior de oreja", (side * 0.703, -0.073, -0.127), (0.068, 0.033, 0.098), self.warm, skull)
        hair_style(skull, buyer)
        self.eyes = []
        self.brows = []
        self.pupils = []
        for side in (-1, 1):
            eye = mount("Párpado", (side * 0.239, -0.54, 0.018), (0, 0, side * 16), skull)
            self.eyes.append(eye)
            oval(
                "Ojos del comprador" if buyer else "Ojos del productor",
                (0, 0, 0),
                (0.128, 0.062, 0.142),
                ivory,
                eye,
            )
            pupil = mount("Foco de la mirada", (0, -0.052, 0), parent=eye)
            self.pupils.append(pupil)
            oval("Iris", (0, 0, 0), (0.086, 0.034, 0.101), hair, pupil)
            oval("Pupila", (0, -0.023, 0.006), (0.067, 0.02, 0.082), finish("111323"), pupil)
            oval(
                "Reflejo en el ojo",
                (-0.025, -0.043, 0.038),
                (0.021, 0.01, 0.024),
                finish("fffbed", 0.25),
                pupil,
            )
            brow = mount("Ceja", (side * 0.25, -0.54, 0.243), (0, 0, side * 18), skull)
            self.brows.append(brow)
            line("Expresión", [(-0.143, 0, -0.01), (0, -0.027, 0.036), (0.143, 0, -0.002)], 0.029, hair, brow)
            if not buyer:
                ring(
                    "Armazón de anteojos",
                    (side * 0.241, -0.668, 0.016),
                    (0.20, 0.184),
                    0.024,
                    finish("222236"),
                    skull,
                )
                line(
                    "Patilla de anteojos",
                    [
                        (side * 0.441, -0.664, 0.052),
                        (side * 0.621, -0.303, 0.053),
                        (side * 0.704, -0.006, 0.045),
                    ],
                    0.024,
                    finish("222236"),
                    skull,
                )
        if not buyer:
            line(
                "Puente de los anteojos",
                [(-0.055, -0.675, 0.056), (0, -0.693, 0.066), (0.055, -0.675, 0.056)],
                0.023,
                hair,
                skull,
            )
        oval("Nariz", (0, -0.585, -0.133), (0.105, 0.116, 0.089), self.skin, skull, (-12, 0, 0))
        self.mouth = mount("Boca", (0, -0.552, -0.321), (17, 0, 0), skull)
        oval("Palabra", (0, 0, 0), (0.122, 0.026, 0.062), finish("702829"), self.mouth)
        line(
            "Gesto de la boca",
            [
                (-0.141, 0.015, 0.033),
                (-0.097, 0, -0.003),
                (0, -0.012, -0.019),
                (0.098, 0, -0.003),
                (0.141, 0.015, 0.033),
            ],
            0.017,
            finish("671f24"),
            self.mouth,
        )

    def act(self, head_poses, gazes, blinks, speech, lifts):
        for frame, tilt, roll, yaw in head_poses:
            key(self.head, "rotation_euler", frame, tuple(map(radians, (tilt, roll, yaw * self.side))))
        for eye in self.eyes:
            for frame in blinks:
                for offset, ratio in [(-2, 1), (0, 0.06), (2, 1)]:
                    key(eye, "scale", frame + offset, (1, 1, ratio))
        for pupil in self.pupils:
            for frame, x, z in gazes:
                key(pupil, "location", frame, (x * self.side, -0.054, z))
        for frame, aperture in speech:
            key(self.mouth, "scale", frame, (1, 1, aperture))
        for index, brow in enumerate(self.brows):
            for frame, height in lifts:
                key(
                    brow,
                    "location",
                    frame,
                    ((index * 2 - 1) * 0.25, -0.539, 0.243 + height * (0.6 if index else 1.0)),
                )


def hand(name, skin, pointing=False, mirror=1):
    """The fingertips point along local X. Keep each digit separate for close-ups."""
    root = mount(name)
    oval("Palma", (0, 0, 0), (0.196, 0.147, 0.126), skin, root)
    for index in range(4):
        length = 0.155 if not pointing else (0.25 if index == 0 else 0.096)
        x = (0.247 if index == 0 and pointing else 0.153) - index * 0.012
        y = mirror * (-0.117 + 0.078 * index)
        oval(
            "Índice" if index == 0 else "Dedo",
            (x, y, -0.01 if index == 0 else -0.02),
            (length, 0.051, 0.066),
            skin,
            root,
            (0, 9 if pointing and index == 0 else 3, 0),
        )
    oval("Pulgar", (0.033, mirror * 0.108, 0.079), (0.14, 0.069, 0.072), skin, root, (0, -12, -32 * mirror))
    return root


def sleeve(actor, side, wrist, duration):
    """Solve a bent arm in world space, anchoring the wrist to the animated prop at each frame."""
    shoulder = mount("Hombro", (0.506 * side, -0.008, 0.626), parent=actor.torso)
    joint = oval("Codo", (0, 0, 0), (0.172, 0.172, 0.172), actor.jacket)
    upper = oval("Manga superior", (0, 0, 0), (1, 1, 1), actor.jacket)
    lower = oval("Antebrazo", (0, 0, 0), (1, 1, 1), actor.jacket)
    cuff = oval(
        "Puño de camisa", (0, 0, 0), (0.153, 0.153, 0.094), actor.trim if actor.buyer else finish("ffefce")
    )
    for item in (upper, lower, cuff):
        item.rotation_mode = "QUATERNION"
    scene = bpy.context.scene
    for frame in range(1, duration + 1):
        scene.frame_set(frame)
        start = shoulder.matrix_world.translation.copy()
        end = wrist.matrix_world @ Vector((-0.074, 0, 0))
        direction = end - start
        length = direction.length
        axis = direction.normalized()
        across = Vector((side * 0.88, 0.38, -0.90))
        bend = (across - axis * axis.dot(across)).normalized()
        reach = 0.838
        middle = (start + end) * 0.5 + bend * sqrt(max(0.036, reach**2 - (length * 0.5) ** 2))
        if side == actor.side:
            middle.x = (start.x * 0.55 + end.x * 0.45) - side * 0.205
            middle.y = start.y * 0.51 + end.y * 0.49
            middle.z = max(1.551, (start.z + end.z) * 0.5 - 0.15)
        middle.z = max(middle.z, 1.458)
        key(joint, "location", frame, middle)
        for piece, first, second, thickness in [(upper, start, middle, 0.196), (lower, middle, end, 0.159)]:
            span = second - first
            orient = span.to_track_quat("Z", "Y")
            if orient.dot(piece.rotation_quaternion) < 0:
                orient.negate()
            key(piece, "rotation_quaternion", frame, orient)
            key(piece, "location", frame, (first + second) * 0.5)
            key(piece, "scale", frame, (thickness, thickness, span.length * 0.5 + 0.091))
        key(cuff, "location", frame, end + (middle - end).normalized() * 0.096)
        key(cuff, "rotation_quaternion", frame, lower.rotation_quaternion)
    return cuff
