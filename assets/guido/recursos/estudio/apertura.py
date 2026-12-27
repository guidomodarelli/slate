"""El punto del signo se desprende, rebota en la claqueta y enciende la reproducción."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from escena import Vector, bpy, camera_at, key, prepare, radians, save, selected, stage

scene, question = prepare("Q1", 72)
slate = selected("R2")
hinge = next(obj for obj in slate.children_recursive if obj.type == "EMPTY" and obj.name.startswith("Bisagra"))
play = next(obj for obj in slate.children_recursive if obj.name.startswith("Reproducir"))
dot = next(obj for obj in question.children_recursive if obj.name == "Punto")
edge = next(obj for obj in question.children_recursive if obj.name.startswith("Línea de luz"))
spot = bpy.data.objects.new("La pregunta da la señal", None)
scene.collection.objects.link(spot)
for piece in (dot, edge):
    piece.parent = spot
    piece.location.z += 1.088
camera_at(
    scene,
    [
        (1, (0, 0, 2.31), 4.05, 18, 0.56),
        (11, (0, 0, 2.16), 6.34, 8, 0.67),
        (23, (0, 0, 2.28), 6.03, -9, 0.36),
        (37, (0, 0, 2.81), 7.43, -18, 0.84),
        (48, (0, 0, 2.28), 6.62, 8, 0.49),
        (63, (0, 0, 2.25), 6.36, 16, 0.67),
        (72, (0, 0, 2.32), 5.55, 7, 0.38),
    ],
)
stage(
    question,
    [
        (1, (-0.1, -0.41, 2.53), (5, 31, 64), 1.197),
        (9, (-0.033, -0.01, 2.51), (-6, -19, -14), 1.06),
        (17, (-0.052, 0, 2.45), (-6, -2, 13), 1.014),
        (23, (0.018, 0, 2.615), (-6, -3, -5), 1.052),
        (33, (-0.31, 0.03, 4.65), (2, 17, -41), 0.71),
        (39, (-0.93, 1.2, 6.33), (1, 34, -100), 0.04),
        (45, (-1, 1, 8), (0, 42, -114), 0.0001),
    ],
)
# En los primeros cuadros las dos piezas de la pregunta mantienen la articulación del signo.
for frame in range(1, 26):
    scene.frame_set(frame)
    parent = next(part for part in question.children_recursive if part.name == "Pregunta")
    center = parent.matrix_world @ Vector((0, 0, -1.088))
    for prop, value in [
        ("location", center),
        ("rotation_euler", parent.matrix_world.to_euler()),
        ("scale", parent.matrix_world.to_scale()),
    ]:
        key(spot, prop, frame, value)
stage(
    spot,
    [
        (32, (0.34, -0.59, 3.023), (-3, 27, 15), 0.858),
        (37, (0.089, -0.549, 3.129), (-9, 45, 3), 0.741),
        (43, (0.007, -0.724, 2.043), (-17, 89, -28), 0.579),
        (46, (0.011, -0.623, 1.951), (-10, 90, 0), 0.008),
    ],
)
stage(
    slate,
    [
        (1, (0, 1, 1), (0, 4, 37), 0.0001),
        (24, (-0.53, 0.93, 1.253), (-64, 8, 50), 0.0001),
        (32, (-0.37, 0.806, 1.77), (-13, 21, 44), 0.481),
        (38, (0.032, 0.228, 2.042), (-5, 6, 13), 0.88),
        (46, (0, 0, 2.29), (-4, 5, -7), 1.05),
        (49, (0.015, -0.07, 2.20), (1, 8, -4), 1.069),
        (57, (0.003, 0.03, 2.357), (-6, -2, 2), 1.003),
        (68, (0, -0.01, 2.33), (-5, -1, 10), 0.997),
        (72, (0, -0.46, 2.37), (-6, -2, 18), 1.173),
    ],
)
for frame, degree in ((24, -15), (38, -31), (43, -36), (46, 0.05), (48, -5), (51, 0), (72, 0)):
    key(hinge, "rotation_euler", frame, (0, radians(degree), 0))
for frame, multiple in ((1, 0.001), (41, 0.001), (47, 1.164), (53, 0.992), (63, 1.028), (72, 1.114)):
    key(play, "scale", frame, (multiple,) * 3)
for name, color, energy in [
    ("Luz de fondo", (0.038, 0.15, 0.375), 447),
    ("Luz de recorte", (0.075, 0.69, 0.927), 870),
    ("Borde posterior", (1.0, 0.365, 0.163), 1203),
]:
    lamp = bpy.data.objects[name].data
    lamp.color = color
    lamp.energy = energy
for frame, energy in [(1, 623), (29, 456), (43, 295), (47, 2155), (54, 836), (72, 565)]:
    key(bpy.data.objects["Luz de fondo"].data, "energy", frame, energy)
save(scene, "pregunta")
