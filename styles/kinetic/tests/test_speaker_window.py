"""Exercise the two cutaway renderers with synthetic footage."""
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.append(str(Path.home() / "ekia" / "tools"))
from auto_inserts import InsertScene
from constants import CANVAS_SIZE
from effects import Pixelate, idea_glitch
from pixel_stage import PixelStageScene, StageActor
from pixel_props import PROPS
from render import ReelPlan, _compose, _prepare_cutaways
from scenes import FrameContext
from speaker_window import DIAMETER
from sound import peak_sound
from text_layers import PlacedWord, WordBlock


@pytest.mark.parametrize("insert", [True, False])
def test_eye_crop_follows_speaker_and_leaves_text_free(tmp_path, insert):
    if insert:
        path = tmp_path / "cover.png"
        Image.new("RGBA", (300, 300), "purple").save(path)
        scene = InsertScene([dict(start=.2, end=.8, id="cover", path=str(path))], tmp_path, 0, 1)
    else:
        actor = StageActor(next(iter(PROPS)), ((0, (520, 800)),), .2, pixel_size=4)
        scene = PixelStageScene(.2, .8, [actor])
    plan = ReelPlan("", "", [scene], [], None, (.2, (520, 800)), defocus_intro=False)
    _prepare_cutaways(plan, 25)
    assert plan.glitch_start is None
    plan.sound_events = [peak_sound(.2, "pop")]
    _prepare_cutaways(plan, 25)
    assert plan.glitch_start == .2
    left, top = scene.speaker_corner
    title = PlacedWord(Image.new("RGBA", (90, 90), "yellow"), 0, 0, .2, "pop")
    plan.text_blocks = [WordBlock([title], (left+100, top+100), .7)]
    _prepare_cutaways(plan, 25)
    assert scene.speaker_corner is not None and scene.speaker_corner != (left, top)
    for x in (420, 640):
        footage = Image.new("RGB", CANVAS_SIZE, "lime")
        draw = ImageDraw.Draw(footage)
        draw.ellipse((x-120, 680, x+120, 1000), fill="orange")
        draw.rectangle((x-35, 786, x+35, 814), fill="blue")
        context = FrameContext(.52, footage, None, (x, 800))
        assert scene.face_box(context) == scene.face_box(FrameContext(.52, None, None, (x, 800)))
        frame = _compose(plan, context)
        eye_x, eye_y = map(round, scene.eye_point(context))
        assert tuple(frame[eye_y, eye_x]) == (0, 0, 255)
        assert tuple(frame[eye_y+26, eye_x]) == (255, 165, 0)
        assert tuple(frame[top+100, left+100]) == (255, 255, 0)
        assert eye_x == scene.speaker_corner[0]+DIAMETER//2
    plan.speaker_window = False
    plan.pixelates = [Pixelate(.2)]
    _prepare_cutaways(plan, 25)
    assert scene.speaker_corner is None and plan.glitch_start is None
    assert tuple(_compose(plan, context)[eye_y, eye_x]) != (0, 0, 255)


def test_glitch_only_affects_first_two_frames():
    image = Image.fromarray(np.tile(np.arange(200, dtype=np.uint8)[None, :, None], (200, 1, 3)))
    for time in (.20, .24):
        assert idea_glitch(image, time, .19).tobytes() != image.tobytes()
    for time in (.16, .28):
        assert idea_glitch(image, time, .19) is image


def test_last_explanation_gets_one_large_soft_portrait():
    scenes = [PixelStageScene(start, start + .8, [
        StageActor(next(iter(PROPS)), ((start, (520, 800)),), start, pixel_size=4)
    ]) for start in (.2, 1.2)]
    plan = ReelPlan("", "", scenes, [], None, (0, (540, 800)), defocus_intro=False)
    _prepare_cutaways(plan, 50)
    assert scenes[0].speaker_corner is None
    left, top = scenes[-1].speaker_corner
    footage = Image.new("RGB", CANVAS_SIZE, "lime")
    frame = _compose(plan, FrameContext(1.6, footage, None, (540, 800)))
    assert tuple(frame[top+155, left+297]) == (0, 255, 0)
    assert 0 < frame[top+155, left+304, 1] < 255
    assert frame[top+155, left+310, 1] < 100
    scenes[-1].speaker_cutaway = False
    _prepare_cutaways(plan, 50)
    assert scenes[-1].speaker_corner is None and scenes[0].speaker_corner is not None


def test_pixelate_keeps_a_caption_sharp_through_the_cut():
    from framing import Framing, FramingTimeline
    from scenes import TalkingScene

    eyes = (540, 840)
    timeline = FramingTimeline([(0., Framing(1., *eyes))])
    label = Image.new("RGBA", (215, 93))
    ImageDraw.Draw(label).text((6, 6), "COTIZÁS", font_size=40, fill="yellow")
    caption = WordBlock([PlacedWord(label, 0, 0, .1, "pop")], (383, 1170), 1.8)
    scene = TalkingScene(0., 2., timeline)
    plan = ReelPlan("", "", [scene], [caption], timeline, (0., eyes), defocus_intro=False)
    footage = Image.new("RGB", CANVAS_SIZE, "black")
    ImageDraw.Draw(footage).line((0, 440, 1040, 540), fill="blue", width=5)
    for time in (.96, 1., 1.04):
        context = FrameContext(time, footage, None, eyes)
        plan.pixelates = []
        plain = _compose(plan, context).copy()
        plan.pixelates = [Pixelate(1.)]
        transitioned = _compose(plan, context)
        assert not np.array_equal(plain[:1000], transitioned[:1000])
        assert np.count_nonzero(plain[1100:, :, 0]) > 300
        np.testing.assert_array_equal(plain[1100:], transitioned[1100:])
