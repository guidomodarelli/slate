"""Exercise the saved Blender shots, changing only in-memory copies of their objects."""

import json
from pathlib import Path
import sys
import unittest

import bpy

LIBRARY = Path(__file__).resolve().parents[1] / "guido" / "recursos"
sys.path.insert(0, str(LIBRARY / "estudio"))
from contactos import inspect_motion
from precision import VARIANTS

TAKES = {take["id"]: take for take in json.loads((LIBRARY / "escenas/tomas.json").read_text())}


def open_take(name):
    path = LIBRARY / TAKES[name]["model"]
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    return bpy.context.scene


class AnimatedContactTests(unittest.TestCase):
    def test_each_variant_preserves_its_physical_interactions(self):
        for name, (base, _) in VARIANTS.items():
            with self.subTest(name=name):
                scene = open_take(name)
                self.assertEqual(scene.frame_end, TAKES[name]["frames"])
                inspect_motion(scene, base)
        scene = open_take("retiro-viernes")
        scene.frame_set(112)
        self.assertEqual(scene.objects["VIERNES"].data.body, "RETIRO · VIERNES")

    def test_envelope_finishes_its_flight_in_the_time_of_the_shot(self):
        scene = open_take("envio-cliente")
        self.assertEqual(scene.render.frame_map_old, 71)
        self.assertEqual(scene.render.frame_map_new, scene.frame_end)
        self.assertEqual(scene.frame_end, TAKES["envio-cliente"]["frames"])
        scene.frame_set(scene.frame_end)
        plane = scene.objects["Carta · avión"]
        self.assertFalse(plane.hide_render)
        self.assertAlmostEqual(scene.frame_current_final, 71, places=3)
        self.assertGreater(plane.matrix_world.translation.x, 3.5)

    def test_each_shot_preserves_the_work_done_on_the_sheet(self):
        for name, part, finding in [
            ("consulta-presencial", "Espacio de respuesta", "guía"),
            ("hoja-del-asesor", "Espacio de respuesta.001", "guía"),
            ("hoja-del-asesor", "Renglón del productor.002", "renglón"),
            ("lista-guion", "Renglón del productor", "trazos"),
        ]:
            with self.subTest(name=name, part=part):
                scene = open_take(name)
                inspect_motion(scene, name)
                scene.objects[part].animation_data_clear()
                scene.objects[part].hide_render = True
                with self.assertRaisesRegex(ValueError, finding):
                    inspect_motion(scene, name)

    def test_lifted_pencil_cannot_leave_ink(self):
        name = "hoja-del-asesor"
        scene = open_take(name)
        scene.objects["Lápiz del productor"].delta_location.z += 0.125
        with self.assertRaisesRegex(ValueError, "punta"):
            inspect_motion(scene, name)

    def test_all_tires_stay_on_the_moving_surface_until_the_handoff(self):
        for name in ("mirada-cinta", "proxima-salida"):
            scene = open_take(name)
            inspect_motion(scene, name)
            for shift, finding in [
                ((0, 0, 0.125), "aire"),
                ((0, 0, -0.125), "atraviesa"),
                ((0, 4, 0), "huella"),
            ]:
                with self.subTest(name=name, shift=shift):
                    scene = open_take(name)
                    scene.objects["Cubierta.002"].delta_location = shift
                    with self.assertRaisesRegex(ValueError, finding):
                        inspect_motion(scene, name)


if __name__ == "__main__":
    result = unittest.main(argv=[__file__], exit=False).result
    if not result.wasSuccessful():
        raise RuntimeError("Revisá el contacto del lápiz, los renglones y las ruedas en las tomas editables.")
