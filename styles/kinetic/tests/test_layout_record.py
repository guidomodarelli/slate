"""The box of the ink decides where each text and each graphic goes."""
from pathlib import Path
import random
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from layout_record import INK_ALPHA_THRESHOLD, ink_box, wipe


def test_the_ink_box_matches_the_pixels_and_a_canvas_can_be_reused():
    draws, canvas = random.Random(4), Image.new("RGBA", (300, 420), (0, 0, 0, 0))
    for case in range(60):
        wipe(canvas)
        assert not np.asarray(canvas).any(), (
            f"ERROR: el lienzo {case} quedó con restos. POR QUÉ: el gráfico siguiente mediría de más y se correría de lugar. "
            "CÓMO: revisá wipe en styles/kinetic/layout_record.py.")
        for _ in range(case % 4):
            left, top = draws.randrange(300), draws.randrange(420)
            color = (*(draws.randrange(256) for _ in range(3)), draws.choice([0, 1, 60, 127, 128, 200, 255]))
            ImageDraw.Draw(canvas).rectangle([left, top, left + draws.randrange(90), top + draws.randrange(90)], fill=color)
        rows, columns = np.nonzero(np.asarray(canvas)[..., 3] >= INK_ALPHA_THRESHOLD)
        expected = (columns.min(), rows.min(), columns.max() + 1, rows.max() + 1) if rows.size else None
        assert ink_box(canvas) == expected, (
            f"ERROR: la caja de tinta {case} da {ink_box(canvas)} y los píxeles, {expected}. POR QUÉ: los textos se correrían o "
            "taparían la cara. CÓMO: revisá ink_box en styles/kinetic/layout_record.py.")
