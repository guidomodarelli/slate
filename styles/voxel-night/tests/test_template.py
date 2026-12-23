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
sys.path.insert(0, str(TOOLS))
from motion import project as projects, rendering  # noqa: E402

TEMPLATE = Path(__file__).resolve().parents[1] / "template"
MISSING = rendering.missing_reason()
FEW_SAMPLES = 2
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
        paths, _ = rendering.stills(projects.load(studio), [2.4, 2.9, 6], Path(folder.name) / "stills", FEW_SAMPLES)
        cls.early, cls.text, cls.desk = (np.asarray(Image.open(path).convert("RGB"), dtype=int) for path in paths)

    def test_a_text_screen_is_never_plain_letters_on_black(self):
        corner = self.text[1500:, :]
        self.assertGreater(corner.max(axis=2).std(), 1.5, "el fondo del tema no se ve abajo de las letras")
        self.assertLess(np.percentile(corner.max(axis=2), 99), 110, "el fondo brilla tanto que compite con el texto")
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


if __name__ == "__main__":
    unittest.main()
