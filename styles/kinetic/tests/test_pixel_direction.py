"""Exercise the real editorial planner, animation, layout checks and peak-normalized mixer."""
from pathlib import Path
import pickle
import subprocess
import sys

import numpy as np
from PIL import Image
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kinetic_paths  # noqa: F401
from auto_plan import build_job_plan
from composition import check_split_layout
from constants import CANVAS_SIZE, FRAMES_PER_SECOND
from editorial.plan import build_plan
from pixel_audio import MOTIFS, PixelSound, gesture
from pixel_direction import CONCEPTS, ConceptStage
from reel_contracts import KINETIC_SOUND_GAP_SECONDS
from render import _compose, _prepare_cutaways, _scene_at
from safe_layout import SAFE_BOTTOM, SAFE_LEFT, SAFE_RIGHT, SAFE_TOP
from scenes import FrameContext
from sound import SAMPLE_RATE, build_soundtrack, effect_start_sample, envelope_peak_seconds
from text_layers import WordBlock
from video_io import FFMPEG


def _plan(folder, phrase="Dinero en efectivo.", *, identity="pixel", cues=(), demonstration=False,
          preferences=None, hook=None, words_file=None):
    words = [dict(word=word, start=index*.5, end=index*.5+.42) for index, word in enumerate(
        ("Una idea para entender esto con calma ahora. " + phrase + " Otra cosa distinta acá.").split())]
    duration = words[-1]["end"]+.5
    job = dict(input=str(folder/"input.mp4"), output=str(folder/"v1/reel.mp4"), hook=hook or ["Una idea"],
               editorial={**(preferences or {}), "cues":list(cues)})
    if words_file:
        job["words"] = str(words_file)
    if identity:
        job["editorial"]["identity"] = identity
    if demonstration:
        asset = folder/"demo.png"
        Image.new("RGBA", (800, 500), "purple").save(asset)
        job["b_roll"] = [dict(path=str(asset), start=4, end=6)]
    track = np.tile([540., 850.], (int(duration*FRAMES_PER_SECOND), 1))
    plan = build_job_plan(job, words, build_plan(words, duration, job), duration, [], track, 122, folder)
    plan.eye_span_in_use = 122
    _prepare_cutaways(plan, len(track))
    return plan, track


def test_pixel_requires_opt_in_and_respects_demonstrations_and_rest(tmp_path):
    plain, _ = _plan(tmp_path, identity=None)
    assert not any(isinstance(scene, ConceptStage) for scene in plain.scenes)
    assert all(not isinstance(sound, PixelSound) for sound in plain.sound_events)
    demo, _ = _plan(tmp_path, demonstration=True)
    assert _scene_at(demo.scenes, 5).path.name == "demo.png"
    for phrase, cues in [("No existe problema.", []), ("Solo una idea.", []),
                         ("Dinero en efectivo.", [dict(word_index=8, intent="rest")])]:
        plan, _ = _plan(tmp_path, phrase, cues=cues)
        assert not any(isinstance(scene, ConceptStage) for scene in plan.scenes)
        if cues:
            assert not any(4 <= event.time < 5.5 for event in plan.sound_events)


def test_animation_and_spacing_survive_worker_transfer_and_layout_preflight(tmp_path):
    plan, track = _plan(tmp_path, "Cobrar en efectivo.", cues=[dict(word_index=8, intent="focus")])
    plan = pickle.loads(pickle.dumps(plan))
    stage = _scene_at(plan.scenes, 4.5)
    assert stage.concept == "income"
    assert stage.actors[0].drawing_at(5.4)[0] == "wallet_cash"
    check_split_layout(plan, len(track), track, _scene_at)
    times = [event.time for event in plan.sound_events]
    assert 4. in times and all(right-left >= KINETIC_SOUND_GAP_SECONDS for left, right in zip(times, times[1:]))
    assert next(event for event in plan.sound_events if event.time == 4).motif == "discovery"
    footage = Image.new("RGB", CANVAS_SIZE, "lime")
    images = [_compose(plan, FrameContext(time, footage, None, (540, 850), eye_span=122))
              for time in (4.45, 5.4)]
    assert not np.array_equal(images[0][400:950], images[1][400:950])
    caption = next(block for block in plan.text_blocks if isinstance(block, WordBlock)
                   and block.is_visible(block.moment_at(4.5)))
    caption.translate(0, -610)
    with pytest.raises(ValueError, match="invade"):
        check_split_layout(plan, len(track), track, _scene_at)


@pytest.mark.parametrize("key", list(CONCEPTS))
def test_illustrations_are_large_and_stay_safe_on_every_frame(key):
    stage = ConceptStage(key, 0, 1.8)
    boxes = [part.box for frame in range(45) for part in stage.layout_parts(frame / FRAMES_PER_SECOND)]
    assert max(max(right-left, bottom-top) for left, top, right, bottom in boxes) >= 250
    for left, top, right, bottom in boxes:
        assert SAFE_LEFT <= left < right <= SAFE_RIGHT and SAFE_TOP <= top < bottom <= SAFE_BOTTOM
    assert len(set(boxes)) > 1


