"""Render consecutive RGBA plates without reinitializing EEVEE for each frame."""

from contextlib import contextmanager
from hashlib import sha256
from itertools import groupby
import json
from pathlib import Path
import struct
from tempfile import NamedTemporaryFile, TemporaryDirectory
from time import monotonic

PNG_HEADER = b"\x89PNG\r\n\x1a\n"
PNG_TRAILER = b"\x00\x00\x00\x00IEND\xaeB\x60\x82"


def missing_runs(missing):
    """Group a sorted sequence of missing frame numbers into inclusive contiguous spans."""
    for _, group in groupby(enumerate(missing), key=lambda pair: pair[1] - pair[0]):
        numbers = [number for _, number in group]
        yield numbers[0], numbers[-1]


def plate_digest(path, size):
    """Catch truncated or wrongly configured output before replacing an existing plate."""
    data = path.read_bytes()
    if (len(data) < 45 or not data.startswith(PNG_HEADER) or not data.endswith(PNG_TRAILER)
            or data[12:16] != b"IHDR" or struct.unpack(">II", data[16:24]) != size or data[25] != 6):
        raise ValueError(f"Blender · Revisá {path.name}. Se esperaba un PNG RGBA completo de {size[0]} × {size[1]}.")
    return sha256(data).hexdigest()


@contextmanager
def _temporary_output(scene, folder):
    """Restore timeline and output on failure or cancellation. Never reuse partial writes."""
    render = scene.render
    original = scene.frame_start, scene.frame_end, scene.frame_step, scene.frame_current, render.filepath
    with TemporaryDirectory(dir=folder) as temporary:
        try:
            render.filepath = str(Path(temporary) / "plate-####")
            scene.frame_step = 1
            yield Path(temporary)
        finally:
            scene.frame_start, scene.frame_end, scene.frame_step, frame, render.filepath = original
            scene.frame_set(frame)


def pending_plates(folder, record, signature, source, count, size):
    """Reuse intact frames only when their source and edit match."""
    previous = json.loads(record.read_text(encoding="utf-8")) if record.is_file() else {}
    model = sha256(Path(source).read_bytes()).hexdigest()
    if not isinstance(previous, dict) or not isinstance(previous.get("images", {}), dict):
        raise ValueError(f"Blender · Revisá los cuadros registrados en {record.name}.")
    known = previous.get("images", {}) if previous.get("input") == signature and previous.get("source") == model else {}
    missing = []
    images = {}
    for number in range(1, count + 1):
        target = folder / f"{number:04d}.png"
        if target.is_symlink():
            raise ValueError(f"Blender · El cuadro {target.name} apunta a otro archivo.")
        expected = known.get(target.name)
        if expected and target.is_file():
            try:
                actual = plate_digest(target, size)
            except ValueError:
                # Regenerate an incomplete file without discarding its neighbors.
                missing.append(number)
                continue
            if actual != expected:
                missing.append(number)
                continue
            images[target.name] = expected
        else:
            missing.append(number)
    return model, images, missing


def render_plates(scene, folder, record, signature, source, *, size=(1080, 1920)):
    """Render an independent, baked shot. Include all inputs, camera, lighting and engine in signature."""
    import bpy

    if (scene != bpy.context.scene or scene.frame_start != 1 or scene.render.image_settings.file_format != "PNG"
            or scene.render.image_settings.color_mode != "RGBA" or not scene.render.use_file_extension
            or scene.render.resolution_percentage != 100
            or (scene.render.resolution_x, scene.render.resolution_y) != size):
        raise ValueError("Blender · Usá la escena activa, rango desde 1 y salida PNG con alfa a tamaño completo.")
    folder, record = Path(folder), Path(record)
    if folder.is_symlink() or record.is_symlink() or not signature:
        raise ValueError("Blender · Elegí una carpeta de trabajo local y verificá la huella de la toma.")
    folder.mkdir(exist_ok=True, parents=True)
    record.parent.mkdir(exist_ok=True, parents=True)
    model, images, missing = pending_plates(folder, record, signature, source, scene.frame_end, size)
    started = monotonic()
    if not missing:
        return 0
    with _temporary_output(scene, folder) as temporary:
        def checkpoint():
            metadata = dict(input=signature, source=model, images=images, seconds=monotonic() - started)
            with NamedTemporaryFile("w", dir=record.parent, encoding="utf-8", delete=False) as pending:
                json.dump(metadata, pending, indent=2)
            Path(pending.name).replace(record)

        errors = []

        def save_frame(current, *_):
            # Blender logs exceptions inside render handlers and carries on. Propagate them after the batch.
            if current != scene or errors:
                return
            try:
                number = current.frame_current
                frame = temporary / f"plate-{number:04d}.png"
                digest = plate_digest(frame, size)
                target = folder / f"{number:04d}.png"
                frame.replace(target)
                images[target.name] = digest
                checkpoint()
            except (OSError, ValueError) as error:
                errors.append(error)

        checkpoint()
        callbacks = bpy.app.handlers.render_write
        callbacks.append(save_frame)
        try:
            for first, last in missing_runs(missing):
                scene.frame_start = first
                scene.frame_end = last
                status = bpy.ops.render.render(animation=True)
                if errors:
                    raise RuntimeError(f"Blender · Falló el guardado de {folder.name} en {first}–{last}.") from errors[0]
                if 'FINISHED' not in status or any(f"{number:04d}.png" not in images for number in range(first, last+1)):
                    raise RuntimeError(f"Blender · Se interrumpió {folder.name} en el tramo {first}–{last}.")
        finally:
            callbacks.remove(save_frame)
    return len(missing)
