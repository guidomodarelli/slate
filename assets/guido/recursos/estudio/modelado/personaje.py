"""Build three studio characters. Each part has its own volume, pivot and material."""

from taller import box, cos, disk, link, material, pi, pivot, power, radians, ring, roundform, sin, tube
from acabados import (
    black_gum,
    bronze,
    champagne,
    driver,
    lens,
    midnight,
    onyx,
    ruby,
    sapphire,
    silk,
    titanium,
    visage,
)

black = material("Obsidiana · vidrio de pantalla", "050d19", 0.31, 0.19, 0.34)
gasket = material("Junta · elastómero", "121623", 0.13, 0.54, 0.03)
rubber = material("Almohadilla · cuero", "242533", 0.06, 0.44, 0.11, texture=57)
chrome = material("Borde · níquel pulido", "b5c7d9", 0.91, 0.17, 0.3)
metal = material("Aluminio · cepillado", "647286", 0.8, 0.29, 0.14, texture=164)
dark = material("Acero pavonado", "243146", 0.82, 0.23, 0.19)
white = material("Porcelana · nácar", "edf3ff", 0.19, 0.195, 0.51)
navy = material("Traje · azul medianoche", "12203b", 0.21, 0.33, 0.24, texture=148)
lapel = material("Solapa · satén", "314263", 0.35, 0.26, 0.3)
red = material("Laca carmesí", "c51326", 0.33, 0.195, 0.64)
tie = material("Seda roja", "c41028", 0.14, 0.34, 0.16, texture=120)
gold = material("Latón satinado", "e7ad55", 0.87, 0.215, 0.25)
amber = material("Fósforo ámbar", "ffae05", 0.04, 0.26, 0.07, 2.38)
cream = material("Marfil", "ffebc9", 0.075, 0.26, 0.48)
copper = material("Oro rosa", "dd8750", 0.92, 0.19, 0.24)
carbon = material("Grafito", "212536", 0.64, 0.28, 0.46, texture=185)
teal = material("Azul petróleo", "12474c", 0.38, 0.25, 0.31)
coral = material("Rojo cereza", "de2f21", 0.19, 0.224, 0.52)
blush = material("Indicador · rubor", "ff392c", 0.12, 0.26, 0.08, 1.05)
aqua = material("Luz de plasma", "33eafd", 0.03, 0.2, 0.07, 2.7)
cool = material("Tira de luz", "72bfea", 0.06, 0.22, 0.38, 1.45)
soft = material("Tornillo", "4e5664", 0.58, 0.38, 0.03)


