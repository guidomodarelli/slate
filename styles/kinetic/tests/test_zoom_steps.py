"""A phrase that repeats its beat gets one closer framing per beat and then returns to the wide shot."""

import numpy as np
import pytest

from test_automatic import diagnosis

LOCATION = "zoom_steps.py"


def spoken(text, step=0.4):
    return [{"word": word, "start": round(1 + index * step, 2), "end": round(1 + index * step + step - 0.06, 2)}
            for index, word in enumerate(text.split())]


@pytest.mark.parametrize(
    "text,beats,last",
    [
        ("Esto se arma paso a paso a paso y listo.", (3, 5, 7), 7),
        ("No quiero ni esto, ni esto, ni esto. Quiero cobrar.", (2, 4, 6), 7),
        ("Sin jefe. Sin horarios. Sin excusas. Así trabajo.", (0, 2, 4), 5),
        ("Es ni esto ni esto ni esto y seguimos.", (1, 3, 5), 6),
        ("Buscás más ventas, más clientes, más tiempo libre, más vida.", (1, 3, 5, 8), 9),
        ("Me dijo que no, no, no, y me fui.", (3, 4, 5), 5),
    ],
)
def test_each_beat_of_a_repeated_phrase_is_found_on_its_own_word(text, beats, last):
    from zoom_steps import repeated_phrases

    words = spoken(text)
    (phrase,) = repeated_phrases(words)
    assert phrase.beats == beats and phrase.last == last, diagnosis(
        f"«{text}» dio {phrase}", "el encuadre cambia fuera del golpe", LOCATION
    )


@pytest.mark.parametrize(
    "text",
    [
        "La casa tiene la puerta que da a la calle.",
        "La casa, la mesa, la silla y listo.",
        "El cliente quiere que otro cliente pague y ese cliente no aparece.",
        "Ni esto, ni aquello y nada más.",
        "Sin jefe trabajo mejor. Hoy hablamos de muchas cosas distintas. Sin horarios también se puede. Sin excusas.",
        "Es que es lo que es.",
    ],
)
def test_a_casual_repetition_does_not_move_the_camera(text):
    from zoom_steps import repeated_phrases

    assert repeated_phrases(spoken(text)) == [], diagnosis(
        f"«{text}» se tomó como una enumeración", "la cámara salta sin motivo", LOCATION
    )


def test_beats_too_close_or_too_far_apart_are_not_a_sequence():
    from zoom_steps import repeated_phrases

    for step in (0.08, 1.6):
        assert repeated_phrases(spoken("Paso a paso a paso.", step)) == [], diagnosis(
            f"golpes cada {2 * step} s", "se ven como un parpadeo o no se leen como una serie", LOCATION
        )


def camera(words, events, *, span=130, zoom=1.0, duration=9.0):
    from auto_plan import _timeline

    centers = np.tile(np.array([500.0, 760.0]), (int(duration * 25), 1))
    timeline = _timeline(events, centers, duration, zoom, span, words)
    return [(round(time, 3), framing.zoom) for time, framing in timeline.keyframes]


def push(start, strength=0.6, end=None, index=0):
    return {"layer": "camera", "kind": "push", "start": start, "end": end or start + 1, "strength": strength, "word_index": index}


@pytest.mark.parametrize("span", [100, 130, 190])
def test_the_framing_closes_in_on_every_beat_and_returns_without_touching_other_accents(span):
    from auto_plan import MAX_PUSH

    words = spoken("Hoy arrancamos. Sin jefe. Sin horarios. Sin excusas. Y ahora viene lo mejor.")
    starts = [words[index]["start"] for index in (2, 4, 6)]
    end = words[7]["end"]
    before, inside, after = push(1.0), push(starts[1] + 0.1, index=4), push(words[11]["start"], index=11)
    frames = dict(camera(words, [before, inside, after], span=span))
    plain = dict(camera(words[:2], [before, after], span=span))
    steps = [frames[start] for start in starts]
    assert steps == sorted(set(steps)) and min(np.diff([1, *steps])) >= 0.07, diagnosis(
        f"los encuadres {steps} no crecen", "no se nota el golpe", "auto_plan.py"
    )
    assert steps[-1] <= 1 + MAX_PUSH + 1e-9 and inside["start"] not in frames, diagnosis(
        f"el último encuadre llega a {steps[-1]}", "pasa el acercamiento máximo del motor", "auto_plan.py"
    )
    assert frames[end] == 1, diagnosis("no volvió al plano", "el resto queda encima de la cara", "auto_plan.py")
    assert frames[1.0] == plain[1.0] and frames[after["start"]] == plain[after["start"]], diagnosis(
        "cambió otro acento", "cada énfasis dirigido conserva su encuadre", "auto_plan.py"
    )


def test_the_return_gives_way_to_an_accent_that_follows_right_away():
    words = spoken("Sin jefe. Sin horarios. Sin excusas. Cobrá.")
    accent = push(words[6]["start"], index=6)
    times = [time for time, _ in camera(words, [accent])]
    assert words[5]["end"] not in times and accent["start"] in times, diagnosis(
        f"encuadres en {times}", "dos cortes pegados se ven como un parpadeo", "auto_plan.py"
    )


def test_the_zoom_preference_also_scales_the_steps():
    words = spoken("Sin jefe. Sin horarios. Sin excusas. Y listo todo.")
    full, soft = (dict(camera(words, [], zoom=zoom)) for zoom in (1.0, 0.3))
    last = words[4]["start"]
    assert 1 < soft[last] < full[last], diagnosis("ignora la preferencia de zoom", "se pidió una cámara suave", "auto_plan.py")


def test_opening_beats_take_priority_over_the_fallback_cut():
    words = spoken("Sin jefe. Sin horarios. Sin excusas. Y ahora viene lo mejor.")
    for word in words:
        for key in ("start", "end"):
            word[key] = round(word[key] - 1, 2)
    frames = dict(camera(words, []))
    assert frames[0] < frames[.8] < frames[1.6]
    assert frames[words[5]["end"]] == 1
