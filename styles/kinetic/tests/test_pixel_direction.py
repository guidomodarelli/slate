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
from frame_composer import scene_at
from render import _compose, _prepare_cutaways
from safe_layout import SAFE_BOTTOM, SAFE_LEFT, SAFE_RIGHT, SAFE_TOP
from scenes import FrameContext
from sound import SAMPLE_RATE, build_soundtrack, effect_start_sample, envelope_peak_seconds
from text_layers import WordBlock
from video_io import FFMPEG


def _plan(folder, phrase="Dinero en efectivo.", *, identity="pixel", cues=(), demonstration=False,
          preferences=None, hook=None, words_file=None, drawing=None):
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
    if drawing:
        asset = folder/f"{drawing}.png"
        Image.new("RGBA", (80, 80), "purple").save(asset)
        job["b_roll"] = [dict(path=str(asset), start=.6, end=2)]
        job["inserts"] = [dict(id=drawing, start=.6, end=2)]
    track = np.tile([540., 850.], (int(duration*FRAMES_PER_SECOND), 1))
    plan = build_job_plan(job, words, build_plan(words, duration, job), duration, [], track, 122, folder)
    plan.eye_span_in_use = 122
    _prepare_cutaways(plan, len(track))
    return plan, track


def test_an_idea_never_repeats_a_drawing_the_director_already_showed(tmp_path):
    def stages(shown):
        plan, _ = _plan(tmp_path, "Perdés tiempo.", drawing=shown)
        return [scene.layout_scene for scene in plan.scenes if isinstance(scene, ConceptStage)]

    assert stages("agenda") == ["alarm_clock"]
    assert stages("alarm_clock") == [], (
        "ERROR: el reloj aparece dos veces. POR QUÉ: la segunda vez tiene que ser otra cosa (chequeo «Escenas»). "
        "CÓMO: revisá en pixel_direction.py qué dibujos ya usó el director.")


def test_pixel_requires_opt_in_and_respects_demonstrations_and_rest(tmp_path):
    plain, _ = _plan(tmp_path, identity=None)
    assert plain.duck_effects
    assert not any(isinstance(scene, ConceptStage) for scene in plain.scenes)
    assert all(not isinstance(sound, PixelSound) for sound in plain.sound_events)
    demo, _ = _plan(tmp_path, demonstration=True)
    assert scene_at(demo.scenes, 5).path.name == "demo.png"
    for phrase, cues in [("No existe problema.", []), ("Solo una idea.", []),
                         ("Dinero en efectivo.", [dict(word_index=8, intent="rest")])]:
        plan, _ = _plan(tmp_path, phrase, cues=cues)
        assert not any(isinstance(scene, ConceptStage) for scene in plan.scenes)
        if cues:
            assert not any(4 <= event.time < 5.5 for event in plan.sound_events)


def test_animation_and_spacing_survive_worker_transfer_and_layout_preflight(tmp_path):
    plan, track = _plan(tmp_path, "Cobrar en efectivo.", cues=[dict(word_index=8, intent="focus")])
    plan = pickle.loads(pickle.dumps(plan))
    assert plan.duck_effects
    stage = scene_at(plan.scenes, 4.5)
    assert stage.concept == "income"
    assert stage.actors[0].drawing_at(5.4)[0] == "wallet_cash"
    check_split_layout(plan, len(track), track, scene_at)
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
        check_split_layout(plan, len(track), track, scene_at)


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
    if term == "multa":
        assert _artwork(plan) == ("traffic_ticket",)
    else:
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
    assert [(stage.concept, round(stage.start, 2)) for stage in stages] == [("research", 4.46)]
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


def _artwork(plan):
    stage, = [scene for scene in plan.scenes if isinstance(scene, ConceptStage)]
    actor, = stage.actors
    return (actor.kind, *(name for _, name in actor.changes))


@pytest.mark.parametrize("phrase", ["Un ejemplo de IA.", "La inteligencia artificial.", "La I.A. responde."])
def test_illustrate_ai_as_a_conversation_without_lending_the_mascot(tmp_path, phrase):
    for profile, artwork in [("Guido", ("robot_head", "robot_reply")),
                             ("multitas", ("dialogue", "dialogue_reply")), ("otra", ("dialogue", "dialogue_reply"))]:
        (tmp_path / "project.txt").write_text(f"para: {profile}\nestilo: kinetic\n")
        plan, _ = _plan(tmp_path, phrase)
        assert _artwork(plan) == artwork
    (tmp_path / "project.txt").write_text("para: guido")
    (tmp_path / "symbols.json").write_text('{"ai":"dialogue"}')
    assert _artwork(_plan(tmp_path, phrase)[0]) == ("dialogue", "dialogue_reply")
    (tmp_path / "symbols.json").write_text('{"ai":"processor"}')
    with pytest.raises(ValueError, match="symbols.json"):
        _plan(tmp_path, phrase)


