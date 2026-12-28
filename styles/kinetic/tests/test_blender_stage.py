"""Exercise actual preflight, frame composition and the per-profile model inventory on an isolated project."""
import hashlib
import json
import os
from pathlib import Path
import sys

from PIL import Image
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import kinetic_paths  # noqa: F401
from blender_library import check_shots
from blender_stage import BlenderShot, check_blender_plan
from constants import CANVAS_SIZE, FRAMES_PER_SECOND
from direction_guard import Direction
from layout_record import LayoutRecorder
from render import ReelPlan, _compose, render, render_stills, review_plan
from scenes import FrameContext

SHOT = "saludo | B3"
SECOND_SHOT = "despedida | B3"


def _digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _project(root, *, approved=True):
    destination = root / "3 Edited" / "ejemplo" / "v1"
    destination.mkdir(parents=True)
    video = destination / "reel_v1.mp4"
    (destination / "project.txt").write_text(f"para: guido\nestilo: kinetic\nblender: {SHOT}\n")
    library = root / "assets" / "guido" / "recursos"
    library.mkdir(parents=True)
    # File integrity is checked without executing the contents of a project file.
    model = library / "figura.blend"
    model.write_bytes(b"modelo de prueba")
    preview = library / "vista.png"
    Image.new("RGB", (64, 64), "navy").save(preview)
    entry = {"model": model.name, "preview": preview.name, "sha256": _digest(model),
             "preview_sha256": _digest(preview), "category": "Robot",
             "status": "aprobado" if approved else "propuesta", "approval": "Elijo el modelo B3"}
    (library / "catalogo.json").write_text(json.dumps({"profile": "guido", "assets": {"B3": entry}}))
    frames = destination / "escena"
    frames.mkdir()
    for index in (1, 2):
        image = Image.new("RGBA", CANVAS_SIZE)
        image.paste("red", (180 + index, 500, 620, 900))
        image.save(frames / f"{index:04}.png")
    shot = BlenderShot(.04, .12, SHOT, frames, "robotito")
    plan = ReelPlan("", str(video), [shot], [], None, (0, (540, 840)), defocus_intro=False, silent_text=True)
    return plan, library


def test_declared_demonstration_needs_a_named_active_shot_before_composition(tmp_path):
    plan, _ = _project(tmp_path)
    project = Path(plan.output_path).parent / "project.txt"
    original = project.read_text()
    for entry in ("ausente | El personaje corta dos tomas", "saludo | OK", "saludo",
                  "saludo | Une las tomas\ndemostracion: saludo | Borra un error"):
        project.write_text(original + f"demostracion: {entry}\n")
        with pytest.raises(ValueError, match="demostración"):
            check_blender_plan(plan)
    project.write_text(original + "demostracion: saludo | La mano suelta el sobre\n")
    check_blender_plan(plan)
    folder = plan.scenes[0].folder
    (folder / "0002.png").write_bytes((folder / "0001.png").read_bytes())
    with pytest.raises(ValueError, match="demostración.*saludo.*inmóvil"):
        check_blender_plan(plan)


def test_preflight_compares_the_selected_voice_with_the_last_app_frame_before_drawing(tmp_path):
    from text_layers import WordBlock, WordSpec, build_stack

    approved = tmp_path / "approved.words.json"
    words = "por WhatsApp. Con tus cuentas conectadas".split()
    approved.write_text(json.dumps([{"word": word, "start": index * .24, "end": index * .24 + .23}
                                    for index, word in enumerate(words)]))
    logo = BlenderShot(0, 1.16, "contacto | W1", tmp_path, "WhatsApp")
    text = WordBlock(build_stack([[WordSpec("WhatsApp", 0)]], 60), (0, 0), .72, exit_style="cut", lead_seconds=.24)
    plan = ReelPlan(str(tmp_path / "cut.mp4"), str(tmp_path / "reel.mp4"), [logo], [text], None, None,
                    transcript_path=str(approved))

    def changes():
        return [issue for issue in review_plan(plan) if issue["code"] == "story.channel-overlap"]

    issue, = changes()
    assert issue["time"] == .48 and "1.16" in issue["advice"]
    logo.end = .48
    assert not changes()
    text.lead_seconds = 0
    assert len(changes()) == 1
    plan.silent_text = True
    assert not changes()


