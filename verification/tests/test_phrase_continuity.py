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


def _tone(path, rest=.05):
    times = np.arange(4 * ANALYSIS_SAMPLE_RATE) / ANALYSIS_SAMPLE_RATE
    samples = np.sin(2 * np.pi * 440 * times) * 12000
    samples[(times < .4) | (times > 3.6) | (abs(times-1) < rest) | (abs(times-2) < .05)] = 0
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


def test_only_a_current_cut_next_to_the_reel_can_supply_unmixed_audio(tmp_path):
    reel = tmp_path / "reel.mp4"
    source = tmp_path / "take_corte.mp4"
    manifest = {"fuente": "missing.wav", "transcripcion_fuente": "take.words.json", "segmentos": [[0, 1], [1, 4]]}
    for video in (source, reel):
        video.with_suffix(".cuts.json").write_text(json.dumps(manifest))
    reel.with_suffix(".words.json").write_text(json.dumps([dict(word="otra", start=.6, end=.96)]))
    _tone(source)
    assert measure_continuity(reel, 4, 25) is None
    current = tmp_path / "take_cut.mp4"
    source.rename(current)
    source.with_suffix(".cuts.json").rename(current.with_suffix(".cuts.json"))
    assert [time for time, _ in measure_continuity(reel, 4, 25)] == [1.]


def test_joined_pieces_map_internal_marks_but_not_the_seam(tmp_path):
    """Both the flattened and the multi-source list retain the same local decisions."""
    _tone(tmp_path / "take.wav")
    reel = tmp_path / "reel.mp4"
    reel.with_suffix(".words.json").write_text(json.dumps([
        dict(word="otra", start=.6, end=.96), dict(word="más", start=1.6, end=1.96)]))
    cuts = tmp_path / "cuts"
    cuts.mkdir()
    pieces = tmp_path / "pieces" / "v1"
    pieces.mkdir(parents=True)
    joined, sources = [], []
    for name, segments in (("hook", [[0, 1]]), ("body", [[1, 2], [2, 4]])):
        source = dict(fuente="take.wav", transcripcion_fuente="take.words.json", segmentos=segments)
        sources.append(source)
        joined.append(dict(video=f"pieces/v1/{name}.mp4", lista=f"pieces/v1/{name}.cuts.json"))
        for folder, prefix in ((pieces, "../../"), (cuts, "../")):
            manifest = dict(source, fuente=prefix+"take.wav", transcripcion_fuente=prefix+"take.words.json")
            (folder / f"{name}.cuts.json").write_text(json.dumps(manifest))
    pauses = cuts / "body.pauses.json"
    final = reel.with_suffix(".cuts.json")
    for data in (dict(sources[0], segmentos=[[0, 1], [1, 2], [2, 4]]),
                 dict(piezas=[dict(sources[0], duracion=1), dict(sources[1], duracion=3)])):
        final.write_text(json.dumps(dict(data, piezas_unidas=joined)))
        for decision, expected in (("keep", [1.]), ("shorten", [1., 2.])):
            pauses.write_text(json.dumps({"pauses": [dict(kind="emphasis", start=1.9, end=2.1,
                                                           mark={"decision": decision})]}))
            assert [time for time, _ in measure_continuity(reel, 4, 25)] == expected


def test_studio_processing_keeps_intentional_pauses_from_the_matching_cut(tmp_path):
    from reel_contracts import SOUND_SCHEMA, video_digest
    from studio_audio import prepare_voice

    cut = tmp_path / "cuts" / "take_cut.mp4"
    reel = tmp_path / "v1" / "reel_v1.mp4"
    cut.parent.mkdir()
    reel.parent.mkdir()
    _tone(cut, rest=.25)
    raw = tmp_path / "take.wav"
    raw.write_bytes(cut.read_bytes())
    (tmp_path / "project.txt").write_text(f"voz: real | {video_digest(raw)}\n")
    reel.write_bytes(b"Never measure pauses from the mix")
    for media in (cut, reel):
        media.with_suffix(".cuts.json").write_text(json.dumps({
            "fuente": "../take.wav", "transcripcion_fuente": "../take.words.json",
            "segmentos": [[0, 1], [2, 5]]}))
        media.with_suffix(".words.json").write_text(json.dumps([dict(word="otra", start=.6, end=.96)]))
    prepared = prepare_voice(cut, reel, cut.with_suffix(".words.json"))
    reel.with_suffix(".sound.json").write_text(json.dumps({
        "schema": SOUND_SCHEMA, "video_sha256": video_digest(reel),
        "speech_overlaps": [], **prepared.record()}))
    pauses = cut.with_suffix(".pauses.json")
    for choice, expected in (("shorten", [1.]), ("keep", [])):
        pauses.write_text(json.dumps({"pauses": [dict(kind="emphasis", start=.95, end=2.05,
                                                      mark={"decision": choice})]}))
        assert [time for time, _ in measure_continuity(reel, 4, 25)] == expected
