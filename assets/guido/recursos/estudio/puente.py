"""Turn the question on the phone into a clapperboard in one continuous shot."""

from mathutils import Vector
import bpy
from escena import LIBRARY, key, selected, stage
from direccion import clean_curves
from proyeccion import handset
from mate.rapido import configure


def question_to_reel():
    """Keep Q1's dot in sync with the R2 clapper strike, with the phone behind them."""
    bpy.ops.wm.open_mainfile(
        filepath=str(LIBRARY / "escenas/pregunta/pregunta.blend"), load_ui=False, use_scripts=False
    )
    scene = bpy.context.scene
    phone = selected("P1")
    handset(phone)
    stage(
        phone,
        [
            (1, (-0.148, 0.115, 2.236), (-7, -5, 18), 0.829),
            (11, (-0.093, 0.201, 2.272), (-5, -3, 8), 1.096),
            (18, (-0.014, 0.153, 2.195), (5, -6, -2), 1.135),
            (26, (0.027, 1.146, 2.236), (7, -2, -11), 1.053),
            (33, (-0.233, 2.37, 2.126), (14, 5, -23), 0.69),
            (40, (-0.057, 2.251, 2.119), (63, 14, -44), 0.121),
            (43, (0.134, 1.601, 2.176), (78, 5, -76), 0.0001),
        ],
    )
    question = bpy.data.objects["Pregunta · Q1"]
    stage(
        question,
        [
            (1, (-0.145, -0.414, 2.30), (4, -3, 9), 0.453),
            (9, (-0.033, -0.394, 2.44), (2, -8, -4), 0.495),
            (17, (0.009, -0.478, 2.49), (-2, 4, 7), 0.543),
            (23, (-0.057, -0.608, 2.685), (-2, -2, -3), 0.646),
            (33, (-0.686, -0.276, 4.078), (2, 13, -34), 0.54),
        ],
    )
    root = next(part for part in question.children_recursive if part.name == "Pregunta")
    dot = bpy.data.objects["La pregunta da la señal"]
    for frame in range(1, 26):
        scene.frame_set(frame)
        key(dot, "location", frame, root.matrix_world @ Vector((0, 0, -1.088)))
        key(dot, "rotation_euler", frame, root.matrix_world.to_euler())
        key(dot, "scale", frame, root.matrix_world.to_scale())
    configure(scene, 8)
    camera = scene.camera.data
    camera.lens *= 0.935
    size = 1080 if camera.sensor_fit == "HORIZONTAL" else 1920
    camera.shift_x = (540 - 516) / size
    camera.shift_y = (933 - 960) / size
    scene["ambiente"] = "edicion"
    clean_curves()
    return scene