def test_preflight_respects_the_cut_on_an_exact_frame_and_checks_exit_animation(tmp_path):
    from text_layers import WordBlock, WordSpec, build_stack

    transcript = tmp_path / "cut.words.json"
    transcript.write_text(json.dumps([{"word": word, "start": start, "end": start + .1} for word, start in
                                      zip("vía Telegram. Con cuentas conectadas".split(), (0, .14, .28, .47, .79))]))
    text = WordBlock(build_stack([[WordSpec("Telegram", 0)]], 60), (0, 0), .28, lead_seconds=0, exit_style="cut")
    plan = ReelPlan(str(tmp_path / "cut.mp4"), str(tmp_path / "reel.mp4"), [], [text], None, None)
    assert not review_plan(plan)
    text.exit_style = "drop"
    issue, = review_plan(plan)
    assert issue["code"] == "story.channel-overlap" and issue["time"] == .28


def test_preflight_questions_the_spoken_action_independently_of_the_storyboard(tmp_path):
    approved = tmp_path / "voice.words.json"
    plan = ReelPlan(str(tmp_path / "cut.mp4"), str(tmp_path / "reel.mp4"), [], [], None, None,
                    transcript_path=str(approved))

    def actions(phrase):
        approved.write_text(json.dumps([{"word": word, "start": index * .25, "end": index * .25 + .23}
                                        for index, word in enumerate(phrase.split())]))
        return [issue for issue in review_plan(plan) if issue["code"] == "story.exchange"]

    issue, = actions("Por ejemplo, alguien te pregunta en persona.")
    assert issue["time"] == 1. and "en persona" in issue["advice"]
    assert len(actions("Me piden un presupuesto y les entrego el cálculo.")) == 2
    assert len(actions("Pueden mandarte los datos por mensaje.")) == 1
    assert len(actions("Vos lo asesorás.")) == 1
    assert not actions("Una pregunta en pantalla. Preguntate si te sirve.")
    assert not actions("Ella me mira. Preguntan en la sala.")
    assert not actions("Esto te permite guardar una copia en persona.")
    assert not actions("Te. Piden un turno.")
    assert not actions("Me pregunto si te preguntás lo mismo.")
    assert len(actions("Me hacen una pregunta en el taller.")) == 1
    plan.silent_text = True
    assert not actions("¿Te preguntan por precios?")


def test_exchange_keeps_the_recipient_when_the_object_or_the_channel_changes(tmp_path):
    transcript = tmp_path / "consulta.words.json"
    plan = ReelPlan(str(tmp_path / "corte.mp4"), str(tmp_path / "reel.mp4"), [], [], None, None,
                    transcript_path=str(transcript))

    def cues(text):
        transcript.write_text(json.dumps([{"word": word, "start": index * .3, "end": index * .3 + .25}
                                          for index, word in enumerate(text.split())]))
        return [item for item in review_plan(plan) if item["code"] == "story.exchange"]

    for phrase in ("Me lo piden en el local.", "Te la hacen llegar. Te lo preguntan en persona.",
                   "Les hacés una consulta por teléfono.", "Ella pregunta en persona."):
        cue, = cues(phrase)
        assert phrase.split()[round(cue["time"] / .3)] in {"piden", "preguntan", "hacés", "pregunta"}
    for phrase in ("Me lo pregunto al despertar.", "Te lo preguntás cada viernes.",
                   "Una pregunta en persona.", "La consulta en persona.", "Les hacés una copia.",
                   "Me lo. Piden turno.", "Pregunta en otra oficina.", "La pregunta. En persona es distinto."):
        assert not cues(phrase)


