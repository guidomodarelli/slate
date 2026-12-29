"""Exercise the opt-in dialogue policy on real waveforms and timestamped decisions."""
from pathlib import Path
import json
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from inner_pauses import Pause, PauseOptions, classify, decide
from pause_signals import Prosody
from phrase_continuity import join_warnings
from thresholds import ANALYSIS_SAMPLE_RATE
from voice_pacing import natural_pacing


def test_natural_join_detects_haste_and_wait_after_one_sentence(tmp_path):
    path = tmp_path / "cut.wav"
    project = tmp_path / "project.txt"
    path.with_suffix(".words.json").write_text(json.dumps([dict(word="Hola.", start=.4, end=.9)]))

    def warnings(gap):
        times = np.arange(2 * ANALYSIS_SAMPLE_RATE) / ANALYSIS_SAMPLE_RATE
        samples = np.sin(2 * np.pi * 440 * times) * 12000
        samples[(times < .25) | (times >= 1.85) | ((times >= .9) & (times < .93 + gap))] = 0
        return list(join_warnings(path, [1.], samples=samples))

    assert "80–120" in warnings(.15)[0][1]
    project.write_text("para: guido\npausas: natural\n")
    assert "apuro" in warnings(.15)[0][1]
    assert "espera" in warnings(.45)[0][1]
    assert warnings(.28) == []
    version = tmp_path / "v2"
    version.mkdir()
    (version / "project.txt").write_text("pausas: original\n")
    assert not natural_pacing(version / "cut.wav")


def test_equal_pauses_do_not_have_equal_meaning():
    def trial(word, prosody=Prosody(energy_jump_db=-8., closing_fall_semitones=-2.), emphasis=False, marks=None):
        pause = Pause("sample", 1, 0, word, "resultado", 1., 1.45)
        classify(pause, prosody, 1., False, emphasis)
        return decide(pause, PauseOptions(natural=True, marks=marks or {}))

    assert trial("el").target == .12
    assert trial("el", emphasis=True).target is None
    assert trial("esperá…").target is None
    assert trial("marca,").target == .16
    assert trial("año.").target == .275
    assert trial("año.", Prosody()).target is None
    assert trial("el", marks={"sample": ({"decision": "keep"}, None)}).target is None


def test_clip_budget_is_paid_only_once_and_explicit_ending_is_longer():
    from cut_points import CutAir, outgoing_air
    from cut_words import Word
    base = CutAir()
    for text, expected in [("Marca,", .16), ("año.", .275), ("entonces…", .475), ("pasos", .15)]:
        word = Word(text, 1., 2., .95)
        outgoing = outgoing_air(base, word, False)
        assert round(outgoing.tail + base.lead, 3) == expected
        assert outgoing_air(base, word, True).tail == .5


def test_cut_inherits_the_version_even_from_the_private_clip_folder(tmp_path):
    project = tmp_path / "3 Edited" / "Prueba"
    clip = project / "v1/reel.work/clip-1/take_cut.mp4"
    clip.parent.mkdir(parents=True)
    (project / "project.txt").write_text("para: guido\npausas: natural\n")
    assert natural_pacing(clip)
    (project / "v1/project.txt").write_text("pausas: original\n")
    assert not natural_pacing(clip)


def test_raw_and_joined_advice_agree_on_short_sentence(tmp_path):
    from join_silences import CutSide, check_join_silences
    from voice_analysis import analyze
    from results import WARNING
    (tmp_path / "project.txt").write_text("pausas: natural\n")
    (tmp_path / "test.words.json").write_text(json.dumps([dict(word="Hola.", start=.4, end=.9)]))
    times = np.arange(2 * ANALYSIS_SAMPLE_RATE) / ANALYSIS_SAMPLE_RATE
    samples = np.sin(2 * np.pi * 440 * times) * 12000
    samples[(times < .25) | (times >= 1.85) | ((times >= .9) & (times < 1.08))] = 0
    sides = [CutSide(str(index), str(index), analyze(part), 0., 1., index+1)
             for index, part in enumerate(np.split(samples, 2))]
    result = check_join_silences(sides, tmp_path / "test.cuts.json")
    assert result.status == WARNING and "apuro" in result.detail and "150 ms" in result.detail


def test_private_attempt_manifest_keeps_the_video_pacing(tmp_path):
    version = tmp_path / "v1"
    attempt = version / "reel_v1.work/render-test/attempt-1"
    attempt.mkdir(parents=True)
    (version / "project.txt").write_text("pausas: natural\n")
    assert natural_pacing(attempt / "reel_v1.mp4")
    assert natural_pacing(attempt / "reel_v1.cuts.json")


def test_quoted_reveal_uses_the_same_reference_as_the_unquoted_word():
    prosody = Prosody(energy_jump_db=-8., closing_fall_semitones=-2.)
    for ending in ("esperá…", "esperá…»", "esperá...”"):
        pause = Pause("sample", 1, 0, ending, "resultado", 1., 1.85)
        classify(pause, prosody, 1., False, False, natural=True)
        assert decide(pause, PauseOptions(natural=True)).target == .475


def test_confirming_the_pause_keeps_the_selected_pacing():
    prosody = Prosody(energy_jump_db=-8., closing_fall_semitones=-2.)
    for natural, expected in ((True, .475), (False, .3)):
        for person, agent in ((None, None), ({"decision": "ok"}, None), (None, {"decision": "ok"})):
            pause = Pause("sample", 1, 0, "esperá…", "resultado", 1., 1.85)
            classify(pause, prosody, 1., False, False, natural=natural)
            options = PauseOptions(natural=natural, marks={"sample": (person, agent)})
            assert decide(pause, options).target == expected