def ears(head, kind, width, accent, trim):
    # Cushion, yoke, machined cap and perforations. All visible from the reverse angle.
    sporty = kind.startswith("B")
    series = kind in ("B1", "B2", "B3")
    retro = kind == "C"
    height = 1.29 if retro else 1.17
    radius = {"B1": 0.461, "B2": 0.462, "B3": 0.48}.get(kind, 0.435 if sporty else 0.495 if not retro else 0.455)
    if not retro:
        for offset in (-0.128, 0.145):
            arch = [
                (
                    width * 0.99 * power(sin(radians(t)), 0.71),
                    0.11 + offset,
                    -0.025 + height * power(cos(radians(t)), 0.72),
                )
                for t in range(-90, 91, 15)
            ]
            tube("Diadema · guía", arch, 0.066, trim, head)
            tube("Diadema · patín", [(x, y, z - 0.065) for x, y, z in arch[2:-2]], 0.056, gasket, head)
        for offset in (-0.045, 0.055, 0.16, 0.26) if kind != "B2" else (0.03, 0.21):
            arch = [
                (
                    width * 0.996 * power(sin(radians(t)), 0.71),
                    offset,
                    -0.012 + height * power(cos(radians(t)), 0.72),
                )
                for t in range(-80, 81, 10)
            ]
            tube(
                "Diadema acolchada",
                arch,
                0.071,
                midnight if kind == "B3" else onyx if kind == "B2" else accent,
                head,
            )
    for side in (-1, 1):
        mount = pivot(
            "Auricular " + ("derecho" if side < 0 else "izquierdo"),
            (side * (width - 0.07), 0.02, -0.07),
            head,
            (0, 0.045 * side, 0),
        )

        def pad(name, offset, part_radius, length, mat, edge=0.02):
            return disk(name, (side * offset, 0, 0), part_radius, length, mat, mount, (side, 0, 0), edge)

        def hoop(name, offset, part_radius, tube_radius, mat):
            return ring(name, (side * offset, 0, 0), part_radius, tube_radius, mat, mount, (side, 0, 0))

        pad("Carcasa aislante", 0.06, radius * 0.96, 0.215, gasket, 0.065)
        hoop("Cojín", 0.105, radius * 0.84, 0.105, rubber)
        pad("Anillo de ajuste", 0.21, radius * 0.99, 0.082, trim, 0.029)
        pad("Separador oscuro", 0.259, radius * 0.934, 0.056, gasket)
        pad("Copa esmaltada", 0.347, radius * 0.987, 0.206, accent, 0.089)
        if kind == "B3":
            hoop("Cinta roja", 0.32, radius * 0.987, 0.024, ruby)
        hoop("Filo de luz", 0.442, radius * 0.74, 0.012, amber if sporty else trim)
        center = onyx if series else carbon if sporty else cream if retro else red
        pad("Plato exterior", 0.457, radius * 0.65, 0.042, center, 0.019)
        hoop("Grabado", 0.479, radius * 0.57, 0.007, gasket if not retro else coral)
        if series:
            driver(mount, kind, side, trim)
        elif sporty:
            for index in range(16):
                angle = index * 2 * pi / 16
                link(
                    "Ranura de sonido",
                    (side * 0.481, 0.105 * sin(angle), 0.105 * cos(angle)),
                    (side * 0.481, 0.216 * sin(angle), 0.216 * cos(angle)),
                    0.012,
                    dark,
                    mount,
                )
            pad("Inserto de latón", 0.482, radius * 0.19, 0.029, trim, 0.014)
        else:
            for index, height in enumerate((0.065, 0.111, 0.144, 0.095, 0.052)):
                y = (index - 2) * 0.063
                link(
                    "Ecualizador",
                    (side * 0.484, y, -height),
                    (side * 0.484, y, height),
                    0.018,
                    coral if retro else white,
                    mount,
                )
        for angle in (38, 142, 218, 322):
            y, z = 0.385 * sin(radians(angle)), 0.385 * cos(radians(angle))
            if not sporty:
                disk("Fijación", (side * 0.446, y, z), 0.017, 0.013, metal, mount, (1, 0, 0), 0.005)
    if not retro and kind != "B2":
        path = [
            (width + 0.285, -0.23, -0.345),
            (width + 0.217, -0.64, -0.545),
            (width - 0.045, -1, -0.699),
            (width - 0.32, -1.257, -0.717),
            (width - 0.61, -1.37, -0.663),
        ]
        tube("Micrófono · arco", path, 0.041 if series else 0.048, gasket, head)
        if series:
            for index in (-1, 1):
                ring(
                    "Micrófono · abrazadera",
                    (width - 0.65 + index * 0.122, -1.353, -0.658),
                    0.097,
                    0.012,
                    trim,
                    head,
                    (1, 0, -0.114),
                )
        tube("Micrófono · brillo", [(x, y - 0.039, z + 0.014) for x, y, z in path], 0.012, trim, head)
        roundform(
            "Micrófono · cápsula",
            (width - 0.65, -1.35, -0.655),
            (0.382, 0.241, 0.228),
            gasket,
            head,
            0.78,
            (0, 0.115, -0.08),
        )
        for index in (-1, 0, 1):
            link(
                "Micrófono · rejilla",
                (width - 0.673 + 0.05 * index, -1.469, -0.692),
                (width - 0.673 + 0.05 * index, -1.469, -0.618),
                0.011,
                soft,
                head,
            )
        roundform("Grabando", (width - 0.768, -1.451, -0.638), (0.038, 0.031, 0.036), blush, head, 1)