def test_preflight_flags_a_rushed_blender_shot_without_needing_its_renders(tmp_path):
    contact = BlenderShot(33.04, 33.80, "contacto | W1", tmp_path, "WhatsApp")
    plan = ReelPlan(str(tmp_path / "cut.mp4"), str(tmp_path / "reel.mp4"), [contact], [], None, None)
    issue, = review_plan(plan)
    assert issue["code"] == "graphics.short-shot" and issue["time"] == 33.04
    assert "contacto" in issue["advice"] and "0.76" in issue["advice"]
    contact.start = 32.80
    assert not review_plan(plan)


def test_a_stretched_exit_is_reported_on_the_plate_before_the_render(tmp_path, capsys):
    import numpy as np
    plan, _ = _project(tmp_path)
    folder = plan.scenes[0].folder
    plan.scenes[0] = BlenderShot(.04, .36, SHOT, folder, "robotito")
    rows = np.arange(480)
    for index in range(1, 9):
        light = 15 + 186 * np.exp(-((rows - (80 + 9 * index)) / 22) ** 2)
        image = np.full((480, 270), 15, dtype=np.uint8)
        image[:, -12:] = light[:, None]
        Image.fromarray(image).convert("RGBA").resize(CANVAS_SIZE).save(folder / f"{index:04}.png")
    plan.scenes[0].check_files()  # A preview may already have loaded this plate.
    check_blender_plan(plan)
    output = capsys.readouterr().out
    assert "estirado" in output and "0.08" in output and "saludo" in output


def test_a_defocused_studio_light_is_not_a_repeated_edge_or_a_cut(tmp_path):
    import numpy as np
    plan, _ = _project(tmp_path)
    folder = plan.scenes[0].folder
    shot = BlenderShot(.04, .36, SHOT, folder, "robotito")
    rows, columns = np.indices((480, 270))
    for index in range(1, 9):
        image = 15 + (columns * .8) % 48 + 186 * np.exp(-((rows - (80 + 9 * index)) / 22) ** 2)
        Image.fromarray(image.astype("uint8")).convert("RGBA").resize(CANVAS_SIZE).save(folder / f"{index:04}.png")
    shot.check_files()
    assert not shot.inspect_edges()


def test_approved_model_keeps_the_native_stage_budget_and_traces_only_composited_frames(tmp_path):
    plan, _ = _project(tmp_path)
    check_blender_plan(plan)
    assert Direction.measure(plan).stages == 1
    with LayoutRecorder(CANVAS_SIZE, FRAMES_PER_SECOND) as recorder:
        for index in (1, 2):
            recorder.begin_frame(index)
            context = FrameContext(index / FRAMES_PER_SECOND, Image.new("RGB", CANVAS_SIZE, "navy"), None, (540, 840))
            frame = _compose(plan, context, recorder)
            assert tuple(frame[600, 180 + index]) == (255, 0, 0)
            assert tuple(frame[600, 179 + index]) != (255, 0, 0)
        record = recorder.as_dict(3)
    assert record["blender_frames"] == {SHOT: [1, 2]}
    part, = [element for element in record["elements"] if element["label"] == "robotito"]
    assert part["scene"] == "saludo"


def test_both_render_paths_stop_before_opening_the_take_for_a_proposal(tmp_path):
    plan, _ = _project(tmp_path, approved=False)
    with pytest.raises(ValueError, match="B3 no tiene aprobación"):
        render(plan)
    with pytest.raises(ValueError, match="B3 no tiene aprobación"):
        render_stills(plan, [.04], tmp_path / "propuesta")
    assert not Path(plan.output_path).exists()


