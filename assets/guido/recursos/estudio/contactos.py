"""Check physical contact in the editable shots from Guido's library."""

from math import hypot

# Check only forward travel. Posing, turning on a display stand and reversing
# each require a different direction of motion.
MIN_ALIGNMENT = 0.5
MIN_TRAVEL = 0.0001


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


def inspect_motion(scene, name):
    """Inspect the whole action, including interpolated frames between key poses."""
    from mathutils import Vector

    actors = {}
    if name in ("datos-marcados", "presupuesto"):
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
