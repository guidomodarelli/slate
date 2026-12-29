"""Exercise full automatic planning with real captions, fonts and graphic assets."""
from pathlib import Path
import json
import shutil
import sys

import numpy as np
import pytest
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kinetic_paths  # noqa: F401
from auto_plan import _captions, build_job_plan
from composition import check_split_layout
from face_avoidance import ink_boxes
from fonts import current_brand_fonts, find_font
from frame_composer import scene_at
from split_stage import SplitStage
from text_layers import WordBlock


def _plan(folder, mode=None, comparison=True, stage_start=4.):
    source = folder / "corte.mp4"
    asset = folder / "imagen.png"
    Image.new("RGB", (500, 300), "orange").save(asset)
    tokens = "Mirá cómo cambia este documento ahora vemos el primer paso para armar tu descargo aquí".split()
    if not comparison:
        tokens[9] = "ejemplo"
    words = [dict(word=word, start=index*.5, end=index*.5+.45) for index, word in enumerate(tokens)]
    job = dict(input=str(source), output=str(folder / "v1/reel.mp4"), editorial={}, hook=["Mirá esto"],
               b_roll=[dict(path=str(asset), start=stage_start, end=6.)])
    if mode is not None:
        job["composition"] = mode
    track = np.tile([540., 850.], (200, 1))
    plan = build_job_plan(job, words, [], 8., [], track, 122, folder)
    plan.eye_span_in_use = 122
    return plan, track


def test_caption_moves_only_when_split_begins(tmp_path):
    plan, _ = _plan(tmp_path, "split", stage_start=4.)
    caption = next(block for block in plan.text_blocks if isinstance(block, WordBlock)
                   and block.is_visible(block.moment_at(4.)))
    boxes = ink_boxes(caption, [90, 99, 100])
    assert boxes[90][1] > 900
    assert boxes[99][1] > 900
    assert 215 <= boxes[100][1] < boxes[100][3] < 510


def test_comparison_reserves_caption_space_and_blocks_collisions(tmp_path):
    plan, track = _plan(tmp_path, "auto")
    assert isinstance(scene_at(plan.scenes, 5), SplitStage)
    check_split_layout(plan, len(track), track, scene_at)
    caption = next(block for block in plan.text_blocks if isinstance(block, WordBlock)
                   and block.is_visible(block.moment_at(5)))
    caption.translate(0, 390)
    with pytest.raises(ValueError, match="invade el gráfico"):
        check_split_layout(plan, len(track), track, scene_at)


def test_only_explanations_use_the_split_automatically(tmp_path):
    for mode, comparison, expected in [(None, True, False), ("auto", False, False), ("full", True, False), ("split", False, True)]:
        plan, _ = _plan(tmp_path, mode, comparison)
        assert isinstance(scene_at(plan.scenes, 5), SplitStage) is expected
    with pytest.raises(ValueError, match="composition"):
        _plan(tmp_path, "unknown")


def test_project_uses_its_fonts_without_changing_the_next_plan(tmp_path):
    (tmp_path / "project.txt").write_text("para: ejemplo")
    for role in ("heavy", "grotesk"):
        shutil.copy(find_font("serif"), tmp_path / f"{role}.ttf")
    (tmp_path / "fonts.json").write_text(json.dumps(dict(heavy="heavy.ttf", grotesk="grotesk.ttf")))
    before = current_brand_fonts()
    branded, _ = _plan(tmp_path)
    assert branded.brand_fonts["heavy"] == str(tmp_path / "heavy.ttf")
    assert current_brand_fonts() == before
    (tmp_path / "v1").mkdir()
    (tmp_path / "v1/fonts.json").write_text("{}")
    with pytest.raises(ValueError, match="fonts.json"):
        _plan(tmp_path)


def test_phrase_link_does_not_end_a_caption_line():
    words = [dict(word=word, start=index*.4, end=index*.4+.35)
             for index, word in enumerate("herramienta para armar descargos".split())]
    blocks = list(_captions(words, 1.6, []))
    rows = {}
    for index, block in enumerate(blocks):
        for word in block.words:
            rows.setdefault((index, word.center_y), []).append(word.text)
    assert any("para" in row and "armar" in row for row in rows.values())


def test_split_rejects_a_caption_over_the_speakers_eyes(tmp_path):
    plan, track = _plan(tmp_path, "auto")
    caption = next(block for block in plan.text_blocks if isinstance(block, WordBlock)
                   and block.is_visible(block.moment_at(5)))
    caption.translate(0, 1000)
    with pytest.raises(ValueError, match="invade el rostro"):
        check_split_layout(plan, len(track), track, scene_at)