@pytest.mark.parametrize("split", [False, True])
def test_replacing_a_frame_refreshes_both_the_segment_and_its_preview(tmp_path, split):
    import render_cache
    import segments
    from frame_composer import segment_job
    from split_stage import SplitStage

    plan, _ = _project(tmp_path)
    shot, = plan.scenes
    path = shot.folder / "0002.png"

    def replace_frame(color, bounds):
        image = Image.new("RGBA", CANVAS_SIZE)
        image.paste(color, bounds)
        image.save(path, compress_level=0)

    def segment_key():
        check_blender_plan(plan)
        job = segment_job(plan, [(540, 840)] * 3, 1, 3)
        data, files, _ = segments._pack(job)
        return render_cache.key(data, *files)

    replace_frame("red", (182, 500, 620, 900))
    original = path.stat()
    if split:
        plan.scenes = [SplitStage(shot)]
    first = segment_key()
    assert segment_key() == first
    assert shot.split_layer(.08, measure=False)[2].getpixel((0, 0)) == (255, 0, 0, 255)
    replace_frame("blue", (30, 200, 950, 1200))
    os.utime(path, ns=(original.st_atime_ns, original.st_mtime_ns))
    assert path.stat().st_size == original.st_size
    assert segment_key() != first
    _, _, image, box = shot.split_layer(.08, measure=False)
    assert image.getpixel((0, 0)) == (0, 0, 255, 255)
    assert box == (30, 200, 950, 1200)
    if split:
        assert plan.scenes[0].layout_parts(.08) == SplitStage(shot).layout_parts(.08)


@pytest.mark.parametrize("file", ["figura.blend", "vista.png"])
def test_a_changed_model_or_preview_needs_a_new_decision(tmp_path, file):
    plan, library = _project(tmp_path)
    (library / file).write_bytes(b"reemplazo")
    with pytest.raises(ValueError, match="otra aprobación"):
        check_blender_plan(plan)


def test_reuse_the_model_after_moving_the_previous_version_out_of_the_workspace(tmp_path):
    """The approved collection is shared. Each edit renders its own shot, including director attempts."""
    plan, library = _project(tmp_path)
    check_blender_plan(plan)
    first_version = Path(plan.output_path).parent
    new_version = first_version.parent / "v2"
    work = new_version / "reel_v2.work"
    job = work / "render-1" / "attempt-1"
    job.mkdir(parents=True)
    plan.output_path = str(job / "reel_v2.mp4")
    (new_version / "project.txt").write_bytes((first_version / "project.txt").read_bytes())

    with pytest.raises(ValueError, match="esta versión"):
        check_blender_plan(plan)

    shot, = plan.scenes
    shot.folder = work / "escenas" / "1-3"
    shot.folder.mkdir(parents=True)
    for index in (1, 2):
        image = Image.new("RGBA", CANVAS_SIZE)
        image.paste("orange", (210 + index, 502, 640, 960))
        image.save(shot.folder / f"{index:04}.png")
    first_version.rename(tmp_path / "archivo")
    check_blender_plan(plan)
    assert (library / "figura.blend").is_file()
    assert shot.split_layer(.04, measure=False)[2].getpixel((0, 0)) == (255, 165, 0, 255)


def test_an_individual_link_cannot_bind_the_shot_to_another_version(tmp_path):
    plan, _ = _project(tmp_path)
    frame = plan.scenes[0].folder / "0002.png"
    outside = tmp_path / "otra-version" / frame.name
    outside.parent.mkdir()
    frame.rename(outside)
    try:
        frame.symlink_to(outside)
    except OSError as error:
        pytest.skip(f"Esta máquina no permite enlaces simbólicos. {error}")
    with pytest.raises(ValueError, match="0002.png"):
        check_blender_plan(plan)


def test_copying_an_identical_take_to_another_folder_keeps_it_a_duplicate(tmp_path):
    from shutil import copytree

    plan, _ = _project(tmp_path)
    first, = plan.scenes
    folder = copytree(first.folder, first.folder.parent / "alternate")
    second = BlenderShot(.12, .2, SECOND_SHOT, folder, "robotito")
    plan.scenes.append(second)
    with (Path(plan.output_path).parent / "project.txt").open("a") as project:
        project.write(f"blender: {SECOND_SHOT}\n")
    with pytest.raises(ValueError, match="misma secuencia"):
        check_blender_plan(plan)

    # An actual new gesture may share the initial pose.
    image = Image.new("RGBA", CANVAS_SIZE)
    image.paste("red", (306, 494, 754, 930))
    image.save(folder / "0002.png")
    check_blender_plan(plan)
    assert second.layout_parts(.16)[0].box == (306, 494, 754, 930)


