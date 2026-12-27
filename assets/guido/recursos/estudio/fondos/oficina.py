"""An evening office. The desk, lamp, windows, city and shelving occupy separate depth planes."""

from taller import box, bpy, cylinder, grain, lamp, lathe, mat, plant, rng, rod, scene_for, skyline


def reading_lamp(x, y, height=0.59):
    brass = mat("d59a54", 0.37, 0.62)
    enamel = mat("183e3a", 0.44, 0.19)
    opal = mat("ffd59b", energy=3.8)
    cylinder("Pie de lámpara", (x, y, 0.018), 0.108, 0.036, enamel)
    cylinder("Rosca", (x, y, 0.039), 0.066, 0.009, brass)
    cylinder("Mástil", (x, y, height / 2), 0.012, height, brass)
    lathe(
        "Pantalla verde",
        (x, y, height),
        [
            (0.185, -0.037),
            (0.184, -0.003),
            (0.173, 0.029),
            (0.156, 0.061),
            (0.128, 0.083),
            (0.086, 0.101),
            (0.039, 0.113),
            (0, 0.115),
        ],
        enamel,
    )
    lathe(
        "Interior opal", (x, y, height), [(0, -0.053), (0.118, -0.052), (0.177, -0.045), (0.183, -0.036)], opal
    )
    cylinder("Aro de latón", (x, y, height - 0.036), 0.185, 0.006, brass)
    cylinder("Remate", (x, y, height + 0.115), 0.017, 0.016, brass)
    lamp("Lectura", (x, y, height - 0.065), (x + 0.16, y - 0.13, 0), 11, "ffc282", 0.28)
    lamp("Rebote de la lámpara", (x + 0.009, y - 0.015, height - 0.074), None, 2.6, "ffb969", 0.105)


def shelving(left, depth, base_z, width, levels):
    wood = grain("Nogal francés", "2d170e", "8d5837", (12, 10, 1.2))
    box("Fondo de biblioteca", (left + width / 2, depth, base_z + 1.02), (width, 0.07, 3.6), wood)
    for index in range(7):
        box(
            "Listón vertical",
            (left + width - 0.035 + index * 0.043, depth - 0.132, 0.6),
            (0.022, 0.27, 3.4),
            wood,
            0.004,
        )
    for x in (left, left + width):
        box("Costado", (x, depth - 0.17, 0.55), (0.046, 0.41, 3.65), wood, 0.005)
    brass = mat("be8c4b", 0.49, 0.55)
    for row in range(levels):
        height = base_z + row * 0.52
        box("Estante", (left + width * 0.5, depth - 0.19, height), (width, 0.41, 0.041), wood, 0.006)
        box("Línea de bronce", (left + width * 0.5, depth - 0.399, height), (width, 0.011, 0.011), brass)
        box(
            "Luz cálida",
            (left + width * 0.5, depth - 0.21, height - 0.023),
            (width - 0.045, 0.028, 0.005),
            mat("ffd694", energy=1.75),
        )
        lamp(
            "Luz bajo el estante",
            (left + width / 2, depth - 0.32, height - 0.041),
            (left + width / 2, depth - 0.035, height - 0.29),
            5.0,
            "ffc584",
            width - 0.08,
            0.068,
        )
        if row == levels - 1:
            continue
        start = left + 0.06 + (width - 0.425 if row % 2 else 0)
        for index in range(7):
            size = rng.uniform(0.19, 0.346)
            book = rng.choice(["674334", "a09e84", "403732", "514940", "1b2f35", "e1cdaa", "363332", "734738"])
            box(
                "Libro de arte",
                (start, depth - 0.199, height + 0.02 + size * 0.5),
                (0.039, 0.23, size),
                book,
                0.004,
            )
            box("Grabado", (start, depth - 0.315, height + 0.045 + size * 0.47), (0.023, 0.003, 0.005), brass)
            start += 0.043
        x = left + (0.195 if row % 2 else width - 0.207)
        if row % 3 == 0:
            plant(x, depth - 0.177, height + 0.022, 0.44)
        elif row % 3 == 1:
            lathe(
                "Jarrón",
                (x, depth - 0.204, height + 0.023),
                [
                    (0, 0),
                    (0.077, 0),
                    (0.114, 0.099),
                    (0.089, 0.162),
                    (0.039, 0.198),
                    (0.035, 0.299),
                    (0.046, 0.303),
                    (0.046, 0.322),
                    (0.029, 0.32),
                    (0.027, 0.24),
                ],
                "b29c81",
            )
        else:
            box("Peana", (x, depth - 0.198, height + 0.037), (0.194, 0.142, 0.034), "201916", 0.007)
            bpy.ops.mesh.primitive_torus_add(
                major_radius=0.108,
                minor_radius=0.027,
                major_segments=52,
                minor_segments=16,
                location=(x, depth - 0.226, height + 0.188),
                rotation=(1.398, 0, 0.297),
            )
            bpy.context.object.data.materials.append(brass)


