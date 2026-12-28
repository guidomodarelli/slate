"""Pieces without a voice: what the engine marks is measured by its reading time, and nothing else is loosened.

Run with the kit Python (no pytest needed):  python verification/tests/test_silent_piece.py
"""
import os
import sys
import traceback

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from layout_checks import Element, Layout  # noqa: E402
from reel_contracts import COMMENT_LABEL_PREFIX, KIND_FACE, KIND_GRAPHIC, KIND_TEXT, REEL_SIZE  # noqa: E402
from results import ERROR, OK, explained  # noqa: E402
from silent_piece import check_piece_duration, check_reading_time, reading_seconds  # noqa: E402

FPS = 25


def why(problem):
    return explained(problem, "la persona no llega a leer la frase o se afloja el control", "revisá verification/silent_piece.py")


def phrase(number, text, first, last, moving=(), hidden=()):
    """The words of a text block, still in every frame but the moving ones; the last word is missing in the hidden ones."""
    words = text.split()
    found = []
    for index, word in enumerate(words):
        boxes = {}
        for frame in range(first, last):
            if frame in hidden and index == len(words) - 1:
                continue
            shift = frame % 7 if frame in moving else 0
            boxes[frame] = (150 + 90 * index, 300 + shift, 230 + 90 * index, 360 + shift)
        found.append(Element(f"text-{number:04d}-{index + 1:02d}", KIND_TEXT, word, boxes))
    return found


def layout(*elements, seconds=8):
    return Layout(REEL_SIZE, float(FPS), seconds * FPS, tuple(elements), camera_motion=False, silent_text=True)


def test_reading_time_is_two_and_a_half_words_per_second_plus_one_second():
    assert reading_seconds("Cobrá antes de empezar, siempre") == 3.0, why("cambió la velocidad de lectura")
    assert reading_seconds("Cobrá — antes") == reading_seconds("Cobrá antes"), why("un guion suelto contó como palabra")


def test_a_phrase_needs_its_reading_time_still_and_whole():
    text = "Cobrá antes de empezar, siempre"          # 3 s, of which 0.5 s can be entrance and exit
    enough = check_reading_time(layout(*phrase(1, text, 0, 75)))
    assert enough.status == OK, why(enough.detail)
    cases = {
        "se va antes": phrase(1, text, 0, 50),
        "no para de moverse": phrase(1, text, 0, 75, moving=range(20, 75)),
        "le falta una palabra": phrase(1, text, 0, 75, hidden=range(0, 40)),
    }
    for name, elements in cases.items():
        result = check_reading_time(layout(*elements))
        assert result.status == ERROR and text in result.detail and "CÓMO" in result.detail, why(f"{name}: {result}")


def test_word_on_both_sides_of_a_mask_is_read_once_across_both_intervals():
    box = (150, 300, 230, 360)
    behind = Element("text-0001-behind-01", KIND_TEXT, "Listo", {frame: box for frame in range(13)},
                     behind_person=True)
    front = Element("text-0001-01", KIND_TEXT, "Listo", {frame: box for frame in range(13, 26)},
                    unmasked_of=behind.id)
    assert check_reading_time(layout(behind)).status == ERROR
    assert check_reading_time(layout(front)).status == ERROR
    assert check_reading_time(layout(front, behind)).status == OK


def test_every_phrase_and_the_comment_count_on_their_own():
    comment = Element("screen-comment-0003", KIND_GRAPHIC, COMMENT_LABEL_PREFIX + "¿Y cómo cobrás por adelantado?",
                      {frame: (150, 225, 900, 420) for frame in range(0, 30)})
    face = Element("face", KIND_FACE, "cara", {0: (300, 600, 700, 1100)})
    result = check_reading_time(layout(comment, face, *phrase(1, "Así", 30, 120), *phrase(2, "Cobrá antes", 120, 200)))
    assert result.status == ERROR and "¿Y cómo cobrás" in result.detail and "Cobrá antes" not in result.detail, why(str(result))


def test_a_marked_piece_without_any_phrase_is_an_error():
    assert check_reading_time(layout()).status == ERROR, why("una pieza sin voz y sin texto pasó el control")


def test_the_duration_goes_from_seven_to_fifteen_seconds():
    for seconds, expected in ((6.5, ERROR), (7.0, OK), (15.04, OK), (15.5, ERROR)):
        assert check_piece_duration(seconds).status == expected, why(f"{seconds} s dio otro resultado")


def run_all():
    tests = [(name, function) for name, function in sorted(globals().items()) if name.startswith("test_") and callable(function)]
    failures = 0
    for name, function in tests:
        try:
            function()
            print(f"  ✔ {name}")
        except Exception:
            failures += 1
            print(f"  ✘ {name}\n{traceback.format_exc()}")
    print(f"{len(tests) - failures}/{len(tests)} pruebas pasaron")
    return failures


if __name__ == "__main__":
    sys.exit(1 if run_all() else 0)