def test_missing_frames_reused_takes_and_a_renamed_pixel_drawing_are_blocked(tmp_path):
    from overlays import StopwatchSpin
    plan, _ = _project(tmp_path)
    plan.text_blocks.append(StopwatchSpin(.01, .11, center=(800, 600), pixel_size=6))
    with pytest.raises(ValueError, match="ilustración del plan"):
        check_blender_plan(plan)
    plan.text_blocks.clear()
    first, = plan.scenes
    plan.scenes.append(BlenderShot(.12, .2, SECOND_SHOT, first.folder, "robotito"))
    project = Path(plan.output_path).parent / "project.txt"
    with project.open("a") as stream:
        stream.write(f"blender: {SECOND_SHOT}\n")
    with pytest.raises(ValueError, match="misma secuencia"):
        check_blender_plan(plan)
    plan.scenes[-1].folder = first.folder.parent / "otra"
    with pytest.raises(ValueError, match=r"0001.png.*despedida"):
        check_blender_plan(plan)


def test_codes_follow_the_person_not_the_name_of_the_shot(tmp_path):
    plan, library = _project(tmp_path)
    fields = [("para", "guido"), ("blender", SHOT)]
    shots = check_shots(plan.output_path, fields, [SHOT], approval_required=True)
    assert shots.has_robot(SHOT)
    for new, requested, reason in ((SHOT, "saludo | B2", "coincidir"), ("saludo", "saludo", "códigos"),
                                   ("pixel", "pixel", "inválido"), ("saludo | B3,", "saludo | B3,", "inválido")):
        with pytest.raises(ValueError, match=reason):
            check_shots(plan.output_path, [fields[0], ("blender", new)], [requested], approval_required=True)
    with pytest.raises(ValueError, match="repite"):
        check_shots(plan.output_path, fields, [SHOT, SHOT], approval_required=True)
    with pytest.raises(ValueError, match="multitas"):
        check_shots(plan.output_path, [("para", "guido/multitas"), fields[1]], [SHOT], approval_required=False)
    path = library / "catalogo.json"
    catalog = json.loads(path.read_text())
    catalog["profile"] = "guido/multitas"
    path.write_text(json.dumps(catalog))
    with pytest.raises(ValueError, match="identidad"):
        check_blender_plan(plan)


def test_on_grid_start_uses_first_numbered_file_even_when_floating_point_rounds_up(tmp_path):
    plan, _ = _project(tmp_path)
    shot = BlenderShot(.28, .36, SHOT, plan.scenes[0].folder, "robotito")
    shot.check_files()
    assert shot.layout_parts(.28)[0].box == (181, 500, 620, 900)
    assert shot.layout_parts(.32)[0].box == (182, 500, 620, 900)


def test_a_catalog_preview_is_not_a_finished_scene_even_as_a_timed_insert(tmp_path):
    from auto_inserts import InsertScene

    plan, library = _project(tmp_path, approved=False)
    insert = {"start": .04, "end": .12, "id": "robotito", "path": library / "vista.png"}
    plan.scenes = [InsertScene([insert], tmp_path, 0, 1.)]
    (Path(plan.output_path).parent / "project.txt").write_text("para: guido\nestilo: kinetic\n")
    with pytest.raises(ValueError, match="ilustración del plan"):
        check_blender_plan(plan)


def test_a_different_category_cannot_authorize_a_brand(tmp_path):
    plan, _ = _project(tmp_path)
    plan.scenes[0].label = "Instagram"
    with pytest.raises(ValueError, match="Instagram"):
        check_blender_plan(plan)


