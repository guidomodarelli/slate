"""The template of the style draws for real with the kit's 3D engine.

Run with the kit Python (no pytest needed):  python styles/voxel-night/tests/test_template.py
"""
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unittest

import numpy as np
from PIL import Image

TOOLS = Path.home() / "ekia" / "tools"
# Kinetic has an unrelated motion.py. Qualify the kit package even when that module is already loaded.
sys.path.extend((str(TOOLS.parent), str(TOOLS)))
from tools.motion import project as projects, rendering  # noqa: E402

TEMPLATE = Path(__file__).resolve().parents[1] / "template"
MISSING = rendering.missing_reason()
FEW_SAMPLES = 2
FRAME, OFFICE_START = 1 / 30, 9
MOVED_PIXEL = 14      # gray levels, as in the linter's rest measure
REST_SHARE = 0.01
COMMENT = re.compile(r"/\*.*?\*/|//[^\n]*", re.DOTALL)
SPANISH_LETTERS = re.compile(r"[áéíóúñ¿¡«»]", re.IGNORECASE)


def share(picture, mask):
    return mask(*(picture[..., channel] for channel in range(3))).mean()


class LanguageTests(unittest.TestCase):
    def test_code_comments_are_in_english(self):
        spanish = [f"{path.name}: {comment[:60]}" for path in sorted(TEMPLATE.rglob("*.ts*"))
                   for comment in COMMENT.findall(path.read_text(encoding="utf-8")) if SPANISH_LETTERS.search(comment)]
        self.assertEqual(spanish, [], "los comentarios del código van en inglés (AGENTS.md)")


@unittest.skipIf(MISSING, f"motor 3D: {MISSING}")
class TemplateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        studio = Path(folder.name) / "studio"
        shutil.copytree(TEMPLATE, studio)
        paths, _ = rendering.stills(projects.load(studio), [2.4, 2.9, 6, 7.4, 8.5, OFFICE_START - FRAME, OFFICE_START, 9.4, 13.2], Path(folder.name) / "stills", FEW_SAMPLES)
        cls.early, cls.text, cls.desk, cls.uncrossed, cls.crossed, cls.last_denied, cls.first_office, cls.empty, cls.full = (np.asarray(Image.open(path).convert("RGB"), dtype=int) for path in paths)

    def test_a_text_screen_is_never_plain_letters_on_black(self):
        corner = self.text[1500:, :]
        self.assertGreater(corner.max(axis=2).std(), 1.5, "el fondo del tema no se ve abajo de las letras")
        self.assertLess(np.percentile(corner.max(axis=2), 99), 110, "el fondo brilla tanto que compite con el texto")
        self.assertLess(self.text[:200, :200].max(axis=2).mean(), 60, "hay una luz prendida en la esquina que nadie pidió")
        gold = share(self.text[540:830, 710:890], lambda red, green, blue: (red > 170) & (green > 120) & (blue < 110))
        self.assertGreater(gold, .1, "faltan las monedas en bloques")

    def test_the_text_screen_rests_once_its_drawing_has_landed(self):
        moved = (np.abs(self.early - self.text).max(axis=2) > MOVED_PIXEL).mean()
        self.assertLess(moved, REST_SHARE, "algo sigue moviéndose detrás o alrededor del texto")

    def test_the_letters_stay_readable(self):
        bone = share(self.text[400:600, 130:800], lambda red, green, blue: (red > 225) & (green > 215) & (blue > 200))
        self.assertGreater(bone, .15, "no se lee el texto")

    def test_the_robot_is_the_character(self):
        eyes = share(self.desk[400:1200, 200:800], lambda red, green, blue: (red > 220) & (green > 170) & (blue < 90))
        self.assertGreater(eyes, .002, "no se ven los ojos de luz del robotito")

    def test_what_the_voice_denies_is_crossed_out(self):
        red = [share(picture[900:1260, 260:620], lambda red, green, blue: (red > 150) & (green < 75) & (blue < 80)) for picture in (self.uncrossed, self.crossed)]
        self.assertLess(red[0], .01, "el maletín aparece tachado antes de la palabra que lo niega")
        self.assertGreater(red[1], .08, "el maletín no queda tachado")

    def test_the_clients_come_in_and_sit_while_the_camera_stays_still(self):
        # Fixed parts of the office: with a still camera they are drawn in the same place.
        self.assertLess(np.abs(self.empty[760:1150, 480:560] - self.full[760:1150, 480:560]).mean(), 12, "la cámara se mueve mientras entra gente")
        for name, rows, columns in (("izquierda", slice(400, 750), slice(100, 370)), ("derecha", slice(400, 750), slice(800, 1040))):
            changed = (np.abs(self.empty[rows, columns] - self.full[rows, columns]).max(axis=2) > 40).mean()
            self.assertGreater(changed, .25, f"no hay nadie sentado a la {name}")

    def test_a_cut_does_not_mix_two_scenes(self):
        teal = lambda picture: share(picture[500:1200], lambda red, green, blue: (green > red + 45) & (blue > red + 45))
        self.assertLess(teal(self.last_denied), .01, "el último cuadro de la pantalla de texto ya muestra el estudio")
        self.assertGreater(teal(self.first_office), .08, "el primer cuadro del estudio no lo muestra entero")
        self.assertLess(np.abs(self.first_office[760:1150, 480:560] - self.empty[760:1150, 480:560]).mean(), 12, "el primer cuadro mezcla la pantalla de texto con el estudio")


if __name__ == "__main__":
    unittest.main()
