"""Compare decision history, rendered evidence and deliberate changes of section."""
from pathlib import Path
import sys

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kinetic_paths  # noqa: F401
from direction_guard import Direction
from editorial_lint.direction import direction_issues, reel_preferences
from render import ReelPlan
from scenes import TalkingScene
from sound import SAMPLE_RATE, SoundEvent, ducking_gain, voice_activity
from framing import FramingTimeline, Framing


def plan_with_cues():
    timeline = FramingTimeline([(0., Framing(1., 540, 750)), (.6, Framing(1.2, 540, 750))])
    return ReelPlan("", "", [TalkingScene(0, 10, timeline)], [], timeline, (0, (540, 750)),
                    sound_events=[SoundEvent(2, "click"), SoundEvent(6, "click")])


def test_removal_requires_the_matching_cue_and_deliberate_rest():
    plan = plan_with_cues()
    before = Direction.measure(plan)
    plan.sound_events.pop()
    after = Direction.measure(plan)
    assert list(before.losses(after))
    reason = "5-7 | lectura | Leer el precio antes de aceptar"
    assert list(before.losses(after, reel_preferences([("descanso", reason)]).rests))
    rest = reel_preferences([("descanso", reason + " | 6")]).rests
    assert not list(before.losses(after, rest))
    plan.sound_events[0].time = 6
    assert list(before.losses(Direction.measure(plan), rest))
    plan = plan_with_cues()
    plan.sound_events[-1].manual = True
    before = Direction.measure(plan)
    plan.sound_events.pop()
    assert list(before.losses(Direction.measure(plan), rest))


def test_justified_shot_has_no_count_quota_outside_its_interval():
    rest = reel_preferences([("descanso", "0-16 | gesto | Se abre la caja y se ve el resultado")]).rests
    assert list(direction_issues(16, 0, 16, set(), [], []))
    assert not list(direction_issues(16, 0, 16, set(), [], [], rest))
    assert list(direction_issues(35, 0, 35, set(), [], [], rest))
    with pytest.raises(ValueError):
        reel_preferences([("descanso", "0-16 | gesto | ")])


@pytest.mark.parametrize("milliseconds", [319, 320, 321, 349, 350, 351, 390, 450, 600])
@pytest.mark.parametrize("offset", [1, 2])
def test_music_stays_level_only_during_the_directed_rest(milliseconds, offset):
    random = np.random.default_rng(42)
    length = round(SAMPLE_RATE * milliseconds / 1000)
    first = offset * SAMPLE_RATE
    voice = random.normal(0, .08, first + length + SAMPLE_RATE)
    voice[first:first + length] = 0.
    stereo = np.repeat(voice[:, None], 2, axis=1)
    rest = reel_preferences([("descanso", f"{offset}-{offset + 1} | lectura | Confirmar el dato")]).rests
    active = voice_activity(stereo, -22, rest)
    assert np.max(ducking_gain(active, len(voice))) == 1.
    if milliseconds >= 390:
        assert np.max(ducking_gain(voice_activity(stereo, -22), len(voice))) > 1.


def test_a_graphic_freeze_is_only_downgraded_with_sustained_reading():
    from editorial_lint.model import LintContext, ERROR, WARNING
    from editorial_lint.rules.graphics import check_graphic_holds
    from layout_checks import Element
    from dataclasses import replace
    preferences = reel_preferences([("descanso", "1-3 | lectura | Comparar dos resultados")])
    context = LintContext(4., 25, (1080, 1920), (), reel_preferences=preferences, graphic_holds=((1., 2.5),))
    finding, = check_graphic_holds(context)
    assert finding.severity == ERROR
    text = Element("text-001-01", "text", "Resultado", {frame: (200, 700, 540, 880) for frame in range(25, 75)})
    finding, = check_graphic_holds(replace(context, elements=(text,)))
    assert finding.severity == WARNING
    finding, = check_graphic_holds(replace(context, elements=(text,), graphic_holds=((1., 3.5),)))
    assert finding.severity == ERROR