def test_split_preserves_the_cutout_soft_seam_face_and_actual_model_track(tmp_path):
    from split_stage import GRAPHIC_BOTTOM, SplitStage

    plan, _ = _project(tmp_path)
    plan.scenes = [SplitStage(plan.scenes[0])]
    check_blender_plan(plan)
    assert plan.scenes[0].soft_portrait
    assert Direction.measure(plan).stages == 1
    with LayoutRecorder(CANVAS_SIZE, FRAMES_PER_SECOND) as recorder:
        for index in (1, 2):
            recorder.begin_frame(index)
            context = FrameContext(index / FRAMES_PER_SECOND, Image.new("RGB", CANVAS_SIZE, "white"), None, (540, 840))
            frame = _compose(plan, context, recorder)
            assert 0 < frame[710, 60, 0] < frame[830, 60, 0] < frame[960, 60, 0] < frame[990, 60, 0]
            assert frame[600, 450, 0] > frame[600, 450, 2]
        record = recorder.as_dict(3)
    assert record["blender_frames"] == {SHOT: [1, 2]}
    part, = [element for element in record["elements"] if element["label"] == "robotito"]
    assert part["scene"] == "saludo"
    assert all(box[-1] <= GRAPHIC_BOTTOM for box in part["boxes"])
    assert any(element["kind"] == "face" for element in record["elements"])


@pytest.mark.parametrize("staged", [False, True])
def test_automatic_director_replaces_the_concept_in_place_including_staged_attempts(tmp_path, staged):
    from blender_stage import prepare_automatic_shots
    from pixel_direction import ConceptStage

    plan, _ = _project(tmp_path)
    shot, = plan.scenes
    scene = ConceptStage("ai", .04, 1.64, symbol="robot_chat")
    plan.scenes = [scene]
    delivery = Path(plan.output_path)
    frames = delivery.with_suffix(".work") / "escenas" / "1-41"
    frames.parent.mkdir(parents=True)
    shot.folder.rename(frames)
    for index in range(3, 41):
        (frames / f"{index:04d}.png").write_bytes((frames / "0001.png").read_bytes())
    if staged:
        plan.output_path = str(delivery.with_suffix(".work") / "render-test" / "attempt-1" / delivery.name)
    before = Direction.measure(plan)
    project = delivery.parent / "project.txt"
    chosen = project.read_text()
    project.write_text("para: guido\nestilo: kinetic\n")
    with pytest.raises(ValueError, match="1-41"):
        prepare_automatic_shots(plan)
    assert plan.scenes == [scene]
    project.write_text(chosen)
    prepare_automatic_shots(plan)
    replacement, = plan.scenes
    assert isinstance(replacement, BlenderShot)
    assert replacement.blender_shot == SHOT
    assert replacement.folder == frames
    assert (replacement.start, replacement.end) == (scene.start, scene.end)
    assert Direction.measure(plan) == before
    check_blender_plan(plan)


def test_approval_is_independent_of_the_shared_rhythm_and_music():
    from editorial_lint.direction import reel_preferences, resolve_preferences

    assert reel_preferences([("para", "guido")]).approve_models
    for profile in ("guido/multitas", "ezequiel", "sin-ficha"):
        preferences = reel_preferences([("para", profile)])
        assert preferences.dynamic and preferences.music == "energetic"
        assert not preferences.approve_models
    with pytest.raises(ValueError, match="reels.approve_models"):
        resolve_preferences({}, {"reels": {"approve_models": "sí"}})


def test_a_missing_project_record_cannot_enable_flat_art_in_an_edited_version(tmp_path):
    from overlays import StopwatchSpin

    plan, _ = _project(tmp_path)
    (Path(plan.output_path).parent / "project.txt").write_text("")
    plan.scenes.clear()
    plan.text_blocks.append(StopwatchSpin(.01, .11, center=(800, 600), pixel_size=6))
    with pytest.raises(ValueError, match="ilustración del plan"):
        check_blender_plan(plan)


def test_consecutive_animated_shots_count_as_cuts_without_a_decorative_transition(tmp_path):
    from direction_guard import transition_times
    plan, _ = _project(tmp_path)
    first, = plan.scenes
    second = BlenderShot(first.end, .52, SECOND_SHOT, first.folder.parent / "other", "robotito")
    plan.scenes.append(second)
    plan.idea_glitch = False
    assert transition_times(plan) == [first.end]
    second.start = .2
    assert transition_times(plan) == []


def test_full_animation_retains_speech_without_tracking_a_nonexistent_presenter(tmp_path):
    from render import _eye_track
    plan, _ = _project(tmp_path)
    plan.silent_text = False
    plan.scenes[0].speaker_cutaway = False
    plan.scenes[0].use_footage = False
    plan.eye_tracking_start = None
    centers = _eye_track(plan, 3)
    assert centers.shape == (3, 2)
    assert not centers.any()
    assert not plan.silent_text


