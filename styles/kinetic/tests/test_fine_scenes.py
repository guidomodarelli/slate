"""Protect the kitchen details and the physical continuity of the suitcase sequence."""
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fine_scenes import FINE_SCENES
from pixel_props import FLAME_ORANGE, GREEN_DARK, PROPS, SUITCASE_BASE_TOP


def _scene(name):
    width, height = (size * 3 for size in PROPS[name].cells)
    layer = Image.new("RGBA", (width + 8, height + 8))
    FINE_SCENES[name](ImageDraw.Draw(layer))
    left, top, right, bottom = layer.getbbox()
    assert (left, right, bottom) == (0, width, height), name
    if not name.startswith("suitcase_"):
        assert top == 0, name
    return layer.crop((0, 0, width, height))


@pytest.mark.parametrize("name", FINE_SCENES)
def test_scene_has_crisp_details_within_the_original_bounds(name):
    image = _scene(name)
    assert set(image.getchannel("A").tobytes()) <= {0, 255}
    reduced = image.resize(PROPS[name].cells, Image.Resampling.NEAREST)
    assert image.tobytes() != reduced.resize(image.size, Image.Resampling.NEAREST).tobytes()


def test_both_burners_and_checked_notes_survive_at_minimum_size():
    kitchen = _scene("kitchen").resize(PROPS["kitchen"].cells, Image.Resampling.NEAREST)
    for left in (35, 41):
        assert FLAME_ORANGE in {color for _, color in kitchen.crop((left, 13, left+6, 19)).getcolors()}
    assert GREEN_DARK in {color for _, color in kitchen.crop((14, 5, 26, 18)).getcolors()}


def test_lid_descends_onto_papers_then_base_without_sliding_the_case():
    cases = [_scene("suitcase_" + state) for state in ("full", "squeezed", "closed", "empty", "room", "new_client")]
    bases = [image.crop((0, 3*SUITCASE_BASE_TOP, *image.size)).tobytes() for image in cases]
    assert len(set(bases)) == 1
    assert [image.getbbox()[1] for image in cases[:3]] == [18, 42, 63]
    full, squeezed = cases[:2]
    paper_band = (9, 72, 129, 3*SUITCASE_BASE_TOP)
    assert full.crop(paper_band).tobytes() == squeezed.crop(paper_band).tobytes()


def test_only_the_new_green_folder_appears_in_the_available_space():
    room, client = (_scene(name).convert("RGB") for name in ("suitcase_room", "suitcase_new_client"))
    assert ImageChops.difference(room, client).getbbox() == (75, 42, 93, 87)
    assert GREEN_DARK[:3] in {color for _, color in client.crop((75, 42, 93, 87)).getcolors()}
