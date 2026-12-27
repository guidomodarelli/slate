"""Dos actuaciones de Medianoche. El relevo de la claqueta y la presentación del video."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from escena import Vector, bpy, camera_at, key, prepare, radians, save, selected, stage


def child(root, name):
    return next(piece for piece in root.children_recursive if piece.name == name)


def pose(target, angles):
    for frame, angle in angles:
        key(target, "rotation_euler", frame, tuple(radians(value) for value in angle))


def performance(actor, gazes, blinks, lifts):
    """Los ojos se adelantan a la cabeza y una ceja se levanta al descubrir el resultado."""
    for side in ("derecho", "izquierdo"):
        eye = child(actor, "Ojo " + side)
        original = eye.location.copy()
        for frame, horizontal, vertical in gazes:
            key(eye, "location", frame, original + Vector((horizontal, -0.023, vertical)))
        for frame in blinks:
            for offset, aperture in [(-2, 1), (0, 0.095), (2, 1)]:
                key(eye, "scale", frame + offset, (1, 1, aperture))
    for line in actor.children_recursive:
        if not line.name.startswith("Ceja articulada"):
            continue
        origin = line.location.copy()
        for frame, distance in lifts:
            key(line, "location", frame, origin + Vector((0, -0.008, distance)))


def handoff():
    scene, actor = prepare("B3", 48)
    slate = selected("R2")
    camera_at(
        scene,
        [
            (1, (0, 0, 2.43), 9.644, 0, 0.66),
            (10, (-0.1, 0, 2.58), 11.61, -6, 0.59),
            (24, (0, 0, 2.5), 12.38, -4, 0.51),
            (37, (0.05, 0, 2.47), 11.95, 6, 0.67),
            (48, (0, 0, 2.48), 11.24, 11, 0.51),
        ],
    )
    stage(
        actor,
        [
            (1, (0.839, 0.36, 0.013), (0, 0, -21), 0.972),
            (13, (0.848, 0.08, 0.01), (0, 0, -13), 0.987),
            (22, (0.882, -0.066, 0.011), (0, 0, -17), 0.996),
            (38, (0.753, -0.056, 0.011), (0, 0, -3), 0.999),
            (48, (0.538, -0.07, 0.01), (0, 0, 6), 1.009),
        ],
    )
    stage(
        slate,
        [
            (1, (0.01, -4.905, 2.79), (-5, 0, 11), 1.049),
            (5, (-0.802, -3.36, 2.881), (-14, 18, -14), 0.787),
            (13, (-2.055, -0.812, 1.952), (-15, 17, -18), 0.484),
            (18, (-1.698, -0.711, 1.694), (-8, 8, -4), 0.472),
            (25, (-1.851, -0.79, 2.169), (2, -5, 13), 0.563),
            (33, (-1.681, -0.878, 3.495), (4, 2, -2), 0.519),
            (38, (-1.561, -1.155, 3.306), (-3, 10, -11), 0.474),
            (44, (-1.552, -1.286, 3.224), (-2, 6, 14), 0.477),
            (48, (-1.55, -1.33, 3.301), (-8, 2, 27), 0.469),
        ],
    )
    pose(
        child(actor, "Cabeza"),
        [
            (1, (1, -4, -5)),
            (9, (9, 1, -16)),
            (18, (16, -10, -22)),
            (25, (9, -13, -15)),
            (32, (-4, 1, -18)),
            (39, (-4, 8, 3)),
            (43, (5, 7, 4)),
            (48, (-4, 1, 3)),
        ],
    )
    pose(
        child(actor, "Hombro derecho"),
        [
            (1, (0, 2, 3)),
            (9, (-8, -4, 0)),
            (17, (-10, -20, 5)),
            (25, (8, 8, -3)),
            (31, (-5, 33, -7)),
            (42, (-6, 29, 7)),
            (48, (-5, 19, 6)),
        ],
    )
    elbow = next(part for part in child(actor, "Hombro derecho").children if part.name.startswith("Codo"))
    pose(
        elbow, [(1, (1, 15, 0)), (14, (-12, -21, -1)), (21, (5, -34, 13)), (31, (4, -16, 7)), (48, (6, -21, 4))]
    )
    wrist = next(part for part in elbow.children_recursive if part.name.startswith("Muñeca"))
    pose(
        wrist,
        [(1, (14, -48, 8)), (12, (23, -73, 34)), (18, (6, -93, 63)), (31, (19, -83, 58)), (48, (14, -57, 56))],
    )
    performance(
        actor,
        [
            (1, 0, 0),
            (7, -0.065, -0.042),
            (17, -0.064, -0.06),
            (26, -0.071, 0.021),
            (31, -0.045, 0.034),
            (36, 0.01, 0.01),
            (47, 0, 0),
        ],
        [19, 40],
        [(1, 0), (21, 0), (28, 0.07), (37, 0.027), (45, 0)],
    )
    hinge = next(
        part for part in slate.children_recursive if part.name.startswith("Bisagra") and part.type == "EMPTY"
    )
    for frame, degree in [(1, -0.4), (14, -17), (26, -28), (32, 0), (34, -4), (37, 0)]:
        key(hinge, "rotation_euler", frame, (0, radians(degree), 0))
    for frame, watts in [(1, 375), (17, 395), (30, 990), (37, 643), (48, 640)]:
        key(bpy.data.objects["Luz de fondo"].data, "energy", frame, watts)
    bpy.data.objects["Luz de recorte"].data.color = (0.117, 0.339, 1.0)
    # Mantener el canto junto a las yemas durante la recepción y hasta que lo suelta.
    tip = child(actor, "Yema.001")
    for frame in range(11, 22):
        scene.frame_set(frame)
        side = slate.matrix_world.to_3x3() @ Vector((1.5, 0, -0.014))
        key(slate, "location", frame, tip.matrix_world.translation - side + Vector((0.012, 0.013, 0)))
    light = bpy.data.lights.new("Rebote sobre el primer plano", "AREA")
    emitter = bpy.data.objects.new(light.name, light)
    scene.collection.objects.link(emitter)
    emitter.location = (-2.56, -7.7, 6.43)
    emitter.rotation_euler = (Vector((0, -3.2, 2.56)) - emitter.location).to_track_quat("-Z", "Y").to_euler()
    light.size = 4.2
    key(light, "energy", 1, 550)
    key(light, "energy", 9, 22)
    save(scene, "relevo")


if __name__ == "__main__" and sys.argv[-1] != "produccion":
    handoff()


def production():
    """B3 toca la reproducción. El contenido atraviesa el vidrio como maqueta tridimensional."""
    scene, phone = prepare("P1", 95)
    actor = selected("B3")
    car = selected("A2")
    camera_at(
        scene,
        [
            (1, (0, 0, 2.47), 8.49, -14, 1.474),
            (17, (0, 0, 2.364), 9.611, -2, 0.721),
            (31, (0, 0, 2.488), 7.161, 12, 0.64),
            (49, (0, 0, 2.627), 6.328, 9, 0.992),
            (64, (0, 0, 2.578), 7.834, 4, 0.344),
            (82, (-0.031, 0, 2.294), 9.17, -11, 0.554),
            (95, (0, -0.26, 2.567), 8.142, -15, 0.622),
        ],
    )
    stage(
        actor,
        [
            (1, (1.157, 0.63, 0.026), (-0.13, 0, -23), 0.938),
            (17, (0.918, 0.389, 0.04), (0, 0, -13), 0.893),
            (27, (1.573, 0.646, 0.059), (0, 0, -36), 0.859),
            (37, (5.036, 1.662, 0.077), (0, 0, -54), 0.805),
            (62, (6.491, 1.996, 0.014), (0, 0, -68), 0.846),
            (78, (6.705, 1.47, 0.019), (0, 0, -32), 0.865),
            (95, (7.735, 1.118, 0.023), (0, 0, -17), 0.92),
        ],
    )
    pose(
        child(actor, "Cabeza"),
        [
            (1, (4, -6, -23)),
            (13, (9, -8, -4)),
            (21, (13, 4, -5)),
            (28, (-2, 4, -5)),
            (63, (3, -8, 12)),
            (77, (1, -7, 6)),
            (84, (6, 7, 28)),
            (94, (-5, 6, 7)),
        ],
    )
    pose(
        child(actor, "Hombro derecho"),
        [
            (1, (-24, -18, -26)),
            (17, (-9, 2, -9)),
            (26, (-1, 29, 19)),
            (38, (-12, -21, -7)),
            (72, (-5, -9, 2)),
            (83, (1, 11, -6)),
            (95, (-5, 4, 4)),
        ],
    )
    performance(
        actor,
        [
            (1, -0.059, -0.04),
            (20, -0.062, -0.063),
            (29, -0.004, 0.041),
            (74, -0.09, -0.023),
            (84, 0.04, -0.009),
            (93, 0.02, 0.01),
        ],
        [12, 75, 87],
        [(1, -0.01), (19, 0.02), (29, 0.061), (79, 0.023), (89, 0.004)],
    )
    stage(
        phone,
        [
            (1, (-1.556, -0.628, 2.387), (-1, 12, -35), 0.944),
            (12, (-1.431, -0.481, 2.133), (3, 18, 1), 0.865),
            (24, (-1.082, -0.721, 2.408), (-9, 12, 19), 0.917),
            (31, (-0.515, -0.745, 2.424), (-3, 14, 20), 1.158),
            (39, (0.021, -0.355, 2.383), (6, 1, -9), 1.165),
            (56, (0.009, 0.192, 2.644), (-10, 14, 7), 1.113),
            (69, (-0.251, 0.133, 2.557), (-9, 4, 4), 1.279),
            (79, (-0.242, -0.339, 2.25), (-5, 3, -12), 1.389),
            (95, (-0.086, -0.45, 2.432), (4, 15, -2), 1.465),
        ],
    )
    center = child(phone, "Reproducción")
    for frame, amount in [
        (1, 0.0001),
        (18, 0.0001),
        (26, 1.079),
        (30, 0.89),
        (34, 1.06),
        (39, 0.001),
        (90, 0.001),
    ]:
        key(center, "scale", frame, (amount,) * 3)
    stage(
        car,
        [
            (1, (-0.41, -1.09, 2.44), (0, 0, 3), 0.00001),
            (33, (-0.41, -1.119, 2.46), (0, 0, -47), 0.00001),
            (39, (-0.19, -1.41, 2.376), (2, 12, -68), 0.318),
            (49, (-0.046, -1.248, 2.523), (-3, 4, -21), 0.481),
            (58, (-0.157, -0.981, 2.654), (2, -3, 12), 0.47),
            (65, (-0.191, -0.781, 2.781), (0, 1, 31), 0.364),
            (75, (-0.426, -0.918, 2.796), (6, 3, -6), 0.354),
            (81, (-0.424, -1.142, 2.839), (0, 1, -47), 0.377),
            (95, (-0.326, -1.329, 3.041), (0, 1, -48), 0.438),
        ],
    )
    for wheel in car.children_recursive:
        if wheel.name.startswith("Rueda") and wheel.type == "EMPTY":
            key(wheel, "rotation_euler", 33, (0, 0, 0))
            key(wheel, "rotation_euler", 84, (0, 12.56, 0))
    for name, color, energy in [
        ("Luz de fondo", (0.034, 0.34, 0.401), 525),
        ("Luz de recorte", (0.05, 0.361, 1.0), 1120),
        ("Borde posterior", (1.0, 0.382, 0.114), 946),
    ]:
        lamp = bpy.data.objects[name].data
        lamp.color = color
        lamp.energy = energy
    for frame, energy in [(1, 400), (31, 750), (39, 1760), (63, 869), (75, 362), (95, 718)]:
        key(bpy.data.objects["Luz de fondo"].data, "energy", frame, energy)
    # La escritura vive en el vidrio del teléfono. Empieza como guion y después se ordena debajo de la maqueta.
    phone_body = child(phone, "Teléfono")
    for row, length in enumerate((0.88, 1.04, 0.78, 1.02, 0.558)):
        curve = bpy.data.curves.new("Línea impresa", type="CURVE")
        curve.dimensions = "3D"
        curve.resolution_u = 5
        curve.bevel_depth = 0.038 if row == 0 else 0.024
        curve.bevel_resolution = 4
        curve.use_fill_caps = True
        line = curve.splines.new("POLY")
        line.points.add(1)
        line.points[0].co = (0, 0, 0, 1)
        line.points[1].co = (length, 0, 0, 1)
        layer = bpy.data.objects.new("Texto de la publicación", curve)
        scene.collection.objects.link(layer)
        layer.parent = phone_body
        layer.data.materials.append(child(phone, "Progreso" if row == 0 else "Reproducir").active_material)
        for frame, size in [
            (1, 0.001),
            (2 + row * 2, 0.001),
            (6 + row * 2, 1.0),
            (17 + row, 1.0),
            (21 + row, 0.0001),
            (59 + row * 4, 0.0001),
            (65 + row * 4, 1.0),
            (95, 1.0),
        ]:
            key(layer, "scale", frame, (size,) * 3 if size < 0.1 else (size, 1.0, 1.0))
        key(layer, "location", 1, (-0.515, -0.237, 0.396 - row * 0.215))
        key(layer, "location", 27, (-0.515, -0.237, 0.396 - row * 0.215))
        key(layer, "location", 59, (-0.515, -0.237, -0.283 - row * 0.172))
    # Mover la maqueta hacia delante sobre el rayo de la cámara. La silueta conserva su
    # tamaño proyectado y ninguna rueda o paragolpes atraviesa el plano del vidrio.
    corrections = []
    for frame in range(33, 96):
        scene.frame_set(frame)
        camera = scene.camera.matrix_world.translation
        to_glass = phone_body.matrix_world.inverted()
        car_point = car.matrix_world.translation.copy()
        car_scale = car.scale.copy()
        if frame < 46:
            # Entre el botón y el auto no debe quedar un salto de eje.
            button = center.matrix_world.translation
            direction = button - camera
            apparent = camera + direction * (car_point - camera).length / direction.length
            car_point += (apparent - (car.matrix_world @ Vector((0, 0, 0.742)))) * max(
                0.0, 1 - (frame - 34) / 12
            )
        car_matrix = car.matrix_world.copy()
        car_matrix.translation = car_point
        camera_y = (to_glass @ camera).y
        rear_y = max(
            (to_glass @ car_matrix @ Vector((x, y, z))).y
            for x in (-2.36, 2.41)
            for y in (-1.27, 1.27)
            for z in (-0.014, 1.688)
        )
        ratio = min(1.0, (-0.26 - camera_y) / (rear_y - camera_y))
        corrections.append((frame, camera + (car_point - camera) * ratio, car_scale * ratio))
    for frame, position, size in corrections:
        key(car, "location", frame, position)
        key(car, "scale", frame, size)
    save(scene, "produccion")


if __name__ == "__main__" and sys.argv[-1] == "produccion":
    production()
