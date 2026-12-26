"""Exercise the automatic plan with the native compositor and verifier."""

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ENGINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE))
sys.path.append(str(Path.home() / "ekia" / "tools"))
from auto_eyes import MissingSubject, complete_track, detect_landmarks
from frame_composer import draw_element, element_time, scene_at


def diagnosis(problem, reason, location="auto_eyes.py"):
    return f"ERROR: {problem}. POR QUÉ: {reason}. CÓMO: revisá styles/kinetic/{location}."


def test_eye_landmarks_are_converted_from_padded_detector_space():
    heads = {}
    for stride in (8, 16, 32):
        count = (640 // stride) ** 2
        for prefix, channels in (("cls", 1), ("obj", 1), ("kps", 10)):
            heads[f"{prefix}_{stride}"] = np.zeros((1, count, channels), dtype=np.float32)
    index = 16 * 40 + 20
    heads["cls_16"][0, index] = 0.99
    heads["obj_16"][0, index] = 0.99
    heads["kps_16"][0, index, :4] = [-1.5, 1, 1.5, 1]
    result = detect_landmarks(heads)
    assert result is not None, diagnosis("se perdió el rostro", "no se puede iniciar la cámara")
    center, width = result
    assert np.allclose(center, (540, 816)) and abs(width - 144) < 0.1, diagnosis(
        "los ojos no quedaron en el centro medido", "la cámara usaría otra coordenada"
    )
    heads["obj_16"][0, index] = 0
    assert detect_landmarks(heads) is None, diagnosis(
        "se detectó una cara en el fondo", "los textos evitarían una cara inexistente"
    )


def test_track_interpolates_brief_occlusion_but_never_across_cuts():
    centers = [(340, 820), None, (360, 840), None, None, (800, 750), (790, 750)]
    result = complete_track(centers, [4])
    assert np.array_equal(result, [[340, 820], [350, 830], [360, 840], [360, 840], [800, 750], [800, 750], [790, 750]]), (
        diagnosis("se mezclaron los ojos de dos planos", "el encuadre salta antes de un corte")
    )


@pytest.mark.parametrize(
    "centers,cuts",
    [
        ([None] * 14, []),
        ([(300, 700)] * 12 + [None] * 4, [12]),
        ([(300, 700)] * 10 + [None] * 25 + [(300, 700)], []),
    ],
)
def test_missing_subject_requires_another_style(centers, cuts):
    with pytest.raises(MissingSubject, match="rostro"):
        complete_track(centers, cuts)


def run_job(tmp_path, description):
    path = tmp_path / "job.json"
    path.write_text(json.dumps(description), encoding="utf-8")
    return subprocess.run(
        [sys.executable, str(ENGINE / "automatic.py"), str(path)], capture_output=True, text=True, encoding="utf-8"
    )


def example_job(tmp_path):
    source = tmp_path / "corte.mp4"
    words = source.with_suffix(".words.json")
    words.write_text(json.dumps([{"word": "Probá", "start": 0.1, "end": 0.8}]), encoding="utf-8")
    source.touch()
    return dict(
        input=str(source),
        output=str(tmp_path / "v1.mp4"),
        words=str(words),
        format="vertical",
        editorial={},
        hook=["Probá"],
    )


@pytest.mark.parametrize(
    "case,expected",
    [
        ("orientation", "vertical"),
        ("original", "existe"),
        ("words", "existe"),
        ("output", "existe"),
        ("missing", "input"),
    ],
)
def test_cli_refuses_an_invalid_or_destructive_job(tmp_path, case, expected):
    job = example_job(tmp_path)
    if case == "orientation":
        job["format"] = "horizontal"
    elif case == "original":
        job["output"] = job["input"]
    elif case == "words":
        Path(job["output"]).with_suffix(".words.json").write_text("guardado")
    elif case == "output":
        Path(job["output"]).write_bytes(b"original")
    else:
        del job["input"]
    result = run_job(tmp_path, job)
    assert result.returncode == 2 and expected in result.stderr and "Traceback" not in result.stderr, diagnosis(
        f"se aceptó {case} o no se explicó el problema ({result.stderr})",
        "se perdería material o el encuadre",
        "automatic.py",
    )


def test_no_dialogue_is_distinct_from_an_invalid_job(tmp_path):
    job = example_job(tmp_path)
    Path(job["words"]).write_text("[]")
    result = run_job(tmp_path, job)
    assert result.returncode == 3 and "voz" in result.stderr and not Path(job["output"]).exists(), diagnosis(
        f"no se identificó la ausencia de voz ({result.stderr})", "el director no puede cambiar de estilo", "automatic.py"
    )


def native_plan(folder, *, zoom=1.0, music_level=-20, inserts=(), descriptions=(), centers=None,
                text="Es un error. Probá un plan, controlá todo y volvé.", cuts=(1.25,), **extras):
    from auto_plan import build_job_plan
    from thresholds import KIT_FOLDER

    sys.path.append(str(Path(KIT_FOLDER) / "tools"))
    from editorial.plan import build_plan

    words = [
        {"word": word, "start": 0.28 * i, "end": 0.28 * i + 0.24}
        for i, word in enumerate(text.split())
    ]
    job = dict(
        input=str(folder / "corte.mp4"),
        output=str(folder / "salida.mp4"),
        hook=["Antes de", "empezar"],
        b_roll=list(inserts),
        inserts=list(descriptions),
        music="tema.wav",
        music_level_db=music_level,
        editorial={
            "zoom": zoom,
            "cues": [{"word_index": 2, "intent": "warning"}, {"word_index": 9, "intent": "action"}],
            "gap": 1.5,
        },
    ) | extras
    duration = max(3.25, words[-1]["end"] + 0.21)
    events = build_plan(words, duration, job)
    if centers is None:
        centers = np.tile(np.array([485.0, 760.0]), (int(duration * 25), 1))
    return build_job_plan(job, words, events, duration, list(cuts), centers, 130, folder)


def test_native_typography_marks_the_opening_and_the_spoken_accent(tmp_path):
    from constants import YELLOW
    from safe_layout import block_box, intrusions
    from text_layers import WordBlock

    plan = native_plan(tmp_path)
    blocks = [block for block in plan.text_blocks if isinstance(block, WordBlock)]
    assert len(blocks) >= 4, diagnosis("faltan pilas kinéticas", "se pierde la lectura del discurso", "auto_plan.py")
    assert any(word.color == YELLOW for word in blocks[0].words), diagnosis(
        "no se resaltó el título", "la apertura perdió su jerarquía", "auto_plan.py"
    )
    captions = [word for block in blocks[1:] for word in block.words]
    assert [word.text for word in captions] == "es un error probá un plan controlá todo y volvé".split(), diagnosis(
        "se perdió el texto dicho", "las palabras deben aparecer en orden", "auto_plan.py"
    )
    assert captions[2].start == 0.56 and captions[2].color != (255, 255, 255), diagnosis(
        "el énfasis no cayó en su palabra", "el texto deja de seguir a la voz", "auto_plan.py"
    )
    assert all(not intrusions(block_box(block)) for block in blocks), diagnosis(
        "hay palabras debajo de la interfaz", "en el teléfono quedan tapadas", "auto_plan.py"
    )


@pytest.mark.parametrize(
    "lead,focus",
    [
        ("No sos", "desorganizado."),
        ("Ideas", "para crecer"),
        ("Hoy", "no funciona"),
        ("Esto es", "un problema"),
    ],
)
def test_small_opening_gives_a_full_line_to_the_meaningful_phrase(lead, focus):
    from auto_plan import TITLE_WIDTH, _title
    from constants import WHITE, YELLOW
    from safe_layout import block_box, intrusions

    quote = f"{lead} {focus}"
    title = _title([quote], 5)
    lead_words = title.words[: len(lead.split())]
    focus_words = title.words[len(lead_words) :]
    assert " ".join(word.text for word in title.words) == quote, diagnosis(
        f"cambió la cita «{quote}»", "se debe conservar cada palabra", "auto_plan.py"
    )
    assert all(word.color == WHITE and word.weight == "regular" for word in lead_words) and all(
        word.color == YELLOW and word.weight == "heavy" for word in focus_words
    ), diagnosis(f"«{quote}» perdió la jerarquía del título", "el remate necesita peso propio", "auto_plan.py")
    assert lead_words[-1].center_y < focus_words[0].center_y and not intrusions(block_box(title)), diagnosis(
        "el título salió de la zona segura o quedó en un renglón", "se achica en el teléfono", "auto_plan.py"
    )
    assert sum(word.width for word in focus_words) >= 0.9 * TITLE_WIDTH, diagnosis(
        "el remate no aprovecha el ancho del título", "la palabra principal se pierde", "auto_plan.py"
    )


@pytest.mark.parametrize(
    "quote", ["Desorganización", "¿No funciona?", "Nunca abandones", "La organización", "No sos vos"]
)
def test_opening_keeps_short_text_and_inseparable_phrases_on_one_line(quote):
    from auto_plan import _title

    words = _title([quote], 5).words
    assert [word.text for word in words] == quote.split() and len({word.center_y for word in words}) == 1, diagnosis(
        f"«{quote}» se partió o repitió", "un renglón no debe dejar suelta una negación o un artículo", "auto_plan.py"
    )


def test_motion_and_music_preferences_remain_independent(tmp_path):
    full = native_plan(tmp_path)
    softer = native_plan(tmp_path, zoom=0.3, music_level=-31)
    assert full.music_path == "tema.wav" and softer.music_level_db == -31, diagnosis(
        "se perdió la música o su nivel", "la mezcla ignoró la preferencia", "auto_plan.py"
    )
    for plan in (full, softer):
        peaks = {round(event.time, 2): event.kind for event in plan.sound_events}
        assert peaks.get(0.56) == "impact" and peaks.get(2.52) == "whoosh", diagnosis(
            f"acentos sin sincronizar {peaks}", "la frase decide dónde suena el efecto", "auto_plan.py"
        )
    zooms = [plan.framing_timeline.at(0.59)[1] for plan in (full, softer)]
    assert zooms[0] > zooms[1] > 1, diagnosis(
        f"ambos encuadres usan el mismo acercamiento {zooms}", "no responde a la preferencia de zoom", "auto_plan.py"
    )
    assert full.sound_events == softer.sound_events, diagnosis(
        "la cámara cambió la mezcla", "cada preferencia afecta solo su recurso", "auto_plan.py"
    )


def test_native_composition_has_four_layers_without_external_artwork(tmp_path):
    from constants import CANVAS_SIZE, FRAMES_PER_SECOND
    from layout_record import LayoutRecorder
    from PIL import Image
    from render import _compose
    from scenes import FrameContext

    plan = native_plan(tmp_path)
    frame = Image.new("RGB", CANVAS_SIZE, "#294763")
    with LayoutRecorder(CANVAS_SIZE, FRAMES_PER_SECOND) as recorder:
        for index in range(9, 28):
            recorder.begin_frame(index)
            _compose(plan, FrameContext(index / FRAMES_PER_SECOND, frame, None, (485, 760)), recorder)
        layout = recorder.as_dict(28)
    animated = {
        element["kind"] for element in layout["elements"] if len({tuple(box[1:]) for box in element["boxes"]}) > 1
    }
    assert {"graphic", "text"} <= animated and layout["camera_motion"] and plan.sound_events, diagnosis(
        f"capas incompletas {animated}", "se necesita movimiento real sin apoyos externos", "auto_plan.py"
    )


def test_a_photo_and_a_silent_source_of_motion_keep_their_content_and_timing(tmp_path):
    from PIL import Image
    from scenes import FrameContext, TalkingScene
    from safe_layout import intrusions
    from video_io import FFMPEG

    still = tmp_path / "apoyo.png"
    Image.new("RGB", (288, 144), "blue").save(still)
    clip = tmp_path / "apoyo.mp4"
    subprocess.run(
        [
            FFMPEG,
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            "color=green:s=320x240:r=25:d=1",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=880:duration=1",
            "-t",
            "1",
            str(clip),
        ],
        check=True,
    )
    inserts = [{"path": str(still), "start": 0.28, "end": 1.2}, {"path": str(clip), "start": 1.2, "end": 2.2}]
    plan = native_plan(tmp_path, inserts=inserts)
    assert isinstance(scene_at(plan.scenes, 0.2), TalkingScene), diagnosis(
        "se perdió el plano de la introducción", "la escena aparece antes de tiempo", "auto_plan.py"
    )
    for time, channel, expected_ratio in [(0.28, 2, 2), (1.18, 2, 2), (1.2, 1, 4 / 3), (2.16, 1, 4 / 3)]:
        scene = scene_at(plan.scenes, time)
        assert not isinstance(scene, TalkingScene), diagnosis(
            f"falta el plano de apoyo de {time} s", "se pierde la demostración", "auto_plan.py"
        )
        output = scene.render(FrameContext(time, None, None, (490, 700)))
        (part,) = scene.layout_parts(time)
        left, top, right, bottom = part.box
        color = output.getpixel(((left + right) // 2, (top + bottom) // 2))
        assert abs((right - left) / (bottom - top) - expected_ratio) < 0.02 and not intrusions(part.box), diagnosis(
            f"recurso deformado o fuera de zona segura en {time} s", "puede ocultar información", "auto_plan.py"
        )
        assert color[channel] > 100 and color[channel] > max(color[:channel] + color[channel + 1 : 3]), diagnosis(
            "se sustituyó un apoyo por otro dibujo", "no se respeta el catálogo de la persona", "auto_plan.py"
        )
    assert isinstance(scene_at(plan.scenes, 2.24), TalkingScene), diagnosis(
        "no se volvió a la cámara", "la persona desaparece al finalizar la demostración", "auto_plan.py"
    )


@pytest.mark.parametrize("value", [0, -1, 2, "mucho"])
def test_zoom_range_is_enforced(tmp_path, value):
    with pytest.raises(ValueError, match="zoom"):
        native_plan(tmp_path, zoom=value)


@pytest.mark.parametrize("value", [-41, -17, "baja"])
def test_accompaniment_range_is_enforced(tmp_path, value):
    with pytest.raises(ValueError, match="music_level_db"):
        native_plan(tmp_path, music_level=value)


def test_accent_sits_at_the_spoken_word_without_underlining_the_next_row():
    from auto_plan import _captions
    from constants import CANVAS_SIZE, FRAMES_PER_SECOND
    from layout_record import LayoutRecorder
    from PIL import Image
    from text_layers import FRONT_LAYER

    words = [
        {"word": word, "start": 0.25 * i, "end": 0.25 * i + 0.24}
        for i, word in enumerate("hora de volver a casa".split())
    ]
    events = [
        dict(layer="graphic", kind="underline", start=0, end=0.65, word_index=0),
        dict(layer="text", kind="emphasis", start=0, end=0.24, word_index=0),
    ]
    blocks = list(_captions(words, 1.4, events))
    with LayoutRecorder(CANVAS_SIZE, FRAMES_PER_SECOND) as recorder:
        for frame in range(21):
            time = frame / FRAMES_PER_SECOND
            recorder.begin_frame(frame)
            canvas = Image.new("RGBA", CANVAS_SIZE)
            for index, block in enumerate(blocks):
                moment = element_time(block, time)
                if block.is_visible(moment):
                    draw_element(block, index, canvas, moment, FRONT_LAYER, recorder)
        elements = recorder.as_dict(21)["elements"]
    stroke = next(element for element in elements if element["kind"] == "graphic")
    word = next(element for element in elements if element["label"] == "hora")
    edges = {frame: bottom for frame, _, _, _, bottom in word["boxes"]}
    for frame, _, top, _, _ in stroke["boxes"]:
        if frame > 4:
            assert frame in edges and 0 <= top - edges[frame] <= 36, diagnosis(
                f"el trazo de énfasis subrayó otra línea en {frame}", "contradice la voz", "auto_plan.py"
            )


def test_inserts_leave_space_for_spoken_accents(tmp_path):
    from PIL import Image

    asset = tmp_path / "insert.png"
    Image.new("RGB", (220, 140), "green").save(asset)
    plan = native_plan(
        tmp_path,
        inserts=[{"start": 0.56, "end": 1.8, "path": str(asset)}, {"start": 1.8, "end": 2.48, "path": str(asset)}],
    )
    times = [round(event.time, 2) for event in plan.sound_events]
    assert times == [0.56, 2.52], diagnosis(
        f"acentos desplazados ({times})", "se acumulan sonidos", "auto_plan.py"
    )


def test_short_words_wait_for_a_readable_stack_and_keep_authorized_capitals():
    from auto_plan import _captions
    from layout_record import LayoutRecorder
    from text_layers import FRONT_LAYER
    from constants import CANVAS_SIZE, FRAMES_PER_SECOND
    from PIL import Image

    sentence = "es que tenés más trabajo del que te permiten tus HORAS"
    pauses = [2, 3, 10, 6, 8, 6, 4, 2, 14, 6, 10]
    starts = np.cumsum([0, *pauses])
    words = [
        {"word": token, "start": starts[index] / FRAMES_PER_SECOND, "end": starts[index + 1] / FRAMES_PER_SECOND}
        for index, token in enumerate(sentence.split())
    ]
    blocks = list(_captions(words, starts[-1] / FRAMES_PER_SECOND, []))
    with LayoutRecorder(CANVAS_SIZE, FRAMES_PER_SECOND) as recorder:
        for frame in range(starts[-1]):
            time = frame / FRAMES_PER_SECOND
            recorder.begin_frame(frame)
            canvas = Image.new("RGBA", CANVAS_SIZE)
            for index, block in enumerate(blocks):
                moment = element_time(block, time)
                if block.is_visible(moment):
                    draw_element(block, index, canvas, moment, FRONT_LAYER, recorder)
        elements = recorder.as_dict(starts[-1])["elements"]
    assert [element["label"] for element in elements] == sentence.split(), diagnosis(
        "se perdió una palabra breve o las mayúsculas autorizadas",
        "sin sonido no se conserva el texto original",
        "auto_plan.py",
    )
    for index, element in enumerate(elements):
        start = starts[index]
        visible = [frame for frame, *_ in element["boxes"] if frame >= start]
        assert len(visible) >= 5, diagnosis(
            f"la palabra {index} no tiene 200 ms de lectura tras su entrada",
            "la entrada animada consume la duración de la palabra",
            "auto_plan.py",
        )


def test_emphasis_never_strands_a_short_following_word():
    from auto_plan import _captions
    from text_layers import WordBlock

    starts = np.cumsum([0, 3, 5, 2, 6, 4, 6, 12, 6, 9, 7, 8, 16, 5])
    words = [
        {"word": text, "start": starts[i] / 25, "end": starts[i + 1] / 25}
        for i, text in enumerate("Te queda un lugar para otro cliente y ganás más sin trabajar más.".split())
    ]
    events = [
        dict(layer="graphic", kind="underline", start=0.12, end=0.77, word_index=1),
        dict(layer="text", kind="emphasis", start=0.12, end=0.32, word_index=1),
    ]
    blocks = [block for block in _captions(words, starts[-1] / 25, events) if isinstance(block, WordBlock)]
    for block in blocks:
        hold = block.video_time_of(block.end) - block.words[-1].start
        assert round(hold, 4) >= 0.20, diagnosis(
            f"la pila «{block.layout_label()}» deja solo {hold:.2f} s a la última palabra",
            "la palabra breve no llega a leerse",
            "auto_plan.py",
        )
        assert len(block.words) > 1, diagnosis(
            "quedó una palabra suelta en una oración larga", "se cortó la continuidad de la lectura", "auto_plan.py"
        )


@pytest.mark.parametrize(
    "sentence,steps,highlight",
    [
        ("Lo que hay que cambiar es cuánto ocupa cada trabajo.", [2, 3, 4, 4, 10, 4, 8, 12, 6, 10], None),
        (
            "Te queda un lugar para otro cliente y ganás más sin trabajar más.",
            [3, 5, 2, 6, 4, 6, 12, 6, 9, 7, 8, 16, 5],
            1,
        ),
    ],
)
def test_each_spoken_word_has_at_least_five_fully_drawn_frames(sentence, steps, highlight):
    from auto_plan import _captions
    from text_layers import WordBlock

    starts = np.cumsum([0, *steps])
    words = [
        {"word": text, "start": starts[i] / 25, "end": starts[i + 1] / 25} for i, text in enumerate(sentence.split())
    ]
    events = (
        []
        if highlight is None
        else [
            dict(
                layer="graphic",
                kind="underline",
                start=starts[highlight] / 25,
                end=starts[highlight] / 25 + 0.5,
                word_index=highlight,
            )
        ]
    )
    blocks = [block for block in _captions(words, starts[-1] / 25, events) if isinstance(block, WordBlock)]
    for block in blocks:
        for word in block.words:
            actual = sum(
                word.start + block.entrance_seconds <= block.moment_at(index / 25) + 1e-9
                and block.moment_at(index / 25) < block.end - 1e-9
                for index in range(starts[-1])
            )
            assert actual >= 5, diagnosis(
                f"«{word.text}» tiene solo {actual} cuadros a plena escala",
                "se descontó el tiempo de animación de la lectura",
                "auto_plan.py",
            )


@pytest.mark.parametrize("field,value", [("hook", []), ("hook", ["  "]), ("editorial", 3)])
def test_invalid_render_data_is_rejected_before_opening_the_video(tmp_path, field, value):
    job = example_job(tmp_path)
    job[field] = value
    result = run_job(tmp_path, job)
    assert result.returncode == 2 and field in result.stderr, diagnosis(
        f"falta diagnóstico del campo {field}", "el error termina en otro paso", "automatic.py"
    )


def test_cut_sound_follows_the_change_of_scene_and_leaves_room_for_spoken_emphasis(tmp_path):
    from PIL import Image
    from auto_plan import build_job_plan
    from editorial.plan import build_plan

    graphic = tmp_path / "illustration.png"
    Image.new("RGB", (200, 150), "yellow").save(graphic)
    words = [{"word": token, "start": index * .4, "end": index * .4 + .37}
             for index, token in enumerate("Un error. Tres formas de arreglarlo. Primero revisá el archivo.".split())]
    job = {"input": "clip.mp4", "output": "result.mp4", "hook": ["Un error"],
           "editorial": {"gap": 2.0, "cues": [{"word_index": 1, "intent": "warning", "strength": .85},
                                  {"word_index": 7, "intent": "action"}]},
           "b_roll": [{"start": 1.2, "end": 1.6, "path": str(graphic)},
                      {"start": 1.6, "end": 2, "path": str(graphic)}]}
    cuts = [.45, .8, 1.2, 1.6, 2.0, 2.4, 2.8, 3.2, 3.6]
    events = build_plan(words, 4, job)
    plan = build_job_plan(job, words, events, 4, cuts, np.tile([500., 750.], (100, 1)), 130, tmp_path)
    effects = {round(sound.time, 2): sound.kind for sound in plan.sound_events}
    assert effects[.4] == "impact" and len(plan.sound_events) == 2
    assert min(time for time in effects if time > .4) >= 1.9
    assert all(sound.level in ("subtle", "medium") for sound in plan.sound_events)


def test_only_one_fallback_click_for_a_series_of_routine_cuts():
    from auto_plan import _sounds

    effects = _sounds([], [.3, .8, 1.2, 1.6, 2.0, 3.5, 5.0], [], 6)
    assert [(event.time, event.kind) for event in effects] == [(.3, "click")]


def test_priority_gap_and_budget_preserve_the_selected_beats():
    from auto_plan import _sounds

    events = [{"layer": "sfx", "kind": kind, "start": time, "strength": strength}
              for time, kind, strength in [(.2, "click", .4), (.5, "impact", .9),
                                           (2, "chime", .8), (3.5, "pop", .5)]]
    effects = _sounds(events, [.45], [{"start": .6}], 4)
    assert [(event.time, event.kind) for event in effects] == [(.5, "impact"), (2, "chime")]


LONG_TALK = "Es un error. " + "Probá un plan y volvé hoy. " * 7        # 45 words, 12.8 s


def _bare_stretches(plan):
    from auto_inserts import FloatingIcon
    from scenes import TalkingScene

    covered = [(block.start, block.end) for block in plan.text_blocks if isinstance(block, FloatingIcon)]
    covered += [(scene.start, scene.end) for scene in plan.scenes if not isinstance(scene, TalkingScene)]
    covered += [(effect.peak_time, effect.peak_time) for effect in plan.pixelates]
    edges = [0.0]
    for start, end in sorted(covered):
        edges += [start, end]
    edges.append(plan.scenes[-1].end)
    return [stop - start for start, stop in zip(edges[::2], edges[1::2])]


def test_a_long_stretch_without_artwork_gets_a_pixelate_on_the_cut_that_opens_an_idea(tmp_path):
    from editorial_lint.constants import BARE_STRETCH_ERROR_SECONDS

    ideas = [2.51, 5.87, 9.23]
    middle_of_a_phrase = [6.44]
    plan = native_plan(tmp_path, text=LONG_TALK, cuts=sorted(ideas + middle_of_a_phrase))
    assert max(_bare_stretches(plan)) < BARE_STRETCH_ERROR_SECONDS, diagnosis(
        f"quedan {max(_bare_stretches(plan)):.1f} s con solo la cara y los subtítulos",
        "el linter frena la entrega de la edición automática (22/12/2026)", "auto_plan.py")
    assert [effect.peak_time for effect in plan.pixelates] == [5.87], diagnosis(
        "el pixelado no cayó en el corte que abre una idea o hay más de los necesarios",
        "cada transición marca un cambio, no decora", "auto_plan.py")


def test_a_stretch_the_viewer_can_hold_gets_no_pixelate(tmp_path):
    shot = _illustration(tmp_path, "prop", "green", 5.6, 7.3)
    plan = native_plan(tmp_path, text=LONG_TALK, cuts=[2.51, 5.87, 9.23], inserts=[shot])
    assert plan.pixelates == [], diagnosis(
        "se sumó un pixelado sin necesidad", "la ilustración ya corta el tramo", "auto_plan.py")


def _spaced_cues(words, *, intent="focus", every=9):
    return [{"word_index": index, "intent": intent, "strength": 0.75, "automatic": True}
            for index in range(2, words, every)]


def _shot_sizes(plan):
    """The zoom of each shot, once per level the editorial lint tells apart."""
    from editorial_lint.measures import ZOOM_LEVEL_TOLERANCE

    timeline = plan.framing_timeline
    levels = []
    for size in sorted(timeline.at(moment + 0.01)[1] for moment in [0, *timeline.cut_times()]):
        if not levels or size > levels[-1] * ZOOM_LEVEL_TOLERANCE:
            levels.append(size)
    return levels


def test_the_camera_alternates_three_shot_sizes_when_the_take_leaves_room(tmp_path):
    from editorial_lint.constants import MIN_ZOOM_LEVELS

    editorial = {"zoom": 1.0, "gap": 1.5, "cues": _spaced_cues(45)}
    plan = native_plan(tmp_path, text=LONG_TALK, editorial=editorial)
    assert len(_shot_sizes(plan)) >= MIN_ZOOM_LEVELS, diagnosis(
        f"la cámara solo usa los planos {_shot_sizes(plan)}",
        "abierto y cerrado solos se vuelven predecibles", "auto_plan.py")


def test_a_softer_zoom_keeps_two_sizes_instead_of_a_step_nobody_notices(tmp_path):
    editorial = {"zoom": 0.4, "gap": 1.5, "cues": _spaced_cues(45)}
    plan = native_plan(tmp_path, text=LONG_TALK, editorial=editorial)
    pushes = {round(plan.framing_timeline.at(moment + 0.01)[1], 3) for moment in plan.framing_timeline.cut_times()}
    assert len(pushes) == 2, diagnosis(
        f"hay planos casi iguales {sorted(pushes)}", "un cambio chico parece un error de cámara", "auto_plan.py")


PLAIN_TALK = ("Compraste la agenda nueva. Hiciste una lista larga. Pusiste el despertador temprano. "
              "Esta valija es tu semana. Ordenás cada cosa. Falta lugar para otro cliente. "
              "Tenés veinte clientes activos. Cada trabajo ocupa horas. Volvés tarde a casa.")


def _colored(plan):
    from constants import WHITE
    from text_layers import WordBlock

    title, *captions = [block for block in plan.text_blocks if isinstance(block, WordBlock)]
    colored = [[word.text for word in block.words if word.color != WHITE] for block in (title, *captions)]
    return colored[0], [word for block in colored[1:] for word in block]


def test_enough_words_go_in_color_without_painting_the_links_between_them(tmp_path):
    from director.beats import CONNECTORS
    from editorial_lint.constants import MIN_ACCENT_WORDS_PER_10_SECONDS

    cues = [{"word_index": 3, "intent": "focus", "automatic": True},
            *({"word_index": index, "intent": "rest", "automatic": True} for index in (7, 11, 16, 19, 24, 28, 32, 36))]
    plan = native_plan(tmp_path, text=PLAIN_TALK, editorial={"gap": 1.5, "cues": cues})
    title, captions = _colored(plan)
    seconds = plan.scenes[-1].end
    rate = (len(title) + len(captions)) * 10 / seconds
    assert rate >= MIN_ACCENT_WORDS_PER_10_SECONDS, diagnosis(
        f"solo {rate:.1f} palabras de color cada 10 s: {captions}", "sin sonido no se ve qué importa", "keywords.py")
    assert not CONNECTORS.intersection(captions), diagnosis(
        f"se pintaron palabras de enlace {captions}", "el color marca la palabra que importa", "keywords.py")
    assert "veinte" in captions, diagnosis(
        f"la cifra quedó en blanco {captions}", "la cifra es lo primero que se busca", "keywords.py")
    assert len(captions) <= 9, diagnosis("hay más de una palabra por frase", "pintar todo no destaca nada", "keywords.py")


def test_a_rest_the_person_asked_for_stays_white(tmp_path):
    cues = [{"word_index": 3, "intent": "focus"},
            *({"word_index": index, "intent": "rest"} for index in (7, 11, 16, 19, 24, 28, 32, 36))]
    plan = native_plan(tmp_path, text=PLAIN_TALK, editorial={"gap": 1.5, "cues": cues})
    assert _colored(plan)[1] == ["NUEVA"], diagnosis(
        f"se pintó un descanso pedido {_colored(plan)[1]}", "la indicación de la persona manda", "keywords.py")


def _illustration(folder, name, color, start, end):
    from PIL import Image, ImageDraw

    path = folder / f"{name}.png"
    image = Image.new("RGBA", (80, 80))
    ImageDraw.Draw(image).rectangle((10, 10, 69, 69), fill=color)
    image.save(path)
    return {"path": str(path), "start": start, "end": end}


@pytest.mark.parametrize("canvas,ink", [((80, 80), (10, 10, 69, 69)), ((400, 420), (150, 20, 250, 399)),
                                        ((396, 228), (6, 40, 389, 180))])
def test_an_icon_at_rest_is_as_big_as_the_editorial_lint_asks(tmp_path, canvas, ink):
    """The transparent border of the file does not count: what the viewer sees is the drawing."""
    from PIL import Image, ImageDraw

    from auto_inserts import FloatingIcon
    from editorial_lint.constants import MIN_ILLUSTRATION_SIDE_PX
    from face_avoidance import ink_boxes

    path = tmp_path / "prop.png"
    image = Image.new("RGBA", canvas)
    ImageDraw.Draw(image).rectangle(ink, fill="green")
    image.save(path)
    plan = native_plan(tmp_path, inserts=[{"path": str(path), "start": .28, "end": 2.68}])
    icon = next(block for block in plan.text_blocks if isinstance(block, FloatingIcon))
    left, top, right, bottom = ink_boxes(icon, [40])[40]
    side = max(right - left, bottom - top)
    assert MIN_ILLUSTRATION_SIDE_PX <= side <= MIN_ILLUSTRATION_SIDE_PX + 2, diagnosis(
        f"el ícono mide {side} px y el control pide {MIN_ILLUSTRATION_SIDE_PX}",
        "el linter frena la entrega de toda edición automática con mayoría de íconos",
        "auto_inserts.py",
    )


@pytest.mark.parametrize("start,end", [(0.29, 1.15), (0.28, 1.14), (0.28, 1.28)])
def test_isolated_icon_stays_for_one_second_of_visible_frames_without_moving_sound(tmp_path, start, end):
    from auto_inserts import FloatingIcon
    from face_avoidance import ink_boxes

    shot = _illustration(tmp_path, "prop", "green", start, end)
    plan = native_plan(tmp_path, inserts=[shot])
    icon = next(block for block in plan.text_blocks if isinstance(block, FloatingIcon))
    boxes = ink_boxes(icon, range(81))
    assert sorted(boxes) == list(range(8, 33)), diagnosis(
        f"el ícono se ve {len(boxes)} cuadros, se esperan 25 desde el cuadro 8",
        "la entrada con resorte puede empezar con un cuadro vacío",
        "auto_inserts.py",
    )
    assert icon.start == start and [effect.time for effect in plan.sound_events] == pytest.approx([.56, 2.52], abs=1e-8), diagnosis(
        "el ícono desplazó el acento de voz", "la espera se suma al final", "auto_inserts.py"
    )
    assert (shot["start"], shot["end"]) == (start, end), diagnosis(
        "cambió la indicación del director", "la permanencia es propia del estilo", "auto_inserts.py"
    )


@pytest.mark.parametrize("start,end,next_start", [(0.29, 1.15, 1.16), (2.36, 3.22, None), (0.29, 2.0, None)])
def test_isolated_icon_keeps_its_timing_without_room_or_if_already_readable(tmp_path, start, end, next_start):
    from auto_inserts import FloatingIcon

    inserts = [_illustration(tmp_path, "prop", "green", start, end)]
    if next_start:
        inserts.append(_illustration(tmp_path, "following", "red", next_start, 3.1))
    plan = native_plan(tmp_path, inserts=inserts)
    icon = next(block for block in plan.text_blocks if isinstance(block, FloatingIcon))
    assert (icon.start, icon.end) == (start, end), diagnosis(
        "la salida del ícono cambió sin margen o sin necesidad",
        "hay que respetar el siguiente apoyo y el fin del corte",
        "auto_inserts.py",
    )


@pytest.mark.parametrize("eye_height", [760, 865])
def test_extending_an_icon_across_a_cut_does_not_flash_on_the_other_side(tmp_path, eye_height):
    from auto_inserts import FloatingIcon
    from face_avoidance import face_boxes, ink_boxes, keep_off_face
    from safe_layout import intrusions

    shot = _illustration(tmp_path, "prop", "green", 0.29, 1.15)
    track = np.array([(410, eye_height)] * 32 + [(655, eye_height)] * 49)
    plan = native_plan(tmp_path, inserts=[shot], centers=track)
    keep_off_face(plan, 81, track, 130, scene_at, video_cut_times=[1.25])
    icon = next(block for block in plan.text_blocks if isinstance(block, FloatingIcon))
    boxes = ink_boxes(icon, range(81))
    faces = face_boxes(plan.scenes, boxes, track, 130, scene_at)
    title = ink_boxes(plan.text_blocks[0], boxes)
    for frame, box in boxes.items():
        left, top, right, bottom = box
        face_left, face_top, face_right, face_bottom = faces[frame]
        assert (
            not intrusions(box)
            and top > title[frame][3]
            and (right <= face_left or left >= face_right or bottom <= face_top or top >= face_bottom)
        ), diagnosis(
            f"el ícono tapa la cara o la interfaz en el cuadro {frame}", "el rostro debe verse", "auto_inserts.py"
        )
    assert len(boxes) == 25 and abs(boxes[32][0] - boxes[31][0]) <= boxes[31][2] - boxes[31][0], diagnosis(
        "el ícono salta de lado solo en el último cuadro del corte",
        "la salida se percibe como un destello",
        "auto_inserts.py",
    )


@pytest.mark.parametrize("after_cut", [680, 430])
def test_long_icon_holds_its_side_across_a_cut_and_only_lifts_when_needed(tmp_path, after_cut):
    from auto_inserts import FloatingIcon
    from face_avoidance import face_boxes, ink_boxes, keep_off_face
    from safe_layout import intrusions

    shot = _illustration(tmp_path, "moving", "green", 0.28, 2.68)
    track = np.array([(380, 760)] * 32 + [(after_cut, 760)] * 49)
    plan = native_plan(tmp_path, inserts=[shot], centers=track)
    keep_off_face(plan, 81, track, 130, scene_at, video_cut_times=[1.25])
    icon = next(block for block in plan.text_blocks if isinstance(block, FloatingIcon))
    boxes = ink_boxes(icon, range(81))
    faces = face_boxes(plan.scenes, boxes, track, 130, scene_at)
    title = ink_boxes(plan.text_blocks[0], boxes)
    assert list(boxes) == list(range(8, 67)) and [sound.time for sound in plan.sound_events] == pytest.approx([.56, 2.52], abs=1e-8), diagnosis(
        "el ajuste cambió la duración o el sonido del apoyo", "el gesto nace en la palabra original", "auto_inserts.py"
    )
    centers = [(left + right) / 2 for left, _, right, _ in boxes.values()]
    assert max(centers) - min(centers) <= 2, diagnosis(
        f"el ícono cruzó {max(centers) - min(centers)} px durante el corte",
        "la audiencia pierde el objeto al buscarlo en la otra punta",
        "auto_inserts.py",
    )
    for frame, box in boxes.items():
        left, top, right, bottom = box
        face_left, face_top, face_right, _ = faces[frame]
        assert (
            not intrusions(box)
            and top > title[frame][3]
            and (right <= face_left or left >= face_right or bottom <= face_top)
        ), diagnosis(f"el ícono tapa la cara o el título en el cuadro {frame}", "hay que leer ambos", "auto_inserts.py")
    if after_cut == 430:
        assert boxes[32][3] > faces[32][1] and boxes[32][0] > faces[32][2], diagnosis(
            "el ícono abandonó el costado aunque había lugar",
            "la composición lateral identifica el estilo",
            "auto_inserts.py",
        )


def test_single_transparent_icon_springs_in_beside_the_moving_face(tmp_path):
    from constants import CANVAS_SIZE, FRAMES_PER_SECOND
    from face_avoidance import keep_off_face
    from layout_record import LayoutRecorder
    from PIL import Image
    from render import _compose
    from scenes import FrameContext
    from safe_layout import intrusions

    shot = _illustration(tmp_path, "state", "#00ff24", 0.28, 2.68)
    plan = native_plan(tmp_path, inserts=[shot])
    track = np.array([(380.0, 740.0)] * 32 + [(700.0, 740.0)] * 49)
    keep_off_face(plan, 81, track, 130, scene_at, video_cut_times=[1.28])
    canvas = Image.new("RGB", CANVAS_SIZE, "#305679")
    sampled = [8, 14, 22, 41, 50]
    with LayoutRecorder(CANVAS_SIZE, FRAMES_PER_SECOND) as recorder:
        for frame in sampled:
            recorder.begin_frame(frame)
            output = _compose(plan, FrameContext(frame / 25, canvas, None, tuple(track[frame]), eye_span=130), recorder)
            assert max(output[500, 30]) > 100, diagnosis(
                "el ícono reemplazó el plano de la persona", "se pierde la expresión", "auto_inserts.py"
            )
            assert np.count_nonzero(output[:, :, 1] == 255) > 100, diagnosis(
                "no se dibujó la ilustración entregada", "el ícono debe respetar el catálogo", "auto_inserts.py"
            )
        layout = recorder.as_dict(81)
    face = next(item for item in layout["elements"] if item["kind"] == "face")
    icon = next(item for item in layout["elements"] if item["kind"] == "graphic" and len(item["boxes"]) == len(sampled))
    for (frame, left, top, right, bottom), (_, face_left, _, face_right, _) in zip(icon["boxes"], face["boxes"]):
        assert not intrusions((left, top, right, bottom)) and (right <= face_left or left >= face_right), diagnosis(
            f"el ícono tapa la cara o la interfaz en el cuadro {frame}",
            "el movimiento debe liberar la cara",
            "auto_inserts.py",
        )
    sizes = [right - left for _, left, _, right, _ in icon["boxes"]]
    assert sizes[0] < sizes[1] and len(set(sizes)) >= 3, diagnosis(
        "el ícono quedó estático", "debe crecer con resorte", "auto_inserts.py"
    )


def test_related_states_share_one_stage_with_no_flash_between_frames(tmp_path):
    from scenes import FrameContext, TalkingScene

    inserts = [_illustration(tmp_path, "left", "blue", 0.24, 1.2), _illustration(tmp_path, "right", "red", 1.36, 2.6)]
    descriptions = [
        dict(id=name, family="transfer", start=item["start"], end=item["end"])
        for name, item in zip(["initial", "ready"], inserts)
    ]
    plan = native_plan(tmp_path, inserts=inserts, descriptions=descriptions)
    stage = scene_at(plan.scenes, 1.12)
    assert all(
        scene_at(plan.scenes, frame / 25) is stage and not isinstance(stage, TalkingScene) for frame in range(6, 65)
    ), diagnosis(
        "hubo un destello de cámara entre dos estados",
        "se cortó la continuidad de una misma transformación",
        "auto_inserts.py",
    )
    start, middle, finish = [
        np.asarray(stage.render(FrameContext(time, None, None, (430, 700)))) for time in (1.26, 1.56, 2.31)
    ]
    assert start[810, 480, 2] == 255 and finish[810, 480, 0] == 255, diagnosis(
        "se reordenaron los gráficos", "se perdió el cambio original", "auto_inserts.py"
    )
    assert np.count_nonzero(middle[:, :, 0] == 255) > 1000 and np.count_nonzero(middle[:, :, 2] == 255) > 1000, diagnosis(
        "el segundo estado reemplazó al primero de golpe", "debe verse la transformación", "auto_inserts.py"
    )


def test_merely_adjacent_icons_from_different_families_do_not_hide_the_speaker(tmp_path):
    from scenes import TalkingScene

    inserts = [_illustration(tmp_path, "first", "blue", 0.24, 1.2), _illustration(tmp_path, "second", "red", 1.2, 2.62)]
    descriptions = [
        dict(id=name, family=name, start=item["start"], end=item["end"])
        for name, item in zip(["first", "second"], inserts)
    ]
    plan = native_plan(tmp_path, inserts=inserts, descriptions=descriptions)
    assert all(isinstance(scene_at(plan.scenes, time), TalkingScene) for time in (0.6, 1.2, 1.6)), diagnosis(
        "dos iconos independientes ocultaron la cara",
        "la proximidad no los convierte en una secuencia de estados",
        "auto_inserts.py",
    )


def test_spoken_closing_keyword_stays_above_the_face_without_duplication():
    from auto_plan import _captions
    from safe_layout import block_box, intrusions
    from text_layers import WordBlock
    from constants import YELLOW

    sentence = "Este es el primer paso. Comentá PLAN y te lo mando. Usalo mañana."
    words = [
        {"word": text, "start": index * 0.85, "end": index * 0.85 + 0.8} for index, text in enumerate(sentence.split())
    ]
    events = [
        dict(layer="graphic", kind="arrow", start=words[6]["start"], end=words[6]["end"], word_index=6),
        dict(layer="text", kind="emphasis", start=words[6]["start"], end=words[6]["end"], word_index=6),
    ]
    duration = words[-1]["end"] + 0.3
    captions = [block for block in _captions(words, duration, events) if isinstance(block, WordBlock)]
    assert [word.text for block in captions for word in block.words] == sentence.lower().replace("plan", "PLAN").replace(
        ".", ""
    ).split(), diagnosis("el cierre duplica o pierde texto", "la palabra autorizada aparece una vez", "auto_plan.py")
    title = next(block for block in captions if "PLAN" in block.layout_label())
    assert block_box(title)[3] < 520 and not intrusions(block_box(title)) and title.words[-1].color == YELLOW, diagnosis(
        "falta destacar el pedido sobre el rostro", "el cierre compite con los subtítulos", "auto_plan.py"
    )
    assert title.is_visible(title.moment_at(duration - 0.12)) and title.words[-1].start == words[6]["start"], diagnosis(
        "el pedido no quedó visible hasta el cierre", "se debe poder leer el llamado al final", "auto_plan.py"
    )


def test_neighboring_rendered_states_keep_the_same_projection(tmp_path):
    from video_io import FFMPEG
    from scenes import FrameContext

    entries = []
    metadata = []
    for number, color in enumerate(("blue", "green")):
        clip = tmp_path / f"{number}.mp4"
        subprocess.run(
            [
                FFMPEG,
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                f"color={color}:s=320x240:r=25:d=1",
                "-an",
                "-c:v",
                "libx264",
                str(clip),
            ],
            check=True,
        )
        start = 0.24 + number
        entries.append(dict(start=start, end=start + 1, path=str(clip)))
        metadata.append(dict(start=start, end=start + 1, id=f"state{number}", family="paper"))
    plan = native_plan(tmp_path, inserts=entries, descriptions=metadata)
    widths = []
    for time, channel in [(1.2, 2), (1.24, 1)]:
        scene = scene_at(plan.scenes, time)
        box = scene.layout_parts(time)[0].box
        widths.append(box[2] - box[0])
        frame = scene.render(FrameContext(time, None, None, (450, 810)))
        assert frame.getpixel((480, 810))[channel] > 90 and abs(widths[-1] / (box[3] - box[1]) - 4 / 3) < 0.01, diagnosis(
            "cambió la proporción del apoyo o se perdió un estado", "la animación 3D se deforma", "auto_inserts.py"
        )
    assert abs(widths[0] - widths[1]) <= 3, diagnosis(
        f"el apoyo salta de {widths[0]} a {widths[1]} píxeles", "se reinició el zoom entre dos estados", "auto_inserts.py"
    )


def test_voice_emphasis_uses_larger_lettering_and_adapts_the_camera_to_face_size(tmp_path):
    from auto_plan import build_job_plan
    from text_layers import WordBlock
    from safe_layout import block_box, intrusions
    from editorial.plan import build_plan

    words = [
        dict(word=text, start=i * 0.5, end=i * 0.5 + 0.4) for i, text in enumerate("Otro mundo. Otro mundo.".split())
    ]
    job = dict(
        input="source.mp4",
        output="out.mp4",
        hook=["Un mundo", "nuevo"],
        editorial={"cues": [{"word_index": 1, "intent": "focus", "strength": 0.6}]},
    )
    events = build_plan(words, 2.4, job)
    centers = np.tile([490.0, 730.0], (60, 1))
    small, close = [build_job_plan(job, words, events, 2.4, [], centers, span, tmp_path) for span in (120, 180)]
    regular, accented = [block for block in small.text_blocks if isinstance(block, WordBlock)][1:][::-1]
    assert accented.words[1].width > regular.words[1].width and not intrusions(block_box(accented)), diagnosis(
        "el foco del relato quedó igual que una palabra de paso",
        "el énfasis debe distinguirse por tamaño",
        "auto_plan.py",
    )
    assert small.framing_timeline.at(0.6)[1] > close.framing_timeline.at(0.6)[1], diagnosis(
        "un primer plano y una toma lejana reciben el mismo zoom",
        "el ojo debe guiar la escala del encuadre",
        "auto_plan.py",
    )


def test_rendered_scene_continues_the_kit_background(tmp_path):
    from video_io import FFMPEG
    from scenes import FrameContext
    from editorial.b_roll import MATTE

    clip = tmp_path / "scene.mp4"
    tone = "0x" + bytes(MATTE).hex()
    subprocess.run(
        [
            FFMPEG,
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"color={tone}:s=320x240:r=25:d=1",
            "-an",
            "-c:v",
            "libx264",
            str(clip),
        ],
        check=True,
    )
    plan = native_plan(tmp_path, inserts=[dict(start=0.24, end=1.24, path=str(clip))])
    scene = scene_at(plan.scenes, 0.8)
    frame = np.asarray(scene.render(FrameContext(0.8, None, None, (380, 770))))[:, :, :3].astype(int)
    assert np.max(np.abs(frame - MATTE)) < 5, diagnosis(
        "aparece un marco alrededor del apoyo generado", "el fondo tiene que continuar hasta el borde", "auto_inserts.py"
    )


def test_reviewer_recognizes_repeated_icons_and_the_whole_transition(tmp_path):
    from constants import CANVAS_SIZE, FRAMES_PER_SECOND
    from layout_record import LayoutRecorder
    from layout_checks import load_layout, check_graphic_scenes
    from results import WARNING
    from PIL import Image
    from render import _compose
    from scenes import FrameContext

    inserts = [
        _illustration(tmp_path, "first", "blue", 0.04, 0.40),
        _illustration(tmp_path, "second", "green", 0.64, 0.89),
        _illustration(tmp_path, "third", "red", 0.89, 1.25),
        _illustration(tmp_path, "again", "blue", 2.55, 3.1),
    ]
    descriptions = [
        dict(id=name, family=family, start=item["start"], end=item["end"])
        for name, family, item in zip(["icon", "one", "two", "icon"], ["icon", "set", "set", "icon"], inserts)
    ]
    plan = native_plan(tmp_path, inserts=inserts, descriptions=descriptions)
    frame = Image.new("RGB", CANVAS_SIZE, "#484854")
    with LayoutRecorder(CANVAS_SIZE, FRAMES_PER_SECOND) as recorder:
        for index in range(81):
            recorder.begin_frame(index)
            _compose(plan, FrameContext(index / 25, frame, None, (450, 820)), recorder)
        layout = load_layout(recorder.write(plan.output_path, 81))
    report = check_graphic_scenes(layout)
    assert report.status == WARNING and "se repite" in report.detail and "icon" in report.detail, diagnosis(
        f"no se detectó el gráfico repetido ({report.detail})",
        "se debe revisar la repetición incluso entre archivos distintos",
        "auto_inserts.py",
    )
    assert "one" in report.detail and "two" in report.detail and "menos" in report.detail, diagnosis(
        f"no se detectó la secuencia fugaz ({report.detail})", "cada secuencia cuenta como una escena", "auto_inserts.py"
    )


def test_opening_pulse_tracks_percussive_attacks_without_confusing_gain_with_energy():
    from sound import opening_pulse, SAMPLE_RATE
    from editorial_lint.direction import pulse_issue
    samples = np.zeros((SAMPLE_RATE * 8, 2))
    assert pulse_issue(opening_pulse(samples))
    for start in range(SAMPLE_RATE // 4, len(samples), SAMPLE_RATE // 4):
        samples[start:start+1200] = np.hanning(1200)[:, None]
    assert not pulse_issue(opening_pulse(samples))
    assert opening_pulse(samples * .1) == opening_pulse(samples)
    samples[:2*SAMPLE_RATE] = 0
    assert pulse_issue(opening_pulse(samples))
    samples[:1200] = np.hanning(1200)[:, None]
    assert opening_pulse(samples)["first"] == 0
    assert not pulse_issue(opening_pulse(samples))


def test_piece_can_turn_music_off_and_keep_the_dynamic_opening(tmp_path):
    from direction_guard import transition_times
    (tmp_path / "project.txt").write_text("para: ezequiel\nmusica: off\n")
    plan = native_plan(tmp_path, text=LONG_TALK, editorial={"cues": []})
    assert plan.music_path is None
    assert any(0 < time <= 1 for time in transition_times(plan))
    (tmp_path / "project.txt").write_text("para: ezequiel\nritmo: calm\n")
    calm = native_plan(tmp_path, text=LONG_TALK, editorial={"cues": []})
    assert calm.music_path == "tema.wav"
    assert not any(0 < time <= 1 for time in transition_times(calm))


def test_short_hook_is_ready_for_a_longer_join(tmp_path):
    from direction_guard import transition_times
    plan = native_plan(tmp_path, editorial={"cues": []})
    assert any(0 < time <= 1 for time in transition_times(plan))


def test_opening_photo_keeps_a_visible_transition(tmp_path):
    from PIL import Image
    from direction_guard import transition_times
    path = tmp_path / "photo.jpg"
    Image.new("RGB", (540, 960), "blue").save(path)
    plan = native_plan(tmp_path, text=LONG_TALK, inserts=[dict(path=str(path), start=0, end=2)])
    assert any(0 < time <= 1 for time in transition_times(plan))


def test_calm_profile_preserves_zoom_and_edge_protection(tmp_path):
    from editorial_lint.direction import zoom_directions
    (tmp_path / "project.txt").write_text("para: guido\nritmo: calm\n")
    plan = native_plan(tmp_path, text=LONG_TALK, zoom=.1, centers=np.tile([160., 760.], (600, 1)))
    assert plan.framing_timeline.keyframes[0][1].face_x == 0
    assert zoom_directions(plan.framing_timeline.base_zooms) == {"acercamiento", "alejamiento"}


def test_calm_opening_holds_even_during_a_list(tmp_path):
    (tmp_path / "project.txt").write_text("ritmo: calm\n")
    plan = native_plan(tmp_path, text="Sin jefe. Sin horarios. Sin excusas. " + LONG_TALK)
    assert plan.framing_timeline.keyframes[0][1].zoom == 1
    assert all(time > 1 for time in plan.framing_timeline.cut_times())


def test_compound_focus_builds_together_without_a_premature_stroke(tmp_path):
    from auto_plan import StageCaption, Accent
    text = "Usá inteligencia artificial para crear un video animado. " + LONG_TALK
    plan = native_plan(tmp_path, text=text, editorial={"cues": [dict(word_index=1, intent="focus")]})
    concept = next(block for block in plan.text_blocks if isinstance(block, StageCaption)
                   and any(word.text == "INTELIGENCIA" for word in block.words))
    assert [word.text for word in concept.words] == ["INTELIGENCIA", "ARTIFICIAL"]
    assert concept.words[0].start < concept.words[1].start < concept.end
    assert all(word.weight == "heavy" for word in concept.words)
    assert not any(isinstance(block, Accent) and block.caption is concept for block in plan.text_blocks)


def test_list_emphasizes_every_item_on_the_spoken_beat(tmp_path):
    from auto_plan import StageCaption
    plan = native_plan(tmp_path, text="Elegí marca, modelo y año. " + LONG_TALK)
    group = next(block for block in plan.text_blocks if isinstance(block, StageCaption)
                 and any(word.text == "MARCA" for word in block.words))
    assert [word.text for word in group.words] == ["MARCA", "MODELO", "Y", "AÑO"]
    assert [word.start for word in group.words] == pytest.approx([.28, .56, .84, 1.12])

    from PIL import Image
    for time, expected in [(.4, 0), (.68, 1), (1.19, 3)]:
        accented = []
        for index in (0, 1, 3):
            canvas = Image.new("RGBA", (1080, 1920))
            group.draw(canvas, group.moment_at(time), only_word=index)
            pixels = np.asarray(canvas)
            if np.any((pixels[..., 0] > 185) & (pixels[..., 2] < 80) & (pixels[..., 3] > 150)):
                accented.append(index)
        assert accented == [expected]


def test_pixel_backdrop_uses_the_active_footage_only_when_requested(tmp_path):
    from PIL import Image
    from direction_guard import apply_backdrop, project_preferences
    from pixel_stage import PixelStageScene, StageActor
    from scenes import FrameContext
    plan = native_plan(tmp_path)
    stage = PixelStageScene(0, 2, [StageActor("robot", ((0, (480, 715)),), 0, height=310)])
    plan.scenes.append(stage)
    footage = Image.new("RGB", (1080, 1920), "red")
    context = FrameContext(.7, footage, None, (540, 850))
    record = tmp_path / "project.txt"
    record.write_text("para: guido\n")
    apply_backdrop(plan, project_preferences(plan.output_path))
    red, green, blue = stage.render(context).getpixel((155, 730))
    assert red > green + 50 and red > blue + 50
    record.write_text("para: guido\nfondo: style\n")
    apply_backdrop(plan, project_preferences(plan.output_path))
    assert stage.render(context).getpixel((155, 730))[0] < red