def test_each_motif_keeps_its_own_peak_and_sits_below_the_voice(tmp_path):
    source = tmp_path/"speech.wav"
    subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "sine=frequency=320:duration=12", source], check=True)
    events = [gesture(1+index*1.8, name) for index, name in enumerate(MOTIFS)]
    raw = [event.synthesize(index) for index, event in enumerate(events)]
    assert len({waveform.tobytes() for waveform in raw}) == len(events)
    for event, waveform in zip(events, raw):
        peak = effect_start_sample(event, waveform)/SAMPLE_RATE + envelope_peak_seconds(waveform)
        assert abs(peak-event.time) < 2/SAMPLE_RATE
    report = build_soundtrack(str(source), events, str(tmp_path/"mix.wav"))
    assert all(abs(effect.above_voice_db + 12) < .5 for effect in report.effects)


@pytest.mark.parametrize("phrase", ["Pagar plata.", "Pagar menos.", "El pago.", "Plata para pagar."])
def test_spending_is_not_an_income_animation(tmp_path, phrase):
    plan, _ = _plan(tmp_path, phrase)
    stage = next(scene for scene in plan.scenes if isinstance(scene, ConceptStage))
    actor, = stage.actors
    assert actor.kind == "wallet_cash" and actor.changes[0][1] == "wallet"


@pytest.mark.parametrize("term", ["multa", "acta", "reclamo", "escrito", "descargo"])
def test_adjacent_rest_phrases_preserve_document_beats(tmp_path, term):
    cues = [dict(word_index=index, intent=intent, automatic=True, strength=.6) for index, intent in
            [(6, "rest"), (8, "focus"), (11, "rest")]]
    plan, _ = _plan(tmp_path, f"{term} de hoy.", cues=cues)
    stage, = [scene for scene in plan.scenes if isinstance(scene, ConceptStage)]
    assert stage.start == 4 and stage.end == 5.5
    assert stage.actors[0].changes[0][1] == "contract_blank"
    assert [sound.time for sound in plan.sound_events] == [4.]


def test_checking_sources_is_not_a_confirmation_or_a_decorative_fountain(tmp_path):
    plan, _ = _plan(tmp_path, phrase="Buscá la fuente oficial de la cita.")
    assert [scene.concept for scene in plan.scenes if isinstance(scene, ConceptStage)] == ["research"]
    other, _ = _plan(tmp_path, phrase="Una fuente en la plaza.")
    assert not any(isinstance(scene, ConceptStage) for scene in other.scenes)


def test_a_late_accent_uses_the_first_matching_object_before_a_rest(tmp_path):
    cues = [{"word_index": 13, "intent": "focus"}, {"word_index": 18, "intent": "rest"}]
    plan, _ = _plan(tmp_path, "La ley indica consultar la fuente oficial.", cues=cues)
    stages = [scene for scene in plan.scenes if isinstance(scene, ConceptStage)]
    assert [(stage.concept, stage.start) for stage in stages] == [("research", 4.5)]
    assert stages[0].end <= 7.5


def test_pixel_preference_from_the_profile_can_be_overridden_for_the_piece(tmp_path):
    inherited, _ = _plan(tmp_path, identity=None, preferences={"profile": {"identity": "pixel"}})
    standard, _ = _plan(tmp_path, identity="classic", preferences={"profile": {"identity": "pixel"}})
    assert any(isinstance(scene, ConceptStage) for scene in inherited.scenes)
    assert not any(isinstance(scene, ConceptStage) for scene in standard.scenes)


def test_preflight_reads_the_approved_transcript_and_the_actual_opening(tmp_path):
    import json
    from render import review_plan

    (tmp_path / "project.txt").write_text("estilo: kinetic", encoding="utf-8")
    (tmp_path / "audience.json").write_text(json.dumps({"jargon": {"crm": "agenda", "turno": "cita"}}))
    custom = tmp_path / "approved.words.json"
    custom.write_text(json.dumps([{"word": "Turno", "start": .2, "end": .6}]))
    plan, _ = _plan(tmp_path, hook=["Tu CRM"], words_file=custom)
    issues = review_plan(plan)
    assert any(item["time"] == 0 and "agenda" in item["advice"] for item in issues)
    assert any(item["time"] == .2 and "cita" in item["advice"] for item in issues)


@pytest.mark.parametrize("start, end", [(0., 1.8), (2.021, 3.523)])
def test_art_finishes_its_exit_before_the_last_frame(start, end):
    stage = ConceptStage("payment", start, end)
    last = (np.ceil(end * FRAMES_PER_SECOND) - 1) / FRAMES_PER_SECOND
    assert stage.layout_parts(end - .21)
    assert not stage.layout_parts(last)
