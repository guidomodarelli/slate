"""The comment being answered opens the reel, before the hook title and without its author's name."""

import numpy as np
import pytest

from test_automatic import diagnosis, example_job, native_plan, run_job
from test_series_counter import frame_boxes

QUESTION = "¿Y cómo hacés para que te paguen por adelantado si recién arrancás y nadie te conoce todavía?"


def comment_of(plan):
    return next((block for block in plan.text_blocks if type(block).__name__ == "ScreenComment"), None)


def spoken(text, step=0.35):
    return [{"word": word, "start": round(index * step, 2), "end": round(index * step + step - 0.05, 2)}
            for index, word in enumerate(text.split())]


@pytest.mark.parametrize(
    "text,expected",
    [
        # The first sentence that goes past four seconds keeps the comment until it ends.
        ("uno dos tres. " + "a " * 9 + "cierra. " + "b " * 20, 4.5),
        # A first sentence that never ends does not leave the comment on screen forever.
        ("a " * 40, 4.0),
        ("uno dos. " + "a " * 25 + "tarde.", 4.0),
    ],
)
def test_the_comment_leaves_with_the_first_sentence_past_four_seconds(text, expected):
    from screen_comment import comment_end

    assert comment_end(spoken(text), 30) == pytest.approx(expected, abs=0.06), diagnosis(
        "el comentario se va en mitad de una frase o se queda", "distrae de lo que se dice", "screen_comment.py"
    )


def test_the_comment_opens_above_the_face_and_the_title_enters_after_it(tmp_path):
    from auto_plan import MAX_TITLE_SECONDS
    from constants import FRAMES_PER_SECOND
    from safe_layout import intrusions

    text = "Es un error. " + "Probá un plan, controlá todo y volvé. " * 6
    centers = np.tile(np.array([485.0, 760.0]), (900, 1))
    plan = native_plan(tmp_path, text=text, centers=centers, comment={"text": QUESTION}, series_counter={"day": 8, "total": 22})
    comment = comment_of(plan)
    assert comment is not None and comment.start == 0, diagnosis(
        "no aparece el comentario", "no se entiende a qué se responde", "auto_plan.py"
    )
    title = plan.text_blocks[0]
    last = int((title.end + 0.3) * FRAMES_PER_SECOND)
    elements = frame_boxes(plan, range(0, last), centers)
    bubble = next(element for element in elements if element["id"].startswith("screen-comment-"))
    boxes = {frame: box for frame, *box in bubble["boxes"]}
    titles = {frame for element in elements if element["id"].startswith("text-0001-") for frame, *_ in element["boxes"]}
    faces = {frame: box for element in elements if element["kind"] == "face" for frame, *box in element["boxes"]}
    assert min(boxes) == 0 and not set(boxes) & titles, diagnosis(
        "el comentario y el título del gancho se muestran a la vez", "chocan arriba y ninguno se lee", "auto_plan.py"
    )
    assert max(titles) - min(titles) >= (MAX_TITLE_SECONDS - 0.2) * FRAMES_PER_SECOND, diagnosis(
        "el título perdió tiempo por esperar al comentario", "no se llega a leer", "auto_plan.py"
    )
    assert all(not intrusions(tuple(box)) for box in boxes.values()), diagnosis(
        "el globo cae debajo de la interfaz de Instagram", "queda tapado en el celular", "screen_comment.py"
    )
    assert all(box[3] <= faces[frame][1] for frame, box in boxes.items()), diagnosis(
        "el globo tapa la cara", "la persona no se ve", "screen_comment.py"
    )
    assert plan.opening_text and QUESTION not in plan.opening_text


def test_the_bubble_breaks_up_to_three_lines_and_never_cuts_the_text():
    from screen_comment import MAX_LINES, ScreenComment

    comment = ScreenComment(QUESTION, 4)
    assert 1 < len(comment.lines) <= MAX_LINES and " ".join(comment.lines) == QUESTION, diagnosis(
        "se perdió parte del comentario", "cambia lo que preguntó la persona", "screen_comment.py"
    )
    with pytest.raises(ValueError, match="renglones") as failure:
        ScreenComment(QUESTION * 2, 4)
    assert "POR QUÉ" in str(failure.value) and "CÓMO" in str(failure.value)


def test_a_face_that_fills_the_top_rejects_the_bubble_before_rendering():
    from screen_comment import ScreenComment

    comment = ScreenComment(QUESTION, 4)
    comment.check_faces({0: (300, 700, 700, 1200)})
    with pytest.raises(ValueError, match="cara"):
        comment.check_faces({0: (250, 260, 850, 1000)})


@pytest.mark.parametrize("comment", ["hola", {}, {"text": ""}, {"text": 8}, {"text": "hola", "user": "pepe"}])
def test_an_invalid_comment_is_rejected_before_rendering(tmp_path, comment):
    result = run_job(tmp_path, example_job(tmp_path) | {"comment": comment})
    assert result.returncode == 2 and "comment" in result.stderr and "CÓMO" in result.stderr, diagnosis(
        f"se aceptó {comment} ({result.stderr})", "saldría un globo vacío o con un nombre real", "screen_comment.py"
    )