@pytest.mark.parametrize("phrase", ["Sin sumar horas de trabajo.", "Con las mismas horas.",
                                    "Sin trabajar más.", "Sin agregar más horas.", "Sin alargar la jornada."])
def test_the_clock_does_not_move_as_tasks_get_done(tmp_path, phrase):
    plan, _ = _plan(tmp_path, phrase)
    names = _artwork(plan)
    assert names == ("tasks_open", "tasks_first", "tasks_next", "tasks_done")
    stage = next(scene for scene in plan.scenes if isinstance(scene, ConceptStage))
    actor, = stage.actors
    assert not actor.bob
    assert actor.changes[-1][0] + actor.morph_seconds < actor.leave
    from pixel_props import make_prop
    sprites = [make_prop(name, 3) for name in names]
    assert len({sprite.crop((56, 38, 114, 96)).tobytes() for sprite in sprites}) == 1
    assert len({sprite.crop((14, 27, 37, 85)).tobytes() for sprite in sprites}) == 4


@pytest.mark.parametrize("phrase, first", [
    ("Un engranaje.", "gear"), ("El procesador de la PC.", "processor"),
    ("El procesador para una PC.", "processor"), ("La CPU para juegos.", "processor"),
    ("Organizá el trabajo.", "tasks_pending"), ("Sumar horas de trabajo.", "alarm_clock"),
    ("La multa de tránsito.", "traffic_ticket"), ("El PDF.", "pdf_file"),
    ("Un documento.", "review_page"), ("Ya quedó verificado.", "review_page"),
])
def test_literal_object_precedes_a_technical_metaphor(tmp_path, phrase, first):
    plan, _ = _plan(tmp_path, phrase)
    assert _artwork(plan)[0] == first


def test_visual_lead_fits_the_available_pause_and_keeps_the_audio_on_the_word(tmp_path):
    plan, _ = _plan(tmp_path, "Dinero en efectivo.", cues=[dict(word_index=8, intent="focus")])
    stage = next(scene for scene in plan.scenes if isinstance(scene, ConceptStage))
    assert 3.92 <= stage.start < 4
    assert 4 in [sound.time for sound in plan.sound_events]
    assert stage.layout_parts(4)


def test_verification_has_one_short_sound_on_the_drawing_and_no_early_ding(tmp_path):
    plan, _ = _plan(tmp_path, "Dejalo verificado.", cues=[dict(word_index=9, intent="result")])
    stage = next(scene for scene in plan.scenes if isinstance(scene, ConceptStage))
    actor, = stage.actors
    assert _artwork(plan) == ("review_page", "report_checked")
    accent, = [event for event in plan.sound_events if stage.start <= event.time < stage.end]
    assert accent.motif == "verification"
    assert actor.changes[0][0] <= accent.time <= actor.changes[0][0] + actor.morph_seconds
    assert len(accent.synthesize(0)) / SAMPLE_RATE < .14


def test_verification_of_a_document_outweighs_its_generic_noun(tmp_path):
    plan, _ = _plan(tmp_path, "El documento quedó verificado.")
    assert _artwork(plan) == ("review_page", "report_checked")
    for phrase in ("El documento no quedó verificado.", "¿El documento quedó verificado?"):
        plan, _ = _plan(tmp_path, phrase)
        assert _artwork(plan) == ("review_page",)
        assert not any(event.motif == "verification" for event in plan.sound_events)


def test_final_layout_reports_the_visible_pixel_sequence_to_the_reviewer(tmp_path):
    from layout_record import LayoutRecorder
    from layout_checks import load_layout, check_graphic_scenes
    from results import WARNING

    plan, _ = _plan(tmp_path, "Documento verificado.")
    (tmp_path / "v1").mkdir(exist_ok=True)
    stage = next(scene for scene in plan.scenes if isinstance(scene, ConceptStage))
    frame = Image.new("RGB", CANVAS_SIZE, "gray")
    first = int(np.ceil((stage.start + .1) * FRAMES_PER_SECOND))
    with LayoutRecorder(CANVAS_SIZE, FRAMES_PER_SECOND) as recorder:
        for index in range(first, first+12):
            recorder.begin_frame(index)
            _compose(plan, FrameContext(index / FRAMES_PER_SECOND, frame, None, (540, 850), eye_span=122), recorder)
        layout = load_layout(recorder.write(plan.output_path, first+12))
    report = check_graphic_scenes(layout)
    assert report.status == WARNING and "review_page → report_checked" in report.detail


@pytest.mark.parametrize("phrase", ["¿Sin sumar horas de trabajo?", "Quizás con las mismas horas.",
                                    "Si trabajás las mismas horas.", "No pudimos hacerlo sin sumar horas."])