def test_layout_identifies_a_missing_frame_instead_of_reading_outside_the_last_shot(tmp_path):
    from frame_composer import scene_at
    from safe_layout import scene_parts_layout

    plan, _ = _project(tmp_path)
    last = plan.scenes[0]  # Images 0001 and 0002 at 0.04 and 0.08 s.
    first = BlenderShot(0, .04, SECOND_SHOT, last.folder, "salida")
    layout = scene_parts_layout([first, last], 3, scene_at)
    assert {frame for item in layout.elements for frame in item.boxes} == {0, 1, 2}
    for shots, frames, at in (([last], 3, "0.00"), ([first, last], 4, "0.12")):
        with pytest.raises(ValueError, match=rf"Falta un plano en {at} s"):
            scene_parts_layout(shots, frames, scene_at)
    last.start, last.end = .08, .16
    with pytest.raises(ValueError, match=r"Falta un plano en 0\.04 s"):
        scene_parts_layout([first, last], 4, scene_at)


def test_reopening_a_shot_reuses_verified_frame_analysis_and_rechecks_same_size_changes(tmp_path, monkeypatch):
    import numpy as np

    cache = tmp_path / "analysis"
    monkeypatch.setenv("KINETIC_CACHE_DIR", str(cache))
    plan, _ = _project(tmp_path)
    folder = plan.scenes[0].folder
    rows = np.arange(480)
    for index in range(1, 9):
        pixels = np.full((480, 270), 45, dtype=np.uint8)
        pixels[:, -12:] = (15 + 186 * np.exp(-((rows - (80 + 9 * index)) / 22) ** 2))[:, None]
        frame = Image.fromarray(pixels).convert("RGBA").resize(CANVAS_SIZE)
        frame.save(folder / f"{index:04}.png", compress_level=0)

    def inspect():
        shot = BlenderShot(.04, .36, SHOT, folder, "robotito")
        shot.check_files()
        return shot.inspect_edges()

    observed = inspect()
    assert observed and inspect() == observed
    snapshots = list(cache.glob("*.npy"))
    assert snapshots
    for snapshot in snapshots:
        snapshot.write_bytes(b"incompleto")
    assert inspect() == observed
    still = (folder / "0001.png").read_bytes()
    for file in folder.glob("*.png"):
        original = file.stat()
        assert len(still) == original.st_size
        file.write_bytes(still)
        os.utime(file, ns=(original.st_atime_ns, original.st_mtime_ns))
    assert not inspect()


def test_an_empty_alpha_is_rejected_even_after_an_earlier_cached_success(tmp_path, monkeypatch):
    monkeypatch.setenv("KINETIC_CACHE_DIR", str(tmp_path / "analysis"))
    plan, _ = _project(tmp_path)
    folder = plan.scenes[0].folder
    for index in range(1, 9):
        Image.new("RGBA", CANVAS_SIZE, (10, 80, 10, 100)).save(folder / f"{index:04}.png", compress_level=0)
    shot = BlenderShot(.04, .36, SHOT, folder, "robotito")
    shot.check_files()
    assert not shot.inspect_edges()
    Image.new("RGBA", CANVAS_SIZE).save(folder / "0007.png", compress_level=0)
    shot.check_files()
    with pytest.raises(ValueError, match="0007.png"):
        shot.inspect_edges()