def test_caption_avoids_a_break_after_a_preposition():
    words = [dict(word=word, start=index*.4, end=index*.4+.35)
             for index, word in enumerate("la herramienta ideal para armar descargos".split())]
    captions = [block.layout_label() for block in _captions(words, 2.4, [])]
    assert any("para armar" in text for text in captions)
    assert " ".join(captions) == "la herramienta ideal para armar descargos"


def test_caption_reserves_only_one_explanation_even_with_two_related_sequences(tmp_path):
    from auto_inserts import InsertScene
    from composition import compose_explanation

    asset = tmp_path / "state.png"
    Image.new("RGB", (340, 200), "green").save(asset)
    def pair(start):
        return InsertScene([dict(path=str(asset), start=start+index, end=start+index+1, id=str(index))
                            for index in range(2)], tmp_path, 0, 12)
    scenes = [pair(0), pair(4), pair(8)]
    compose_explanation(scenes, [], 3.4, "auto")
    assert [type(scene) for scene in scenes] == [InsertScene, SplitStage, InsertScene]


def test_preflight_reports_a_sustained_main_face_crop_only(tmp_path, capsys):
    plan, track = _plan(tmp_path, "full")
    track[25:29, 0] = 10
    check_split_layout(plan, len(track), track, scene_at)
    assert "borde lateral" not in capsys.readouterr().out
    track[25:50, 0] = 10
    check_split_layout(plan, len(track), track, scene_at)
    warning = capsys.readouterr().out
    assert "borde lateral" in warning and "1.00" in warning and "2.00" in warning


def test_reading_shift_uses_one_position_for_the_whole_trajectory():
    from safe_layout import reading_shift
    box = (260, 250, 780, 410)
    center = reading_shift(box, [], 24)
    assert center == 630
    focus = [(410, top, 610, top + 120) for top in range(700, 901)]
    beside = reading_shift(box, focus, 24)
    assert 1020 + 24 <= box[1] + beside and 330 + beside <= 1920 * .66
    assert reading_shift(box, [(210, 300, 800, 1400)], 24) is None


def test_reading_keeps_negation_and_amount_with_its_unit():
    words = [dict(word=word, start=index * .5, end=index * .5 + .4)
             for index, word in enumerate("Hoy no pagues 20 pesos por adelantado".split())]
    labels = [block.layout_label().casefold() for block in _captions(words, 4, []) if isinstance(block, WordBlock)]
    assert any("no pagues" in label for label in labels)
    assert any("20 pesos" in label for label in labels)


@pytest.mark.parametrize("target", [(60, 1080), (64, 560)])
def test_receding_caption_settles_after_scaling_or_moving(target):
    from frame_composer import draw_element
    from layout_record import LayoutRecorder, LAYOUT_UNSTABLE
    from text_layers import Recede, WordSpec, build_stack, FRONT_LAYER, RECEDE_SECONDS

    block = WordBlock(build_stack([[WordSpec("Hoy", 0)]], 60), (60, 1080), 4,
                      recede=Recede(1, target, .7))
    with LayoutRecorder((1080, 1920), 25) as recorder:
        for frame, time in enumerate([.8, 1 + RECEDE_SECONDS / 2, 1 + RECEDE_SECONDS, 3]):
            recorder.begin_frame(frame)
            draw_element(block, 1, Image.new("RGBA", (1080, 1920)), time, FRONT_LAYER, recorder)
        word, = recorder.as_dict(4)["elements"]
    assert word.get(LAYOUT_UNSTABLE) == [[1]]


def test_reading_time_takes_priority_over_the_number_of_stacks():
    from auto_plan import _chunks
    words = [dict(word=word, start=index * .9, end=index * .9 + .85)
             for index, word in enumerate("Hoy pagás menos dinero".split())]
    assert list(_chunks(words, set(), 3.6, None)) == [range(2), range(2, 4)]


def test_next_entrance_cannot_steal_the_previous_captions_reading_time():
    words = [dict(word=word, start=start, end=start + .35)
             for word, start in zip("Hoy vas muy bien".split(), [0., .40, .84, 1.24])]
    captions = [block for block in _captions(words, 2.08, []) if isinstance(block, WordBlock)]
    assert [block.layout_label().casefold() for block in captions] == ["hoy vas muy bien"]
    block, = captions
    assert block.end - block.words[-1].start - block.entrance_seconds == pytest.approx(.84)
