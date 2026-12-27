"""Use real audio through ffmpeg, without altering the cut or the planned sound events."""
import json
from pathlib import Path
import sys
import wave

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kinetic_paths  # noqa: F401
from audio_preflight import warn_before_mix
from sound import peak_sound
from thresholds import ANALYSIS_SAMPLE_RATE


def test_a_quiet_closing_phrase_is_detected_before_mixing_and_on_the_export(tmp_path, capsys):
    """The final word can be complete even when the invitation suddenly becomes hard to hear."""
    from checks import check_ending
    from results import OK, WARNING

    clip = tmp_path / "voice.wav"
    transcript = clip.with_suffix(".words.json")
    words = [dict(word="ejemplo", start=index / 2, end=index / 2 + .4) for index in range(10)]
    transcript.write_text(json.dumps(words))
    times = np.arange(6 * ANALYSIS_SAMPLE_RATE) / ANALYSIS_SAMPLE_RATE

    def verify(drop, start):
        samples = np.sin(2 * np.pi * 280 * times) * 8200
        samples[times >= start] *= 10 ** (-drop / 20)
        samples[times > words[-1]["end"]] = 0
        with wave.open(str(clip), "wb") as stream:
            stream.setparams((1, 2, ANALYSIS_SAMPLE_RATE, 0, "NONE", ""))
            stream.writeframes(samples.astype("<i2").tobytes())
        warn_before_mix(clip, [], [])
        return capsys.readouterr().out, check_ending(str(clip), 6., str(transcript))

    preflight, final = verify(8, 3.4)
    assert "cierre" in preflight and "8.0 dB" in preflight
    assert final.status == WARNING and "cierre" in final.detail and "3.40" in final.detail
    for drop, start in [(0, 3.4), (3, 3.4), (12, 4.7)]:
        preflight, final = verify(drop, start)
        assert not preflight and final.status == OK

    transcript.write_text(json.dumps(words[-2:]))
    preflight, final = verify(8, 3.4)
    assert not preflight and final.status == OK
    approved = tmp_path / "selected.words.json"
    approved.write_text(json.dumps(words))
    warn_before_mix(clip, [], [], transcript_path=approved)
    assert "8.0 dB" in capsys.readouterr().out


def test_measures_only_cut_boundaries_before_the_mix(tmp_path, capsys):
    path = tmp_path / "cut.wav"
    times = np.arange(3 * ANALYSIS_SAMPLE_RATE) / ANALYSIS_SAMPLE_RATE
    samples = np.sin(2 * np.pi * 440 * times) * 12000
    for start, end in ((0, .3), (.8, 1.2), (1.96, 2.04), (2.4, 2.9)):
        samples[(times >= start) & (times < end)] = 0
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, ANALYSIS_SAMPLE_RATE, 0, "NONE", ""))
        stream.writeframes(samples.astype("<i2").tobytes())
    original = path.read_bytes()
    warn_before_mix(path, [1., 2.], [])
    output = capsys.readouterr().out
    assert output.count("Unión") == 1 and "1.000 s" in output
    milliseconds = int(output.split("1.000 s: ")[1].split()[0])
    assert 340 <= milliseconds <= 400
    assert path.read_bytes() == original


def test_effect_warnings_do_not_change_manual_events_or_require_cuts(tmp_path, capsys):
    events = [peak_sound(2.6, "tick"), peak_sound(.3, "pop"), peak_sound(1.1, "click")]
    warn_before_mix(tmp_path / "missing.mp4", [], events)
    output = capsys.readouterr().out
    assert output.count("aviso") == 1 and "0.800 s" in output and "tick" not in output
    assert [event.time for event in events] == [2.6, .3, 1.1]
    warn_before_mix(tmp_path / "missing.mp4", [1.], events)
    assert "no pude medir" in capsys.readouterr().out


def test_targets_follow_the_previous_word_even_at_rounded_joins(tmp_path, capsys):
    path = tmp_path / "cut.wav"
    times = np.arange(6 * ANALYSIS_SAMPLE_RATE) / ANALYSIS_SAMPLE_RATE
    samples = np.sin(2 * np.pi * 440 * times) * 12000
    samples[(times < .4) | (times > 5.6)] = 0
    for cut in (1, 2, 3, 4, 5):
        samples[abs(times - cut) < .06] = 0
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, ANALYSIS_SAMPLE_RATE, 0, "NONE", ""))
        stream.writeframes(samples.astype("<i2").tobytes())
    words = [dict(word=word, start=index-.5, end=index+.003)
             for index, word in enumerate(["otra", "«Mirá,»", "listo.”", "¿hoy?", "¡sí!"], 1)]
    words.insert(1, dict(word="palabra.", start=1.01, end=1.22))
    path.with_suffix(".words.json").write_text(json.dumps(words))
    cuts = [1., 2., 3., 4., 5.]
    warn_before_mix(path, cuts, [])
    output = capsys.readouterr().out
    assert output.count("Unión") == 2
    assert "1.000 s" in output and "20–40 ms" in output
    assert "2.000 s" in output and "50–80 ms" in output

    path.with_suffix(".cuts.json").write_text(json.dumps({"segmentos": [[10, 11], [12, 13], [14, 18]]}))
    path.with_suffix(".pauses.json").write_text(json.dumps({
        "pauses": [{"kind": "action", "start": 10.95, "end": 12.05},
                   {"mark": {"decision": "keep"}, "start": 12.95, "end": 14.05}]}))
    warn_before_mix(path, cuts, [])
    assert not capsys.readouterr().out
    for kind in ("action", "emphasis"):
        path.with_suffix(".pauses.json").write_text(json.dumps({
            "pauses": [{"kind": kind, "mark": {"decision": "shorten"}, "start": 10.95, "end": 12.05},
                       {"mark": {"decision": "keep"}, "start": 12.95, "end": 14.05}]}))
        warn_before_mix(path, cuts, [])
        warning = capsys.readouterr().out
        assert warning.count("Unión") == 1 and "1.000 s" in warning
    path.with_suffix(".words.json").write_text("{")
    warn_before_mix(path, cuts, [])
    assert "120 ms" in capsys.readouterr().out
