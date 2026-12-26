"""Exercise actual layout, camera tracking and one speaker with both cutaway sources."""
from pathlib import Path
import pickle
import sys

import numpy as np
from PIL import Image, ImageDraw
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.append(str(Path.home() / "ekia" / "tools"))
from auto_inserts import InsertScene
from constants import CANVAS_SIZE, FRAMES_PER_SECOND
from layout_record import LayoutRecorder
from pixel_props import PROPS
from pixel_stage import PixelStageScene, StageActor
from render import ReelPlan, _compose, _prepare_cutaways
from scenes import FrameContext
from split_stage import EYE_Y, GRAPHIC_BOTTOM, SPLIT_Y, SplitStage


@pytest.mark.parametrize("insert", [False, True])
def test_split_keeps_one_tracked_speaker_and_measures_only_the_transformed_graphic(insert, tmp_path):
    if insert:
        path = tmp_path / "graphic.png"
        Image.new("RGB", (540, 430), "red").save(path)
        base = InsertScene([dict(start=.2, end=1., id="graphic", path=str(path))], tmp_path, 0, 1)
    else:
        actor = StageActor(next(iter(PROPS)), ((.2, (350, 730)), (.85, (600, 740))), .2, pixel_size=10)
        base = PixelStageScene(.2, 1., [actor])
    base.speaker_corner = (140, 400)
    split = pickle.loads(pickle.dumps(SplitStage(base, graphic_top=530)))
    plan = ReelPlan("", "", [split], [], None, (.2, (520, 800)), defocus_intro=False)
    _prepare_cutaways(plan, 25)
    assert (split.start, split.end) == (.2, 1.)
    expected = []
    with LayoutRecorder(CANVAS_SIZE, FRAMES_PER_SECOND) as recorder:
        for frame, x in ((12, 498), (16, 582)):
            time = frame / FRAMES_PER_SECOND
            recorder.begin_frame(frame)
            footage = Image.new("RGB", CANVAS_SIZE, "lime")
            draw = ImageDraw.Draw(footage)
            draw.rectangle((x-50, 508, x+50, 700), fill="magenta")
            draw.rectangle((x-20, 797, x+20, 803), fill="blue")
            context = FrameContext(time, footage, None, (x, 800), eye_span=112)
            image = _compose(plan, context, recorder)
            assert split.face_box(context) == split.face_box(FrameContext(time, None, None, (x, 800), eye_span=112))
            assert tuple(image[EYE_Y, 540]) == (0, 0, 255)
            assert tuple(image[EYE_Y-200, 540]) == (255, 0, 255)
            assert tuple(image[EYE_Y-365, 540]) == (255, 0, 255)
            assert tuple(image[SPLIT_Y, 540]) == (0, 255, 0)
            assert not np.any((image[:SPLIT_Y] == (0, 255, 0)).all(axis=2))
            part, = split.layout_parts(time)
            left, top, right, bottom = part.box
            assert 530 <= top < bottom <= GRAPHIC_BOTTOM and 130 <= left < right <= 950
            assert max(right-left, bottom-top) >= 250
            expected.append([frame, *part.box])
            if insert:
                rows, columns = np.where((image == (255, 0, 0)).all(axis=2))
                assert part.box == (columns.min(), rows.min(), columns.max()+1, rows.max()+1)
        layout = recorder.as_dict(25)
    assert layout["camera_motion"]
    face, = [item for item in layout["elements"] if item["kind"] == "face"]
    assert face["secondary_face_frames"] == [[12], [16]]
    assert face["eyes"] == [[12, 540, EYE_Y], [16, 540, EYE_Y]]
    graphic, = [item for item in layout["elements"] if item["kind"] == "graphic"]
    assert graphic["boxes"] == expected
    assert expected[0][1:] != expected[1][1:]
    if insert:
        from reel_contracts import STILL_INSERT_LABEL
        assert graphic["label"] == STILL_INSERT_LABEL
        assert graphic["scene"] == "graphic"


def test_spawn_replays_a_split_with_no_shared_recorder():
    import multiprocessing

    actor = StageActor(next(iter(PROPS)), ((0, (500, 700)),), 0)
    split = SplitStage(PixelStageScene(0, 1, [actor]))
    with multiprocessing.get_context("spawn").Pool(1) as pool:
        assert pool.apply(split.layout_parts, (.52,)) == split.layout_parts(.52)


def test_footage_split_centers_off_axis_eyes_and_feathers_the_join():
    actor = StageActor(next(iter(PROPS)), ((0, (500, 700)),), 0)
    base = PixelStageScene(0, 1, [actor])
    base.use_footage = True
    split = SplitStage(base, graphic_top=400)
    frame = Image.new("RGB", CANVAS_SIZE, "lime")
    ImageDraw.Draw(frame).ellipse((150, 625, 180, 655), fill="blue")
    context = FrameContext(.5, frame, None, (165, 640), eye_span=175)
    image = np.asarray(split.render(context))
    x, y = map(round, split.eye_point(context))
    assert 200 < x < 250 and tuple(image[y, x, :3]) == (0, 0, 255)
    assert tuple(image[y, 0, :3]) == (0, 255, 0)
    assert split.face_box(context) == split.face_box(FrameContext(.5, None, None, (165, 640), eye_span=175))
    assert 0 < int(image[925, 730, 1]) - int(image[880, 730, 1]) < 70
    assert image[980, 730, 1] == 255