def test_small_silhouette_returning_after_a_complete_exit_is_flagged_even_without_a_named_box(tmp_path, capsys):
    plan, _ = _project(tmp_path)
    folder = plan.scenes[0].folder
    plan.scenes = [BlenderShot(.04, .68, SHOT, folder, "personaje")]
    for index in range(1, 17):
        frame = Image.new("RGBA", CANVAS_SIZE)
        frame.paste("white", (250, 470, 670, 1250))
        if index <= 3:
            frame.paste("blue", (710, 800, 1080, 1080))
        if index >= 10:
            frame.paste("blue", (1020, 760, 1080, 890))
        frame.save(folder / f"{index:04d}.png", compress_level=0)
    check_blender_plan(plan)
    output = capsys.readouterr().out
    assert "reaparece" in output and "derecho" in output and "0.40" in output
    for index in range(10, 17):
        Image.new("RGBA", CANVAS_SIZE, (30, 90, 100, 255)).save(folder / f"{index:04d}.png", compress_level=0)
    check_blender_plan(plan)
    assert "reaparece" not in capsys.readouterr().out


def test_preflight_flags_held_plates_before_export_even_with_distinct_file_names(tmp_path, capsys):
    plan, _ = _project(tmp_path)
    scene = plan.scenes[0]
    for index in range(3, 18):
        (scene.folder / f"{index:04}.png").hardlink_to(scene.folder / "0002.png")
    scene.end = .68
    check_blender_plan(plan)
    assert "graphics.hold" not in capsys.readouterr().out
    scene.end = .72
    check_blender_plan(plan)
    message = capsys.readouterr().out
    assert "graphics.hold" in message and "0.08" in message and "0.72" in message
    with Path(plan.output_path).with_name("project.txt").open("a") as project:
        project.write("ritmo: calm\n")
    check_blender_plan(plan)
    assert "graphics.hold" not in capsys.readouterr().out


def test_a_subject_already_in_motion_can_hook_without_an_extra_cut(tmp_path):
    from direction_guard import _opening_tracks
    from editorial_lint.direction import opening_frames, opening_issue, opening_motion

    # Step through the same three actual poses in the preflight and final checks.
    for index, offset in enumerate((0, 35, 70), 1):
        image = Image.new("RGBA", CANVAS_SIZE)
        image.paste("red", (90 + offset, 470, 525 + offset, 970))
        image.save(tmp_path / f"{index:04}.png")
    for frame in range(3, FRAMES_PER_SECOND):
        (tmp_path / f"{frame + 1:04}.png").hardlink_to(tmp_path / f"{frame // 9 + 1:04}.png")
    shot = BlenderShot(0, 1, SHOT, tmp_path, "figura")
    tracks = list(_opening_tracks([shot]))
    assert len(tracks) == 1 and len(tracks[0]) == len(opening_frames(FRAMES_PER_SECOND))
    assert opening_issue(25, [], tracks) is None
    assert opening_issue(25, [], [tracks[0][:2]])
    assert opening_issue(25, [.8], []) is None
    assert not opening_motion([[(i, 420, 819 + i, 760) for i in range(9)]])
    assert not opening_motion([[(50, 200, 420, 910)], [(500, 200, 890, 910)]])


def test_resume_reuses_only_complete_plates_from_the_selected_shot(tmp_path):
    from blender_batch import pending_plates, missing_runs, plate_digest
    model = tmp_path / "scene.blend"
    model.write_bytes(b"source")
    record = tmp_path / "plates.json"
    size = (50, 100)
    paths = [tmp_path / f"{number:04d}.png" for number in range(1, 7)]
    for path in paths:
        Image.new("RGBA", size, "green").save(path)
    images = {path.name: plate_digest(path, size) for path in paths}
    record.write_text(json.dumps(dict(source=hashlib.sha256(model.read_bytes()).hexdigest(),
                                      input="original", images=images)))
    def required(signature="original"):
        _, _, pending = pending_plates(tmp_path, record, signature, model, len(paths), size)
        return list(missing_runs(pending))
    assert required() == []
    paths[0].write_bytes(paths[0].read_bytes()[:-3])
    Image.new("RGBA", size, "yellow").save(paths[1])
    paths[3].rename(tmp_path / "renamed.png")
    Image.new("RGB", size).save(paths[5])
    assert required() == [(1, 2), (4, 4), (6, 6)]
    assert required("otra cámara") == [(1, 6)]
    model.write_bytes(b"changed")
    assert required() == [(1, 6)]
    paths[3].symlink_to(paths[1])
    with pytest.raises(ValueError, match="apunta"):
        required()
