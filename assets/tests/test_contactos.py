"""Check trajectories in Blender world space before projecting them onto the image."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import unittest

STUDIO = Path(__file__).resolve().parents[1] / "guido" / "recursos" / "estudio"
spec = spec_from_file_location("contactos", STUDIO / "contactos.py")
contacts = module_from_spec(spec)
spec.loader.exec_module(contacts)


class PhysicalContactTests(unittest.TestCase):
    def test_branches_must_face_their_own_destinations(self):
        for side in (-1, 1):
            with self.subTest(side=side):
                self.assertTrue(contacts.check_advance("ruta", 62, (0, 1, 0), (side, 1, 1), (side, 0, 1)))
        for wrong in [(1, 0, 0), (0, 1, 0), (0, 0, 0)]:
            with self.subTest(wrong=wrong), self.assertRaisesRegex(ValueError, "ruta · cuadro 62"):
                contacts.check_advance("ruta", 62, (0, 0, 0), (-1, 0, 0), wrong)

    def test_a_deliberate_stop_is_not_reverse_travel(self):
        point = (1, 2, 3)
        self.assertFalse(contacts.check_advance("reloj", 60, point, point, (1, 0, 0)))

    def test_body_stays_on_viewer_side_even_while_moving_between_checkmarks(self):
        tip = (0.6, -0.19, 1.1)
        contacts.check_writing("selección", 76, tip, (1.2, -0.7, 1.7))
        with self.assertRaisesRegex(ValueError, "selección · cuadro 76"):
            contacts.check_writing("selección", 76, tip, (1.2, 0.1, 1.7))