def test_conditional_or_denied_progress_cannot_complete_a_task(tmp_path, phrase):
    plan, _ = _plan(tmp_path, phrase)
    assert "tasks_done" not in _artwork(plan)


@pytest.mark.parametrize("phrase", [
    "El documento debe ser verificado.", "El documento puede ser revisado.",
    "El documento espera ser aprobado.", "Falta que el documento sea revisado.",
    "El documento sería correcto.", "Buscamos una solución.", "Ojalá quede verificado.",
])
def test_a_requested_or_possible_result_is_not_a_confirmation(tmp_path, phrase):
    plan, _ = _plan(tmp_path, phrase)
    assert all(scene.concept != "result" for scene in plan.scenes if isinstance(scene, ConceptStage))
    assert not any(event.motif == "verification" for event in plan.sound_events)


@pytest.mark.parametrize("phrase", [
    "El mecanismo de pago.", "Un mecanismo de defensa.", "Procesador de texto.",
    "El procesador de alimentos.", "El procesador para alimentos.", "Procesadores para textos.",
    "Con las mismas horas de sueño.", "Sin trabajar más lento.",
])
def test_a_shared_word_is_not_literally_a_machine_or_completed_work(tmp_path, phrase):
    plan, _ = _plan(tmp_path, phrase)
    assert not any(scene.concept in {"mechanism", "hardware", "same_hours"}
                   for scene in plan.scenes if isinstance(scene, ConceptStage))


def test_repeated_artwork_counts_as_one_scene_even_when_the_noun_changes(tmp_path):
    plan, _ = _plan(tmp_path, "Leé el documento con cuidado y atención. Después compará los resultados.")
    assert _artwork(plan) == ("review_page",)


def test_later_anchor_keeps_the_whole_idea_when_the_previous_illustration_needs_room(tmp_path):
    (tmp_path / "project.txt").write_text("para: guido\nestilo: kinetic\n")
    plan, _ = _plan(tmp_path, "IA. Ahora mirá cómo queda. Sin sumar horas de trabajo. El documento quedó verificado.")
    stages = [scene for scene in plan.scenes if isinstance(scene, ConceptStage)]
    assert [stage.concept for stage in stages] == ["ai", "same_hours", "result"]
    assert stages[1].actors[0].changes[-1][1] == "tasks_done"
    assert stages[1].start - stages[0].end >= .8


def test_a_later_time_reference_after_the_expression_uses_its_own_illustration(tmp_path):
    plan, _ = _plan(tmp_path, "IA. Sin sumar horas, en dos minutos lo tenés.")
    assert [scene.concept for scene in plan.scenes if isinstance(scene, ConceptStage)] == ["ai", "time"]


@pytest.mark.parametrize("text,intent,artwork", [
    ("El documento quedó verificado.", "result", ("review_page", "report_checked")),
    ("Un ejemplo de IA.", "focus", ("robot_head", "robot_reply")),
])
def test_reveal_matches_the_last_word_before_a_protected_rest(tmp_path, text, intent, artwork):
    (tmp_path / "project.txt").write_text("para: guido\nestilo: kinetic\n")
    cues = [dict(word_index=11, intent=intent), dict(word_index=12, intent="rest")]
    plan, track = _plan(tmp_path, text, cues=cues)
    assert _artwork(plan) == artwork
    stage, = [scene for scene in plan.scenes if isinstance(scene, ConceptStage)]
    actor, = stage.actors
    assert 4.42 <= stage.start <= 4.5 and stage.end == 6
    assert actor.drawing_at(5.4)[0] == artwork[0]
    assert actor.drawing_at(5.7)[:2] == (artwork[1], None)
    assert not stage.layout_parts(5.96)
    check_split_layout(plan, len(track), track, scene_at)
    accent, = [sound for sound in plan.sound_events if stage.start <= sound.time < stage.end]
    assert 5.46 <= accent.time <= 5.6


@pytest.mark.parametrize("text", ["Con IA.", "Sin sumar horas de trabajo.", "El documento quedó verificado."])
def test_kinetic_style_and_director_keep_a_personal_still_out_of_an_animated_phrase(text):
    from director.animations import reserve_animations
    from director.drafts import context_for

    context = context_for(kinetic_paths.REPO_FOLDER, style="kinetic", orientation="vertical")
    words = [dict(word=word, start=index*.5, end=index*.5+.42) for index, word in enumerate(text.split())]
    image = dict(id="page", start=0, end=1)
    plan = {"inserts": [image], "decisions": []}
    reserve_animations(plan, words, context["animation_terms"]["pixel"], {"page"})
    assert plan["inserts"] == []
    assert plan["decisions"] == [{**image, "verdict": "reserved_animation"}]
