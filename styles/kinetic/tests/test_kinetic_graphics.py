"""Check the actual GSAP layer, fallback, and frame addressing."""
from pathlib import Path
import sys

from PIL import Image
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kinetic_graphics import prepare_graphics, sprite_at
from text_layers import PlacedWord, WordBlock


def test_animated_sprites(monkeypatch):
    image = Image.new("RGBA", (84, 30), "red")
    first = PlacedWord(image, 0, 0, .16, "pop")
    second = PlacedWord(Image.new("RGBA", image.size, "blue"), 0, 0, .38, "slam")
    block = WordBlock([first, second], (100, 100), .8)
    monkeypatch.setenv("EKIA_HYPERFRAMES", "off")
    assert prepare_graphics([block]) is False
    assert not first.motion_frames
    hyperframes = pytest.importorskip("hyperframes")
    monkeypatch.delenv("EKIA_HYPERFRAMES")
    if not hyperframes.available():
        pytest.skip("Falta HyperFrames")
    assert prepare_graphics([block]) is True
    assert set(first.motion_frames) == {1, 2, 3}
    assert set(second.motion_frames) == {6, 7, 8, 9}
    early = sprite_at(first.motion_frames, .04)
    settled = sprite_at(first.motion_frames, .12)
    assert early.getbbox() and early.tobytes() != settled.tobytes()
    assert early.getpixel((0, 0))[3] == 0
    blue = sprite_at(second.motion_frames, .24)
    assert blue.getpixel((blue.width//2, blue.height//2))[:3] == (0, 0, 255)
    canvas = Image.new("RGBA", (200, 200))
    block.draw(canvas, block.moment_at(.04))
    assert canvas.getbbox() and canvas.getpixel((100, 100))[0] == 255
    monkeypatch.setenv("EKIA_HYPERFRAMES", "off")
    assert prepare_graphics([block]) is False
    assert not first.motion_frames


def test_svg_hold(monkeypatch):
    from text_layers import build_karaoke, WordSpec
    from prop_overlays import PixelProp
    from pixel_props import PROPS
    blocks = build_karaoke([WordSpec("¡Sí!", 0)], (200, 200), 80, 1)
    icon = PixelProp(0, 1, next(iter(PROPS)), (100, 100))
    monkeypatch.delenv("EKIA_HYPERFRAMES", raising=False)
    prepare_graphics([*blocks, icon])
    word = blocks[0].words[0]
    if not word.motion_frames:
        pytest.skip("Falta HyperFrames")
    assert word.motion_frames["rest"].getbbox()
    assert word.motion_frames["rest"].size == word.image.size
    assert sprite_at(icon.motion_frames, .08).getbbox()


def test_optional_glass_finish_uses_orange_and_keeps_the_default_yellow(monkeypatch):
    from constants import YELLOW
    from text_layers import build_karaoke, WordSpec
    blocks = build_karaoke([WordSpec("Acción", 0, YELLOW)], (360, 200), 92, 1)
    monkeypatch.delenv("EKIA_HYPERFRAMES", raising=False)
    prepare_graphics(blocks)
    word = blocks[0].words[0]
    if not word.motion_frames:
        pytest.skip("Falta HyperFrames")
    def bright_green(image):
        return max(green for red, green, blue, alpha in image.get_flattened_data()
                   if red > 240 and blue < 35 and alpha > 245)
    assert bright_green(word.motion_frames["rest"]) > 190
    prepare_graphics(blocks, premium=True)
    assert bright_green(word.motion_frames["rest"]) < 170
    assert word.color == YELLOW
