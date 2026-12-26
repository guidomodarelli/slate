"""An insert grows softly while it is on screen. Each size has to look like a direct reduction of the original file."""
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import kinetic_paths  # noqa: E402,F401  (adds the kit's tools/ to the path)
from auto_inserts import InsertScene  # noqa: E402

MOMENTS = (0, .3, .9, 1.9)


def _photo(path, side=1500):
    """Soft shapes with fine texture, as in a real photo."""
    noise = np.random.default_rng(3).integers(0, 255, (side // 6, side // 6, 3), np.uint8)
    pixels = cv2.GaussianBlur(cv2.resize(noise, (side, side), interpolation=cv2.INTER_CUBIC), (0, 0), 2)
    Image.fromarray(pixels).save(path)


def _scene(path):
    return InsertScene([dict(path=str(path), start=0, end=2, id="support")], path.parent, 0, 2)


def _size(scene, time):
    left, top, right, bottom = scene._box(time)
    return right - left, bottom - top


@pytest.mark.parametrize("time", MOMENTS)
def test_a_photo_looks_like_a_direct_reduction_at_every_size(tmp_path, time):
    path = tmp_path / "photo.png"
    _photo(path)
    scene = _scene(path)
    size = _size(scene, time)
    with Image.open(path) as photo:
        expected = np.asarray(photo.convert("RGB").resize(size, Image.Resampling.LANCZOS)).astype(int)
    drawn = scene._draw_at(time, size)
    difference = np.abs(np.asarray(drawn.convert("RGB")) - expected)
    assert drawn.size == size and difference.mean() < 1.5, (
        f"ERROR: a los {time} s la foto se aparta {difference.mean():.2f} niveles de la reducción directa. POR QUÉ: se vería "
        "borrosa o corrida mientras crece. CÓMO: revisá _draw_at en styles/kinetic/auto_inserts.py.")


@pytest.mark.parametrize("time", MOMENTS)
def test_a_transparent_border_never_darkens(tmp_path, time):
    path = tmp_path / "drawing.png"
    pixels = np.zeros((1400, 1400, 4), np.uint8)
    cv2.circle(pixels, (700, 700), 500, (240, 200, 40, 255), -1)
    Image.fromarray(pixels).save(path)
    scene = _scene(path)
    drawn = np.asarray(scene._draw_at(time, _size(scene, time))).astype(int)
    visible = drawn[drawn[..., 3] > 128]
    assert len(visible) and np.abs(visible[:, :3] - (240, 200, 40)).mean(0).max() < 1, (
        "ERROR: el borde del dibujo cambia de color. POR QUÉ: se vería un contorno oscuro sobre el fondo. "
        "CÓMO: reescalá con el color multiplicado por la transparencia en _draw_at (styles/kinetic/auto_inserts.py).")


def test_each_new_state_punches_in_and_settles_for_reading(tmp_path):
    path = tmp_path / "drawing.png"
    _photo(path)
    entries = [dict(path=str(path), start=index, end=index+1, id=str(index)) for index in range(2)]
    scene = InsertScene(entries, tmp_path, 0, 2)
    scene.punch = True
    for start in (0, 1):
        assert _size(scene, start)[0] < .8 * _size(scene, start+.4)[0]
        assert abs(_size(scene, start+.8)[0] / _size(scene, start+.4)[0] - 1) < .05