def journal(x, y, height):
    cover = mat("683529", 0.71)
    gold = mat("c5814c", 0.44, 0.66)
    for label, level, dx, dy, dz, color in [
        ("Tapa", 0.009, 0.29, 0.20, 0.014, cover),
        ("Hojas", 0.023, 0.28, 0.194, 0.023, "d5ba93"),
        ("Tapa", 0.039, 0.29, 0.20, 0.011, cover),
    ]:
        box(label, (x, y, height + level), (dx, dy, dz), color, 0.005, -17)
    rod(
        "Lapicera",
        (x - 0.112, y + 0.016, height + 0.055),
        (x + 0.073, y - 0.014, height + 0.055),
        0.008,
        "131918",
    )
    for offset in (0.11, 0.13):
        rod(
            "Aro",
            (x - 0.112 + offset, y + 0.016 - offset * 0.162, height + 0.055),
            (x - 0.109 + offset, y + 0.016 - offset * 0.162, height + 0.055),
            0.0085,
            gold,
        )


def office():
    scene = scene_for((0, -1.58, 0.465), (0, 0, 0.25), 69, 1.60, 2.22)
    skyline(15)
    wood = grain("Nogal aceitado", "3b1e10", "ab6641", (1.4, 49, 8), 0.48)
    # The C-suite desk is a miniature stage for B3. The mat receives the shoes' contact shadows.
    box("Escritorio", (0, -0.23, -0.045), (2.4, 1.43, 0.09), wood, 0.02)
    leather = grain("Cuero tinta", "222933", "42454b", (250, 242, 200), 0.78)
    box("Secante de cuero", (0.065, -0.034, 0.002), (0.822, 0.516, 0.004), leather, 0.002, 6)
    reading_lamp(-0.375, 0.32, 0.631)
    journal(0.32, -0.406, 0.001)
    box("Cuaderno cerrado", (-0.404, -0.542, 0.007), (0.383, 0.326, 0.024), "1b242d", 0.012, 14)
    shelf_left = 0.24
    shelving(shelf_left, 2.88, -0.61, 0.99, 6)
    for index in range(11):
        box("Lamas de nogal", (1.237 + 0.042 * index, 2.48, 0.61), (0.024, 0.175, 4), wood, 0.006)
    box("Tabique de roble", (1.81, 2.76, 0.61), (1.23, 0.32, 4.08), wood)
    for x in (-2.38, -1.31, -0.627, 0.188):
        box("Carpintería negra", (x, 3.16, 0.64), (0.045, 0.12, 4.4), "151c20", 0.004)
    box("Perfil de ventana", (-1.54, 3.17, 1.38), (3.53, 0.123, 0.038), "141b22", 0.004)
    box("Antepecho", (-1.5, 3.17, -0.53), (3.53, 0.16, 0.5), "191f29")
    # A rounded leather chair catches the window fill behind the writing surface.
    back = box("Respaldo de cuero", (0.286, 0.959, 0.115), (0.66, 0.126, 0.827), "442c21", 0.061, -12)
    back.rotation_euler.x = -0.177
    for index in range(6):
        panel = box(
            "Acolchado",
            (0.286, 0.869 + 0.021 * index, -0.107 + 0.107 * index),
            (0.548, 0.072, 0.103),
            "563528",
            0.031,
            -12,
        )
        panel.rotation_euler.x = -0.177
    plant(0.555, 0.242, 0.002, 0.94)
    plant(-0.93, 1.79, -0.77, 1.64)
    lamp("Última luz", (-1.4, 2.7, 1.99), (0, 0, 0.14), 85, "96c2ff", 2.2, 1.84)
    lamp("Luz de trabajo", (0.52, -0.88, 1.04), (0, 0.1, 0), 8.1, "ffe0b4", 1.12)
    lamp("Perfil sobre el nogal", (1.86, 1.1, 1.04), (1.16, 2.52, 0.7), 41, "ffbf81", 1.39)
    scene.view_settings.exposure = -0.88
    return scene
