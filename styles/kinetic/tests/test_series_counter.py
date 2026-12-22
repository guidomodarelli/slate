"""The day of a series stays small and fixed for the whole piece, away from everything else on screen."""

import json
from pathlib import Path

import numpy as np
import pytest

from test_automatic import diagnosis, example_job, native_plan, run_job


def counter_of(plan):
    return next((block for block in plan.text_blocks if type(block).__name__ == "SeriesCounter"), None)


def frame_boxes(plan, frames, centers):
    """Ink of every drawn element, as the render records it."""
    from constants import CANVAS_SIZE, FRAMES_PER_SECOND
    from layout_record import LayoutRecorder
    from PIL import Image
    from render import _compose
    from scenes import FrameContext

    canvas = Image.new("RGB", CANVAS_SIZE, "#294763")
    with LayoutRecorder(CANVAS_SIZE, FRAMES_PER_SECOND) as recorder:
        for index in frames:
            recorder.begin_frame(index)
            _compose(plan, FrameContext(index / FRAMES_PER_SECOND, canvas, None, tuple(centers[index]), eye_span=130), recorder)
        return recorder.as_dict(max(frames) + 1)["elements"]


@pytest.mark.parametrize("counter,text", [({"day": 8, "total": 22}, "Día 8 de 22"), ({"day": 8}, "Día 8")])
def test_the_day_stays_still_and_clear_of_everything_for_the_whole_piece(tmp_path, counter, text):
    from safe_layout import intrusions

    plan = native_plan(tmp_path, series_counter=counter)
    centers = np.tile(np.array([485.0, 760.0]), (81, 1))
    frames = range(0, 81, 4)
    elements = frame_boxes(plan, frames, centers)
    day = next((element for element in elements if element["label"] == text), None)
    assert day is not None, diagnosis(f"no se ve «{text}»", "la serie pierde el hilo", "series_counter.py")
    boxes = {frame: box for frame, *box in day["boxes"]}
    assert list(boxes) == list(frames) and len({tuple(box) for box in boxes.values()}) == 1, diagnosis(
        "el contador se mueve o desaparece", "tiene que acompañar toda la pieza", "series_counter.py"
    )
    left, top, right, bottom = boxes[0]
    assert not intrusions((left, top, right, bottom)) and 28 <= bottom - top <= 44, diagnosis(
        f"el contador quedó en {boxes[0]}", "lo tapa Instagram o no se lee en el celular", "series_counter.py"
    )
    for element in elements:
        for frame, x0, y0, x1, y1 in element["boxes"]:
            if element is not day:
                assert not (x0 < right and left < x1 and y0 < bottom and top < y1), diagnosis(
                    f"«{element['label']}» pisa el contador en el cuadro {frame}", "se tapan entre sí", "series_counter.py"
                )


def test_a_piece_without_a_series_has_no_counter(tmp_path):
    assert counter_of(native_plan(tmp_path)) is None, diagnosis(
        "apareció un contador que nadie pidió", "numera un reel suelto", "auto_plan.py"
    )


def test_the_counter_changes_side_when_the_face_reaches_its_corner():
    from safe_layout import SAFE_CENTER_X
    from series_counter import SeriesCounter

    faces = {frame: (100, 1200, 420, 1550) for frame in range(20)}
    counter = SeriesCounter({"day": 3, "total": 9}, 5.0)
    counter.keep_off(faces)
    assert counter.box[0] > SAFE_CENTER_X, diagnosis("el contador tapa la cara", "la persona no se ve", "series_counter.py")


@pytest.mark.parametrize(
    "counter",
    [{"day": 0}, {"day": 9, "total": 8}, {"day": True}, {"day": 2.5}, {"day": 1, "total": "22"}, {"total": 4}, 8, {"day": 1, "dia": 2}],
)
def test_an_impossible_day_is_rejected_before_rendering(tmp_path, counter):
    result = run_job(tmp_path, example_job(tmp_path) | {"series_counter": counter})
    assert result.returncode == 2 and "series_counter" in result.stderr and all(
        part in result.stderr for part in ("POR QUÉ", "CÓMO")
    ), diagnosis(f"se aceptó {json.dumps(counter)} ({result.stderr})", "se publicaría un día equivocado", "series_counter.py")
    assert not Path(tmp_path / "v1.mp4").exists()
