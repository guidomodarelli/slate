"""Check physical contact in the editable shots from Guido's library."""

from math import dist, hypot

# Check only forward travel. Posing, turning on a display stand and reversing
# each require a different direction of motion.
MIN_ALIGNMENT = 0.5
MIN_TRAVEL = 0.0001
# Small facets of the tyre do not have the same radius between vertices.
SUPPORT_TOLERANCE = 0.01
# Allow the graphite a quarter of the stroke radius on the viewer-facing side.
TIP_TOLERANCE = 0.25
PHONE_TRANSFER_FRAME = 46
FILM_SURFACE = "Pista de proyección"


def check_advance(name, frame, previous, position, front):
    """Project the local forward direction into world space to exclude the camera pan."""
    delta = tuple(end - start for start, end in zip(previous, position, strict=True))
    distance = hypot(*delta)
    if distance < MIN_TRAVEL:
        return False
    length = hypot(*front)
    if not length:
        raise ValueError(f"{name} · cuadro {frame}. Falta el eje de avance.")
    alignment = sum(step * axis for step, axis in zip(delta, front, strict=True)) / (distance * length)
    if alignment < MIN_ALIGNMENT:
        raise ValueError(
            f"{name} · cuadro {frame}. Frente y avance divergen ({alignment:.2f}). Revisá la curva y la orientación del vehículo."
        )
    return True


def check_writing(name, frame, tip, end):
    """The sheet lies in the XZ plane with its front facing negative Y."""
    if end[1] >= tip[1]:
        raise ValueError(
            f"{name} · cuadro {frame}. El lápiz apunta hacia el interior de la hoja. Revisá la inclinación alrededor de la punta."
        )


def check_support(name, frame, tire, vertices, limits):
    """Check the tyre footprint against the flat film in its own moving coordinate system."""
    context = f"{name} · cuadro {frame} · {tire}"
    if not vertices:
        raise ValueError(f"{context}. Falta la malla de la rueda.")
    bottom = min(point[2] for point in vertices)
    diameter = max(point[2] for point in vertices) - bottom
    if diameter <= 0:
        raise ValueError(f"{context}. La cubierta perdió el volumen.")
    tolerance = diameter * SUPPORT_TOLERANCE
    if abs(bottom) > tolerance:
        issue = "queda en el aire" if bottom > 0 else "atraviesa la cinta"
        raise ValueError(f"{context}. La rueda {issue}. Ajustá su apoyo en la superficie.")
    half_length, half_width = limits
    if any(abs(x) > half_length or abs(y) > half_width for x, y, z in vertices if z <= bottom + tolerance):
        raise ValueError(
            f"{context}. La huella sale de la cinta. Ajustá el recorrido o el ancho del soporte."
        )


def inspect_film(scene, name):
    """Use the top of the editable strip, excluding the backing and the perforations."""
    strip = scene.objects.get(FILM_SURFACE)
    tires = [part for part in scene.objects if part.name.split(".")[0] == "Cubierta" and part.type == "MESH"]
    if strip is None or len(tires) != 4:
        raise ValueError(f"{name}. Revisá que estén la pista y las cuatro cubiertas de la cupé.")
    limits = tuple(max(abs(vertex.co[axis]) for vertex in strip.data.vertices) for axis in (0, 1))
    for frame in range(scene.frame_start, scene.frame_end + 1):
        scene.frame_set(frame)
        if name == "proxima-salida" and frame >= PHONE_TRANSFER_FRAME:
            if not strip.hide_render:
                raise ValueError(f"{name} · cuadro {frame}. La cinta sigue visible dentro del celular.")
            continue
        if strip.hide_render or any(tire.hide_render for tire in tires):
            raise ValueError(f"{name} · cuadro {frame}. Faltan la pista o las ruedas durante el recorrido.")
        local = strip.matrix_world.inverted()
        for tire in tires:
            transform = local @ tire.matrix_world
            positions = [transform @ vertex.co for vertex in tire.data.vertices]
            check_support(name, frame, tire.name, positions, limits)


def check_trace(name, frame, tip, stroke, radius):
    """Compare the pencil with the front of the ink, in the stroke's local space."""
    x, y, z = stroke
    if radius <= 0 or dist(tip, (x, y - radius, z)) > radius * TIP_TOLERANCE:
        raise ValueError(
            f"{name} · cuadro {frame}. La punta se separó del trazo. Alineá la mina con la tinta."
        )


