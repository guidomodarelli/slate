"""Measure detail on the rendered sprite and its phone-size silhouette, including transitions."""
import sys
from pathlib import Path

import numpy as np
from PIL import Image
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kinetic_paths  # noqa: F401
from pixel_assets import make_pixel_hand, make_pixel_star, make_pixel_stopwatch, make_pixel_text
from pixel_morph import Drawing, morph_frame, reference_size
from pixel_props import MARGIN_CELLS, PROPS, make_gear, make_prop
from pixel_robot import DEFAULT_LOOK, PIXEL_OUTFITS, render_pixel_robot
from robot import RobotPose


def check_fine_grid(image):
    """Three detailed cells fit an old six-pixel cell. No mixed colors within a two-pixel step."""
    width, height = image.size
    for step, expected in [(2, True), (6, False)]:
        reduced = image.resize((width // step, height // step), Image.Resampling.NEAREST)
        restored = reduced.resize(image.size, Image.Resampling.NEAREST)
        assert (restored.tobytes() == image.tobytes()) is expected, (image.size, step)


@pytest.mark.parametrize("name", list(PROPS))
def test_every_prop_has_new_detail_at_the_old_display_size(name):
    image = make_prop(name, 6)
    assert image.size == tuple((size+2*MARGIN_CELLS+1)*6 for size in PROPS[name].cells)
    check_fine_grid(image)


@pytest.mark.parametrize("outfit", list(PIXEL_OUTFITS))
def test_robot_fine_grid_preserves_every_outfit(outfit):
    image = render_pixel_robot(RobotPose(), 48*6, DEFAULT_LOOK, outfit)
    assert image.size == (240, 288)
    check_fine_grid(image)


def test_hand_and_game_assets_keep_their_anchors_with_finer_ink():
    hand, tip = make_pixel_hand(120)
    stopwatch, center = make_pixel_stopwatch(34, 130, 6)
    assert hand.getpixel(tuple(map(round, tip)))[3] > 0
    assert stopwatch.getpixel(tuple(map(round, center)))[3] == 255
    for image in (hand, stopwatch, make_pixel_star(6), make_pixel_text("LEVEL UP!", 6), make_gear(12, 6)):
        check_fine_grid(image)


def test_verified_page_has_one_phone_legible_check_instead_of_a_chart():
    page = make_prop("report_checked", 12).convert("RGB")
    preview = np.asarray(page.resize((108,140), Image.Resampling.LANCZOS), dtype=int)
    red, green, blue = preview.transpose(2, 0, 1)
    badge = (green-red > 56) & (green-blue > 20)
    assert badge.sum() > 1200
    assert ((blue-red > 100) & (blue-green > 55)).sum() < 100
    assert (badge[95:116, 28:80]).any()
    assert (preview[67:95, 30:80].min(axis=2) > 220).sum() > 220


@pytest.mark.parametrize("name, target", [("folder", "robot"), ("review_page", "report_checked"),
                                          ("tasks_open", "tasks_done"), ("robot_head", "robot_reply")])
@pytest.mark.parametrize("scale", [5, 6, 11])
def test_morph_endpoints_equal_the_still_at_even_and_odd_sizes(name, target, scale):
    for progress, kind in ((0, name), (1, target)):
        frame = morph_frame(Drawing(name), Drawing(target), progress, scale)
        sprite = render_pixel_robot(RobotPose(), 48*scale) if kind == "robot" else make_prop(kind, scale)
        assert reference_size(frame) == sprite.size
        left, top = frame.reference_offset
        assert frame.image.crop((left, top, left+sprite.width, top+sprite.height)).tobytes() == sprite.tobytes()


def test_the_check_follows_the_pen_from_left_to_right_without_dissolving_the_page():
    initial, final = Drawing("review_page"), Drawing("report_checked")
    frames = [morph_frame(initial, final, progress, 3).image for progress in (.04, .33, .66, 1.)]
    white_counts = []
    for frame in frames:
        pixels = np.asarray(frame)[46:84, 18:59, :3]
        white_mask = pixels.min(axis=2) > 240
        white_counts.append(white_mask.sum())
        assert frame.crop((0, 0, 76, 33)).tobytes() == frames[0].crop((0, 0, 76, 33)).tobytes()
    assert all(before < after for before, after in zip(white_counts, white_counts[1:]))
    assert frames[1].getpixel((34, 75))[:3] == (250, 250, 252)
    assert frames[1].getpixel((54, 52))[:3] != (250, 250, 252)
    assert frames[-1].getpixel((54, 52))[:3] == (250, 250, 252)
