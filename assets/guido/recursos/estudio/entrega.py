"""Desbloqueo, luces y rodaje de la cupé. El avance de las ruedas sale del radio del neumático."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from escena import Vector, bpy, camera_at, cos, key, prepare, radians, save, selected, sin, stage

scene, car = prepare("A2", 77)
remote = selected("L2")
# El auto aparece debajo de la mano que bajaría el llavero.
camera_at(
    scene,
    [
        (1, (-0.023, -3.325, 2.42), 4.695, -7, 0.463),
        (10, (0, -2.886, 2.258), 5.905, 7, 0.476),
        (19, (0.039, -2.83, 2.149), 5.185, 11, 0.24),
        (30, (-0.216, 0.246, 1.182), 6.312, 19, 1.05),
        (43, (-0.057, 0.317, 1.466), 8.81, 6, 2.282),
        (59, (0.115, 0, 1.327), 9.011, -15, 2.11),
        (69, (0.189, -0.244, 0.999), 7.32, -10, 1.129),
        (77, (0.385, -0.674, 1.01), 5.22, 6, 0.624),
    ],
)
scene.camera.data.dof.aperture_fstop = 3.21
key(scene.camera.data.dof, "aperture_fstop", 1, 1.32)
key(scene.camera.data.dof, "aperture_fstop", 21, 1.51)
key(scene.camera.data.dof, "aperture_fstop", 32, 7.34)
stage(
    remote,
    [
        (1, (0.31, -3.425, 2.464), (-14, -57, -44), 1.18),
        (8, (-0.092, -2.916, 2.263), (-7, -4, 23), 0.967),
        (12, (-0.011, -2.862, 2.293), (-3, -8, 0), 0.93),
        (17, (0.045, -2.788, 2.191), (-6, -15, 16), 0.974),
        (20, (0, -2.646, 2.26), (-8, -6, 11), 0.938),
        (26, (-1.749, -3.215, 1.94), (-18, 41, -72), 0.842),
        (32, (-5.54, -3.498, 0.751), (-18, 65, -119), 0.75),
    ],
)
for item in remote.children_recursive:
    if item.name.startswith(("Botón", "Cierre", "Candado", "Bocallave")) and item.location.z < 0:
        resting = item.location.copy()
        for frame, shift in ((1, 0), (13, 0), (17, 0.059), (19, 0.049), (21, 0)):
            key(item, "location", frame, resting + Vector((0, shift, 0)))
    if item.name.startswith("Diodo"):
        strength = item.active_material.node_tree.nodes.get("Principled BSDF").inputs["Emission Strength"]
        for frame, power in ((1, 0.21), (15, 0.24), (17, 13.0), (23, 3.0)):
            key(strength, "default_value", frame, power)
# La rueda gira sin deslizar al desplazarse el auto por la pista.
yaw = radians(-54.0)
wheels = [part for part in car.children_recursive if part.type == "EMPTY" and part.name.startswith("Rueda")]
assert len(wheels) == 4
for frame, distance in [
    (1, -2.306),
    (21, -2.306),
    (28, -2.258),
    (40, -1.547),
    (55, -0.324),
    (63, -0.228),
    (70, 0.049),
    (77, 1.2),
]:
    key(car, "location", frame, (distance * cos(yaw), distance * sin(yaw), 0.004))
    key(car, "rotation_euler", frame, (0, 0, yaw))
    for wheel in wheels:
        key(wheel, "rotation_euler", frame, (0, distance / 0.468, 0))
for side in (-1, 1):
    lamp = bpy.data.lights.new("Haz de la óptica", "SPOT")
    lamp.color = (0.77, 0.908, 1.0)
    lamp.spot_size = radians(71)
    lamp.spot_blend = 0.88
    lamp.shadow_soft_size = 0.069
    beam = bpy.data.objects.new(lamp.name, lamp)
    scene.collection.objects.link(beam)
    beam.parent = car
    beam.location = (2.389, side * 0.658, 0.703)
    beam.rotation_euler = Vector((1, side * 0.06, -0.223)).to_track_quat("-Z", "Y").to_euler()
    for frame, energy in [(1, 0.001), (17, 0.001), (19, 41), (21, 0), (24, 99), (30, 38), (61, 38), (76, 74)]:
        key(lamp, "energy", frame, energy)
for part in car.children_recursive:
    if part.name.startswith("Led frontal"):
        shader = part.active_material.node_tree.nodes.get("Principled BSDF")
        for frame, power in [(1, 0), (16, 0), (18, 21), (21, 0), (24, 32), (31, 5.17), (66, 6), (74, 18)]:
            key(shader.inputs["Emission Strength"], "default_value", frame, power)
for name, color, energy in [
    ("Luz de fondo", (0.971, 0.113, 0.03), 651),
    ("Luz de recorte", (0.089, 0.511, 1.0), 1025),
    ("Borde posterior", (1.0, 0.61, 0.24), 1248),
]:
    lamp = bpy.data.objects[name].data
    lamp.color = color
    lamp.energy = energy
# El reflejo de una franja recorre la chapa y llega al lente al salir.
bar = bpy.data.objects["Franja vertical · reflejo"]
for frame, x, y, power in [
    (1, 4, -3, 452),
    (23, 4.7, -2.6, 469),
    (36, 0.8, -4.6, 699),
    (48, -2.9, -4.1, 375),
    (63, -5, -2.2, 528),
    (77, -4, -1, 647),
]:
    key(bar, "location", frame, (x, y, 4.42))
    key(
        bar,
        "rotation_euler",
        frame,
        (Vector((0.043, 0, 1.039)) - Vector((x, y, 4.42))).to_track_quat("-Z", "Y").to_euler(),
    )
    key(bar.data, "energy", frame, power)
save(scene, "entrega")