def face(head, kind):
    classic = kind == "A"
    sporty = kind.startswith("B")
    series = kind in ("B1", "B2", "B3")
    retro = kind == "C"
    shell, trim, accent = (
        (white, chrome, red) if classic else (carbon, gold, carbon) if sporty else (coral, chrome, teal)
    )
    width = 1.375 if classic else 1.473 if sporty else 1.276
    altitude = 2.075 if classic else 1.875 if sporty else 2.421
    exponent = 0.688 if classic else 0.48 if sporty else 0.94
    if series:
        width, altitude, exponent, shell, trim, accent = {
            "B1": (1.39, 1.99, 0.57, onyx, silk, onyx),
            "B2": (1.524, 1.838, 0.41, titanium, champagne, titanium),
            "B3": (1.399, 2.1, 0.68, midnight, bronze, ruby),
        }[kind]
    roundform("Casco · frontal", (0, 0, 0), (width * 2, 2.01, altitude), shell, head, exponent, segments=96)
    roundform(
        "Casco · junta trasera",
        (0, 0.326, 0.013),
        (width * 1.969, 1.48, altitude * 0.985),
        gasket,
        head,
        exponent,
        segments=80,
    )
    roundform(
        "Casco · nuca",
        (0, 0.386, 0.016),
        (width * 1.945, 1.45, altitude * 0.966),
        shell,
        head,
        exponent,
        segments=80,
    )
    for index in range(-2, 3):
        box(
            "Tobera de disipación",
            (index * 0.123, 1.106, 0.01),
            (0.057, 0.053, 0.285 - 0.042 * abs(index)),
            dark,
            head,
            0.022,
        )
    width_vis = 2.455 if classic else 2.748 if sporty else 2.243
    height_vis = 1.68 if classic else 1.329 if sporty else 1.948
    lens_power = 0.715 if classic else 0.49 if sporty else 0.91
    center_height = 0.017 if not sporty else 0.085
    if series:
        width_vis, height_vis, lens_power, center_height = {
            "B1": (2.55, 1.533, 0.603, 0.045),
            "B2": (2.817, 1.338, 0.429, 0.062),
            "B3": (2.523, 1.673, 0.686, 0.016),
        }[kind]
    for name, y, delta, depth, mat in [
        ("Pantalla · zócalo", -0.601, 0.166, 0.963, gasket if not retro else cream),
        ("Pantalla · aro", -0.673, 0.108, 0.937, trim if not retro else copper),
        ("Pantalla · canto", -0.742, 0.054, 0.876, dark),
        ("Pantalla · cristal", -0.785, 0, 0.864, sapphire if kind == "B3" else lens if series else black),
    ]:
        roundform(
            name,
            (0, y, center_height),
            (width_vis + delta, depth, height_vis + delta),
            mat,
            head,
            lens_power,
            segments=112,
        )

    def glass(x, z):
        amount = max(
            0.024,
            1
            - abs(x / (width_vis * 0.5)) ** (2 / lens_power)
            - abs((z - center_height) / (height_vis * 0.5)) ** (2 / lens_power),
        )
        return -0.785 - 0.432 * amount ** (lens_power / 2)

    eyes = pivot("Expresión", parent=head)
    if series:
        visage(eyes, kind, glass)
        if kind == "B2":
            box("Visera · aleta metálica", (0, -0.648, 0.796), (2.498, 0.661, 0.099), titanium, head, 0.046)
            for side in (-1, 1):
                for index in range(4):
                    box(
                        "Respiradero inferior",
                        (side * (0.5 + 0.085 * index), -0.952, -0.682),
                        (0.045, 0.107, 0.108),
                        onyx,
                        head,
                        0.022,
                        (0, side * 0.39, 0),
                    )
        if kind == "B1":
            for index in range(-3, 4):
                box(
                    "Entrada de aire",
                    (index * 0.074, -0.944, -0.786),
                    (0.039, 0.117, 0.102 - 0.009 * abs(index)),
                    black_gum,
                    head,
                    0.019,
                )
        ears(head, kind, width, accent, trim)
        return eyes
    for side in (-1, 1):
        x = side * (0.477 if not retro else 0.422)
        if retro:
            points = []
            for index in range(13):
                phase = pi * index / 12
                px = x + 0.169 * cos(phase)
                pz = 0.035 + 0.204 * sin(phase)
                points.append((px, glass(px, pz) - 0.024, pz))
            tube("Sonrisa · ojos", points, 0.061, amber, eyes)
            for point in (points[0], points[-1]):
                roundform("Luz", point, (0.122,) * 3, amber, eyes, 1, segments=28)
            for index in range(3):
                px = side * (0.593 + index * 0.055)
                link(
                    "Sonrojo",
                    (px, glass(px, -0.19) - 0.023, -0.19),
                    (px + 0.026, glass(px, -0.12) - 0.024, -0.12),
                    0.014,
                    blush,
                    eyes,
                )
        else:
            z = 0.104 if classic else 0.099
            eye_width = 0.238 if classic else 0.265
            height = 0.49 if classic else 0.336
            rotation = (0, 0, -0.07 * side if classic else -0.02 * side)
            roundform(
                "Ojo · diafragma",
                (x, glass(x, z) + 0.013, z),
                (eye_width + 0.05, 0.088, height + 0.056),
                dark,
                eyes,
                (0.74, 1),
                rotation,
            )
            roundform(
                "Ojo · luz",
                (x, glass(x, z) - 0.023, z),
                (eye_width, 0.106, height),
                amber,
                eyes,
                (0.76, 1),
                rotation,
                segments=60,
            )
            if sporty:
                z = 0.41 if side < 0 else 0.365
                link(
                    "Ceja",
                    (x - 0.147, glass(x, z) - 0.025, z - 0.036),
                    (x + 0.147, glass(x, z) - 0.025, z + 0.022),
                    0.033,
                    amber,
                    eyes,
                )
        if not retro:
            for mark in range(3):
                px = side * (0.803 + 0.043 * mark)
                pz = -0.204
                roundform(
                    "Sensor de luz",
                    (px, glass(px, pz) - 0.008, pz),
                    (0.021, 0.024, 0.021),
                    metal,
                    head,
                    1,
                    segments=16,
                )
    if not sporty:
        smile = []
        for index in range(-6, 7):
            x = index * (0.031 if classic else 0.038)
            z = -0.183 - 0.088 * (1 - (index / 6) ** 2)
            smile.append((x, glass(x, z) - 0.018, z))
        tube("Media sonrisa", smile, 0.022 if classic else 0.04, amber, eyes)
        for tip in (smile[0], smile[-1]):
            roundform("Comisura", tip, (0.044 if classic else 0.08,) * 3, amber, eyes, 1, segments=24)
    else:
        for index in range(5):
            x = (index - 2) * 0.071
            bar = (0.04, 0.076, 0.117, 0.057, 0.09)[index]
            link(
                "Monitor de voz",
                (x, -1.238, -0.283 - bar / 2),
                (x, -1.238, -0.283 + bar / 2),
                0.016,
                amber,
                eyes,
            )
    if retro:
        arm = (-0.43, 0.16, 1.107)
        tip = (-0.735, 0.17, 1.657)
        disk("Antena · soporte", arm, 0.13, 0.146, copper, head, (-0.35, 0, 1), 0.023)
        link("Antena", arm, tip, 0.038, chrome, head, 0.32)
        roundform("Señal", tip, (0.23, 0.23, 0.23), teal, head, 1.0)
    if sporty:
        # A shallow peak shades the eyes. Separate solid rails let the camera read the full thickness.
        box("Visera · superior", (0, -0.59, 0.817), (2.28, 0.65, 0.113), carbon, head, 0.055)
        for index in range(5):
            box(
                "Entrada de aire",
                ((index - 2) * 0.147, -0.958, -0.684),
                (0.069, 0.12, 0.107),
                gasket,
                head,
                0.025,
            )
    ears(head, kind, width, accent, trim)
    return eyes
