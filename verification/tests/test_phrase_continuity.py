"""Exercise real cut discovery, raw fallback and punctuation without reading the final mix."""
import json
from pathlib import Path
import sys
import wave

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from editorial_lint.continuity_measure import measure_continuity
from editorial_lint.model import LintContext
from editorial_lint.rules.rhythm import check_continuity
from results import INFO, WARNING
from thresholds import ANALYSIS_SAMPLE_RATE


def _tone(path):
    times = np.arange(4 * ANALYSIS_SAMPLE_RATE) / ANALYSIS_SAMPLE_RATE
    samples = np.sin(2 * np.pi * 440 * times) * 12000
    samples[(times < .4) | (times > 3.6) | (abs(times-1) < .05) | (abs(times-2) < .05)] = 0
    with wave.open(str(path), "wb") as audio:
        audio.setparams((1, 2, ANALYSIS_SAMPLE_RATE, 0, "NONE", ""))
        audio.writeframes(samples.astype("<i2").tobytes())


def test_clean_cut_then_raw_then_unavailable(tmp_path):
    reel = tmp_path / "v1" / "reel.mp4"
    cut = tmp_path / "cuts" / "take_cut.mp4"
    reel.parent.mkdir()
    cut.parent.mkdir()
    reel.write_bytes(b"unreadable mixed track")
    manifest = {"fuente": "../take.wav", "transcripcion_fuente": "../take.words.json",
                "segmentos": [[0, 1], [2, 4]]}
    for video in (cut, reel):
        video.with_suffix(".cuts.json").write_text(json.dumps(manifest))
    reel.with_suffix(".words.json").write_text(json.dumps([dict(word="otra", start=.6, end=.96)]))
    _tone(cut)
    context = LintContext(3., 25, (1080, 1920), ())

    def findings():
        context.continuity = measure_continuity(reel, 3, 25)
        return check_continuity(context)

    # A file with the right name but the wrong duration is not evidence.
    assert findings()[0].severity == INFO
    with wave.open(str(cut), "rb") as audio:
        frames = audio.readframes(3 * ANALYSIS_SAMPLE_RATE)
    with wave.open(str(cut), "wb") as audio:
        audio.setparams((1, 2, ANALYSIS_SAMPLE_RATE, 0, "NONE", ""))
        audio.writeframes(frames)
    warning, = findings()
    assert warning.severity == WARNING and "20–40 ms" in warning.message
    assert warning.seconds == ((1., 1.),)
    pauses = cut.with_suffix(".pauses.json")
    pauses.write_text(json.dumps({"pauses": [dict(kind="emphasis", start=.95, end=2.05)]}))
    assert findings() == []
    pauses.write_text(json.dumps({"pauses": [dict(kind="emphasis", start=.95, end=2.05,
                                                   mark={"decision": "shorten"})]}))
    assert findings()[0].severity == WARNING
    cut.with_suffix(".cuts.json").write_text(json.dumps(dict(manifest, fuente="../other.wav")))
    assert findings()[0].severity == INFO
    _tone(tmp_path / "take.wav")
    assert findings()[0].severity == WARNING
