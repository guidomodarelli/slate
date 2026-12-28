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

    def test_tires_must_touch_the_film_even_when_their_heading_is_correct(self):
        self.assertTrue(contacts.check_advance("cinta", 36, (0, 0, 0), (1, 0, 0), (1, 0, 0)))
        for height in (0.0002, -0.0002):
            with self.subTest(height=height):
                contacts.check_support(
                    "cinta", 36, "delantera", [(0, 0, height), (0, 0, height + 0.30)], (2, 1)
                )
        for x, y, z in [(0, 0, -0.09), (0, 0, 0.06), (2.1, 0, 0), (0, -1.03, 0)]:
            with (
                self.subTest(x=x, y=y, z=z),
                self.assertRaisesRegex(ValueError, "cinta · cuadro 36 · delantera"),
            ):
                contacts.check_support("cinta", 36, "delantera", [(x, y, z), (x, y, z + 0.30)], (2, 1))

    def test_missing_or_flat_tire_cannot_simulate_contact(self):
        for points in ([], [(0, 0, 0), (0.1, 0, 0)]):
            with (
                self.subTest(points=points),
                self.assertRaisesRegex(ValueError, "cinta · cuadro 39 · trasera"),
            ):
                contacts.check_support("cinta", 39, "trasera", points, (2, 1))

    def test_pencil_traces_the_front_of_the_ink_without_leading_or_lagging(self):
        mark = (0.23, -0.144, 1.563)
        contacts.check_trace("hoja", 6, (0.23, -0.163, 1.563), mark, 0.018)
        for tip in [(0.25, -0.163, 1.563), (0.18, -0.163, 1.563), (0.23, -0.126, 1.563), (0.23, -0.163, 1.7)]:
            with self.subTest(tip=tip), self.assertRaisesRegex(ValueError, "hoja · cuadro 6"):
                contacts.check_trace("hoja", 6, tip, mark, 0.018)