def inspect_worksheet(scene, name):
    """A cut can change the camera while the three guides turn into ink, then a script."""
    from consulta import FIELD_SIZES, GUIDE_NAME, INK_NAME, TRACE_FRAMES

    def rows(label):
        items = [part for part in scene.objects if part.name.split(".")[0] == label]
        if len(items) != len(FIELD_SIZES):
            raise ValueError(f"{name}. Revisá los renglones de «{label}» en la hoja del asesor.")
        return sorted(items, key=lambda part: part.name)

    if name == "consulta-presencial":
        scene.frame_set(scene.frame_end)
        if any(row.hide_render for row in rows(GUIDE_NAME)):
            raise ValueError(f"{name}. Se perdió una guía antes de acercar la hoja.")
        return
    marks = rows(INK_NAME)
    if name == "lista-guion":
        scene.frame_set(scene.frame_start)
        if any(mark.hide_render or mark.data.bevel_factor_end < 1 for mark in marks):
            raise ValueError(f"{name}. B3 tiene que recibir todos los trazos del asesor.")
        return
    pencil = scene.objects["Lápiz del productor"]
    guides = rows(GUIDE_NAME)
    for frame in range(scene.frame_start, scene.frame_end + 1):
        scene.frame_set(frame)
        for guide, mark, (start, end) in zip(guides, marks, TRACE_FRAMES, strict=True):
            if frame < end and guide.hide_render:
                raise ValueError(f"{name} · cuadro {frame}. La guía desaparece antes del trazo.")
            if frame < start:
                continue
            if mark.hide_render or (frame >= end and mark.data.bevel_factor_end < 1):
                raise ValueError(f"{name} · cuadro {frame}. Se perdió un renglón antes de entregar la hoja.")
            if frame <= end:
                first, last = mark.data.splines[0].points
                stroke = first.co.xyz.lerp(last.co.xyz, mark.data.bevel_factor_end)
                tip = mark.matrix_world.inverted() @ pencil.matrix_world.translation
                check_trace(name, frame, tip, stroke, mark.data.bevel_depth)


def inspect_motion(scene, name):
    """Inspect the whole action, including interpolated frames between key poses."""
    from mathutils import Vector

    actors = {}
    if name in ("mirada-cinta", "proxima-salida"):
        inspect_film(scene, name)
    if name in ("consulta-presencial", "hoja-del-asesor", "lista-guion"):
        inspect_worksheet(scene, name)
    if name in ("datos-marcados", "presupuesto", "hoja-del-asesor", "firma-del-asesor"):
        pencil = scene.objects["Lápiz del productor"]
        for frame in range(scene.frame_start, scene.frame_end + 1):
            scene.frame_set(frame)
            transform = pencil.matrix_local
            check_writing(name, frame, transform.translation, transform @ Vector((0, 0, 1)))
    if name in ("mirada-cinta", "cinta-ruta", "dos-salidas"):
        for car in scene.objects:
            if not car.name.startswith("Coupé · granate"):
                continue
            if name == "dos-salidas":
                actors[car] = car["avance_desde"], car["avance_hasta"]
            else:
                actors[car] = 1, scene.frame_end
        expected = 3 if name == "dos-salidas" else 1
        if len(actors) != expected:
            raise ValueError(f"{name} · se esperaban {expected} recorridos, se encontraron {len(actors)}.")
    for car, (first, last) in actors.items():
        if not scene.frame_start <= first < last <= scene.frame_end:
            raise ValueError(f"{name} · recorrido de {car.name} fuera de la toma ({first}–{last}).")
        scene.frame_set(first)
        previous = car.matrix_world.translation.copy()
        moved = False
        for frame in range(first + 1, last + 1):
            scene.frame_set(frame)
            transform = car.matrix_world
            position = transform.translation.copy()
            front = transform.to_3x3() @ Vector((1, 0, 0))
            moved |= check_advance(f"{name} · {car.name}", frame, previous, position, front)
            previous = position
        if not moved:
            raise ValueError(f"{name} · {car.name} no avanzó entre {first} y {last}.")
    scene.frame_set(scene.frame_start)
