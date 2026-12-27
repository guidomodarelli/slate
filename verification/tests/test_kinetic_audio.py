"""Intentional tactile gestures and accidental metronomes in plans and exported reports."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "styles" / "kinetic"))
from audio_preflight import warn_before_mix
from kinetic_audio import timing_warnings
from sound import SoundEvent


def _tap(time, gesture="datos", kind="click", level="subtle"):
    return SoundEvent(time, kind, level, gesture=gesture)


def test_a_short_sequence_of_taps_is_one_gesture_but_not_a_blanket_waiver(tmp_path, capsys):
    touches = [_tap(time) for time in (19.78, 20.19, 20.64)]
    warn_before_mix(tmp_path / "no.mp4", [], touches)
    assert not capsys.readouterr().out
    assert not list(timing_warnings(touches))
    for other in (_tap(21), _tap(20.14, None), _tap(27), _tap(20.18, "otro")):
        assert list(timing_warnings(touches + [other]))
    for bad in (_tap(19.79), _tap(20, kind="impact"), _tap(20, level="medium"), _tap(20, gesture=" ")):
        assert list(timing_warnings([touches[0], bad]))
    assert len(list(timing_warnings([*touches, _tap(21.99, None)]))) == 1


def test_regular_effects_over_five_gaps_get_one_timed_warning_and_musical_spacing_does_not():
    rhythm = [_tap(time, None) for time in (.33, 1.88, 3.46, 5.11, 6.63, 8.17, 9.74)]
    warning, = timing_warnings(rhythm[::-1])
    assert "0.33" in warning and "9.74" in warning
    assert not list(timing_warnings(rhythm[:5]))
    assert not list(timing_warnings([*rhythm[:3], _tap(5.8, None), _tap(7.9, None), _tap(10., None)]))