@pytest.mark.parametrize("rhythm", ["dynamic", "calm"])
def test_quiet_opening_does_not_add_a_zoom_or_fill_a_deliberate_shot(rhythm):
    from auto_plan import _timeline
    from bare_stretches import pixelates_for
    from editorial_lint.direction import opening_issue
    preferences = reel_preferences([("ritmo", rhythm), ("descanso", "0-16 | gesto | Comparar el resultado")])
    track = np.tile([540., 800.], (400, 1))
    timeline = _timeline([], track, 16, 1., 130, [{"start": .6, "word": "pregunta"}],
                         dynamic=False, rests=preferences.rests)
    scene = TalkingScene(0, 16, timeline)
    assert len({timeline.at(time)[1] for time in [0., .56, .6, 10.]}) == 1
    assert pixelates_for([scene], [], [4, 8, 12], [], 16, preferences.rests) == []
    assert opening_issue(16, [], rests=preferences.rests) is None
    assert opening_issue(16, [])


def test_zoom_pauses_inside_a_shot_and_resumes_without_an_extra_cut():
    from auto_plan import _timeline
    rests = reel_preferences([("descanso", "5-7 | lectura | Comparar los precios")]).rests
    timeline = _timeline([], np.tile([540., 800.], (400, 1)), 16, 1., 130,
                         [{"start": .6, "word": "precio"}], rests=rests)
    assert timeline.cut_times() == [.6]
    assert timeline.at(4)[1] < timeline.at(5)[1] == timeline.at(6)[1] == timeline.at(7)[1] < timeline.at(8)[1]


def test_explicit_camera_cue_survives_a_quiet_dynamic_opening(tmp_path):
    from auto_plan import build_job_plan
    (tmp_path / "project.txt").write_text("ritmo: dynamic\ndescanso: 0-2 | gesto | Mostrar el resultado\n")
    job = dict(input=str(tmp_path / "input.mp4"), output=str(tmp_path / "output.mp4"),
               editorial={"cues": [{"word_index": 1, "intent": "focus"}]}, hook=["El resultado"])
    words = [dict(word=word, start=index * .6, end=index * .6 + .5)
             for index, word in enumerate("El precio cambió".split())]
    events = [dict(start=.6, word_index=1, layer="camera", kind="push", strength=1)]
    track = np.tile([540., 800.], (150, 1))
    plan = build_job_plan(job, words, events, 6, [], track, 130, tmp_path)
    assert plan.framing_timeline.cut_times() == [.6]
    automatic = build_job_plan(job, words, [], 6, [], track, 130, tmp_path)
    assert automatic.framing_timeline.cut_times() == []
    assert automatic.framing_timeline.at(0)[1] == 1


def test_directed_rest_keeps_only_authored_camera_beats(tmp_path):
    from auto_plan import build_job_plan
    from editorial.plan import build_plan
    (tmp_path / "project.txt").write_text("para: guido\nritmo: dynamic\ndescanso: 0-10 | gesto | Mostrar el precio\n")
    text = "El precio cambió. La nueva oferta dura tres días. Después el valor aumenta otra vez."
    words = [dict(word=word, start=index * .6, end=index * .6 + .5)
             for index, word in enumerate(text.split())]
    track = np.tile([540., 800.], (250, 1))
    for index, expected in ((None, []), (1, [.3]), (9, [5.1])):
        cues = [] if index is None else [{"word_index": index, "intent": "focus"}]
        job = dict(input=str(tmp_path / "input.mp4"), output=str(tmp_path / "output.mp4"),
                   editorial={"cues": cues}, hook=["El precio"])
        events = build_plan(words, 10, job)
        camera = [event for event in events if event["layer"] == "camera"]
        assert len(camera) >= 2
        plan = build_job_plan(job, words, events, 10, [], track, 130, tmp_path)
        timeline = plan.framing_timeline
        assert timeline.cut_times() == pytest.approx(expected)
        for beat in timeline.cut_times():
            assert timeline.at(beat)[1] > timeline.at(beat - .04)[1]
