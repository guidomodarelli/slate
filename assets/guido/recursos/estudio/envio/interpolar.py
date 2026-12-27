"""Reconstruir el ritmo del avance elegido y darle interpolación 3D a sus controles nativos."""

from pathlib import Path
import bpy
from hashlib import sha256
import json
import math

folder = Path(__file__).resolve().parent
archive = folder.parents[1] / "escenas/envio"
source = archive / "toma-original.blend"
assert (
    sha256(source.read_bytes()).hexdigest() == "d20091244f500af360cdd157a1ba52c81290585ed7a32660e87b72cabf7706cc"
)
bpy.ops.wm.open_mainfile(filepath=str(source), load_ui=False, use_scripts=False)
scene = bpy.context.scene
marks = [int(mark) for mark in json.loads((archive / "poses.json").read_text())]
assert marks == [2, 7, 12, 16, 21, 24, 27, 30, 33, 37, 41, 44, 47, 50, 53, 57, 60, 63, 66, 69, 71, 73, 74, 75]


def sample(frame):
    """Conservar el pase a 8 imágenes/s con aceleración continua entre posiciones."""
    position = max(0.0, (frame - 1) * 8 / 25)
    index = int(position)
    if index >= len(marks) - 1:
        return marks[-1]
    progress = position - index
    start, end = marks[index : index + 2]
    slope_in = (end - marks[index - 1]) / 2 if index > 0 else end - start
    slope_out = (marks[index + 2] - start) / 2 if index + 2 < len(marks) else 0
    return (
        start
        + (end - start) * progress**2 * (3 - 2 * progress)
        + slope_in * progress * (1 - progress) ** 2
        - slope_out * progress**2 * (1 - progress)
    )


times = [1 + index * 0.125 for index in range(74 * 8 + 1)]
references = [1 + index * 25 / 8 for index in range(24)]
errors = []
for action in bpy.data.actions:
    for curve in action.fcurves:
        values = [(frame, curve.evaluate(sample(frame))) for frame in times]
        # En los intermedios del primer gesto la hoja acompaña la inclinación del bolsillo.
        if (
            action.name == "Trayectoria de la cartaAction"
            and curve.data_path == "rotation_euler"
            and curve.array_index == 2
        ):
            values = [
                (
                    frame,
                    value - math.radians(4.25) * math.sin(math.pi * (frame - 1) / 3.125) ** 2
                    if 1 < frame < 4.125
                    else value,
                )
                for frame, value in values
            ]
        known = [curve.evaluate(mark) for mark in marks]
        curve.keyframe_points.clear()
        curve.keyframe_points.add(len(values))
        curve.keyframe_points.foreach_set("co", [value for point in values for value in point])
        for key in curve.keyframe_points:
            key.interpolation = "LINEAR"
        curve.update()
        errors.extend(abs(curve.evaluate(frame) - expected) for frame, expected in zip(references, known))
assert max(errors) < 0.0005, max(errors)
scene.frame_set(1)
scene.render.resolution_x = 1080
scene.render.resolution_y = 1920
scene.render.fps = 25
scene.render.fps_base = 1
scene.render.resolution_percentage = 100
scene.render.filepath = "//cuadros/envio-"
scene.cycles.samples = 16
scene.render.use_persistent_data = True
scene["referencia"] = "envio-avance-01.mp4 · 24 poses originales a 8 por segundo"
for index, title in [
    (0, "Sobre"),
    (1, "Sello"),
    (3, "Extracción"),
    (5, "Carta"),
    (7, "Esquinas"),
    (9, "Pliegue"),
    (12, "Alas"),
    (16, "Planeo"),
    (20, "Vuelo"),
    (23, "Salida"),
]:
    scene.timeline_markers.new(title, frame=round(references[index]))
print("Poses y controles verificados", len(marks), len(errors), max(errors))
bpy.context.preferences.filepaths.save_version = 0
output = folder / "pruebas/envio-animado.blend"
output.parent.mkdir(exist_ok=True)
assert "FINISHED" in bpy.ops.wm.save_as_mainfile(filepath=str(output), compress=True, relative_remap=False)
(output.parent / "poses.json").write_text(json.dumps(dict(zip(marks, references)), indent=2))
