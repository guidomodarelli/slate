"""Check native ink and motion anchors before common outline and resampling."""
from pathlib import Path
import sys

from PIL import Image, ImageDraw
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fine_icons import FINE_ICONS
from pixel_props import PROPS


def _icon(name):
    size = tuple(cells * 3 for cells in PROPS[name].cells)
    image = Image.new("RGBA", size)
    FINE_ICONS[name](ImageDraw.Draw(image))
    return image


@pytest.mark.parametrize("name", FINE_ICONS)
def test_has_native_detail_and_crisp_edges(name):
    image = _icon(name)
    legacy = image.resize(PROPS[name].cells, Image.Resampling.NEAREST)
    enlarged = legacy.resize(image.size, Image.Resampling.NEAREST)
    assert image.tobytes() != enlarged.tobytes()
    assert set(image.getchannel("A").tobytes()) == {0, 255}


@pytest.mark.parametrize("before,after,anchor", [
    ("wallet", "wallet_cash", (0, 40, 96, 81)),
    ("client", "queue", (63, 0, 126, 69)),
    ("processor", "processor_active", (0, 0, 12, 84)),
])
def test_animation_changes_content_without_shifting_anchor(before, after, anchor):
    initial, final = _icon(before), _icon(after)
    assert initial.tobytes() != final.tobytes()
    assert initial.crop(anchor).tobytes() == final.crop(anchor).tobytes()
    assert initial.crop(anchor).getbbox()
