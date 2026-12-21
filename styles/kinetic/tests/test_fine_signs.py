"""Check symbol silhouettes on the native grid and at the smallest phone scale."""
from itertools import groupby
from pathlib import Path
import sys

from PIL import Image, ImageDraw
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fine_signs import FINE_SIGNS
from pixel_assets import PIXEL_INK, PIXEL_YELLOW
from pixel_props import PROPS


def _symbol(name, scale=3):
    width, height = PROPS[name].cells
    canvas = Image.new("RGBA", (width*3, height*3))
    FINE_SIGNS[name](ImageDraw.Draw(canvas))
    return canvas.resize((width*scale, height*scale), Image.Resampling.NEAREST)


@pytest.mark.parametrize("name", FINE_SIGNS)
def test_new_detail_preserves_crisp_pixel_edges(name):
    image = _symbol(name)
    assert set(image.getchannel("A").tobytes()) == {0, 255}
    enlarged = _symbol(name, 1).resize(image.size, Image.Resampling.NEAREST)
    assert image.tobytes() != enlarged.tobytes()


@pytest.mark.parametrize("scale", [1, 3])
def test_four_columns_keep_identical_width_and_spacing(scale):
    image = _symbol("building", scale)
    for y in range(13*scale, 21*scale):
        row = [image.getpixel((x, y)) for x in range(image.width)]
        runs = [len(list(run)) for _, run in groupby(pixel[3] > 0 and pixel != PIXEL_INK for pixel in row)]
        assert runs == [3*scale, 4*scale]*4 + [3*scale]


@pytest.mark.parametrize("scale", [1, 3])
def test_yellow_arrow_narrows_to_a_single_downward_tip(scale):
    image = _symbol("arrow_down", scale)
    widths = []
    for y in range(13*scale, image.height):
        row = [image.getpixel((x, y)) for x in range(image.width)]
        widths.append(sum(color[3] > 0 for color in row))
        if y == 21*scale:
            assert PIXEL_YELLOW in row
    assert widths == sorted(widths, reverse=True)
    assert widths[0] > 4*widths[-1] > 0
