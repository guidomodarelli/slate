"""Exercise the automatic plan with the native compositor and verifier."""

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

ENGINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ENGINE))
from auto_eyes import MissingSubject, complete_track, detect_landmarks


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


def native_plan(folder, *, zoom=1.0, music_level=-20, inserts=()):
    from auto_plan import build_job_plan
    from thresholds import KIT_FOLDER

    sys.path.append(str(Path(KIT_FOLDER) / "tools"))
    from editorial.plan import build_plan

    words = [
        {"word": word, "start": 0.28 * i, "end": 0.28 * i + 0.24}
        for i, word in enumerate("Es un error. Probá un plan, controlá todo y volvé.".split())
    ]
    job = dict(
        input=str(folder / "corte.mp4"),
        output=str(folder / "salida.mp4"),
        hook=["Antes de", "empezar"],
        b_roll=list(inserts),
        music="tema.wav",
        music_level_db=music_level,
        editorial={
            "zoom": zoom,
            "cues": [{"word_index": 2, "intent": "warning"}, {"word_index": 9, "intent": "action"}],
            "gap": 1.5,
        },
    )
    duration = 3.25
    events = build_plan(words, duration, job)
    centers = np.tile(np.array([485.0, 760.0]), (int(duration * 25), 1))
    return build_job_plan(job, words, events, duration, [1.25], centers, 130, folder)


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
    from render import _scene_at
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
    assert isinstance(_scene_at(plan.scenes, 0.2), TalkingScene), diagnosis(
        "se perdió el plano de la introducción", "la escena aparece antes de tiempo", "auto_plan.py"
    )
    for time, channel, expected_ratio in [(0.28, 2, 2), (1.18, 2, 2), (1.2, 1, 4 / 3), (2.16, 1, 4 / 3)]:
        scene = _scene_at(plan.scenes, time)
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
    assert isinstance(_scene_at(plan.scenes, 2.24), TalkingScene), diagnosis(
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
    from render import _draw, _element_time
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
                moment = _element_time(block, time)
                if block.is_visible(moment):
                    _draw(block, index, canvas, moment, FRONT_LAYER, recorder)
        elements = recorder.as_dict(21)["elements"]
    stroke = next(element for element in elements if element["kind"] == "graphic")
    word = next(element for element in elements if element["label"] == "hora")
    edges = {frame: bottom for frame, _, _, _, bottom in word["boxes"]}
    for frame, _, top, _, _ in stroke["boxes"]:
        if frame > 4:
            assert frame in edges and 0 <= top - edges[frame] <= 36, diagnosis(
                f"el trazo de énfasis subrayó otra línea en {frame}", "contradice la voz", "auto_plan.py"
            )


def test_inserts_get_a_sound_and_do_not_double_existing_accents(tmp_path):
    from PIL import Image

    asset = tmp_path / "insert.png"
    Image.new("RGB", (220, 140), "green").save(asset)
    plan = native_plan(
        tmp_path,
        inserts=[{"start": 0.56, "end": 1.8, "path": str(asset)}, {"start": 1.8, "end": 2.48, "path": str(asset)}],
    )
    times = [round(event.time, 2) for event in plan.sound_events]
    assert times.count(0.56) == times.count(1.8) == 1, diagnosis(
        f"apoyos mudos o con efectos duplicados ({times})", "la aparición no se oye", "auto_plan.py"
    )


def test_short_words_wait_for_a_readable_stack_and_keep_authorized_capitals():
    from auto_plan import _captions
    from layout_record import LayoutRecorder
    from text_layers import FRONT_LAYER
    from constants import CANVAS_SIZE, FRAMES_PER_SECOND
    from PIL import Image
    from render import _draw, _element_time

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
                moment = _element_time(block, time)
                if block.is_visible(moment):
                    _draw(block, index, canvas, moment, FRONT_LAYER, recorder)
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
    assert effects[.4] == "impact" and len(effects) == len(plan.sound_events) == len(cuts), diagnosis(
        f"se perdió el acento o se superponen sonidos ({effects})", "el énfasis de voz se tapa", "auto_plan.py")
    assert effects[1.2] != effects[1.6], diagnosis(
        "los dos apoyos usan el mismo sonido", "no se distingue la entrada del siguiente paso", "auto_plan.py")
    assert len({effects[.8], effects[2.0], effects[2.4]}) > 1, diagnosis(
        "un único barrido cubre la secuencia", "el montaje se vuelve mecánico", "auto_plan.py")
    assert all(sound.level in ("subtle", "medium") for sound in plan.sound_events), diagnosis(
        "un efecto automático usa intensidad alta", "la voz debe quedar adelante", "auto_plan.py")


def test_short_cuts_do_not_repeat_the_same_whoosh():
    from auto_plan import _sounds

    cuts = [.3, .8, 1.2, 1.6, 2.0, 3.5, 5.0]
    effects = _sounds([], cuts, [])
    assert [event.time for event in effects] == cuts and len({event.kind for event in effects}) >= 2, diagnosis(
        "los cortes rápidos repiten el barrido", "distraen en vez de acompañar la voz", "auto_plan.py")


@pytest.mark.parametrize("accent", [32.36, 32.355])
def test_a_cut_before_an_insert_always_has_sound_even_near_a_following_beat(accent):
    from auto_plan import _sounds

    events = [{"layer": "sfx", "kind": "click", "start": accent, "strength": .5}]
    effects = _sounds(events, [32.2331], [{"start": 32.24, "end": 33.09}])
    assert len(effects) == 2 and abs(effects[0].time - 32.2331) < .01, diagnosis(
        "se perdió el sonido del corte anterior a la palabra", "la entrada de apoyo quedó muda", "auto_plan.py")
    assert effects[-1].time == accent and effects[-1].kind == "click", diagnosis(
        "se perdió el acento de voz solicitado", "los sonidos de corte tienen menor prioridad", "auto_plan.py")
