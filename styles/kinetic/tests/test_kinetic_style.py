"""Pruebas de comportamiento del motor kinético (encuadre, textos animados, transiciones, máscara y sonido).

Correr con el Python del kit (no necesita pytest):  python styles/kinetic/tests/test_kinetic_style.py
Si pytest está instalado, también las encuentra:     python -m pytest styles/kinetic/tests
"""
import contextlib
import io
import json
import math
import os
import pickle
import shutil
import subprocess
import sys
import tempfile
import traceback

import numpy as np
from PIL import Image, ImageDraw

ENGINE_FOLDER = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ENGINE_FOLDER)

from constants import (BLOCK_EXIT_SECONDS, CANVAS_SIZE, FACE_SOURCE_POINT, FOLLOW_BLUE, FONT_UI,  # noqa: E402
                       FRAMES_PER_SECOND, INK, SOCIAL_DARK_BACKGROUND, WHITE, WORD_SPACE_EM, YELLOW)
from effects import zoom_blur  # noqa: E402
from frame_composer import scene_at  # noqa: E402
from framing import (Framing, FramingTimeline, apply_framing, apply_framing_to_size, coverage_zoom,  # noqa: E402
                     crop_center, face_framing, map_point)
from graphics import make_card  # noqa: E402
from motion import gaussian_blur_rgba  # noqa: E402
from overlays import FollowTap, LevelUpBurst, Overlay, RobotRun, RobotTeach, RobotWave, StopwatchSpin  # noqa: E402
from pixel_assets import make_pixel_hand, make_pixel_text  # noqa: E402
from pixel_detail import DETAIL  # noqa: E402
from pixel_robot import PIXEL_LOOKS, pixel_size_for, render_pixel_robot  # noqa: E402
from robot import RobotPose  # noqa: E402
from scenes import ANALYSIS_HIGHLIGHT_WORDS, AnalysisColumn, FrameContext  # noqa: E402
from segmentation import person_mask, wall_foreground_share  # noqa: E402
from sound import SoundEvent, chime, click, impact, pop, tick, whoosh  # noqa: E402
from text_layers import (BEHIND_LAYER, FRONT_LAYER, TitleLine, WordBlock, WordSpec, build_karaoke,  # noqa: E402
                         build_stack, build_title)
from transcript import CutList, Transcript, TranscriptError  # noqa: E402
from typography import (GROTESK_ON_LIGHT, draw_text_with_emoji, load_font, render_sprite,  # noqa: E402
                        text_length_with_emoji, wrap_text_with_emoji)
from ui_elements import (AVATAR_DIAMETER, AVATAR_POSITION, DOCUMENT_STYLES, InstagramProfile,  # noqa: E402
                         ProfileFlowScreen, ProfileFlowTimes,
                         format_count, load_instagram_profile, make_document, make_follow_button)
from video_io import FFMPEG, TRAILING_REPEAT_LIMIT, FrameReader, VideoReadError, read_frame_at  # noqa: E402
import disk_cache  # noqa: E402
import fonts  # noqa: E402
import kinetic_paths  # noqa: E402,F401  (verification/: los contratos con el verificador)
import legibility  # noqa: E402
import safe_layout  # noqa: E402
from reel_contracts import (CUTS_MANIFEST_SUFFIX, EYES_SUFFIX, LAYOUT_SCHEMA,  # noqa: E402
                            WORDS_SUFFIX, companion_path)

# Sin esto, con la salida redirigida (cp1252 en Windows) el ✔ de cada prueba rompe la suite aunque las pruebas pasen.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

COLOR_TOLERANCE = 30

PIXEL_TOLERANCE = 2
FLOAT_TOLERANCE = 1e-6

# Variables que hacen que Python escriba en UTF-8 por su cuenta: sin ellas, un pipe en Windows usa cp1252
ENCODING_VARIABLES = ("PYTHONIOENCODING", "PYTHONUTF8")
PIPE_RENDER_SECONDS = 1.0
PIPE_RENDER_TIMEOUT_SECONDS = 180
RAW_TONE_HZ = 220
ERROR_TAIL_CHARACTERS = 600


def _raises(error_type, function, *arguments, **keyword_arguments):
    try:
        function(*arguments, **keyword_arguments)
    except error_type:
        return True
    return False


def _marker_source(point, radius=6):
    image = Image.new("RGB", CANVAS_SIZE, (0, 0, 0))
    ImageDraw.Draw(image).ellipse([point[0] - radius, point[1] - radius, point[0] + radius, point[1] + radius], fill=WHITE)
    return image


def _bright_centroid(image):
    pixels = np.asarray(image.convert("L"), dtype=np.float32)
    rows, columns = np.nonzero(pixels > 128)
    return columns.mean(), rows.mean()


def _alpha_sum(canvas):
    return int(np.asarray(canvas.getchannel("A"), dtype=np.int64).sum())


def test_framing_puts_the_face_where_requested():
    framing = Framing(1.3, 420, 900, rotation_deg=2.0)
    framed = apply_framing(_marker_source(FACE_SOURCE_POINT), framing, framing.zoom)
    center_x, center_y = _bright_centroid(framed)
    assert abs(center_x - 420) < PIXEL_TOLERANCE and abs(center_y - 900) < PIXEL_TOLERANCE


def test_map_point_matches_the_rendered_image():
    framing = Framing(1.5, 600, 700, rotation_deg=-3.0)
    source_point = (800, 900)
    framed = apply_framing(_marker_source(source_point), framing, framing.zoom)
    expected_x, expected_y = map_point(framing, framing.zoom, source_point)
    center_x, center_y = _bright_centroid(framed)
    assert abs(center_x - expected_x) < PIXEL_TOLERANCE and abs(center_y - expected_y) < PIXEL_TOLERANCE


def test_coverage_zoom_never_leaves_black_borders():
    framing = Framing(1.0, 300, 500, rotation_deg=3.0)
    zoom = coverage_zoom(framing, framing.zoom)
    framed = np.asarray(apply_framing(Image.new("RGB", CANVAS_SIZE, WHITE), framing, zoom))
    assert zoom > framing.zoom
    assert framed.min() > 200


def test_framing_timeline_switches_on_cuts_and_reports_distance_to_next_cut():
    timeline = FramingTimeline([(0.0, Framing(1.1, 640, 690)), (2.0, Framing(1.4, 700, 790))])
    first, _, _, until_cut = timeline.at(1.5)
    second, _, since_cut, _ = timeline.at(2.25)
    assert first.face_x == 640 and second.face_x == 700
    assert abs(until_cut - 0.5) < FLOAT_TOLERANCE and abs(since_cut - 0.25) < FLOAT_TOLERANCE
    assert timeline.cut_times() == [2.0]


def test_word_block_draws_only_between_its_start_and_its_exit():
    block = WordBlock(build_stack([[WordSpec("hola", 1.0), WordSpec("mundo", 1.4, YELLOW)]], size=100),
                      anchor=(100, 800), end=2.0, exit_style="fade")
    after_exit = 2.0 + BLOCK_EXIT_SECONDS + 0.01
    drawn = {}
    for time in (0.5, 1.2, 1.8, after_exit):
        canvas = Image.new("RGBA", CANVAS_SIZE, (0, 0, 0, 0))
        block.draw(canvas, time)
        drawn[time] = _alpha_sum(canvas)
    assert drawn[0.5] == 0
    assert drawn[1.2] > 0
    assert drawn[1.8] > drawn[1.2]
    assert drawn[after_exit] == 0


def test_word_block_rejects_unknown_exit_style():
    assert _raises(ValueError, WordBlock, build_stack([[WordSpec("hola", 0.0)]], size=80), anchor=(0, 0), end=1.0,
                   exit_style="explode")


def _gaps_between(placed_words):
    """Hueco horizontal entre cada palabra y la siguiente de una misma línea (entre sus cajas de texto)."""
    return [(right.center_x - right.width / 2) - (left.center_x + left.width / 2)
            for left, right in zip(placed_words, placed_words[1:])]


def test_title_lines_keep_normal_word_spacing_even_under_a_wide_heavy_line():
    serif_size = 76
    placed = build_title([TitleLine("serif", [WordSpec("usá", 0.0), WordSpec("la", 0.1), WordSpec("IA", 0.2),
                                              WordSpec("para", 0.3)]),
                          TitleLine("heavy", [WordSpec("potenciar", 0.4, YELLOW)]),
                          TitleLine("serif", [WordSpec("tu", 0.5), WordSpec("trabajo", 0.6)])],
                         max_width=960, serif_size=serif_size)
    normal_space = WORD_SPACE_EM * serif_size
    for line in (placed[0:4], placed[5:7]):
        for gap in _gaps_between(line):
            assert abs(gap - normal_space) < 1.0, f"hueco de {gap:.0f}px entre palabras (debería ser {normal_space:.0f}px)"
    assert placed[4].entrance == "slam" and placed[0].entrance == "fade"


def _glyph_rows(placed_words, anchor):
    """Filas con letra blanca sólida (sin sombra ni brillo) al dibujar solo esas palabras, ya quietas."""
    canvas = Image.new("RGBA", CANVAS_SIZE, (0, 0, 0, 0))
    WordBlock(placed_words, anchor, end=10.0).draw(canvas, 5.0)
    pixels = np.asarray(canvas, dtype=np.int16)
    solid = (pixels[..., 3] > 230) & (pixels[..., :3].min(axis=2) > 230)
    return np.nonzero(solid.any(axis=1))[0]


def test_title_lines_never_overlap_each_other():
    """Cada línea, dibujada sola, tiene que quedar entera por debajo de la anterior (sin compartir filas)."""
    lines = [TitleLine("serif", [WordSpec("usá", 0.0), WordSpec("la", 0.0), WordSpec("IA", 0.0), WordSpec("para", 0.0)]),
             TitleLine("heavy", [WordSpec("potenciar", 0.0)]),
             TitleLine("serif", [WordSpec("tu", 0.0), WordSpec("trabajo", 0.0)])]
    placed = build_title(lines, max_width=960, serif_size=76)
    previous_bottom = -1
    first_word = 0
    for line_number, line in enumerate(lines, start=1):
        rows = _glyph_rows(placed[first_word:first_word + len(line.words)], anchor=(540, 300))
        first_word += len(line.words)
        assert rows.size > 0
        assert rows.min() > previous_bottom, f"la línea {line_number} se encima con la anterior"
        previous_bottom = rows.max()


def test_stack_lines_keep_normal_word_spacing():
    size = 120
    placed = build_stack([[WordSpec("si", 0.0), WordSpec("aprendieras", 0.1)], [WordSpec("a", 0.2), WordSpec("aprovechar", 0.3)]],
                         size=size, align="right")
    for line in (placed[0:2], placed[2:4]):
        for gap in _gaps_between(line):
            assert abs(gap - WORD_SPACE_EM * size) < 1.0


def test_a_title_line_can_go_behind_the_subject_while_the_rest_stays_in_front():
    block = WordBlock(build_title([TitleLine("heavy", [WordSpec("potenciar", 0.0, YELLOW)], behind_subject=True),
                                   TitleLine("serif", [WordSpec("tu", 0.0), WordSpec("trabajo", 0.0)])], max_width=900),
                      anchor=(540, 200), end=5.0)
    behind_canvas = Image.new("RGBA", CANVAS_SIZE, (0, 0, 0, 0))
    front_canvas = Image.new("RGBA", CANVAS_SIZE, (0, 0, 0, 0))
    block.draw(behind_canvas, 1.0, BEHIND_LAYER)
    block.draw(front_canvas, 1.0, FRONT_LAYER)
    assert block.has_words_behind()
    assert _alpha_sum(behind_canvas) > _alpha_sum(front_canvas) > 0
    front_only = WordBlock(build_stack([[WordSpec("hola", 0.0)]], size=80), anchor=(100, 100), end=5.0)
    empty = Image.new("RGBA", CANVAS_SIZE, (0, 0, 0, 0))
    front_only.draw(empty, 1.0, BEHIND_LAYER)
    assert not front_only.has_words_behind() and _alpha_sum(empty) == 0


def test_karaoke_shows_one_word_at_a_time():
    blocks = build_karaoke([WordSpec("una", 0.0), WordSpec("palabra", 0.5), WordSpec("sola", 1.0)], anchor=(540, 900),
                           size=60, end=1.5)
    visible_at = {time: [index for index, block in enumerate(blocks) if block.is_visible(time) and time < block.end]
                  for time in (0.2, 0.7, 1.2)}
    assert visible_at == {0.2: [0], 0.7: [1], 1.2: [2]}


def test_a_kinetic_plan_cannot_request_light_leaks():
    from render import ReelPlan

    assert _raises(TypeError, ReelPlan, video_path="cut.mp4", output_path="reel.mp4", scenes=[], text_blocks=[],
                   framing_timeline=None, eye_tracking_start=(0.0, FACE_SOURCE_POINT), light_leaks=[1.5])


def test_a_cut_between_angles_gets_a_zoom_blur_and_frames_away_from_it_stay_sharp():
    """Guido, 03/12/2026: the transitions come back. The frames next to a cut between angles get the zoom blur (the
    strongest one on the cut frame), and a frame away from any cut is the plain framing."""
    from scenes import TalkingScene
    timeline = FramingTimeline([(0.0, Framing(1.1, 640, 690)), (2.0, Framing(1.4, 700, 790))])
    scene = TalkingScene(0.0, 4.0, timeline)
    display = _noise_image(CANVAS_SIZE)
    frame_seconds = 1 / FRAMES_PER_SECOND

    def rendered_and_plain(time):
        framing, zoom, _, _ = timeline.at(time)
        plain = np.asarray(apply_framing(display, framing, zoom)).astype(np.int16)
        rendered = np.asarray(scene.render(FrameContext(time, display, None, FACE_SOURCE_POINT))).astype(np.int16)
        return rendered, plain

    differences = {}
    for time in (2.0 - frame_seconds, 2.0, 2.0 + frame_seconds):
        rendered, plain = rendered_and_plain(time)
        differences[time] = float(np.abs(rendered - plain).mean())
        assert differences[time] > 1.0, (
            f"ERROR: el cuadro de {time:.2f} s, junto al corte de ángulo de 2.00 s, sale igual al encuadre (diferencia "
            f"media {differences[time]:.2f}). POR QUÉ: Guido volvió a pedir el zoom con desenfoque en los cortes "
            f"(styles/kinetic/STYLE.md, regla del 03/12/2026). CÓMO: TalkingScene.render (styles/kinetic/scenes.py) "
            f"aplica zoom_blur en los ZOOM_BLUR_FRAMES cuadros de cada lado del corte.")
    assert differences[2.0] > differences[2.0 + frame_seconds], ("el cuadro del corte es el más desenfocado",
                                                                 differences)
    rendered, plain = rendered_and_plain(1.0)
    assert np.array_equal(rendered, plain), "lejos de un corte, el encuadre queda nítido"


def test_a_pixelate_on_a_cut_turns_the_composed_frame_into_blocks_only_around_its_peak():
    """Guido, 03/12/2026: the pixelate comes back as a transition the plan asks for on a cut
    (ReelPlan(pixelates=[Pixelate(segundo)])). On the peak the whole frame is made of PIXELATE_MAX_BLOCK_PX blocks;
    PIXELATE_HALF_SECONDS away from it the frame is the same as without the pixelate."""
    from constants import PIXELATE_HALF_SECONDS, PIXELATE_MAX_BLOCK_PX
    from effects import Pixelate
    from render import ReelPlan, _compose
    from scenes import TalkingScene
    timeline = FramingTimeline([(0.0, Framing(1.0, *FACE_SOURCE_POINT))])

    def plan(pixelates):
        return ReelPlan(video_path="", output_path="", scenes=[TalkingScene(0.0, 4.0, timeline)], text_blocks=[],
                        framing_timeline=timeline, eye_tracking_start=(0.0, FACE_SOURCE_POINT), pixelates=pixelates,
                        defocus_intro=False)

    display = _noise_image(CANVAS_SIZE)
    with_pixelate, without = plan([Pixelate(2.0)]), plan([])

    def frame(reel_plan, time):
        return _compose(reel_plan, FrameContext(time, display, None, FACE_SOURCE_POINT))

    peak = frame(with_pixelate, 2.0)
    row = peak[CANVAS_SIZE[1] // 2, :, 0]
    changes = int((np.diff(row.astype(np.int16)) != 0).sum())
    assert changes <= CANVAS_SIZE[0] // PIXELATE_MAX_BLOCK_PX + 1, (
        f"ERROR: en el pico del pixelado la fila del medio cambia de color {changes} veces; con bloques de "
        f"{PIXELATE_MAX_BLOCK_PX} px tendrían que ser {CANVAS_SIZE[0] // PIXELATE_MAX_BLOCK_PX} como mucho. POR QUÉ: "
        f"Guido volvió a pedir el pixelado en los cortes (regla del 03/12/2026). CÓMO: _compose "
        f"(styles/kinetic/render.py) aplica cada Pixelate de plan.pixelates al cuadro.")
    assert not np.array_equal(peak, frame(without, 2.0))
    away = 2.0 + PIXELATE_HALF_SECONDS + 0.01
    assert np.array_equal(frame(with_pixelate, away), frame(without, away)), "lejos del pico, el cuadro no cambia"


def test_person_mask_separates_a_saturated_person_from_a_grey_wall():
    analysis = np.full((960, 540, 3), 120, np.uint8)
    analysis[260:960, 170:370] = (200, 40, 40)
    analysis[150:260, 190:350] = (60, 45, 35)
    small = person_mask(analysis, (540, 600))
    assert small.size == (540, 960), "la máscara queda a la resolución del cuadro de análisis"
    # Encuadrada sin zoom (la cara del crudo en su mismo lugar) vuelve al tamaño del lienzo sin agrandarla antes
    framed = apply_framing(small, Framing(1.0, *FACE_SOURCE_POINT), 1.0, source_scale=small.width / CANVAS_SIZE[0])
    mask = np.asarray(framed, dtype=np.float32) / 255
    assert framed.size == CANVAS_SIZE
    assert mask[1400, 540] > 0.9
    assert mask[400, 540] > 0.9
    assert mask[400, 100] < 0.1 and mask[1400, 1000] < 0.1


def _far_face_under_a_dark_ceiling():
    """Un cuadro de análisis (540×960) como los de #4: la persona lejos de la cámara (cara chica), una pared clara, el
    techo arriba con la junta techo–pared oscura (parece persona) dentro de la zona donde se busca la cabeza, y un
    cuadro colgado oscuro pegado al pelo. Devuelve el cuadro y el centro de los ojos en píxeles del crudo."""
    frame = np.full((960, 540, 3), 200, np.uint8)                 # pared gris clara
    frame[:235] = 170                                             # techo
    frame[235:250] = 70                                           # la junta techo–pared, oscura
    frame[300:360, 318:360] = (60, 50, 45)                        # cuadro colgado oscuro, tocando el pelo
    frame[320:380, 220:320] = (40, 30, 25)                        # pelo
    frame[370:520, 225:315] = (200, 150, 120)                     # cara (piel saturada)
    frame[425:436, 240:258] = frame[425:436, 282:300] = 235       # el blanco de los ojos (parece pared)
    frame[485:496, 255:285] = 235                                 # dientes
    frame[520:560, 250:290] = (200, 150, 120)                     # cuello
    frame[560:, 120:420] = (30, 30, 35)                           # remera oscura
    return frame, (540, 860)


def test_person_mask_starts_the_head_at_the_hair_connected_to_the_face_not_at_a_dark_ceiling():
    """En #4 (la persona lejos, la cara chica) «SEGUNDO» y «TERCERO», detrás de la persona, perdían una letra en el
    techo: la cabeza se rellenaba desde lo primero que parecía persona contando desde arriba (la junta del techo), así
    que todo el rectángulo de la zona de la cabeza, con la pared y el techo, era «persona». Ahora la cabeza es lo
    conectado con la cara: el pelo, la cara con sus ojos y dientes, y lo que la toca (el cuadro colgado), pero no la
    pared de arriba, la de los costados ni la que queda debajo del cuadro."""
    frame, eyes = _far_face_under_a_dark_ceiling()
    mask = np.asarray(person_mask(frame, eyes), np.float32) / 255
    wall = {"la pared entre el techo y el pelo": (270, 290), "la junta del techo": (200, 242),
            "la pared al lado de la cara": (180, 450), "la pared debajo del cuadro colgado": (345, 450)}
    for name, (x, y) in wall.items():
        assert mask[y, x] < 0.1, f"{name} ({x}, {y}) quedó como persona ({mask[y, x]:.2f})"
    for name, (x, y) in {"el pelo": (270, 340), "el ojo izquierdo": (249, 430), "el ojo derecho": (291, 430),
                         "los dientes": (270, 490), "el cuello": (270, 540), "la remera": (270, 800)}.items():
        assert mask[y, x] > 0.9, f"{name} ({x}, {y}) no quedó como persona ({mask[y, x]:.2f})"


def test_person_mask_leaves_the_head_empty_when_nothing_looks_like_a_person_around_the_eyes():
    """Si alrededor de los ojos no hay nada que parezca persona (el punto de los ojos cayó en la pared), la zona de la
    cabeza no se rellena: antes, igual se rellenaba desde lo primero oscuro de arriba."""
    frame, _ = _far_face_under_a_dark_ceiling()
    mask = np.asarray(person_mask(frame, (900, 860)), np.float32) / 255
    assert mask[:600].max() < 0.1, "sin cara alrededor de los ojos, arriba de los hombros no hay persona"
    assert mask[800, 270] > 0.9, "debajo de los hombros sigue lo que parece persona"


def test_synthesized_sounds_are_stereo_and_bounded():
    for sound in (whoosh(), impact(), click()):
        assert sound.ndim == 2 and sound.shape[1] == 2
        assert np.isfinite(sound).all() and np.abs(sound).max() <= 1.5


def test_sound_event_takes_its_family_level_by_default_and_rejects_unknown_values():
    """Guido (30/11/2026): los «boom» (golpe, whoosh) van de vez en cuando y pueden ser fuertes; los de interfaz (pop,
    tick, click, soft_whoosh, chime) van sutiles. Cada efecto pide su intensidad (level) y, si no la pide, toma la de su
    familia; un efecto de interfaz no puede ir fuerte."""
    from reel_contracts import SOUND_FAMILY_ACCENT, SOUND_FAMILY_INTERFACE, SOUND_LEVEL_MEDIUM, SOUND_LEVEL_STRONG, SOUND_LEVEL_SUBTLE
    from sound import sound_family
    assert sound_family("impact") == SOUND_FAMILY_ACCENT and sound_family("whoosh") == SOUND_FAMILY_ACCENT
    for kind in ("pop", "tick", "click", "soft_whoosh", "chime"):
        assert sound_family(kind) == SOUND_FAMILY_INTERFACE, kind
        assert SoundEvent(1.0, kind).level == SOUND_LEVEL_SUBTLE, kind
    assert SoundEvent(1.0, "impact").level == SOUND_LEVEL_MEDIUM
    assert SoundEvent(1.0, "impact", SOUND_LEVEL_STRONG).level == SOUND_LEVEL_STRONG
    assert _raises(ValueError, SoundEvent, 1.0, "pop", SOUND_LEVEL_STRONG)
    assert _raises(ValueError, SoundEvent, 1.0, "impact", "fortísimo")
    assert _raises(ValueError, SoundEvent, 1.0, "explosion")
    assert _raises(TypeError, SoundEvent, 1.0, "whoosh", align="start")


def _voice_file(folder, voice_dbfs, seconds=4.0, voiced_from=3.0):
    """Una «voz» de prueba: silencio y, desde voiced_from, ruido rosado al nivel pedido (dBFS de su RMS)."""
    from sound import SAMPLE_RATE
    import wave
    rng = np.random.default_rng(7)
    samples = np.zeros((int(seconds * SAMPLE_RATE), 2), np.float32)
    voiced = rng.standard_normal(int((seconds - voiced_from) * SAMPLE_RATE)).astype(np.float32)
    voiced *= 10 ** (voice_dbfs / 20) / np.sqrt(np.mean(np.square(voiced)))
    samples[int(voiced_from * SAMPLE_RATE):int(voiced_from * SAMPLE_RATE) + len(voiced)] = voiced[:, None]
    path = os.path.join(folder, f"voz_{abs(voice_dbfs):.0f}.wav")
    with wave.open(path, "wb") as wav_file:
        wav_file.setnchannels(2)
        wav_file.setsampwidth(2)
        wav_file.setframerate(SAMPLE_RATE)
        wav_file.writeframes((samples * 32767).astype(np.int16).tobytes())
    return path


def _synthetic_track(path):
    """Keep the measured level of the synthetic test signal."""
    from studio_audio import prepare_voice
    return prepare_voice(path, path, None, enabled=False)


def test_effects_sit_where_their_level_says_relative_to_the_voice_not_to_full_scale():
    """La v2 de «La cocina» (30/11/2026): los golpes y los pop sonaban 9 dB por encima de la voz, porque su volumen era
    fijo respecto del máximo del archivo y esa voz es baja (−39 dBFS en sus partes fuertes); al llevar el reel a −14
    LUFS subían con ella. Ahora cada efecto se mide contra la voz: con una voz baja o alta queda igual de lejos."""
    from reel_contracts import SOUND_LEVEL_STRONG
    from sound import SAMPLE_RATE, SOUND_LEVEL_DB, build_soundtrack, levels_db, peak_sound
    with tempfile.TemporaryDirectory() as folder:
        for voice_dbfs in (-40.0, -20.0):
            voice = _voice_file(folder, voice_dbfs)
            mix = os.path.join(folder, "mezcla.wav")
            events = [peak_sound(0.5, "pop"), peak_sound(1.5, "impact", SOUND_LEVEL_STRONG)]
            report = build_soundtrack(_synthetic_track(voice), events, mix)
            assert abs(report.voice_reference_dbfs - voice_dbfs) < 1.0, report.voice_reference_dbfs
            samples = _read_stereo_wav(mix)
            pop_level = levels_db(samples[:int(1.0 * SAMPLE_RATE)]).max() - report.voice_reference_dbfs
            impact_level = levels_db(samples[int(1.2 * SAMPLE_RATE):int(2.9 * SAMPLE_RATE)]).max() - report.voice_reference_dbfs
            assert abs(pop_level - SOUND_LEVEL_DB["interface"]["subtle"]) < 1.0, (voice_dbfs, pop_level)
            assert abs(impact_level - SOUND_LEVEL_DB["accent"]["strong"]) < 1.0, (voice_dbfs, impact_level)
            assert [effect.kind for effect in report.effects] == ["pop", "impact"]
            assert abs(report.effects[0].above_voice_db - pop_level) < 0.5, report.effects[0]
            assert abs(report.effects[1].time - 1.5) < 1e-6 and report.effects[1].level == SOUND_LEVEL_STRONG


def test_a_soundtrack_without_voice_fails_explicitly():
    """Sin voz no hay contra qué medir a los efectos: el render lo dice en vez de inventar un volumen."""
    from sound import SAMPLE_RATE, build_soundtrack, peak_sound
    with tempfile.TemporaryDirectory() as folder:
        voice = os.path.join(folder, "silencio.wav")
        subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", f"anullsrc=r={SAMPLE_RATE}:cl=stereo",
                        "-t", "2", voice], check=True)
        try:
            build_soundtrack(_synthetic_track(voice), [peak_sound(0.5, "pop")], os.path.join(folder, "mezcla.wav"))
        except ValueError as error:
            assert "voz" in str(error) and "silencio.wav" in str(error), error
        else:
            raise AssertionError("una mezcla sin voz tenía que fallar")


def test_the_render_leaves_the_sound_record_next_to_the_reel():
    """A mix record reports the active effects and their level relative to the voice."""
    from reel_contracts import (SOUND_EFFECTS_KEY, SOUND_LIGHT_LEAKS_KEY, SOUND_SCHEMA, SOUND_SUFFIX,
                                SOUND_VOICE_REFERENCE_KEY)
    from render import write_sound_record
    from sound import build_soundtrack, peak_sound
    with tempfile.TemporaryDirectory() as folder:
        voice = _voice_file(folder, -30.0)
        reel = os.path.join(folder, "mezcla.wav")
        report = build_soundtrack(_synthetic_track(voice), [peak_sound(0.5, "click")], reel)
        path = write_sound_record(reel, report)
        assert path == companion_path(reel, SOUND_SUFFIX)
        with open(path, encoding="utf-8") as record_file:
            record = json.load(record_file)
    assert record["schema"] == SOUND_SCHEMA and abs(record[SOUND_VOICE_REFERENCE_KEY] + 30.0) < 1.0
    assert SOUND_LIGHT_LEAKS_KEY not in record
    [effect] = record[SOUND_EFFECTS_KEY]
    assert effect["kind"] == "click" and effect["family"] == "interface" and effect["level"] == "subtle"
    assert effect["time"] == 0.5 and -13 < effect["above_voice_db"] < -11, effect
    assert record["music"] == [], "sin música en el plan, el registro lo dice con una lista vacía"


VOICED_SPANS = ((1.5, 3.5), (5.5, 7.5))   # a 2 s pause in the middle and a silent tail for the music's fade out
MUSIC_TEST_REEL_SECONDS = 10.0
MUSIC_TEST_TRACK_SECONDS = 4.0             # shorter than the reel: it has to repeat with its crossfade
MUSIC_TEST_SEED = 1                   # without a seed the noise changes on every run and its level drifts past the margin


def _voice_with_pause(folder, voice_dbfs=-24.0):
    """A test "voice": noise at voice_dbfs (RMS) in VOICED_SPANS and silence elsewhere."""
    from sound import SAMPLE_RATE
    import wave
    rng = np.random.default_rng(11)
    samples = np.zeros((int(MUSIC_TEST_REEL_SECONDS * SAMPLE_RATE), 2), np.float32)
    for start, end in VOICED_SPANS:
        voiced = rng.standard_normal(int((end - start) * SAMPLE_RATE)).astype(np.float32)
        voiced *= 10 ** (voice_dbfs / 20) / np.sqrt(np.mean(np.square(voiced)))
        samples[int(start * SAMPLE_RATE):int(start * SAMPLE_RATE) + len(voiced)] = voiced[:, None]
    path = os.path.join(folder, "voz_con_pausa.wav")
    with wave.open(path, "wb") as wav_file:
        wav_file.setnchannels(2)
        wav_file.setsampwidth(2)
        wav_file.setframerate(SAMPLE_RATE)
        wav_file.writeframes((samples * 32767).astype(np.int16).tobytes())
    return path


def test_effects_follow_the_voice_without_moving_their_peak_or_raising_the_pauses():
    """Measure isolated effects in the actual mix before, during and after speech."""
    from sound import SAMPLE_RATE, build_soundtrack, envelope_peak_seconds, peak_sound
    with tempfile.TemporaryDirectory() as folder:
        source = _voice_with_pause(folder)
        voice = _read_stereo_wav(source)
        peaks = (0.0, 1.5, 2.7, 3.59, 4.6, 5.5, 9.99)
        events = [peak_sound(time, "pop") for time in peaks]
        manual, automatic = [os.path.join(folder, name) for name in ("manual.wav", "auto.wav")]
        base = build_soundtrack(_synthetic_track(source), events, manual)
        mixed = build_soundtrack(_synthetic_track(source), events, automatic, duck_effects=True)
        gain = [after.above_voice_db - before.above_voice_db
                for after, before in zip(mixed.effects, base.effects, strict=True)]
        assert all(abs(gain[index]) < .2 for index in (0, 4, 6))
        assert all(-6.2 <= gain[index] <= -5.5 for index in (1, 2, 5))
        assert gain[2] < gain[3] < gain[4]
        effects = _read_stereo_wav(automatic) - voice
        assert np.abs(effects[int(2*SAMPLE_RATE):int(2.5*SAMPLE_RATE)]).max() < 2/32768
        for time in peaks[1:-1]:
            window = effects[round((time-.08)*SAMPLE_RATE):round((time+.12)*SAMPLE_RATE)]
            assert abs(envelope_peak_seconds(window) - .08) < .003


def test_local_effect_balance_hears_the_sum_but_spares_silence_and_ducked_words():
    """A global peak can be legal while two simultaneous sounds overpower a quieter syllable."""
    import wave
    from render import write_sound_record
    from sound import SAMPLE_RATE, build_soundtrack, peak_sound
    from sound_checks import load_sound_record

    with tempfile.TemporaryDirectory() as folder:
        source = _voice_file(folder, -25., seconds=4, voiced_from=.75)
        voice = _read_stereo_wav(source)
        voice[2*SAMPLE_RATE:3*SAMPLE_RATE] *= 10 ** (-7 / 20)
        with wave.open(source, "wb") as stream:
            stream.setparams((2, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
            stream.writeframes((voice * 32767).astype("<i2").tobytes())

        def mix(times, duck=False):
            events = [peak_sound(moment, "pop", "subtle") for moment in times]
            reel = os.path.join(folder, "mix.wav")
            measured = build_soundtrack(_synthetic_track(source), events, reel, duck_effects=duck)
            write_sound_record(reel, measured)
            return load_sound_record(reel)[0]

        collision = mix([.26, 1.25, 2.42, 2.42])
        assert all(effect["above_voice_db"] <= -11.9 for effect in collision["effects"])
        [peak] = collision["speech_overlaps"]
        assert abs(peak["time"] - 2.42) < .05
        assert peak["start"] < peak["time"] < peak["end"] < peak["start"] + .3
        assert 0 < peak["effects_above_speech_db"] < 2.
        assert not mix([.26, .26, 1.25, 2.42])["speech_overlaps"]
        assert not mix([2.42, 2.42], duck=True)["speech_overlaps"]
        assert not mix([])["speech_overlaps"]


def test_an_entering_pixel_prop_stands_where_it_will_rest():
    """The browser hands each entrance pose inside a transparent cell. How much air the cell has must not move the
    drawing: it lands on the pixel grid of the drawing, as it does once at rest."""
    import io
    from pixel_props import make_prop
    from prop_overlays import PixelProp

    drawing, time = make_prop("warning", 8), 1.0
    canvas_box = []
    for air in (None, 48, 50, 54):
        prop = PixelProp(0.0, 3.0, "warning", (303, 1111), pixel_size=8, bob=False)
        if air is not None:
            cell = Image.new("RGBA", (drawing.width + air, drawing.height + air))
            cell.paste(drawing, (air // 2, air // 2))
            stream = io.BytesIO()
            cell.save(stream, "PNG")
            prop.motion_frames = {round(time * 25): stream.getvalue()}
        canvas = Image.new("RGBA", (1080, 1920))
        prop._draw(canvas, time)
        canvas_box.append(canvas.getbbox())
    assert len(set(canvas_box)) == 1, (
        f"ERROR: el mismo dibujo cae en {canvas_box} según el aire de su celda. POR QUÉ: el ícono da un saltito al "
        "terminar de entrar y se corre al cambiar otra palabra. CÓMO: revisá PixelProp._draw en "
        "styles/kinetic/prop_overlays.py: la grilla se calcula con el tamaño del dibujo, no con el de la celda.")


def _music_track(folder, seconds=MUSIC_TEST_TRACK_SECONDS):
    """A test track: pink noise, as steady as a music bed, made with the kit's ffmpeg."""
    path = os.path.join(folder, "tema.wav")
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i",
                    f"anoisesrc=color=pink:amplitude=0.3:duration={seconds}:sample_rate=48000:seed={MUSIC_TEST_SEED}", "-ac", "2", path],
                   check=True, capture_output=True)
    return path


def test_background_music_sits_at_its_level_under_the_voice_and_ducks_while_the_voice_sounds():
    """Guido, 03/12/2026: background music under the voice, very low, going down by itself while you talk and up a
    little in the pauses. While the voice sounds the music's loud parts are MUSIC_DEFAULT_LEVEL_DB from the loud parts
    of the voice; in the pause they rise MUSIC_PAUSE_LIFT_DB; the track (shorter than the reel) repeats without a hole
    and fades in and out."""
    from sound import (MUSIC_DEFAULT_LEVEL_DB, MUSIC_PAUSE_LIFT_DB, SAMPLE_RATE, BackgroundMusic, build_soundtrack,
                       levels_db)
    with tempfile.TemporaryDirectory() as folder:
        voice_path = _voice_with_pause(folder)
        mix_path = os.path.join(folder, "mezcla.wav")
        report = build_soundtrack(_synthetic_track(voice_path), [], mix_path, BackgroundMusic(_music_track(folder)))
        music = _read_stereo_wav(mix_path) - _read_stereo_wav(voice_path)
    assert report.music.file == "tema.wav" and report.music.level_db == MUSIC_DEFAULT_LEVEL_DB
    assert abs(report.music.above_voice_db - MUSIC_DEFAULT_LEVEL_DB) < 0.5, report.music
    # The pauses include the fades and the ramps in and out of each pause: their loud parts sit between the two levels
    assert MUSIC_DEFAULT_LEVEL_DB + 1 < report.music.pause_above_voice_db <= MUSIC_DEFAULT_LEVEL_DB + MUSIC_PAUSE_LIFT_DB + 0.5, report.music

    def loud_parts(start, end):
        return float(np.percentile(levels_db(music[int(start * SAMPLE_RATE):int(end * SAMPLE_RATE)]), 90))

    while_talking = loud_parts(2.0, 3.3) - report.voice_reference_dbfs
    in_the_pause = loud_parts(4.2, 5.2) - report.voice_reference_dbfs
    assert abs(while_talking - MUSIC_DEFAULT_LEVEL_DB) < 1.0, (
        f"ERROR: mientras suena la voz, la música queda a {while_talking:+.1f} dB de la voz y se pidió "
        f"{MUSIC_DEFAULT_LEVEL_DB:+.1f}. POR QUÉ: la música va muy bajita debajo de la voz (Guido, 03/12/2026). CÓMO: "
        f"revisá music_bed en styles/kinetic/sound.py.")
    assert 3.0 < in_the_pause - while_talking < MUSIC_PAUSE_LIFT_DB + 1.0, ("en la pausa la música sube un poco",
                                                                            while_talking, in_the_pause)
    voiced = levels_db(music[int(5.7 * SAMPLE_RATE):int(7.3 * SAMPLE_RATE)])
    assert voiced.min() > np.median(voiced) - 6, "la música se repite sin un hueco (cruce suave al volver a empezar)"
    assert levels_db(music[:int(0.05 * SAMPLE_RATE)]).max() < loud_parts(0.9, 1.4) - 12, "entra con un fundido"
    assert np.abs(music[-int(0.01 * SAMPLE_RATE):]).max() < 1e-3, "sale con un fundido"


def test_background_music_can_not_be_asked_louder_than_the_verifier_allows_and_silent_music_fails():
    from sound import BackgroundMusic, build_soundtrack
    from thresholds import MUSIC_MAX_ABOVE_VOICE_DB
    assert _raises(ValueError, BackgroundMusic, "tema.mp3", MUSIC_MAX_ABOVE_VOICE_DB + 1)
    with tempfile.TemporaryDirectory() as folder:
        silent = os.path.join(folder, "mudo.wav")
        subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "2",
                        silent], check=True)
        try:
            build_soundtrack(_synthetic_track(_voice_with_pause(folder)), [], os.path.join(folder, "mezcla.wav"), BackgroundMusic(silent))
        except ValueError as error:
            assert "mudo.wav" in str(error) and "música" in str(error), error
        else:
            raise AssertionError("una música sin sonido tenía que fallar")


def _music_only_in_the_pause(folder, start=3.9, end=5.1):
    """A test track as long as the reel: silent while the voice sounds (VOICED_SPANS) and noise only in the pause."""
    from sound import SAMPLE_RATE
    import wave
    rng = np.random.default_rng(23)
    samples = np.zeros((int(MUSIC_TEST_REEL_SECONDS * SAMPLE_RATE), 2), np.float32)
    playing = rng.standard_normal((int((end - start) * SAMPLE_RATE), 2)).astype(np.float32) * 0.1
    samples[int(start * SAMPLE_RATE):int(start * SAMPLE_RATE) + len(playing)] = playing
    path = os.path.join(folder, "tema_que_entra_tarde.wav")
    with wave.open(path, "wb") as wav_file:
        wav_file.setnchannels(2)
        wav_file.setsampwidth(2)
        wav_file.setframerate(SAMPLE_RATE)
        wav_file.writeframes((samples * 32767).astype(np.int16).tobytes())
    return path


def test_music_silent_while_the_voice_sounds_is_not_raised_over_the_voice():
    """Codex, PR #39: a track that is silent all the time the voice sounds and starts playing in a later pause measured
    -120 dB "while talking", so the gain raised it about 76 dB and the peak limiter then pushed the whole mix (the voice
    too) down. The voice has to stay at its level and the music under it."""
    from sound import SAMPLE_RATE, BackgroundMusic, build_soundtrack, levels_db
    from thresholds import MUSIC_MAX_PAUSE_ABOVE_VOICE_DB
    with tempfile.TemporaryDirectory() as folder:
        voice_path = _voice_with_pause(folder)
        mix_path = os.path.join(folder, "mezcla.wav")
        report = build_soundtrack(_synthetic_track(voice_path), [], mix_path, BackgroundMusic(_music_only_in_the_pause(folder)))
        mix = _read_stereo_wav(mix_path)
        music = mix - _read_stereo_wav(voice_path)

    def loud_parts(samples, start, end):
        return float(np.percentile(levels_db(samples[int(start * SAMPLE_RATE):int(end * SAMPLE_RATE)]), 90))

    voice_in_the_mix = loud_parts(mix, 2.0, 3.3) - report.voice_reference_dbfs
    assert abs(voice_in_the_mix) < 1.0, (
        f"ERROR: la voz quedó a {voice_in_the_mix:+.1f} dB de su nivel en la mezcla. POR QUÉ: una música muda mientras "
        f"hablás se subía decenas de dB y el limitador bajaba todo, también la voz. CÓMO: revisá music_bed en "
        f"styles/kinetic/sound.py.")
    music_in_the_pause = loud_parts(music, 4.1, 4.9) - report.voice_reference_dbfs
    assert -40 < music_in_the_pause <= MUSIC_MAX_PAUSE_ABOVE_VOICE_DB + 0.5, ("la música suena debajo de la voz",
                                                                              music_in_the_pause, report.music)
    assert report.music.pause_above_voice_db <= MUSIC_MAX_PAUSE_ABOVE_VOICE_DB + 0.5, report.music


def test_a_reel_rendered_with_music_and_a_pixelate_records_its_music_next_to_the_reel():
    """The plan passes the music with ReelPlan(music_path=…, music_level_db=…): the render mixes it before the -14 LUFS
    normalization and leaves it in <reel>.sound.json, measured against the voice."""
    import render
    from effects import Pixelate
    from reel_contracts import SOUND_LIGHT_LEAKS_KEY, SOUND_MUSIC_KEY, SOUND_SUFFIX
    from scenes import TalkingScene
    with tempfile.TemporaryDirectory() as folder, _cache_in(folder):
        video = os.path.join(folder, "crudo.mp4")
        _synthetic_raw_video(video, 2.0)
        timeline = FramingTimeline([(0.0, Framing(1.0, *FACE_SOURCE_POINT))])
        reel = os.path.join(folder, "reel.mp4")
        plan = render.ReelPlan(video_path=video, output_path=reel, scenes=[TalkingScene(0.0, 2.0, timeline)],
                               text_blocks=[], framing_timeline=timeline, eye_tracking_start=(0.0, FACE_SOURCE_POINT),
                               defocus_intro=False, pixelates=[Pixelate(1.0)], music_path=_music_track(folder),
                               music_level_db=-22.0)
        with contextlib.redirect_stdout(io.StringIO()) as output:
            render.render(plan)
        from reel_contracts import video_digest
        from layout_checks import load_layout, layout_path_for
        layout = load_layout(layout_path_for(reel))
        assert layout.transitions == (1.0,)
        assert layout.video_digest == video_digest(reel)
        with open(companion_path(reel, SOUND_SUFFIX), encoding="utf-8") as record_file:
            record = json.load(record_file)
    assert SOUND_LIGHT_LEAKS_KEY not in record
    [track] = record[SOUND_MUSIC_KEY]
    assert track["file"] == "tema.wav" and track["level_db"] == -22.0 and track["start"] == 0.0
    assert abs(track["end"] - 2.0) < 0.05 and abs(track["above_voice_db"] + 22.0) < 0.5, track
    assert "música «tema.wav»" in output.getvalue(), output.getvalue()


def _read_stereo_wav(path):
    import wave
    with wave.open(path, "rb") as wav_file:
        frames = wav_file.readframes(wav_file.getnframes())
    return np.frombuffer(frames, np.int16).reshape(-1, 2).astype(np.float32) / 32768


def test_every_effect_lands_its_measured_peak_on_the_requested_time():
    """Measure actual mixed audio, including a peak whose attack starts before the video."""
    from sound import SAMPLE_RATE, build_soundtrack, effect_peak_seconds, envelope_peak_seconds, peak_sound
    assert 0.2 < effect_peak_seconds("whoosh") < 0.35 and effect_peak_seconds("click") < 0.01
    with tempfile.TemporaryDirectory() as folder:
        voice = _voice_file(folder, -20.0)   # la voz arranca a los 3 s: los efectos caen antes, en silencio
        mix = os.path.join(folder, "mezcla.wav")
        build_soundtrack(_synthetic_track(voice), [peak_sound(0.1, "whoosh"), peak_sound(1.0, "whoosh"), SoundEvent(2.0, "chime")], mix)
        samples = _read_stereo_wav(mix)
    def peak_between(start, end):
        return start + envelope_peak_seconds(samples[int(start * SAMPLE_RATE):int(end * SAMPLE_RATE)])
    assert abs(peak_between(0.6, 1.5) - 1.0) < 0.005, peak_between(0.6, 1.5)
    assert abs(peak_between(0.0, 0.5) - 0.1) < 0.005, peak_between(0.0, 0.5)
    assert abs(peak_between(1.6, 2.7) - 2.0) < 0.005, peak_between(1.6, 2.7)


def test_a_spring_passes_its_target_a_little_and_comes_back():
    """M23: el resorte va de 0 a 1 en forma cerrada (una función pura del tiempo): arranca quieto, cruza el objetivo,
    se pasa un poco (leve, como pidió Guido: un 9 % al aparecer y un 3 % en un recorrido) y vuelve; a su tiempo de
    asentarse ya casi no se mueve."""
    from motion import PATH_DAMPING_RATIO, POP_DAMPING_RATIO, spring
    settle = 0.25
    for damping, most in ((POP_DAMPING_RATIO, 1.10), (PATH_DAMPING_RATIO, 1.04)):
        values = [spring(step / 1000, settle, damping) for step in range(0, 1001)]
        crossing = next(index for index, value in enumerate(values) if value >= 1) / 1000
        assert values[0] == 0.0 and values[1] < 0.01, "arranca quieto"
        assert 1.0 < max(values) <= most, (damping, max(values))
        assert crossing < settle, (damping, crossing)
        assert abs(spring(settle, settle, damping) - 1) < 0.03 and abs(spring(2 * settle, settle, damping) - 1) < 0.005
    assert _raises(ValueError, spring, 0.1, settle, 1.0)


def test_a_path_with_several_targets_is_one_spring_per_change():
    """Un recorrido con varios puntos es la suma de un resorte por cada cambio de objetivo (Guido, 28/11/2026): cada
    uno arranca en su punto de partida con la diferencia hasta el siguiente. Así no se simula nada cuadro a cuadro, no
    salta al cambiar de objetivo y, en el segundo de cada punto, el actor ya está ahí."""
    from motion import PATH_DAMPING_RATIO, PATH_SETTLE_SHARE, spring, spring_path
    from pixel_stage import StageActor
    path = ((0.0, (300, 900)), (1.0, (780, 700)), (1.6, (540, 1200)), (1.6, (540, 1200)))
    actor = StageActor("report", path, appear=0.0, bob=False)
    for frame in range(0, 2 * FRAMES_PER_SECOND + 1):
        time = frame / FRAMES_PER_SECOND
        first = spring(time, 1.0 * PATH_SETTLE_SHARE, PATH_DAMPING_RATIO)
        second = spring(time - 1.0, 0.6 * PATH_SETTLE_SHARE, PATH_DAMPING_RATIO)
        expected = (300 + 480 * first - 240 * second, 900 - 200 * first + 500 * second)
        assert all(abs(got - want) < 1e-9 for got, want in zip(actor.center(time), expected)), (time, actor.center(time))
    for time in (1.0, 1.6):
        before, after = actor.center(time - 1e-6), actor.center(time + 1e-6)
        assert math.hypot(after[0] - before[0], after[1] - before[1]) < 1e-3, f"salta en {time}"
    assert math.hypot(*(got - want for got, want in zip(actor.center(1.0), (780, 700)))) < 0.01 * 520
    assert spring_path(0.5, ((0.0, 10.0), (0.01, 50.0))) == 50.0, "un tramo de menos de medio cuadro es un salto"
    # El objeto que se corre con la cara (overlays.FaceShift, PR #29) va igual: se desliza con un resorte por cada
    # cambio de lugar y salta en un corte (dos puntos a 1 ms), siempre en píxeles enteros
    from overlays import FaceShift
    points = ((0.0, 0), (0.4, 0), (0.9, -120), (1.5 - 1e-3, -120), (1.5, 200))
    shift = FaceShift(points)
    for frame in range(0, 2 * FRAMES_PER_SECOND):
        time = frame / FRAMES_PER_SECOND
        assert shift.at(time) == int(round(spring_path(time, points))), (time, shift.at(time))
    assert min(shift.at(frame / 100) for frame in range(40, 150)) < -120, "se pasa apenas al deslizarse"
    assert shift.at(1.49) > -125 and shift.at(1.5) == 200, "en el corte salta de una"


def _sizes_and_centers(overlay, times, cell_width):
    sizes, centers = [], []
    for time in times:
        canvas = Image.new("RGBA", CANVAS_SIZE, (0, 0, 0, 0))
        overlay.draw(canvas, time)
        box = _ink_box(canvas)
        if box is None:
            sizes.append(0)
            centers.append(None)
            continue
        assert (box[2] - box[0]) % cell_width == 0, ("el ancho no es de celdas enteras", time, box)
        pixel = (box[2] - box[0]) // cell_width
        assert box[0] % pixel == 0 and box[1] % pixel == 0, ("fuera de la grilla de su píxel", time, box)
        sizes.append(pixel)
        centers.append((box[0] + box[2]) / 2)
    return sizes, centers


def test_a_pixel_prop_grows_with_a_spring_one_pixel_past_its_size_and_back():
    """La entrada de un objeto pixel crece con un resorte: llega a su tamaño, se pasa un píxel del dibujo y vuelve,
    siempre de a píxeles enteros. Con pixel_size 6, la curva de antes (ease_out_back, un 8 %) nunca llegaba a 7."""
    from pixel_props import make_prop
    from prop_overlays import PixelProp
    cell_width = _ink_box(make_prop("contract", 1))[2] - _ink_box(make_prop("contract", 1))[0]
    prop = PixelProp(1.0, 3.0, "contract", (540, 700), pixel_size=6, bob=False)
    sizes, _ = _sizes_and_centers(prop, [1.0 + frame / FRAMES_PER_SECOND for frame in range(20)], cell_width)
    peak = sizes.index(max(sizes))
    assert max(sizes) == 7 and sizes[-1] == 6, sizes
    assert sizes[:peak + 1] == sorted(sizes[:peak + 1]) and 6 in sizes[peak:], sizes


def test_a_pixel_prop_slides_to_its_target_with_a_spring_on_its_pixel_grid():
    """move_to va con un resorte: se pasa apenas del punto de llegada y vuelve antes de irse, siempre en la grilla de
    su píxel (antes iba a velocidad pareja y recién llegaba al irse)."""
    from pixel_props import make_prop
    from prop_overlays import PixelProp
    cell_width = _ink_box(make_prop("magnifier", 1))[2] - _ink_box(make_prop("magnifier", 1))[0]
    times = [1.3 + frame / FRAMES_PER_SECOND for frame in range(38)]   # de 1,3 a 2,78 s: ya creció y todavía no se va
    sliding = PixelProp(1.0, 3.0, "magnifier", (300, 900), pixel_size=6, move_to=(780, 900), bob=False)
    still = PixelProp(1.0, 3.0, "magnifier", (780, 900), pixel_size=6, bob=False)
    _, centers = _sizes_and_centers(sliding, times, cell_width)
    _, target = _sizes_and_centers(still, times[-1:], cell_width)
    furthest = max(centers)
    assert target[0] < furthest <= target[0] + 0.03 * 480 + 6, (furthest, target)
    assert abs(centers[-1] - target[0]) <= 6, (centers[-1], target)
    assert centers.index(furthest) < len(centers) - 3, "vuelve antes de irse"


def _frame_of(overlay, time):
    canvas = Image.new("RGBA", CANVAS_SIZE, (0, 0, 0, 0))
    overlay.draw(canvas, time)
    return canvas


def _ink_colors(image):
    pixels = np.asarray(image).reshape(-1, 4)
    return {tuple(pixel) for pixel in pixels[pixels[:, 3] > 0]}


def test_a_prop_sequence_can_turn_one_drawing_into_the_next_cell_by_cell():
    """M26: con morph_seconds, el informe se vuelve el informe con tildes celda por celda en vez de cambiar de golpe.
    Antes y después de la transformación es exactamente lo de siempre; en el medio hay celdas de los dos dibujos, sin
    mezclar colores, y la imagen sigue hecha de celdas enteras. Sin morph_seconds, cambia de golpe como antes."""
    from pixel_morph import MORPH_SECONDS
    from prop_overlays import PixelPropSequence
    changes = [(1.0, "report"), (2.0, "report_checked")]
    morphing = PixelPropSequence(changes, 3.5, (540, 900), pixel_size=6, morph_seconds=MORPH_SECONDS)
    instant = PixelPropSequence(changes, 3.5, (540, 900), pixel_size=6)
    report_only = PixelPropSequence(changes[:1], 3.5, (540, 900), pixel_size=6)
    middle_time, after_time = 2.0 + MORPH_SECONDS / 2, 2.0 + MORPH_SECONDS + 0.05
    assert _frame_of(morphing, 1.98).tobytes() == _frame_of(instant, 1.98).tobytes()
    assert _frame_of(morphing, after_time).tobytes() == _frame_of(instant, after_time).tobytes()
    middle = _frame_of(morphing, middle_time)
    report, checked = _frame_of(report_only, middle_time), _frame_of(instant, middle_time)
    assert _ink_colors(middle) <= _ink_colors(report) | _ink_colors(checked), "no se mezclan colores"
    pixels = np.asarray(middle)
    from_report = np.all(pixels == np.asarray(report), axis=2) & (pixels[..., 3] > 0)
    from_checked = np.all(pixels == np.asarray(checked), axis=2) & (pixels[..., 3] > 0)
    differs = ~np.all(np.asarray(report) == np.asarray(checked), axis=2)
    assert (from_report & differs).any() and (from_checked & differs).any(), "en el medio hay celdas de los dos"
    left, top, right, bottom = _ink_box(middle)
    grid = middle.crop((left - left % 6, top - top % 6, right + (-right) % 6, bottom + (-bottom) % 6))
    step = 6 // DETAIL
    cells = grid.resize((grid.width // step, grid.height // step), Image.Resampling.NEAREST)
    assert cells.resize(grid.size, Image.Resampling.NEAREST).tobytes() == grid.tobytes(), "píxeles enteros en la grilla fina"
    assert _raises(ValueError, PixelPropSequence, changes, 3.5, (540, 900), 6, "center", morph_seconds=-1.0)


def test_a_stage_actor_turns_into_the_robot_on_its_pixel_grid_and_lays_out_its_ink():
    """Un actor de la escena pixel que cambia de dibujo en su recorrido (la carpeta que se vuelve el robotito): antes y
    después es igual que cada uno solo; mientras se transforma, la caja del layout es su tinta y su etiqueta nombra
    los dos dibujos. Los cambios en desorden o con un objeto que no existe fallan."""
    from layout_record import placed_ink_box
    from pixel_morph import MORPH_SECONDS
    from pixel_stage import ROBOT, PixelStageScene, StageActor
    common = dict(path=((0.0, (540, 900)),), appear=0.0, pixel_size=8, bob=False, height=360)
    actor = StageActor("folder", changes=((1.0, ROBOT),), **common)
    scene = PixelStageScene(0.0, 3.0, [actor])
    folder_alone = PixelStageScene(0.0, 3.0, [StageActor("folder", **common)])
    robot_alone = PixelStageScene(0.0, 3.0, [StageActor(ROBOT, **common)])

    def same(first, second):
        return first[1:] == second[1:] and first[0].tobytes() == second[0].tobytes()
    assert same(scene._sprite(actor, 0.9), folder_alone._sprite(folder_alone.actors[0], 0.9))
    late = 1.0 + MORPH_SECONDS + 0.4
    assert same(scene._sprite(actor, late), robot_alone._sprite(robot_alone.actors[0], late))
    middle_time = 1.0 + MORPH_SECONDS / 2
    image, left, top = scene._sprite(actor, middle_time)
    assert left % 8 == 0 and top % 8 == 0 and image.width % 8 == 0 and image.height % 8 == 0, (left, top, image.size)
    assert not same((image, left, top), folder_alone._sprite(folder_alone.actors[0], middle_time))
    parts = scene.layout_parts(middle_time)
    assert parts[0].box == placed_ink_box(image, left, top), parts
    assert "«folder»" in parts[0].label and "robotito" in parts[0].label, parts[0].label
    for broken in (lambda: StageActor("folder", changes=((2.0, ROBOT), (1.0, "report")), **common),
                   lambda: StageActor("folder", changes=((1.0, "no_existe"),), **common)):
        try:
            broken()
            raise AssertionError("tenía que fallar")
        except ValueError as error:
            assert "StageActor" in str(error) or "pixel_props" in str(error), error


def test_a_robot_that_shrinks_into_a_one_pixel_prop_never_disappears_while_it_transforms():
    """Codex en el PR #30: del robotito (píxel de 8) a un objeto de píxel 1, el resorte del tamaño se pasa por debajo
    de 1 y el actor desaparecía unos cuadros. Nunca baja del píxel más chico de los dos dibujos."""
    from pixel_morph import MORPH_SECONDS
    from pixel_stage import ROBOT, PixelStageScene, StageActor
    actor = StageActor(ROBOT, ((0.0, (540, 900)),), appear=0.0, pixel_size=1, bob=False, height=360,
                       changes=((1.0, "report"),))
    scene = PixelStageScene(0.0, 3.0, [actor])
    for frame in range(int(1.0 * FRAMES_PER_SECOND), int((1.0 + MORPH_SECONDS) * FRAMES_PER_SECOND) + 2):
        assert scene._sprite(actor, frame / FRAMES_PER_SECOND) is not None, f"desaparece a los {frame} cuadros"


def test_a_morphing_stage_actor_under_instagram_is_warned_before_drawing():
    from pixel_stage import PixelStageScene, StageActor
    actor = StageActor("report", ((0.0, (930, 1300)),), appear=0.0, bob=False, changes=((0.4, "report_checked"),))
    warned = safe_layout.warn_about_scenes([PixelStageScene(0.0, 1.0, [actor])], FRAMES_PER_SECOND, scene_at,
                                           report=lambda message: None)
    assert warned and "«report_checked»" in warned[0] and "íconos" in warned[0], warned


def _pixels_near(image, color):
    pixels = np.asarray(image.convert("RGBA"), dtype=np.int16)
    close = np.all(np.abs(pixels[..., :3] - np.array(color)) < COLOR_TOLERANCE, axis=2) & (pixels[..., 3] > 200)
    return int(close.sum())


def test_marker_puts_a_highlight_behind_the_word_only_when_asked():
    plain = render_sprite("cuenta", GROTESK_ON_LIGHT, 80, INK).image
    marked = render_sprite("cuenta", GROTESK_ON_LIGHT, 80, INK, False, YELLOW).image
    assert _pixels_near(plain, YELLOW) == 0
    assert _pixels_near(marked, YELLOW) > 500


def test_follow_button_goes_from_blue_seguir_to_grey_siguiendo():
    follow = make_follow_button(400, 100)
    following = make_follow_button(400, 100, following=True)
    assert _pixels_near(follow, FOLLOW_BLUE) > 10000
    assert _pixels_near(following, FOLLOW_BLUE) == 0


def test_documents_have_a_colored_badge_per_kind():
    for kind, (_, color) in DOCUMENT_STYLES.items():
        assert _pixels_near(make_document(kind, 200), color) > 200


PROFILE_TIMES = ProfileFlowTimes(typing_start=0.1, typing_end=0.4, result_show=0.3, result_tap=0.5, profile_in=0.6,
                                 reel_tap=1.2, reel_open_end=1.5)
REEL_COLOR = (200, 30, 40)


def _profile_flow(theme, photo_path=None):
    profile = InstagramProfile("guidoasesor.ia", "Guido | IA para profesionales", ("🚀 Potenciá tu trabajo.",), posts=1,
                               followers=7, following=1, photo_path=photo_path)
    screen = ProfileFlowScreen(profile, (("usá la IA", WHITE),), "caption", PROFILE_TIMES, theme=theme)
    context = FrameContext(0.0, Image.new("RGB", CANVAS_SIZE, (200, 160, 140)), None, (540, 640))
    return screen, context, Image.new("RGB", (560, 1212), REEL_COLOR)


def test_profile_flow_goes_from_search_to_profile_to_playing_reel():
    screen, context, reel_frame = _profile_flow("claro")
    search = screen.render(context, 0.2, reel_frame)
    profile = screen.render(context, 1.0, reel_frame)
    reel = screen.render(context, 2.0, reel_frame)
    assert search.getpixel((280, 700)) == WHITE
    assert _pixels_near(profile, FOLLOW_BLUE) > 2000
    assert _pixels_near(reel, REEL_COLOR) > 0.5 * 560 * 1212


def test_dark_profile_shows_the_real_photo_and_only_the_real_posts():
    photo_color = (20, 200, 60)
    with tempfile.TemporaryDirectory() as folder:
        photo_path = os.path.join(folder, "foto.png")
        Image.new("RGB", (64, 64), photo_color).save(photo_path)
        screen, context, reel_frame = _profile_flow("oscuro", photo_path)
        profile = screen.render(context, 1.0, reel_frame)
    left, top, right, bottom = screen.first_tile_box
    assert profile.getpixel((560 - 10, 1212 - 10)) == SOCIAL_DARK_BACKGROUND
    assert _pixels_near(profile, photo_color) > 2000
    assert _pixels_near(profile.crop(screen.first_tile_box), REEL_COLOR) > 0.3 * (right - left) * (bottom - top)
    assert profile.getpixel((int(right + (right - left) / 2), int((top + bottom) / 2))) == SOCIAL_DARK_BACKGROUND


def test_a_profile_without_photo_uses_the_primed_frame_whatever_frame_is_drawn_first():
    """Sin «foto» en el perfil, el avatar sale de un cuadro del video: tiene que ser el que se preparó antes de
    repartir el plan, no el primero que le toque dibujar a cada proceso."""
    primed_color, later_color = (30, 160, 200), (220, 120, 20)
    screen, _, reel_frame = _profile_flow("oscuro")
    primed = FrameContext(0.6, Image.new("RGB", CANVAS_SIZE, primed_color), None, (540, 640))
    later = FrameContext(1.0, Image.new("RGB", CANVAS_SIZE, later_color), None, (540, 640))
    screen.prime(reel_frame, primed)
    profile = screen.render(later, 1.0, reel_frame)
    # The rocket in the bio can also contain the second frame's orange.
    x, y = AVATAR_POSITION
    avatar = profile.crop((x, y, x + AVATAR_DIAMETER, y + AVATAR_DIAMETER))
    assert _pixels_near(avatar, primed_color) > 1000 and _pixels_near(avatar, later_color) == 0
    reference, _, _ = _profile_flow("oscuro")
    assert np.array_equal(profile, reference.render(primed, 1.0, reel_frame))


def test_instagram_profile_loads_from_json_with_spanish_keys():
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "profile.json")
        with open(path, "w", encoding="utf-8") as profile_file:
            json.dump({"usuario": "guidoasesor.ia", "nombre": "Guido", "bio": ["🤖 hola"], "seguidores": 7,
                       "foto": "foto.png"}, profile_file)
        profile = load_instagram_profile(path)
        assert (profile.handle, profile.followers, profile.posts) == ("guidoasesor.ia", 7, 0)
        assert profile.photo_path == os.path.join(folder, "foto.png")
        with open(path, "w", encoding="utf-8") as profile_file:
            json.dump({"usuario": "guidoasesor.ia"}, profile_file)
        assert _raises(ValueError, load_instagram_profile, path)


def test_counts_look_like_instagram_in_spanish():
    assert [format_count(value) for value in (7, 1234, 12500, 1_200_000)] == ["7", "1.234", "12,5 mil", "1,2 M"]


def test_bio_emojis_are_drawn_in_color_next_to_the_text():
    image = Image.new("RGB", (420, 70), (0, 0, 0))
    font = load_font(FONT_UI, 30)
    end = draw_text_with_emoji(image, (10, 10), "🚀 hola", font, WHITE)
    pixels = np.asarray(image, dtype=np.int16)
    colorful = (np.abs(pixels[..., 0] - pixels[..., 1]) > 40) | (np.abs(pixels[..., 1] - pixels[..., 2]) > 40)
    assert colorful.sum() > 30
    assert abs(end - (10 + text_length_with_emoji("🚀 hola", font))) < 1


# Original single-glyph BDF fixture. The 16 px strike is deliberately different from the requested 19 px.
BITMAP_STAND_IN_FONT = os.path.join(os.path.dirname(__file__), "rocket.bdf")


def test_a_bitmap_emoji_font_is_drawn_at_a_size_it_has_and_scaled():
    """Exercise the same FreeType fixed-size path as Noto Color Emoji and Apple Color Emoji."""
    from PIL import ImageFont
    import typography
    assert os.path.exists(BITMAP_STAND_IN_FONT), f"falta la fuente de mapa de bits de prueba «{BITMAP_STAND_IN_FONT}»"
    assert _raises(OSError, ImageFont.truetype, BITMAP_STAND_IN_FONT, 19), "a 19 px no abre, como NotoColorEmoji"
    previous = os.environ.get(fonts.FONTS_FOLDER_VARIABLE)
    initial = fonts.resolve("emoji")
    bio_font = load_font(FONT_UI, 21)
    typography.emoji_font_for(bio_font)
    with tempfile.TemporaryDirectory() as folder:
        selected = os.path.join(folder, "NotoColorEmoji.ttf")
        shutil.copyfile(BITMAP_STAND_IN_FONT, selected)
        os.environ[fonts.FONTS_FOLDER_VARIABLE] = folder
        try:
            emoji_font = typography.emoji_font_for(bio_font)
            image = Image.new("RGB", (300, 60), (0, 0, 0))
            end = draw_text_with_emoji(image, (10, 10), "🚀 hola", bio_font, WHITE)
            screen, context, reel_frame = _profile_flow("oscuro")
            profile = screen.render(context, 1.0, reel_frame)
            assert isinstance(emoji_font, typography.ScaledBitmapFont) and (emoji_font.size, emoji_font.font.size) == (19, 16)
            assert abs(emoji_font.getlength("🚀") - emoji_font.font.getlength("🚀") * 19 / 16) < 1e-6
            assert abs(end - (10 + emoji_font.getlength("🚀") + bio_font.getlength(" hola"))) < 1
            drawn = np.asarray(image.crop((10, 0, 10 + round(emoji_font.getlength("🚀")), 60))).max()
            assert drawn > 0 and profile is not None, "el emoji se dibujó (escalado) y el perfil se armó"
            assert os.path.samefile(emoji_font.font.path, selected)
            del emoji_font  # Release the font handle before deleting the temporary directory on Windows.
        finally:
            if previous is None:
                os.environ.pop(fonts.FONTS_FOLDER_VARIABLE, None)
            else:
                os.environ[fonts.FONTS_FOLDER_VARIABLE] = previous
            typography.load_emoji_font.cache_clear()
        assert os.path.samefile(fonts.resolve("emoji"), initial)


def test_long_bio_lines_wrap_by_words_within_the_width():
    font = load_font(FONT_UI, 21)
    text = "🤖 Potenciá tu trabajo con inteligencia artificial y mucho más todavía."
    rows = wrap_text_with_emoji(text, font, 200)
    assert len(rows) > 1 and " ".join(rows) == text
    assert all(text_length_with_emoji(row, font) <= 200 for row in rows)


def _max_white_runs(image):
    """Cuántos tramos blancos separados hay como mucho en una fila (dedos separados por rayitas o bordes)."""
    pixels = np.asarray(image.convert("RGBA"), dtype=np.int16)
    white = np.all(pixels[..., :3] > 225, axis=2) & (pixels[..., 3] > 200)
    best = 0
    for row in white[: int(white.shape[0] * 0.6)]:
        runs = int(np.count_nonzero(row[1:] & ~row[:-1])) + int(row[0])
        best = max(best, runs)
    return best


def test_the_pixel_hand_shows_four_separate_fingers():
    hand, (tip_x, tip_y) = make_pixel_hand(230)
    assert _max_white_runs(hand) >= 4
    assert hand.getpixel((int(tip_x), int(tip_y) + 2))[3] > 200


def test_pixel_robot_looks_use_whole_pixels_and_reject_unknown_names():
    for name, look in PIXEL_LOOKS.items():
        image = render_pixel_robot(RobotPose(), 400, name)
        pixel_size = pixel_size_for(name, 400)
        assert image.size == (look.canvas[0] * pixel_size, look.canvas[1] * pixel_size)
        assert _pixels_near(image, YELLOW) > 0
    assert _raises(ValueError, render_pixel_robot, RobotPose(), 400, "acuarela")
    assert _raises(ValueError, render_pixel_robot, RobotPose(), 400, "16bits", "pijama")


def test_pixel_robot_runs_on_legs_floats_otherwise_and_dresses_as_teacher():
    shoe_red = (214, 40, 54)
    floating = render_pixel_robot(RobotPose(), 480, "16bits")
    running = render_pixel_robot(RobotPose(legs_deg=(126, 54)), 480, "16bits")
    bottom = (0, int(floating.height * 0.86), floating.width, floating.height)
    assert _pixels_near(running.crop(bottom), shoe_red) > 0 and _pixels_near(floating.crop(bottom), shoe_red) == 0
    cap = (30, 32, 42)
    teacher = render_pixel_robot(RobotPose(), 480, "16bits", "profesor")
    assert _pixels_near(teacher, cap) > _pixels_near(floating, cap)


def test_pixel_text_only_uses_letters_it_knows():
    assert make_pixel_text("LEVEL UP!", 4).width > 0
    assert _raises(ValueError, make_pixel_text, "HOLA", 4)


def test_level_up_bar_fills_one_step_per_word_and_completes_at_the_level():
    burst = LevelUpBurst(1.0, 2.0, 2.5, (540, 300), step_times=(1.1, 1.3, 1.5))
    ratios = [burst.fill_ratio(time) for time in (1.05, 1.28, 1.48, 1.7)]
    assert ratios[0] < ratios[1] < ratios[2] < ratios[3] < 1.0
    assert abs(burst.fill_ratio(2.3) - 1.0) < FLOAT_TOLERANCE


def test_stopwatch_turns_faster_and_faster():
    watch = StopwatchSpin(0.0, 1.0, (540, 900))
    first_half, second_half = watch.turns(0.5) - watch.turns(0.0), watch.turns(1.0) - watch.turns(0.5)
    assert second_half > first_half > 0


def test_robot_teach_rejects_missing_taps_and_unknown_sides():
    assert _raises(ValueError, RobotTeach, 1.0, (), 2.0, (900, 900), 300, (500, 400))
    assert _raises(ValueError, RobotTeach, 1.0, (1.3,), 2.0, (900, 900), 300, (500, 400), side="arriba")


def test_overlays_only_draw_inside_their_time_window():
    for overlay in (RobotWave(1.0, 2.0, (540, 1500), 300), LevelUpBurst(1.0, 1.5, 2.0, (540, 900), step_times=(1.1,)),
                    FollowTap(1.0, 1.4, 2.0, (540, 1200), "@guidoasesor.ia"),
                    RobotTeach(1.0, (1.3,), 2.0, (900, 900), 300, (500, 400)), RobotRun(1.0, 2.0, 1700, 288),
                    StopwatchSpin(1.0, 2.0, (540, 900))):
        before, during = (Image.new("RGBA", CANVAS_SIZE, (0, 0, 0, 0)) for _ in range(2))
        overlay.draw(before, 0.5)
        overlay.draw(during, 1.6)
        assert _alpha_sum(before) == 0 and _alpha_sum(during) > 0
        assert not overlay.has_words_behind()


def test_analysis_lines_repeat_exactly_and_highlight_the_key_words():
    column = AnalysisColumn(40, 22, 60.0, seed=5)
    lines = [column.line(index) for index in range(200)]
    assert lines == [column.line(index) for index in range(200)]
    assert any(any(word in line for word in ANALYSIS_HIGHLIGHT_WORDS) for line in lines)


def test_new_sounds_are_stereo_and_bounded():
    for sound in (chime(), pop(), tick()):
        assert sound.ndim == 2 and sound.shape[1] == 2
        assert np.isfinite(sound).all() and np.abs(sound).max() <= 1.0 + FLOAT_TOLERANCE


# Lo que corre el proceso aparte: el reel entero si la salida es un .mp4, o un cuadro suelto si es una carpeta
RENDER_THROUGH_A_PIPE = """
import sys
engine_folder, video, output, seconds = sys.argv[1:5]
sys.path.insert(0, engine_folder)
from constants import FACE_SOURCE_POINT
from framing import Framing, FramingTimeline
from render import ReelPlan, render, render_stills
from scenes import TalkingScene
timeline = FramingTimeline([(0.0, Framing(1.0, *FACE_SOURCE_POINT))])
plan = ReelPlan(video_path=video, output_path=output, scenes=[TalkingScene(0.0, float(seconds), timeline)], text_blocks=[],
                framing_timeline=timeline, eye_tracking_start=(0.0, FACE_SOURCE_POINT), defocus_intro=False)
if output.endswith(".mp4"):
    render(plan)
else:
    render_stills(plan, [0.0], output)
"""


def _synthetic_raw_video(path, seconds, faststart=False):
    """Un crudo vertical de prueba (cuadros que cambian y un tono de fondo), hecho con el ffmpeg del kit.

    faststart pone el índice del mp4 al principio: así un archivo cortado a la mitad se puede decodificar a medias."""
    width, height = CANVAS_SIZE
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s={width}x{height}:d={seconds}:r={FRAMES_PER_SECOND}",
                    "-f", "lavfi", "-i", f"sine=frequency={RAW_TONE_HZ}:duration={seconds}", "-map", "0:v", "-map", "1:a",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-t", str(seconds)]
                   + (["-movflags", "+faststart"] if faststart else []) + [path],
                   check=True, capture_output=True)


SMALL_FRAME_SIZE = (108, 192)
SHORT_VIDEO_SECONDS = 1.0


def test_frame_reader_fails_instead_of_freezing_when_the_video_ends_early():
    """Pedirle más cuadros de los que tiene el video era repetir el último sin avisar (el reel quedaba congelado)."""
    with tempfile.TemporaryDirectory() as folder:
        video = os.path.join(folder, "corto.mp4")
        _synthetic_raw_video(video, SHORT_VIDEO_SECONDS)
        real_frames = int(SHORT_VIDEO_SECONDS * FRAMES_PER_SECOND)
        reader = FrameReader(video, SMALL_FRAME_SIZE, FRAMES_PER_SECOND)
        frames = [reader.read().copy() for _ in range(real_frames + TRAILING_REPEAT_LIMIT)]
        assert not np.array_equal(frames[0], frames[real_frames - 1]), "los cuadros reales cambian"
        assert np.array_equal(frames[-1], frames[real_frames - 1]), "el redondeo del final repite el último"
        assert _raises(VideoReadError, reader.read), "un cuadro más ya es un video cortado: tiene que fallar"
        reader.close()


def test_frame_reader_fails_with_a_video_cut_in_half():
    with tempfile.TemporaryDirectory() as folder:
        video = os.path.join(folder, "entero.mp4")
        _synthetic_raw_video(video, 2 * SHORT_VIDEO_SECONDS, faststart=True)
        broken = os.path.join(folder, "roto.mp4")
        with open(video, "rb") as whole, open(broken, "wb") as half:
            data = whole.read()
            half.write(data[:len(data) // 2])
        reader = FrameReader(broken, SMALL_FRAME_SIZE, FRAMES_PER_SECOND)
        requested = int(2 * SHORT_VIDEO_SECONDS * FRAMES_PER_SECOND)

        def read_everything():
            try:
                for _ in range(requested):
                    reader.read()
            finally:
                reader.close()
        assert _raises(VideoReadError, read_everything), "el video cortado a la mitad tiene que fallar, no congelarse"


def _wrote_something(path):
    if os.path.isdir(path):
        return bool(os.listdir(path))
    return os.path.isfile(path) and os.path.getsize(path) > 0


@contextlib.contextmanager
def _cache_in(folder):
    """La caché en disco del motor en una carpeta temporal (y la de antes al salir)."""
    previous = os.environ.get(disk_cache.CACHE_FOLDER_VARIABLE)
    os.environ[disk_cache.CACHE_FOLDER_VARIABLE] = os.path.join(folder, "cache")
    try:
        yield
    finally:
        if previous is None:
            os.environ.pop(disk_cache.CACHE_FOLDER_VARIABLE, None)
        else:
            os.environ[disk_cache.CACHE_FOLDER_VARIABLE] = previous


def _noise_image(size, seed=7):
    return Image.fromarray(np.random.default_rng(seed).integers(0, 256, (size[1], size[0], 3), dtype=np.uint8))


def test_framing_straight_to_a_card_gives_the_same_pixels_as_framing_the_whole_canvas():
    """Las tarjetas encuadran solo la parte que recortan: tiene que dar lo mismo que encuadrar el lienzo entero,
    recortar y achicar (salvo algún redondeo de 1 nivel por el orden de las cuentas)."""
    source = _noise_image(CANVAS_SIZE)
    for card_size, card_framing in (((560, 700), Framing(1.6, 540, 900, rotation_deg=-5)), ((600, 780), Framing(1.3, 560, 860))):
        whole = apply_framing(source, card_framing, card_framing.zoom)
        expected = crop_center(whole, card_size[0] / card_size[1]).resize(card_size, Image.Resampling.BILINEAR)
        direct = apply_framing_to_size(source, card_framing, card_framing.zoom, card_size)
        delta = np.abs(np.asarray(direct, np.int16) - np.asarray(expected, np.int16))
        assert delta.max() <= 1 and (delta > 0).mean() < 0.001, (card_size, delta.max(), (delta > 0).mean())


def test_zoom_blur_averages_the_slightly_enlarged_copies():
    source = _noise_image((216, 384))
    strength, center = 0.075, (100, 150)
    expected = np.zeros((384, 216, 3), np.float32)
    samples = 5
    for sample in range(samples):
        inverse = 1 / (1 + strength * sample / (samples - 1))
        coefficients = (inverse, 0, center[0] * (1 - inverse), 0, inverse, center[1] * (1 - inverse))
        expected += np.asarray(source.transform(source.size, Image.Transform.AFFINE, coefficients,
                                                resample=Image.Resampling.BILINEAR), np.float32)
    expected = (expected / samples).astype(np.uint8)
    delta = np.abs(np.asarray(zoom_blur(source, strength, center), np.int16) - expected.astype(np.int16))
    assert delta.max() <= 1, "es el promedio de las copias"
    assert zoom_blur(source, 0.001, center) is source, "sin fuerza no toca la imagen"


def test_gaussian_blur_keeps_the_color_of_the_word_without_dark_halos():
    """Lo transparente de un sprite es negro transparente: sin premultiplicar, el borde se mezcla con ese negro."""
    word = Image.new("RGBA", (120, 60), (0, 0, 0, 0))
    ImageDraw.Draw(word).rectangle([40, 20, 80, 40], fill=(255, 208, 0, 255))
    blurred = np.asarray(gaussian_blur_rgba(word, 6.0), np.float32)
    alpha = blurred[..., 3:4] / 255
    assert (alpha > 0.03).sum() > 41 * 21, "el desenfoque abre la palabra"
    # Lo que se ve es el color por el alfa: comparado así, un borde oscurecido sale enseguida
    visible_error = (np.abs(blurred[..., :3] - np.array((255, 208, 0), np.float32)) * alpha).max()
    assert visible_error <= 2, f"el borde desenfocado se oscurece ({visible_error:.1f} niveles): falta premultiplicar"


def test_cards_with_the_same_size_reuse_one_shadow_and_still_look_the_same():
    content = _noise_image((560, 700))
    first = make_card(content, (560, 700), rotation_deg=-5)
    second = make_card(content, (560, 700), rotation_deg=-5)
    assert np.array_equal(np.asarray(first), np.asarray(second))
    alpha = np.asarray(first.getchannel("A"))
    assert alpha.max() == 255 and alpha[0, 0] == 0, "la tarjeta es opaca y la esquina de la sombra, transparente"


def test_reading_one_frame_directly_gives_the_same_frame_as_reading_in_order():
    with tempfile.TemporaryDirectory() as folder:
        video = os.path.join(folder, "crudo.mp4")
        _synthetic_raw_video(video, SHORT_VIDEO_SECONDS)
        reader = FrameReader(video, SMALL_FRAME_SIZE, FRAMES_PER_SECOND)
        in_order = [reader.read().copy() for _ in range(int(SHORT_VIDEO_SECONDS * FRAMES_PER_SECOND))]
        reader.close()
        for index in (0, 7, 18):
            assert np.array_equal(read_frame_at(video, index, SMALL_FRAME_SIZE, FRAMES_PER_SECOND), in_order[index]), index
        assert _raises(VideoReadError, read_frame_at, video, len(in_order) + 5, SMALL_FRAME_SIZE, FRAMES_PER_SECOND)


def test_disk_cache_computes_once_and_recomputes_when_the_input_file_changes():
    with tempfile.TemporaryDirectory() as folder, _cache_in(folder):
        source = os.path.join(folder, "entrada.bin")
        with open(source, "wb") as data:
            data.write(b"uno")
        calls = []

        def compute():
            calls.append(1)
            return np.arange(12, dtype=np.float32).reshape(3, 4) * len(calls)
        first = disk_cache.cached_array("prueba", disk_cache.cache_key(disk_cache.file_identity(source)), compute)
        again = disk_cache.cached_array("prueba", disk_cache.cache_key(disk_cache.file_identity(source)), compute)
        assert len(calls) == 1 and np.array_equal(first, again), "la segunda vez sale de la caché, idéntico"
        with open(source, "wb") as data:
            data.write(b"otro contenido")
        disk_cache.cached_array("prueba", disk_cache.cache_key(disk_cache.file_identity(source)), compute)
        assert len(calls) == 2, "si el archivo de entrada cambia, la clave cambia y se vuelve a calcular"
        image = Image.new("RGB", (5, 3), (10, 200, 30))
        stored = disk_cache.cached_image("prueba", "clave", lambda: image)
        loaded = disk_cache.cached_image("prueba", "clave", lambda: Image.new("RGB", (5, 3)))
        assert np.array_equal(np.asarray(stored), np.asarray(loaded)), "la imagen vuelve sin pérdida"


PNG_SIGNATURE_ONLY = bytes([0x89]) + b"PNG"   # el principio de un PNG cortado ahí


def test_disk_cache_survives_broken_entries_and_two_writers_of_the_same_key():
    """Dos procesos que llenan la misma clave no comparten el temporal, y una entrada rota (un .npy vacío da EOFError)
    se recalcula en vez de cortar el render."""
    import threading
    with tempfile.TemporaryDirectory() as folder, _cache_in(folder):
        os.makedirs(disk_cache.cache_folder(), exist_ok=True)
        broken_array = os.path.join(disk_cache.cache_folder(), "prueba_rota.npy")
        open(broken_array, "wb").close()
        recomputed = disk_cache.cached_array("prueba", "rota", lambda: np.arange(4))
        assert np.array_equal(recomputed, np.arange(4)) and np.array_equal(np.load(broken_array), np.arange(4))
        broken_image = os.path.join(disk_cache.cache_folder(), "prueba_rota.png")
        with open(broken_image, "wb") as half:
            half.write(PNG_SIGNATURE_ONLY)
        image = disk_cache.cached_image("prueba", "rota", lambda: Image.new("RGB", (3, 2), (1, 2, 3)))
        assert image.size == (3, 2) and Image.open(broken_image).size == (3, 2)
        both_inside = threading.Barrier(2)
        temporaries = []

        def write(temporary):
            temporaries.append(temporary)
            both_inside.wait(timeout=10)   # los dos escritores están escribiendo a la vez
            with open(temporary, "wb") as target:
                np.save(target, np.ones(1000))
        target = os.path.join(disk_cache.cache_folder(), "prueba_dos.npy")
        writers = [threading.Thread(target=disk_cache._store, args=(target, write)) for _ in range(2)]
        for writer in writers:
            writer.start()
        for writer in writers:
            writer.join()
        assert len(set(temporaries)) == 2, temporaries
        assert np.array_equal(np.load(target), np.ones(1000))
        assert not [name for name in os.listdir(disk_cache.cache_folder()) if name.endswith(disk_cache.TEMPORARY_SUFFIX)]


def _composed_in_order(plan, frame_count, eye_track):
    """The frames the render draws in a single segment, before encoding them."""
    import frame_composer
    import segments
    composed = []
    decoded = segments.read_frames(frame_composer.source_of(plan.video_path), 0, frame_count)
    frame_composer.paint(frame_composer.segment_job(plan, eye_track, 0, frame_count), range(frame_count), decoded,
                         lambda frame: composed.append(np.array(frame[..., :3])))
    return composed


def test_stills_match_the_frames_of_the_full_render():
    """Los cuadros sueltos se buscan directo en el video: tienen que ser los del render (salvo el tramado de la
    viñeta, que ffmpeg sortea cuadro a cuadro y mueve como mucho 1 nivel de 255)."""
    import render
    from scenes import TalkingScene
    with tempfile.TemporaryDirectory() as folder, _cache_in(folder):
        video = os.path.join(folder, "crudo.mp4")
        _synthetic_raw_video(video, SHORT_VIDEO_SECONDS)
        timeline = FramingTimeline([(0.0, Framing(1.0, *FACE_SOURCE_POINT))])
        plan = render.ReelPlan(video_path=video, output_path=os.path.join(folder, "reel.mp4"),
                               scenes=[TalkingScene(0.0, SHORT_VIDEO_SECONDS, timeline)], text_blocks=[],
                               framing_timeline=timeline, eye_tracking_start=(0.0, FACE_SOURCE_POINT),
                               defocus_intro=False)
        frame_count, eye_track = render._prepare(plan)
        in_order = _composed_in_order(plan, frame_count, eye_track)
        wanted = (3, 12, frame_count - 1)
        paths = render.render_stills(plan, [index / FRAMES_PER_SECOND for index in wanted], os.path.join(folder, "cuadros"))
        for index, path in zip(wanted, paths):
            delta = np.abs(np.asarray(Image.open(path).convert("RGB"), np.int16) - in_order[index].astype(np.int16))
            assert delta.max() <= 1 and delta.mean() < 0.5, (index, delta.max(), delta.mean())


EXAMPLES_FOLDER = os.path.join(ENGINE_FOLDER, "examples")
EXAMPLE_PLAN = os.path.join(EXAMPLES_FOLDER, "account_intro_plan.py")
EXAMPLE_WORDS = os.path.join(EXAMPLES_FOLDER, "account_intro.words.json")
SAMPLE_WORDS = [{"word": text, "start": start, "end": start + 0.3} for text, start in (
    ("¿Te", 0.1), ("pasó", 0.5), ("que", 0.9), ("tu", 1.3), ("trabajo", 1.7), ("se", 2.1), ("trabó?", 2.5),
    ("Hola,", 3.4), ("soy", 3.8), ("Guido.", 4.2), ("Tu", 4.9), ("trabajo", 5.3), ("importa.", 5.7))]


def test_words_are_found_by_text_ignoring_case_accents_and_punctuation():
    script = Transcript(SAMPLE_WORDS)
    hello = script.phrase("hola soy guido")
    assert [word.index for word in hello] == [7, 8, 9] and hello.start == 3.4
    assert hello["Guido"].display_text({"guido": "Guido"}) == "Guido" and hello["soy"].display_text() == "soy"
    assert script.phrase("¿te pasó")[0].display_text() == "¿te", "la puntuación del final se va, la pregunta queda"
    assert script.phrase("se trabo").end == 2.8, "sin tildes ni signos también la encuentra"
    assert [word.text for word in script.phrase("tu trabajo", after=hello)] == ["Tu", "trabajo"]
    assert script.phrase("tu trabajo", occurrence=2)[0].index == 10
    assert [word.index for word in script.phrase("¿Te pasó que tu trabajo se trabó?").span("tu trabajo")] == [3, 4]


def test_a_missing_or_repeated_reference_fails_saying_what_there_is():
    script = Transcript(SAMPLE_WORDS, "prueba.words.json")
    try:
        script.phrase("tu laburo")
        raise AssertionError("una frase que no está tiene que fallar")
    except TranscriptError as error:
        assert "no aparece" in str(error) and "Lo más parecido: «tu trabajo» en 1.30 s" in str(error), error
    try:
        script.phrase("trabajo")
        raise AssertionError("una frase repetida tiene que fallar")
    except TranscriptError as error:
        assert "aparece 2 veces" in str(error) and "1.70 s" in str(error) and "5.30 s" in str(error), error
    question = script.phrase("¿te pasó que tu trabajo se trabó?")
    assert _raises(TranscriptError, question.__getitem__, "guido"), "una palabra que no está en la frase"
    assert _raises(TranscriptError, Transcript(SAMPLE_WORDS + SAMPLE_WORDS[:1]).phrase("hola soy guido").__getitem__, ("soy", 2))


def test_a_new_filler_word_does_not_move_the_words_the_plan_picked():
    """Con números, un «eh» nuevo al principio corría todas las palabras sin error. Por texto, cada referencia sigue
    en su palabra, y si el «eh» cae adentro de una frase del plan, la frase deja de aparecer y falla."""
    with_filler = SAMPLE_WORDS[:2] + [{"word": "eh", "start": 0.75, "end": 0.85}] + SAMPLE_WORDS[2:]
    before, after = Transcript(SAMPLE_WORDS), Transcript(with_filler)
    by_number = [before.words[index].text for index in (4, 9)], [after.words[index].text for index in (4, 9)]
    assert by_number[0] != by_number[1], "por número cambian de palabra sin avisar"
    for text, pick in (("hola soy guido", "guido"), ("que tu trabajo se", "trabajo")):
        assert before.phrase(text)[pick].start == after.phrase(text)[pick].start, text
    assert _raises(TranscriptError, after.phrase, "¿te pasó que"), "el «eh» quedó adentro de la frase: tiene que fallar"


def test_cut_times_come_from_the_cuts_list_and_need_a_cut_right_there():
    with tempfile.TemporaryDirectory() as folder:
        video = os.path.join(folder, "x_cut.mp4")
        with open(os.path.join(folder, "x_cut.cortes.json"), "w", encoding="utf-8") as legacy:
            json.dump({"segmentos": [[0.0, 3.2], [4.0, 7.5]]}, legacy)
        assert _raises(TranscriptError, CutList.load_for, video)
        with open(os.path.join(folder, "x_cut.cuts.json"), "w", encoding="utf-8") as current:
            json.dump({"segmentos": [[0.0, 3.3], [4.0, 7.5], [8.0, 9.0]]}, current)
        cuts = CutList.load_for(video)
    assert cuts.boundaries == [3.3, 6.8] and cuts.duration == 7.8
    script = Transcript(SAMPLE_WORDS)
    assert cuts.before(script.phrase("hola soy")) == 3.3
    assert _raises(TranscriptError, cuts.before, script.phrase("soy guido")), "entre «Hola» y «soy» no hay corte"
    assert _raises(TranscriptError, CutList.load_for, os.path.join(tempfile.gettempdir(), "no_existe_x.mp4"))


def test_a_video_joined_from_clips_of_several_raws_has_its_inner_cuts_and_every_join_between_clips():
    """The multi-source list (cutting/join_clips.py): the cuts are those inside each clip and the joins, counted with
    how long each piece lasts in the video (not with the sum of its segments)."""
    with tempfile.TemporaryDirectory() as folder:
        video = os.path.join(folder, "skill_cut.mp4")
        with open(os.path.join(folder, "skill_cut.cuts.json"), "w", encoding="utf-8") as manifest_file:
            json.dump({"piezas": [
                {"fuente": "a.MOV", "transcripcion_fuente": "a.words.json", "segmentos": [[1.0, 3.0], [4.0, 5.5]],
                 "duracion": 3.55},
                {"fuente": "b.MOV", "transcripcion_fuente": "b.words.json", "segmentos": [[0.2, 2.2]], "duracion": 2.0},
                {"fuente": "c.MOV", "transcripcion_fuente": "c.words.json", "segmentos": [[0.0, 1.0]], "duracion": 1.0}]},
                manifest_file)
        cuts = CutList.load_for(video)
    assert cuts.boundaries == [2.0, 3.55, 5.55], cuts.boundaries
    assert abs(cuts.duration - 6.55) < 1e-9 and len(cuts.segments) == 4
    script = Transcript([{"word": "uno", "start": 0.1, "end": 0.5}, {"word": "dos", "start": 3.6, "end": 3.9}])
    assert cuts.before(script.phrase("dos")) == 3.55, "el corte antes de «dos» es la unión entre los clips"


def test_the_reel_of_a_video_joined_from_clips_keeps_the_raw_of_every_piece():
    import render
    with tempfile.TemporaryDirectory() as folder:
        project = os.path.join(folder, "3 Edited", "skill")
        os.makedirs(project)
        cut_video = os.path.join(project, "skill_cut.mp4")
        output = os.path.join(project, "v", "reel_v1.mp4")
        os.makedirs(os.path.dirname(output))
        pieces = [{"fuente": f"../../2 Raw/skill/IMG_{number}.MOV", "transcripcion_fuente": f"IMG_{number}.words.json",
                   "segmentos": [[0.5, 1.5]], "duracion": 1.0} for number in (5028, 5022)]
        with open(os.path.join(project, "skill_cut" + CUTS_MANIFEST_SUFFIX), "w", encoding="utf-8") as current:
            json.dump({"piezas": pieces}, current)
        render._copy_cuts_manifest(cut_video, output)
        with open(os.path.join(project, "v", "reel_v1" + CUTS_MANIFEST_SUFFIX), encoding="utf-8") as copied:
            manifest = json.load(copied)
    assert [piece["fuente"] for piece in manifest["piezas"]] == ["../../../2 Raw/skill/IMG_5028.MOV",
                                                                 "../../../2 Raw/skill/IMG_5022.MOV"], manifest
    assert [piece["transcripcion_fuente"] for piece in manifest["piezas"]] == ["../IMG_5028.words.json",
                                                                               "../IMG_5022.words.json"]
    assert [piece["duracion"] for piece in manifest["piezas"]] == [1.0, 1.0]


def test_previewing_a_copied_plan_twice_leaves_the_next_output_version_free():
    import runpy
    from reel_contracts import next_version_number
    from unittest.mock import patch
    with tempfile.TemporaryDirectory(dir=ENGINE_FOLDER) as project, _cache_in(project), patch.dict(os.environ):
        for key in ("CUADROS_DIR", "KINETIC_EXAMPLE_OUTPUT", "KINETIC_EXAMPLE_VIDEO"):
            os.environ.pop(key, None)
        plans = os.path.join(project, "planes")
        os.makedirs(plans)
        plan_path = shutil.copy(EXAMPLE_PLAN, os.path.join(plans, "reel_plan.py"))
        plan = runpy.run_path(plan_path)
        assert plan["STILLS_FOLDER"] == os.path.join(plans, "review", "cuadros", "v1")
        assert plan["VIDEO_PATH"] == os.path.join(project, "cuts", "EXEN6302_cut.mp4")
        assert plan["OUTPUT_PATH"] == os.path.join(project, "v1", "reel_v1.mp4")
        for _ in range(2):
            os.makedirs(plan["STILLS_FOLDER"], exist_ok=True)
            assert next_version_number(project) == 1


def test_preparation_rejects_invalid_cuts_before_probing_the_input_video():
    import render
    from types import SimpleNamespace
    with tempfile.TemporaryDirectory() as folder:
        video = os.path.join(folder, "prueba.mp4")
        manifest = companion_path(video, CUTS_MANIFEST_SUFFIX)
        assert render._video_cut_times(video) == []
        with open(manifest, "w", encoding="utf-8") as cuts:
            json.dump({"sin_cortes_verificables": "Toma continua"}, cuts)
        assert render._video_cut_times(video) == []
        for invalid in ({"fuente": "voz.mp4", "segmentos": [[0, 1]], "piezas": ["voz"]},
                        {"sin_cortes_verificables": ""}, {"sin_cortes_verificables": "Toma continua", "piezas": []}, {}):
            with open(manifest, "w", encoding="utf-8") as cuts:
                json.dump(invalid, cuts)
            assert _raises(TranscriptError, render._video_cut_times, video), invalid
            assert _raises(TranscriptError, render._prepare, SimpleNamespace(video_path=video)), invalid


def test_the_example_plan_resolves_against_its_versioned_transcript_and_draws_every_scene():
    """El plan de ejemplo del repo se arma sin el video: sus frases están en la transcripción versionada y cada
    escena dibuja un cuadro."""
    import importlib.util
    import render
    from scenes import FrameContext
    with tempfile.TemporaryDirectory() as folder, _cache_in(folder):
        spec = importlib.util.spec_from_file_location("account_intro_plan", EXAMPLE_PLAN)
        example = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(example)
    potenciar = Transcript.load(EXAMPLE_WORDS).words[34]
    assert potenciar.text == "potenciar" and example.HELLO["potenciar"] == potenciar
    assert [round(cut, 4) for cut in (example.CUT_HELLO, example.CUT_CONTENT, example.CUT_CLOSING)] == [6.18, 12.9134, 32.9467]
    assert [scene.start for scene in example.SCENES][1] == example.CUT_HELLO
    display = Image.new("RGB", CANVAS_SIZE, (128, 128, 128))
    analysis = np.full((CANVAS_SIZE[1] // 2, CANVAS_SIZE[0] // 2, 3), 128, np.uint8)
    for scene in example.SCENES[:-1]:
        middle = (scene.start + scene.end) / 2
        frame = render._compose(example.PLAN, FrameContext(middle, display, analysis, example.EYE_TRACKING_START[1]))
        assert frame.shape == (CANVAS_SIZE[1], CANVAS_SIZE[0], 3), type(scene).__name__



def test_the_example_plan_teaches_the_sound_and_transitions_of_today():
    """The example demonstrates a few distinct gestures, leaving routine cuts silent."""
    import importlib.util
    from reel_contracts import KINETIC_SOUND_GAP_SECONDS, SOUND_FAMILY_ACCENT, SOUND_FAMILY_INTERFACE
    from sound import SOUND_LEVEL_DB
    from sound_checks import check_booms
    with tempfile.TemporaryDirectory() as folder, _cache_in(folder):
        spec = importlib.util.spec_from_file_location("account_intro_plan_sound", EXAMPLE_PLAN)
        example = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(example)
    assert [pixelate.peak_time for pixelate in example.PLAN.pixelates] == [example.CUT_IDEA], "pixelado en un corte"
    events = sorted(example.PLAN.sound_events, key=lambda event: event.time)
    record = {"effects": [{"time": event.time, "kind": event.kind, "family": event.family,
                           "above_voice_db": SOUND_LEVEL_DB[event.family][event.level]} for event in events]}
    booms = check_booms(record)
    assert booms.status == "ok", booms.detail
    assert all(second.time - first.time >= KINETIC_SOUND_GAP_SECONDS for first, second in zip(events, events[1:]))
    assert all(abs(event.time - cut) >= 0.05 for cut in example.CUTS.boundaries for event in events)
    assert any(event.family == SOUND_FAMILY_INTERFACE for event in events), events
    assert any(event.family == SOUND_FAMILY_ACCENT for event in events), "el ejemplo muestra dónde va un «boom»"

LAYOUT_TOLERANCE_PX = 16


def test_the_render_writes_where_each_text_graphic_and_the_face_went():
    """V3: al lado del reel queda <reel>.layout.json con la caja de tinta de cada elemento en cada cuadro donde se ve,
    para que el verificador controle zonas, encimados y la cara."""
    import render
    from frame_composer import source_still
    from scenes import TalkingScene
    with tempfile.TemporaryDirectory() as folder, _cache_in(folder):
        video = os.path.join(folder, "crudo.mp4")
        _synthetic_raw_video(video, SHORT_VIDEO_SECONDS)
        timeline = FramingTimeline([(0.0, Framing(1.0, *FACE_SOURCE_POINT))])
        word_block = WordBlock(build_stack([[WordSpec("hola", 0.0)]], size=120), anchor=(100, 300), end=0.9)
        stopwatch = StopwatchSpin(0.2, 0.8, center=(800, 600), pixel_size=6)
        plan = render.ReelPlan(video_path=video, output_path=os.path.join(folder, "reel.mp4"),
                               scenes=[TalkingScene(0.0, SHORT_VIDEO_SECONDS, timeline)], text_blocks=[word_block, stopwatch],
                               framing_timeline=timeline, eye_tracking_start=(0.0, FACE_SOURCE_POINT), defocus_intro=False)
        render.render(plan)
        with open(os.path.join(folder, "reel.layout.json"), encoding="utf-8") as layout_file:
            layout = json.load(layout_file)
        assert layout.get("camera_motion") is True, (
            "ERROR: no quedó registrado el acercamiento. POR QUÉ: la entrega no puede comprobar la cámara. "
            "CÓMO: registrá el encuadre aplicado en styles/kinetic/framing.py.")
        frame_count, eye_track = render._prepare(plan)
        frame = int(0.5 * FRAMES_PER_SECOND)
        context = source_still(video, frame, eye_track[frame], plan.eye_span_in_use)
        with_text = render._compose(plan, context).astype(np.int16)
        plan.text_blocks = [stopwatch]
        without_text = render._compose(plan, context).astype(np.int16)
    assert layout["schema"] == LAYOUT_SCHEMA and layout["size"] == list(CANVAS_SIZE)
    assert layout["fps"] == FRAMES_PER_SECOND and layout["frame_count"] == frame_count
    elements = {element["id"]: element for element in layout["elements"]}
    text, graphic, face = elements["text-0001-01"], elements["stopwatch-spin-0002"], elements["face"]
    assert (text["kind"], text["label"]) == ("text", "hola"), "cada palabra tiene su caja (text-<bloque>-<palabra>)"
    assert graphic["kind"] == "graphic" and graphic["scene"] == "cronometro" and face["kind"] == "face"
    text_frames = [box[0] for box in text["boxes"]]
    graphic_frames = [box[0] for box in graphic["boxes"]]
    assert min(graphic_frames) >= int(0.2 * FRAMES_PER_SECOND) and max(graphic_frames) < int(0.8 * FRAMES_PER_SECOND) + 1
    assert max(text_frames) <= int((0.9 + BLOCK_EXIT_SECONDS) * FRAMES_PER_SECOND) + 1
    assert len(face["boxes"]) == frame_count, "la cara está en todos los cuadros de una escena a cámara"
    eyes = {entry[0]: entry[1:] for entry in face["eyes"]}
    assert sorted(eyes) == list(range(frame_count)), "el punto de los ojos que usó el motor está en cada cuadro"
    for index, (eye_x, eye_y) in eyes.items():
        framing, zoom, _, _ = timeline.at(index / FRAMES_PER_SECOND)
        expected = map_point(framing, zoom, eye_track[index])
        x0, y0, x1, y1 = next(box[1:] for box in face["boxes"] if box[0] == index)
        assert abs(eye_x - expected[0]) <= 1 and abs(eye_y - expected[1]) <= 1, (index, (eye_x, eye_y), expected)
        assert x0 < eye_x < x1 and y0 < eye_y < y1, "el punto de los ojos cae adentro de la caja de la cara"
    rows, columns = np.nonzero(np.abs(with_text - without_text).max(axis=2) > 60)
    drawn = (columns.min(), rows.min(), columns.max() + 1, rows.max() + 1)
    recorded = next(box[1:] for box in text["boxes"] if box[0] == frame)
    assert all(abs(a - b) <= LAYOUT_TOLERANCE_PX for a, b in zip(drawn, recorded)), (drawn, recorded)


def test_each_word_in_the_layout_says_if_it_is_colored_and_how_heavy_its_letter_is():
    """Para saber si un texto se distingue de la interfaz de Instagram, el layout dice por palabra si es de color
    («accent») y el grosor de su tipografía («weight»), con los mismos nombres que usa el verificador."""
    import render
    from constants import FONT_WEIGHTS, RED
    from layout_record import LayoutRecorder
    from scenes import FrameContext, TalkingScene
    from text_layers import is_accent
    timeline = FramingTimeline([(0.0, Framing(1.0, *FACE_SOURCE_POINT))])
    title = WordBlock(build_title([TitleLine("serif", [WordSpec("vos", 0.0)]),
                                   TitleLine("heavy", [WordSpec("NO", 0.0, RED), WordSpec("IMPORTA", 0.0, YELLOW)])],
                                  max_width=700), anchor=(540, 600), end=2.0)
    stack = WordBlock(build_stack([[WordSpec("hola", 0.0)]], size=120), anchor=(200, 1200), end=2.0)
    plan = render.ReelPlan(video_path="", output_path="", framing_timeline=timeline, eye_tracking_start=(0.0, FACE_SOURCE_POINT),
                           scenes=[TalkingScene(0.0, 2.0, timeline)], text_blocks=[title, stack], defocus_intro=False)
    display = Image.new("RGB", CANVAS_SIZE, (128, 128, 128))
    analysis = np.full((CANVAS_SIZE[1] // 2, CANVAS_SIZE[0] // 2, 3), 128, np.uint8)
    with LayoutRecorder(CANVAS_SIZE, FRAMES_PER_SECOND) as recorder:
        recorder.begin_frame(0)
        render._compose(plan, FrameContext(1.0, display, analysis, FACE_SOURCE_POINT), recorder)
        words = {element["label"]: element for element in recorder.as_dict(1)["elements"] if element["kind"] == "text"}
    assert (words["vos"].get("accent", False), words["vos"]["weight"]) == (False, "regular")
    assert (words["NO"]["accent"], words["NO"]["weight"]) == (True, "heavy")
    assert (words["IMPORTA"]["accent"], words["IMPORTA"]["weight"]) == (True, "heavy")
    assert (words["hola"].get("accent", False), words["hola"]["weight"]) == (False, "bold")
    assert set(FONT_WEIGHTS.values()) == set(safe_layout.ZONES.WEIGHTS), "los mismos nombres que el verificador"
    assert not is_accent(WHITE) and not is_accent((128, 128, 128)) and not is_accent((0, 0, 0)) and is_accent(YELLOW)


def test_the_layout_the_engine_writes_is_found_and_read_by_the_verifier():
    """M8: el layout es un contrato con el verificador (verification/reel_contracts.py: sufijo, esquema, tipos de
    elemento y grosores). El que el motor deja al lado del reel lo encuentra y lo lee el verificador, con cada tipo de
    elemento y el grosor de cada palabra."""
    import render
    from constants import RED
    from layout_checks import check_layout, layout_path_for, load_layout
    from layout_record import LayoutRecorder
    from scenes import FrameContext, TalkingScene
    timeline = FramingTimeline([(0.0, Framing(1.0, *FACE_SOURCE_POINT))])
    title = WordBlock(build_title([TitleLine("serif", [WordSpec("vos", 0.0)]), TitleLine("heavy", [WordSpec("NO", 0.0, RED)])],
                                  max_width=700), anchor=(540, 600), end=2.0)
    stack = WordBlock(build_stack([[WordSpec("hola", 0.0)]], size=120), anchor=(200, 1200), end=2.0)
    stopwatch = StopwatchSpin(0.5, 1.5, center=(700, 900), pixel_size=6)
    plan = render.ReelPlan(video_path="", output_path="", framing_timeline=timeline, eye_tracking_start=(0.0, FACE_SOURCE_POINT),
                           scenes=[TalkingScene(0.0, 2.0, timeline)], text_blocks=[title, stack, stopwatch],
                           defocus_intro=False)
    display = Image.new("RGB", CANVAS_SIZE, (128, 128, 128))
    analysis = np.full((CANVAS_SIZE[1] // 2, CANVAS_SIZE[0] // 2, 3), 128, np.uint8)
    with tempfile.TemporaryDirectory() as folder:
        reel = os.path.join(folder, "reel_v1.mp4")
        with LayoutRecorder(CANVAS_SIZE, FRAMES_PER_SECOND) as recorder:
            recorder.begin_frame(0)
            render._compose(plan, FrameContext(1.0, display, analysis, FACE_SOURCE_POINT), recorder)
            written = recorder.write(reel, 1)
        layout = load_layout(layout_path_for(reel))
        results = check_layout(reel, reel_size=CANVAS_SIZE)
    assert written == layout_path_for(reel), "el motor lo deja donde lo busca el verificador"
    assert (layout.size, layout.fps, layout.frame_count) == (CANVAS_SIZE, FRAMES_PER_SECOND, 1)
    assert {element.kind for element in layout.elements} == {"text", "graphic", "face"}
    weights = {element.label: element.weight for element in layout.elements if element.kind == "text"}
    assert weights == {"vos": "regular", "NO": "heavy", "hola": "bold"}, weights
    unreadable = [(result.name, result.detail) for result in results if result.name == "Layout"]
    assert not unreadable, f"el verificador no pudo usar el layout del motor: {unreadable}"


# Un tono de varios segundos (el volumen integrado se mide en bloques de 0,4 s) bajado muy por debajo de -14 LUFS
LOUDNESS_PROBE_SECONDS = 6
QUIET_GAIN_DB = -30


def test_the_engine_loudness_filter_leaves_the_audio_where_the_verifier_wants_it():
    """M8 y M25: el volumen es un contrato con el verificador. El motor (y la unión de piezas y el A/B del corte) mide
    primero y aplica después una ganancia fija con verification/loudness_normalization.py, hacia el objetivo de
    reel_contracts.py: un audio muy bajo que sube y baja (sílabas de un tono) queda a ±0,5 de -14 LUFS, con una
    ganancia lineal."""
    from checks import OK, check_loudness, measure_loudness
    from loudness_normalization import MODE_LINEAR, normalization_for_input
    from reel_contracts import TARGET_LOUDNESS_LUFS
    syllables = f"volume='{10 ** (QUIET_GAIN_DB / 20):.4f}*gt(sin(2*PI*3*t),0.2)':eval=frame"
    with tempfile.TemporaryDirectory() as folder:
        quiet = os.path.join(folder, "bajo.wav")
        normalized = os.path.join(folder, "normalizado.m4a")
        subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency=300:duration={LOUDNESS_PROBE_SECONDS}",
                        "-af", syllables, quiet], check=True)
        plan = normalization_for_input(["-i", quiet], "el audio bajo de prueba", FFMPEG)
        subprocess.run([FFMPEG, "-v", "error", "-y", "-i", quiet, "-af", plan.audio_filter, "-ar", "48000", "-c:a", "aac",
                        normalized], check=True)
        before, after = measure_loudness(quiet), measure_loudness(normalized)
    assert check_loudness(before).status != OK, f"el audio de prueba ya estaba en volumen ({before:.1f} LUFS)"
    assert plan.mode == MODE_LINEAR, plan
    assert abs(after - TARGET_LOUDNESS_LUFS) <= 0.5, f"quedó en {after:.1f} LUFS"


class BrandCaption(Overlay):
    """Use the project's live typeface when a custom plan draws a caption during export."""
    def _draw(self, canvas, time):
        from typography import GROTESK, load_font
        font = load_font(GROTESK.font_path, 64)
        ImageDraw.Draw(canvas).text((100, 1300), "Más tiempo", fill=WHITE, font=font)


def test_drawing_in_several_processes_gives_the_same_reel_and_layout_as_in_one():
    """M3: el render reparte los cuadros entre procesos; el video y el layout tienen que salir iguales que en uno solo."""
    import render
    from scenes import TalkingScene
    with tempfile.TemporaryDirectory() as folder, _cache_in(folder):
        video = os.path.join(folder, "crudo.mp4")
        _synthetic_raw_video(video, SHORT_VIDEO_SECONDS)
        outputs = {}
        for workers in ("1", "3"):
            timeline = FramingTimeline([(0.0, Framing(1.0, *FACE_SOURCE_POINT))])
            plan = render.ReelPlan(video_path=video, output_path=os.path.join(folder, f"reel_{workers}.mp4"),
                                   scenes=[TalkingScene(0.0, SHORT_VIDEO_SECONDS, timeline)],
                                   text_blocks=[WordBlock(build_stack([[WordSpec("hola", 0.0), WordSpec("vos", 0.3)]],
                                                                      size=120), anchor=(100, 300), end=0.9),
                                                StopwatchSpin(0.2, 0.8, center=(700, 600), pixel_size=6),
                                                BrandCaption(0.0, 0.8)],
                                   framing_timeline=timeline, eye_tracking_start=(0.0, FACE_SOURCE_POINT),
                                   defocus_intro=False, brand_fonts={"grotesk": fonts.find_font("serif")})
            previous = os.environ.get(render.RENDER_WORKERS_VARIABLE)
            os.environ[render.RENDER_WORKERS_VARIABLE] = workers
            try:
                render.render(plan)
            finally:
                if previous is None:
                    os.environ.pop(render.RENDER_WORKERS_VARIABLE, None)
                else:
                    os.environ[render.RENDER_WORKERS_VARIABLE] = previous
            reader = FrameReader(plan.output_path, SMALL_FRAME_SIZE, FRAMES_PER_SECOND)
            frames = [reader.read().copy() for _ in range(int(SHORT_VIDEO_SECONDS * FRAMES_PER_SECOND))]
            reader.close()
            with open(os.path.splitext(plan.output_path)[0] + ".layout.json", encoding="utf-8") as layout_file:
                outputs[workers] = (frames, json.load(layout_file))
        from checks import measure_loudness
        from reel_contracts import TARGET_LOUDNESS_LUFS
        reel_loudness = measure_loudness(os.path.join(folder, "reel_1.mp4"))
    assert abs(reel_loudness - TARGET_LOUDNESS_LUFS) <= 0.5, f"el reel quedó en {reel_loudness:.1f} LUFS (M25)"
    (one_frames, one_layout), (many_frames, many_layout) = outputs["1"], outputs["3"]
    assert all(np.array_equal(first, second) for first, second in zip(one_frames, many_frames)), "los cuadros cambian"
    assert one_layout == many_layout, "el layout cambia según cuántos procesos dibujan"


@contextlib.contextmanager
def _windows_font_tree():
    """Isolate both Windows font locations, even when the host has its own fonts configured."""
    local_bold = fonts.find_font("grotesk")
    with tempfile.TemporaryDirectory() as folder:
        windows = os.path.join(folder, "Windows")
        system = os.path.join(windows, "Fonts")
        os.makedirs(system)
        shutil.copyfile(local_bold, os.path.join(system, "arialbd.ttf"))
        environment = {"WINDIR": windows, "LOCALAPPDATA": folder, fonts.FONTS_FOLDER_VARIABLE: ""}
        previous = {key: os.environ.get(key) for key in environment}
        os.environ.update(environment)
        try:
            yield folder
        finally:
            for key, value in previous.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value


def test_fonts_are_found_with_their_windows_mac_or_linux_names():
    """Use the same real font with each platform's file naming and directory conventions."""
    from PIL import ImageFont
    with _windows_font_tree() as folder:
        windows_bold = fonts.find_font("grotesk", platform="win32")
        assert os.path.basename(windows_bold).casefold() == "arialbd.ttf"
        mac = os.path.join(folder, "mac")
        linux = os.path.join(folder, "linux", "truetype", "msttcorefonts")
        empty = os.path.join(folder, "vacia")
        for created in (mac, linux, empty):
            os.makedirs(created)
        shutil.copyfile(windows_bold, os.path.join(mac, "Arial Bold.ttf"))
        shutil.copyfile(windows_bold, os.path.join(linux, "arialbd.ttf"))
        found_on_mac = fonts.find_font("grotesk", extra_folders=[mac], platform="darwin")
        found_on_linux = fonts.find_font("grotesk", extra_folders=[os.path.join(folder, "linux")], platform="linux")
        assert os.path.dirname(found_on_mac) == mac and os.path.basename(found_on_mac) == "Arial Bold.ttf"
        assert os.path.dirname(found_on_linux) == linux
        for path in (windows_bold, found_on_mac, found_on_linux):
            assert ImageFont.truetype(path, 40).getbbox("Hola")[2] > 0
        try:
            fonts.find_font("heavy", extra_folders=[empty], platform="win32")
            raise AssertionError("sin Arial Black tiene que fallar")
        except fonts.FontNotFoundError as error:
            assert "Arial Black" in str(error) and fonts.FONTS_FOLDER_VARIABLE in str(error), error
    assert _raises(ValueError, fonts.find_font, "comic")


def test_an_invalid_explicit_font_is_not_replaced_with_a_system_namesake():
    """A selected font with a common filename must either open as-is or report its own failure."""
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, os.path.basename(fonts.find_font("grotesk")))
        with open(path, "wb") as broken:
            broken.write(b"broken font")
        try:
            load_font(path, 40)
            raise AssertionError("ERROR: se sustituyó la fuente dañada. POR QUÉ: el estilo cambia según la máquina. "
                                 "CÓMO: respetá la ruta elegida en typography.load_font.")
        except RuntimeError as error:
            assert path in str(error) and isinstance(error.__cause__, OSError)


OTHER_RECORDING_FACE = (430, 820)
BEIGE_WALL = (205, 170, 130)


def test_framing_puts_the_face_of_another_recording_where_requested():
    """M4: la cara de EXEN6302 estaba fija en (650, 650); con la de otra grabación caía a 300–406 px del lugar pedido."""
    shot = face_framing(OTHER_RECORDING_FACE)(1.3, 540, 760, rotation_deg=1.2)
    framed = apply_framing(_marker_source(OTHER_RECORDING_FACE), shot, shot.zoom)
    landed = _bright_centroid(framed)
    assert abs(landed[0] - 540) < PIXEL_TOLERANCE and abs(landed[1] - 760) < PIXEL_TOLERANCE, landed
    assert all(abs(a - b) < FLOAT_TOLERANCE for a, b in zip(map_point(shot, shot.zoom, OTHER_RECORDING_FACE), (540, 760)))
    assert Framing(1.0, 540, 960).source_point == FACE_SOURCE_POINT, "sin decir nada, la de siempre"


def test_a_horizontal_recording_is_cropped_not_stretched():
    with tempfile.TemporaryDirectory() as folder:
        video = os.path.join(folder, "horizontal.mp4")
        circle = "geq=lum='if(lt(hypot(X-960,Y-540),300),235,16)':cb=128:cr=128"
        subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=1920x1080:d=0.4:r=25",
                        "-vf", circle, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", video],
                       check=True, capture_output=True)
        reader = FrameReader(video, CANVAS_SIZE, FRAMES_PER_SECOND, gray=True)
        frame = reader.read().copy()
        reader.close()
    rows, columns = np.nonzero(frame > 128)
    width, height = columns.max() - columns.min(), rows.max() - rows.min()
    assert abs(width / height - 1) < 0.05, f"el círculo llegó de {width}×{height}: se estiró"


def test_a_colored_wall_is_detected_before_the_text_behind_the_head_gets_lost():
    grey = np.full((960, 540, 3), 120, np.uint8)
    grey[300:960, 170:370] = (200, 40, 40)
    beige = grey.copy()
    beige[grey[..., 1] == 120] = BEIGE_WALL
    assert wall_foreground_share(grey) < 0.02 and wall_foreground_share(beige) > 0.9
    import render
    from scenes import TalkingScene
    with tempfile.TemporaryDirectory() as folder, _cache_in(folder):
        video = os.path.join(folder, "pared_beige.mp4")
        subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0xCDAA82:s=1080x1920:d=0.4:r=25",
                        "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", video], check=True, capture_output=True)
        timeline = FramingTimeline([(0.0, Framing(1.0, *FACE_SOURCE_POINT))])
        behind = WordBlock(build_title([TitleLine("heavy", [WordSpec("atrás", 0.0)])], max_width=900), anchor=(540, 300),
                           end=0.4, behind_subject=True)
        plan = render.ReelPlan(video_path=video, output_path=os.path.join(folder, "reel.mp4"),
                               scenes=[TalkingScene(0.0, 0.4, timeline)], text_blocks=[behind], framing_timeline=timeline,
                               eye_tracking_start=(0.0, FACE_SOURCE_POINT), defocus_intro=False)
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            render._prepare(plan)
    assert "la pared del fondo tiene color" in printed.getvalue(), printed.getvalue()


def _bottom_stack(anchor):
    return WordBlock(build_stack([[WordSpec("todo", 0.0), WordSpec("lo", 0.1)], [WordSpec("trabajo", 0.2, YELLOW)]],
                                 size=122, tilt_deg=3), anchor=anchor, end=3.0)


def test_pin_puts_the_ink_of_a_block_against_the_requested_safe_edges():
    block = safe_layout.pin(_bottom_stack((60, 1290)), left=safe_layout.SAFE_LEFT, bottom=safe_layout.SAFE_BOTTOM)
    x0, _, _, y1 = safe_layout.block_box(block)
    assert abs(x0 - safe_layout.SAFE_LEFT) <= 1 and abs(y1 - safe_layout.SAFE_BOTTOM) <= 1, (x0, y1)
    assert not safe_layout.intrusions(safe_layout.block_box(block))


def test_keep_inside_moves_what_instagram_would_cover_and_reports_what_does_not_fit():
    """La zona segura (pedido de Guido): lo que cae bajo la descripción, los íconos o el borde se corre lo mínimo;
    lo que es más grande que lo libre no se toca y se avisa."""
    low = _bottom_stack((60, 1440))
    assert {zone.name for zone in safe_layout.intrusions(safe_layout.block_box(low))} >= {"bottom_caption"}
    huge = WordBlock(build_title([TitleLine("heavy", [WordSpec("INTELIGENCIA", 0.0)])], max_width=1400,
                                 heavy_max_size=260), anchor=(540, 600), end=3.0)
    watch = StopwatchSpin(0.5, 2.0, center=(1040, 600), pixel_size=8)
    run = RobotRun(0.5, 1.5, ground_y=1760, height=200)
    huge_anchor = huge.anchor
    messages = []
    safe_layout.keep_inside([low, huge, watch, run], report=messages.append)
    assert not safe_layout.intrusions(safe_layout.block_box(low)), "el bloque de abajo quedó adentro"
    assert safe_layout.block_box(low)[3] == safe_layout.SAFE_BOTTOM, "se corrió lo justo"
    assert huge.anchor == huge_anchor and any("no entra" in message for message in messages), messages
    assert not safe_layout.intrusions(safe_layout.graphic_box(watch)), "el cronómetro se corrió adentro"
    run_box = safe_layout.graphic_box(run)
    assert run_box[3] <= safe_layout.SAFE_BOTTOM and run_box[0] < 0, "el que corre sube, pero sigue cruzando el cuadro"


def test_every_text_and_graphic_of_the_example_plan_is_inside_the_safe_area():
    """Los textos y los gráficos del plan, y también lo que dibujan sus escenas (el celular, las tarjetas, la carpeta):
    el plan de ejemplo es el molde de los nuevos y no deja nada debajo de lo que pone Instagram."""
    import importlib.util
    with tempfile.TemporaryDirectory() as folder, _cache_in(folder), contextlib.redirect_stdout(io.StringIO()):
        spec = importlib.util.spec_from_file_location("account_intro_plan_safe", EXAMPLE_PLAN)
        example = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(example)
    scene_warnings = safe_layout.warn_about_scenes(example.SCENES, int(example.CUTS.duration * FRAMES_PER_SECOND),
                                                   scene_at, report=lambda message: None)
    assert not scene_warnings, scene_warnings
    for element in example.TEXT_BLOCKS:
        box = safe_layout.element_box(element)
        if box is None:
            continue
        if getattr(element, "crosses_frame", False):
            box = (safe_layout.SAFE_LEFT, box[1], safe_layout.SAFE_LEFT + 1, box[3])
        touched = [zone.name for zone in safe_layout.intrusions(box)]
        label = element.layout_label() if callable(element.layout_label) else element.layout_label
        assert not touched, f"«{label}» toca {touched} en {box}"


def test_visible_fraction_counts_the_ink_the_person_does_not_cover_and_what_a_lift_uncovers():
    alpha = np.zeros((400, 300), np.uint8)
    alpha[100:200, 50:250] = 255                      # una «palabra» de 100 px de alto
    mask = np.zeros((400, 300), np.uint8)
    mask[150:, :] = 255                                # la persona tapa de la mitad para abajo
    assert abs(legibility.visible_fraction(alpha, mask) - 0.5) < 1e-6
    ink = legibility.WordInk(alpha, mask, max_lift=60)
    assert abs(ink.visible(0) - 0.5) < 1e-6 and ink.visible(60) == 1.0 and abs(ink.visible(20) - 0.7) < 1e-6
    # Solo guarda recortes: la palabra (100×200) y la franja de máscara que puede taparla subiéndola hasta 60 px
    assert ink.ink.base is None and ink.person.base is None, "copias, no vistas del cuadro entero"
    assert ink.ink.shape == (100, 200) and ink.person.shape == (160, 200), (ink.ink.shape, ink.person.shape)
    assert _raises(ValueError, ink.visible, 61), "no se midió para subir más"
    assert legibility.visible_fraction(np.zeros((4, 4), np.uint8), mask[:4, :4]) is None
    hidden_then_seen = [{0: ink}] * 10 + [{0: legibility.WordInk(alpha, np.zeros_like(mask), max_lift=60)}] * 10
    assert legibility.readable_share(hidden_then_seen) == 0.5 and legibility.readable_share(hidden_then_seen, 60) == 1.0


def test_a_behind_text_read_only_part_of_the_time_goes_up_until_it_reads_almost_always_or_to_the_front():
    """Guido («Sí, subilo»): no alcanza con que se lea un rato. Leída el 60 % del tiempo, sube lo justo para leerse
    casi siempre; si con lo que puede subir no llega, pasa adelante; leída el 95 %, queda donde está."""
    alpha = np.zeros((300, 300), np.uint8)
    alpha[100:200, 50:250] = 255                       # una «palabra» de 100 px de alto
    covered = np.zeros((300, 300), np.uint8)
    covered[130:, :] = 255                             # la cabeza le tapa el 70 %: subiéndola L px se ve (30 + L) %
    free = legibility.WordInk(alpha, np.zeros((300, 300), np.uint8), max_lift=60)
    hidden = legibility.WordInk(alpha, covered, max_lift=60)
    sometimes = [{0: free}] * 12 + [{0: hidden}] * 8
    assert legibility.is_readable(sometimes) and legibility.readable_share(sometimes) == 0.6, "se lee, pero un rato"
    assert legibility.lift_to_read(sometimes, 60) == 50, "con 50 px se ve el 80 % de la tinta en todos los cuadros"
    assert legibility.lift_to_read(sometimes, 40) == legibility.FRONT, "subiendo 40 px no llega: va adelante"
    almost_always = [{0: free}] * 19 + [{0: hidden}]
    assert legibility.lift_to_read(almost_always, 60) == 0, "el 95 % del tiempo ya es casi siempre"
    assert legibility.FIXED_READABLE_SHARE == 0.9


def test_the_engine_asks_for_the_same_readable_run_as_the_verifier():
    """A 25 cps y midiendo cuadro por medio, una palabra legible solo en los cuadros 0–11 (12 cuadros) no alcanza: el
    verificador pide 13 seguidos. Con la cuenta redondeada hacia abajo, el motor la daba por legible."""
    alpha = np.zeros((40, 40), np.uint8)
    alpha[10:30, 10:30] = 255
    seen = legibility.WordInk(alpha, np.zeros((40, 40), np.uint8))
    hidden = legibility.WordInk(alpha, np.full((40, 40), 255, np.uint8))
    frames_per_sample = legibility.SAMPLE_EVERY_FRAMES

    def readable_frames(count):   # muestras en los cuadros 0, 2, 4…: legibles mientras el cuadro < count
        return [{0: seen if frame < count else hidden} for frame in range(0, 40, frames_per_sample)]
    verifier_frames = math.ceil(legibility.MIN_READABLE_SECONDS * FRAMES_PER_SECOND - 1e-9)
    assert legibility.MIN_READABLE_FRAMES == verifier_frames == 13
    assert not legibility.is_readable(readable_frames(12)), "cuadros 0–11: el verificador la marca"
    assert legibility.is_readable(readable_frames(13)), "cuadros 0–12: alcanza"


def test_the_cached_legibility_decision_changes_when_the_entrance_changes():
    """entrance_seconds cambia posición, escala, desenfoque y opacidad de la palabra mientras entra: con otra entrada,
    la decisión guardada en la caché no vale."""
    from types import SimpleNamespace
    block = WordBlock(build_title([TitleLine("heavy", [WordSpec("IMPORTA", 0.0)])], max_width=700), anchor=(540, 300),
                      end=2.0, behind_subject=True)
    plan = SimpleNamespace(scenes=[])
    eye_track = np.zeros((10, 2), np.float32)
    identity = ("video.mp4", 1, 1)
    before = legibility._decision_key(plan, block, eye_track, identity)
    block.entrance_seconds = 0.4
    assert legibility._decision_key(plan, block, eye_track, identity) != before


def test_lifting_a_block_that_recedes_moves_the_whole_animation():
    """Con recede, subir solo el ancla se iba perdiendo mientras el bloque se aleja y desaparecía después: el destino
    del recede se corre igual."""
    from text_layers import Recede
    block = WordBlock(build_stack([[WordSpec("hola", 0.0)]], size=140), anchor=(100, 900), end=3.0,
                      recede=Recede(1.0, (100, 500), 0.5))
    times = (0.6, 1.1, 2.0)   # antes, durante y después de alejarse
    before = [safe_layout.block_box(block, time) for time in times]
    legibility.lift_block(block, 30)
    after = [safe_layout.block_box(block, time) for time in times]
    for time, old, new in zip(times, before, after):
        assert abs((old[1] - new[1]) - 30) <= 1 and abs((old[3] - new[3]) - 30) <= 1, (time, old, new)


def test_the_safe_area_moves_a_receding_block_all_the_way_through():
    """Con recede, pin() y keep_inside() corrían solo el ancla: la corrección se perdía mientras el bloque se aleja y
    volvía abajo de la descripción. Ahora el destino del recede se corre igual."""
    from text_layers import Recede

    def receding():
        return WordBlock(build_stack([[WordSpec("todo", 0.0)], [WordSpec("trabajo", 0.1)]], size=130),
                         anchor=(safe_layout.SAFE_LEFT, 1440), end=3.0,
                         recede=Recede(1.0, (safe_layout.SAFE_LEFT + 20, 1500), 0.6))
    after_recede = 2.0
    pinned = safe_layout.pin(receding(), left=safe_layout.SAFE_LEFT, bottom=safe_layout.SAFE_BOTTOM)
    kept = receding()
    safe_layout.keep_inside([kept], report=lambda message: None)
    for block in (pinned, kept):
        resting, receded = safe_layout.block_box(block), safe_layout.block_box(block, after_recede)
        assert not safe_layout.intrusions(resting), resting
        assert not safe_layout.intrusions(receded), f"durante el recede vuelve a la zona de abajo: {receded}"


def test_the_safe_area_keeps_a_receding_block_inside_also_once_it_has_receded():
    """En la v10, «¿te imaginás» se acomodaba mirando solo su caja en reposo (abajo): ya alejado (chico, arriba a la
    izquierda) quedaba 5 px dentro del aire del borde. keep_inside lo corre lo justo para que quede adentro en los dos
    momentos."""
    from constants import RECEDE_SECONDS
    from text_layers import Recede
    block = WordBlock(build_stack([[WordSpec("¿te", 0.0)], [WordSpec("imaginás", 0.1)]], size=168, tilt_deg=3),
                      anchor=(60, 1080), end=3.0, recede=Recede(1.5, (64, 560), 0.46))
    safe_layout.keep_inside([block], report=lambda message: None)
    resting = safe_layout.block_box(block)
    receded = safe_layout.block_box(block, 1.5 + RECEDE_SECONDS)
    assert not safe_layout.intrusions(resting) and not safe_layout.intrusions(receded), (resting, receded)
    assert receded[0] - safe_layout.SAFE_LEFT <= safe_layout.GRID_NUDGE_PX, "lo justo, no más"


def _wide_bottom_stack(size):
    """Two lines stacked at the bottom left, like the Multitas descargo block (15/12/2026)."""
    block = WordBlock(build_stack([[WordSpec("DESCARGO", 0.0)], [WordSpec("IMPORTANTE", 0.1)]], size=size),
                      anchor=(60, 1290), end=3.0)
    return safe_layout.pin(block, left=safe_layout.SAFE_LEFT, bottom=safe_layout.SAFE_BOTTOM)


def test_keep_inside_does_not_teleport_a_block_that_only_fits_in_the_upper_rectangle():
    """Guido (15/12/2026): «hay una parte del texto que me tapa la cara». A bottom block 6 px wider than the lower
    safe area (845) only fit the wider upper rectangle (950): keep_inside moved it 560 px up, over the eyes. Such a
    jump is not fitting: it stays put with a warning."""
    safe_width = safe_layout.SAFE_RIGHT - safe_layout.SAFE_LEFT
    size = next(size for size in range(60, 400)
                if safe_layout.block_box(_wide_bottom_stack(size))[2] - safe_layout.SAFE_LEFT > safe_width)
    block = _wide_bottom_stack(size)
    before = safe_layout.block_box(block)
    messages = []
    safe_layout.keep_inside([block], report=messages.append)
    assert safe_layout.block_box(block) == before, "it must not move"
    assert len(messages) == 1 and "achicá la letra o partí la frase" in messages[0], messages
    assert str(safe_layout.MAX_FIT_VERTICAL_SHIFT_PX) in messages[0], messages
    # a block that fits with a small move is still moved
    low = _bottom_stack((60, 1440))
    safe_layout.keep_inside([low], report=lambda message: None)
    assert not safe_layout.intrusions(safe_layout.block_box(low))


def test_keep_inside_takes_ordinary_content_out_of_the_caution_zone():
    """Codex (PR #10): una palabra blanca chica que arranca adentro de la zona de precaución, sin tocar lo que Instagram
    tapa siempre, quedaba ahí (el ajuste no contaba esa zona) y el verificador avisaba que se confunde con los botones.
    Lo común sale de la zona de precaución; solo la legibilidad la usa a propósito."""
    small = safe_layout.pin(WordBlock(build_stack([[WordSpec("hola", 0.0)]], size=50), anchor=(400, 130), end=1.0),
                            left=400, top=130)
    box = safe_layout.block_box(small)
    assert not safe_layout.ZONES.intrusions(box) and safe_layout.ZONES.cautions(box), box
    safe_layout.keep_inside([small], report=lambda message: None)
    moved = safe_layout.block_box(small)
    assert moved[1] == safe_layout.SAFE_TOP and moved[0] == box[0] and not safe_layout.intrusions(moved), moved


def test_the_fitting_shift_combines_the_limits_of_every_box_of_a_block():
    """Codex (PR #10): la caja quieta pegada al costado izquierdo y la del recede abajo de todo. El corrimiento mínimo
    de cada una no sirve para la otra, pero (90, −40) deja las dos adentro. Y la L: una caja más ancha que lo de abajo
    solo entra arriba de los íconos, mientras la otra puede quedar abajo."""
    left, top, right, bottom = safe_layout.SAFE_LEFT, safe_layout.SAFE_TOP, safe_layout.SAFE_RIGHT, safe_layout.SAFE_BOTTOM
    assert safe_layout.shift_into_free([(40, 500, 140, 600), (450, 1400, 550, 1500)]) == (left - 40, bottom - 1500)
    wide = (left - 30, 300, left - 30 + (right - left) + 60, 400)            # más ancha que el área de abajo
    low = (left - 30, bottom - 100, left + 170, bottom + 40)
    assert safe_layout.shift_into_free([wide, low]) == (30, -40)
    assert safe_layout.shift_into_free([(0, top, safe_layout.UPPER_RIGHT - left + 1, top + 10)]) is None, "no entra"
    assert safe_layout.shift_into_free([(left, top, right, top + 10)]) == (0, 0)


def test_the_highest_allowed_lift_is_tried_even_if_it_is_not_a_multiple_of_the_step():
    """Codex (PR #10): con el tope de 107 px se probaba hasta 100. Una palabra que se lee recién subiéndola 103 px (a
    107 se ve el 79 % de su tinta) iba adelante de la persona."""
    alpha = np.zeros((400, 300), np.uint8)
    alpha[150:250, 50:250] = 255                       # una «palabra» de 100 px de alto
    covered = np.zeros((400, 300), np.uint8)
    covered[122:, :] = 255                             # subiéndola L px se ve (L − 28) % de su tinta
    samples = [{0: legibility.WordInk(alpha, covered, max_lift=107)}] * 10
    assert not legibility.is_readable(samples, 100) and legibility.is_readable(samples, 107)
    assert legibility.lift_candidates(107)[-2:] == [100, 107] and legibility.lift_candidates(100)[-1] == 100
    assert legibility.lift_to_read(samples, 107) == 107


def _wall_with_person(path, person_top):
    """Un crudo de 1 s: pared gris y una «persona» roja (saturada) desde person_top hasta abajo, en el medio."""
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=1080x1920:d=1:r=25",
                    "-f", "lavfi", "-i", f"sine=frequency={RAW_TONE_HZ}:duration=1",
                    "-vf", f"drawbox=x=400:y={person_top}:w=500:h={1920 - person_top}:color=red:t=fill",
                    "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-t", "1", path], check=True, capture_output=True)


# El título detrás de la cabeza arranca en SAFE_TOP: una «persona» 25 px más abajo lo tapa casi entero, y subiéndolo
# dentro de la zona de precaución de arriba (sin llegar a la barra que Instagram tapa siempre) se lee.
PERSON_COVERING_THE_TITLE = safe_layout.SAFE_TOP + 25


def _behind_title_plan(video, output, line_kind="heavy", color=YELLOW, text="IMPORTA"):
    import render
    from scenes import TalkingScene
    timeline = FramingTimeline([(0.0, Framing(1.0, *FACE_SOURCE_POINT))])
    title = safe_layout.pin(WordBlock(build_title([TitleLine(line_kind, [WordSpec(text, 0.0, color)])], max_width=700,
                                                  heavy_max_size=150), anchor=(540, 300), end=0.9, behind_subject=True),
                            top=safe_layout.SAFE_TOP, center_x=540)
    return render.ReelPlan(video_path=video, output_path=output, scenes=[TalkingScene(0.0, 1.0, timeline)],
                           text_blocks=[title], framing_timeline=timeline, eye_tracking_start=(0.0, FACE_SOURCE_POINT),
                           defocus_intro=False), title


def test_a_text_behind_the_head_that_is_never_readable_goes_up_into_the_margin_or_to_the_front():
    """Regla de Guido (26/11/2026): «si la palabra nunca se va a ver, podés comer un poco de margen». Con la cabeza
    tapando la palabra, el motor la sube dentro de la zona de precaución de arriba (se distingue de Instagram: grande
    y de color), sin llegar a la barra de siempre; si ni así se lee, la pasa adelante."""
    import render
    with tempfile.TemporaryDirectory() as folder, _cache_in(folder), contextlib.redirect_stdout(io.StringIO()) as printed:
        video = os.path.join(folder, "persona.mp4")
        _wall_with_person(video, PERSON_COVERING_THE_TITLE)
        plan, title = _behind_title_plan(video, os.path.join(folder, "reel.mp4"))
        covered_before = safe_layout.block_box(title)
        render.render(plan)
        with open(os.path.join(folder, "reel.layout.json"), encoding="utf-8") as layout_file:
            layout = json.load(layout_file)
        full = os.path.join(folder, "persona_entera.mp4")
        _wall_with_person(full, 0)
        hopeless_plan, hopeless = _behind_title_plan(full, os.path.join(folder, "reel_2.mp4"))
        render._prepare(hopeless_plan)
    lifted_top = safe_layout.block_box(title)[1]
    assert safe_layout.CAUTION_TOP <= lifted_top < safe_layout.SAFE_TOP, (covered_before, lifted_top)
    assert legibility.HIGHEST_TOP == safe_layout.CAUTION_TOP, "nunca a la barra que Instagram tapa siempre"
    assert "lo subo" in printed.getvalue() and "zona de precaución" in printed.getvalue(), printed.getvalue()
    assert "lo paso adelante" in printed.getvalue(), printed.getvalue()
    word = next(element for element in layout["elements"] if element["label"] == "IMPORTA")
    assert word["behind_person"] and word["accent"] and word["weight"] == "heavy" and "margin_tradeoff" not in word, word
    assert max(fraction for _, fraction in word["visible"]) >= legibility.READABLE_VISIBLE_FRACTION, word["visible"][:5]
    assert not hopeless.has_words_behind(), "si ni subiéndola se lee, va adelante"


def test_a_behind_text_that_does_not_stand_out_from_instagram_goes_to_the_front_instead_of_the_caution_zone():
    """En la zona de precaución entra solo lo que se distingue de la interfaz de Instagram. Una serif blanca (fina y
    chica) tapada por la cabeza no sube ahí: pasa adelante de la persona, donde se queda."""
    import render
    with tempfile.TemporaryDirectory() as folder, _cache_in(folder), contextlib.redirect_stdout(io.StringIO()) as printed:
        video = os.path.join(folder, "persona.mp4")
        _wall_with_person(video, PERSON_COVERING_THE_TITLE)
        plan, title = _behind_title_plan(video, os.path.join(folder, "reel.mp4"), "serif", WHITE, "importa")
        top_before = safe_layout.block_box(title)[1]
        render._prepare(plan)
    assert not title.has_words_behind() and safe_layout.block_box(title)[1] == top_before, printed.getvalue()
    assert "lo paso adelante" in printed.getvalue(), printed.getvalue()


def test_only_words_that_stand_out_from_instagram_may_enter_the_caution_zone():
    """caution_limit: «NO» rojo grande entra entero; una palabra blanca fina más abajo frena la subida justo antes de
    entrar (subiendo, lo que entra ya no sale)."""
    looks_no = legibility.WordLook(highest_top=safe_layout.SAFE_TOP, height=140, weight="heavy", accent=True)
    thin = legibility.WordLook(highest_top=safe_layout.SAFE_TOP + 150, height=50, weight="regular", accent=False)
    big_white = legibility.WordLook(highest_top=safe_layout.SAFE_TOP + 150, height=120, weight="heavy", accent=False)
    caution_height = safe_layout.CAUTION_BOTTOM - safe_layout.CAUTION_TOP
    assert legibility.caution_limit([looks_no], caution_height) == caution_height
    assert legibility.caution_limit([looks_no, thin], 400) == safe_layout.SAFE_TOP + 150 - safe_layout.CAUTION_BOTTOM
    assert legibility.caution_limit([looks_no, big_white], 400) == 400
    assert not thin.stands_out() and looks_no.stands_out() and big_white.stands_out()


def test_a_plan_with_a_scene_that_cannot_be_pickled_still_gets_its_behind_text_fixed():
    """Con una escena propia que no se puede serializar (una subclase local), la clave de la caché no se puede armar:
    el render tiene que seguir (en un proceso) y decidir igual, sin caché."""
    import render
    from scenes import TalkingScene

    class LocalScene(TalkingScene):
        pass
    previous = os.environ.get(render.RENDER_WORKERS_VARIABLE)
    os.environ[render.RENDER_WORKERS_VARIABLE] = "1"
    try:
        with tempfile.TemporaryDirectory() as folder, _cache_in(folder), contextlib.redirect_stdout(io.StringIO()):
            video = os.path.join(folder, "persona.mp4")
            _wall_with_person(video, PERSON_COVERING_THE_TITLE)
            plan, title = _behind_title_plan(video, os.path.join(folder, "reel.mp4"))
            top_before = safe_layout.block_box(title)[1]
            plan.scenes = [LocalScene(scene.start, scene.end, scene.timeline) for scene in plan.scenes]
            assert _raises((pickle.PicklingError, TypeError, AttributeError), pickle.dumps, plan.scenes)
            render._prepare(plan)
    finally:
        if previous is None:
            os.environ.pop(render.RENDER_WORKERS_VARIABLE, None)
        else:
            os.environ[render.RENDER_WORKERS_VARIABLE] = previous
    assert safe_layout.block_box(title)[1] < top_before, "se decidió igual: la palabra subió para que se lea"


CARD_LAYOUT_TOLERANCE_PX = 24


def _load_example_plan(folder):
    import importlib.util
    with _cache_in(folder), contextlib.redirect_stdout(io.StringIO()):
        spec = importlib.util.spec_from_file_location("account_intro_plan_cards", EXAMPLE_PLAN)
        example = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(example)
    return example


def test_a_card_label_that_is_entirely_off_the_frame_is_not_registered():
    """Codex (PR #9): mientras la cámara del mapa se va, la etiqueta «herramientas» queda entera afuera del cuadro
    (16,0 a 16,9 s) y se seguía anotando: el verificador la daba por texto cortado en el borde. Lo que no toca el
    cuadro no va al layout; lo que se ve en parte, sí, con su caja entera."""
    import render
    from layout_record import LayoutRecorder
    from scenes import FrameContext
    with tempfile.TemporaryDirectory() as folder:
        example = _load_example_plan(folder)
        display = Image.new("RGB", CANVAS_SIZE, (128, 128, 128))
        analysis = np.full((CANVAS_SIZE[1] // 2, CANVAS_SIZE[0] // 2, 3), 128, np.uint8)
        eye = example.EYE_TRACKING_START[1]
        times = [example.TOOLS.start + 0.4] + [16.0 + step / 10 for step in range(10)]
        with LayoutRecorder(CANVAS_SIZE, FRAMES_PER_SECOND) as recorder:
            for frame, time in enumerate(times):
                recorder.begin_frame(frame)
                render._compose(example.PLAN, FrameContext(time, display, analysis, eye), recorder)
            labels = [element for element in recorder.as_dict(len(times))["elements"] if element["id"].endswith("-label")]
    width, height = CANVAS_SIZE
    tools = [element for element in labels if element["label"] == "herramientas"]
    assert tools and any(box[0] == 0 for element in tools for box in element["boxes"]), "cuando se ve, se anota"
    outside = [(element["label"], box) for element in labels for box in element["boxes"]
               if not (box[1] < width and box[3] > 0 and box[2] < height and box[4] > 0)]
    assert not outside, outside[:3]


def test_the_text_inside_a_card_counts_only_up_to_the_edge_of_the_card():
    """Codex (PR #9): el texto de adentro de una tarjeta se juntaba con la caja entera del sprite antes de que
    paste_rgba lo recortara a la tarjeta: se anotaba texto que nunca se pintó (encimados o avisos de Instagram falsos).
    Ahora cuenta hasta el borde de la tarjeta, y lo que queda entero afuera no se anota."""
    from layout_record import LayoutRecorder
    from scenes import FrameContext, MapCard, draw_video_card
    size, center = (400, 500), (540, 900)
    outside = WordBlock(build_stack([[WordSpec("afuera", 0.0)]], size=80), anchor=(size[0] + 60, 200), end=5.0)
    half_out = WordBlock(build_stack([[WordSpec("mitad", 0.0)]], size=80), anchor=(size[0] - 100, 320), end=5.0)
    card = MapCard(center, size, 0.0, 0.0, Framing(1.0, 540, 960), inner_blocks=[outside, half_out])
    display = Image.new("RGB", CANVAS_SIZE, (90, 90, 90))
    context = FrameContext(2.0, display, None, FACE_SOURCE_POINT)
    canvas = Image.new("RGBA", CANVAS_SIZE, (0, 0, 0, 255))
    with LayoutRecorder(CANVAS_SIZE, FRAMES_PER_SECOND) as recorder:
        recorder.begin_frame(0)
        draw_video_card(canvas, card, 1.0, context, *center, layout_id="card")
        elements = {element["id"]: element for element in recorder.as_dict(1)["elements"]}
    card_right = center[0] + size[0] // 2
    assert "card-text-01" not in elements, "queda entero afuera de la tarjeta: no se pinta ni se anota"
    box = elements["card-text-02"]["boxes"][0][1:]
    assert box[0] < card_right and box[2] == card_right, box


def _changed_box(first, second):
    rows, columns = np.nonzero(np.abs(first.astype(np.int16) - second.astype(np.int16)).max(axis=2) > 40)
    return columns.min(), rows.min(), columns.max() + 1, rows.max() + 1


def test_the_layout_registers_the_text_inside_cards_and_their_labels_where_they_land_on_the_frame():
    """Lo que dibujan las escenas (las palabras dentro de la tarjeta de «analizando» y la etiqueta «herramientas» del
    mapa) también va al layout, llevado al cuadro con la posición, la escala y el giro de la tarjeta."""
    import render
    from layout_record import LayoutRecorder
    from scenes import FrameContext
    with tempfile.TemporaryDirectory() as folder:
        example = _load_example_plan(folder)
        display = Image.new("RGB", CANVAS_SIZE, (128, 128, 128))
        analysis = np.full((CANVAS_SIZE[1] // 2, CANVAS_SIZE[0] // 2, 3), 128, np.uint8)
        eye = example.EYE_TRACKING_START[1]
        cases = ((example.IDEA["aprendamos"].start + 0.3, "aprendamos", "inner_blocks", []),
                 (example.TOOLS.start + 0.4, "herramientas", "label", None))
        for time, label, attribute, emptied in cases:
            context = FrameContext(time, display, analysis, eye)
            with LayoutRecorder(CANVAS_SIZE, FRAMES_PER_SECOND) as recorder:
                recorder.begin_frame(0)
                with_text = render._compose(example.PLAN, context, recorder)
                elements = recorder.as_dict(1)["elements"]
            registered = next(element for element in elements if element["label"] == label)
            card = next(card for scene in example.SCENES for card in getattr(scene, "cards", [])
                        if getattr(card, attribute) and (attribute == "label" and card.label == label
                                                         or attribute == "inner_blocks"))
            kept = getattr(card, attribute)
            setattr(card, attribute, emptied)
            try:
                without_text = render._compose(example.PLAN, FrameContext(time, display, analysis, eye))
            finally:
                setattr(card, attribute, kept)
            drawn = _changed_box(with_text, without_text)
            box = registered["boxes"][0][1:]
            assert registered["kind"] == "text", registered
            assert all(abs(a - b) <= CARD_LAYOUT_TOLERANCE_PX for a, b in zip(drawn, box)), (label, drawn, box)


COPIED_PLAN_SCRIPT = """
import runpy, sys
module = runpy.run_path(sys.argv[1], run_name="plan_copiado")
print(module["ENGINE"])
print(module["PLAN"].video_path)
print(module["PLAN"].output_path)
print(len(module["PLAN"].text_blocks))
"""


def test_the_example_plan_still_works_when_copied_into_a_project_folder():
    """A plan in the project's plans directory must find the engine and template of that workspace."""
    repo = os.path.abspath(os.path.join(ENGINE_FOLDER, "..", ".."))
    with tempfile.TemporaryDirectory() as folder:
        work = os.path.join(folder, "Editar con IA")
        shutil.copytree(ENGINE_FOLDER, os.path.join(work, "styles", "kinetic"), ignore=shutil.ignore_patterns("__pycache__"))
        for needed in ("assets", "verification", "plantillas"):
            if os.path.isdir(os.path.join(repo, needed)):
                shutil.copytree(os.path.join(repo, needed), os.path.join(work, needed),
                                ignore=shutil.ignore_patterns("__pycache__", "tests", "pruebas", "cuadros"))
        project = os.path.join(work, "3 Edited", "PROYECTO")
        os.makedirs(os.path.join(project, "v3"))
        os.makedirs(os.path.join(project, "planes"))
        copied = os.path.join(project, "planes", "reel_plan.py")
        shutil.copy(EXAMPLE_PLAN, copied)
        environment = {**os.environ, "PYTHONIOENCODING": "utf-8", "KINETIC_CACHE_DIR": os.path.join(folder, "cache")}
        environment.pop("KINETIC_EXAMPLE_VIDEO", None)
        environment.pop("KINETIC_EXAMPLE_OUTPUT", None)
        result = subprocess.run([sys.executable, "-c", COPIED_PLAN_SCRIPT, copied], capture_output=True, text=True,
                                encoding="utf-8", env=environment, cwd=project)
        assert result.returncode == 0, result.stderr[-ERROR_TAIL_CHARACTERS:]
        engine_used, video, output, block_count = result.stdout.splitlines()[-4:]
        assert os.path.samefile(engine_used, os.path.join(work, "styles", "kinetic")), engine_used
        assert int(block_count) > 0
        assert video == os.path.join(project, "cuts", "EXEN6302_cut.mp4"), video
        assert output == os.path.join(project, "v4", "reel_v4.mp4"), output


def test_the_fonts_folder_asked_for_wins_over_the_system_one():
    """A configured Liberation takes precedence even when the system has the higher-ranked Arial."""
    with _windows_font_tree() as folder:
        windows_bold = fonts.find_font("grotesk", platform="win32")
        custom = os.path.join(folder, "custom")
        os.mkdir(custom)
        liberation = os.path.join(custom, "LiberationSans-Bold.ttf")
        shutil.copyfile(windows_bold, liberation)
        os.environ[fonts.FONTS_FOLDER_VARIABLE] = custom
        assert fonts.find_font("grotesk", platform="win32") == liberation
        os.environ.pop(fonts.FONTS_FOLDER_VARIABLE)
        assert fonts.find_font("grotesk", platform="win32") == windows_bold


def test_behind_words_count_as_behind_only_where_the_scene_really_masks_the_person():
    """Una palabra de la capa de atrás queda detrás de la persona solo si la escena tiene máscara. En la ventana de
    presentación (sin máscara) se dibuja encima: el layout no la puede marcar «detrás» (el chequeo de la cara la
    saltearía) y, como el mismo bloque pasa de una escena a la otra, va con otro id."""
    import render
    from layout_record import LayoutRecorder
    from scenes import FrameContext, IntroWindowScene, TalkingScene
    timeline = FramingTimeline([(0.0, Framing(1.0, *FACE_SOURCE_POINT))])
    block = WordBlock(build_title([TitleLine("heavy", [WordSpec("IMPORTA", 0.0)])], max_width=700), anchor=(540, 300),
                      end=2.0, behind_subject=True)
    plan = render.ReelPlan(video_path="", output_path="", framing_timeline=timeline, eye_tracking_start=(0.0, FACE_SOURCE_POINT),
                           scenes=[TalkingScene(0.0, 1.0, timeline),
                                   IntroWindowScene(1.0, 2.0, Framing(1.18, 760, 880), eye_boxes_start=1.1)],
                           text_blocks=[block], defocus_intro=False)
    display = Image.new("RGB", CANVAS_SIZE, (128, 128, 128))
    analysis = np.full((CANVAS_SIZE[1] // 2, CANVAS_SIZE[0] // 2, 3), 128, np.uint8)
    with LayoutRecorder(CANVAS_SIZE, FRAMES_PER_SECOND) as recorder:
        for frame, time in enumerate((0.5, 1.5)):
            recorder.begin_frame(frame)
            render._compose(plan, FrameContext(time, display, analysis, FACE_SOURCE_POINT), recorder)
        elements = {element["id"]: element for element in recorder.as_dict(2)["elements"]}
    masked, unmasked = elements["text-0001-behind-01"], elements["text-0001-01"]
    assert masked["behind_person"] and [box[0] for box in masked["boxes"]] == [0], masked
    assert not unmasked.get("behind_person") and [box[0] for box in unmasked["boxes"]] == [1], unmasked


def test_a_behind_word_drawn_on_top_keeps_unmasked_of_even_if_its_block_was_registered_before():
    """Codex (PR #10): en el render de un proceso, «NO» (adelante) registra el bloque en la escena con máscara, sin
    unmasked_of; cuando «IMPORTA» (detrás) pasa por la ventana sin máscara, el mismo id llegaba con unmasked_of y se
    ignoraba: la palabra quedaba sin él y el verificador la contaba tapada. Tampoco «NO» se lo tiene que llevar,
    pase primero la escena que pase."""
    import render
    from layout_record import LayoutRecorder
    from scenes import IntroWindowScene, TalkingScene
    timeline = FramingTimeline([(0.0, Framing(1.0, *FACE_SOURCE_POINT))])
    block = WordBlock(build_title([TitleLine("heavy", [WordSpec("NO", 0.0)]),
                                   TitleLine("heavy", [WordSpec("IMPORTA", 0.0)], behind_subject=True)], max_width=700),
                      anchor=(540, 300), end=2.0)
    plan = render.ReelPlan(video_path="", output_path="", framing_timeline=timeline, eye_tracking_start=(0.0, FACE_SOURCE_POINT),
                           scenes=[TalkingScene(0.0, 1.0, timeline),
                                   IntroWindowScene(1.0, 2.0, Framing(1.18, 760, 880), eye_boxes_start=1.1)],
                           text_blocks=[block], defocus_intro=False)
    display = Image.new("RGB", CANVAS_SIZE, (128, 128, 128))
    analysis = np.full((CANVAS_SIZE[1] // 2, CANVAS_SIZE[0] // 2, 3), 128, np.uint8)
    for times in ((0.5, 1.5), (1.5, 0.5)):
        with LayoutRecorder(CANVAS_SIZE, FRAMES_PER_SECOND) as recorder:
            for frame, time in enumerate(times):
                recorder.begin_frame(frame)
                render._compose(plan, FrameContext(time, display, analysis, FACE_SOURCE_POINT), recorder)
            elements = {element["id"]: element for element in recorder.as_dict(2)["elements"]}
        on_top, front = elements["text-0001-02"], elements["text-0001-01"]
        assert on_top.get("unmasked_of") == "text-0001-behind-02" and "text-0001-behind-02" in elements, (times, on_top)
        assert "unmasked_of" not in front, (times, front)


def test_frames_without_a_person_mask_count_as_uncovered_for_the_behind_text():
    """Si el título de detrás pasa por una escena sin máscara (la ventana de presentación), ahí va encima y se lee
    entero: el motor no lo tiene que subir ni pasar adelante (antes salteaba esos cuadros), y el layout lo dice con
    «unmasked_of» para que el verificador cuente lo mismo."""
    import render
    from scenes import IntroWindowScene, TalkingScene
    with tempfile.TemporaryDirectory() as folder, _cache_in(folder), contextlib.redirect_stdout(io.StringIO()):
        video = os.path.join(folder, "persona.mp4")
        _wall_with_person(video, PERSON_COVERING_THE_TITLE)
        plan, title = _behind_title_plan(video, os.path.join(folder, "reel.mp4"))
        timeline = plan.framing_timeline
        plan.scenes = [TalkingScene(0.0, 0.06, timeline),   # tapa solo el primer cuadro medido: se lee el 92 %
                       IntroWindowScene(0.06, 1.0, Framing(1.0, *FACE_SOURCE_POINT), eye_boxes_start=0.5)]
        anchor_before = title.anchor
        render.render(plan)
        with open(os.path.join(folder, "reel.layout.json"), encoding="utf-8") as layout_file:
            layout = json.load(layout_file)
    assert title.anchor == anchor_before and title.has_words_behind(), title.anchor
    elements = {element["id"]: element for element in layout["elements"] if element["kind"] == "text"}
    on_top = [element for element in elements.values() if element.get("unmasked_of")]
    assert on_top and all(element["unmasked_of"] in elements and not element.get("behind_person") for element in on_top)


def test_the_engine_rejects_ambiguous_cuts_before_copying_or_using_them():
    import render

    with tempfile.TemporaryDirectory() as folder:
        source = os.path.join(folder, "source.mp4")
        output = os.path.join(folder, "result.mp4")
        _write_json(os.path.join(folder, "source.cuts.json"),
                    dict(SAMPLE_CUTS_MANIFEST, piezas=[{"video": "hook.mp4", "lista": "hook.cuts.json"}]))
        assert _raises(TranscriptError, CutList.load_for, source)
        assert _raises(ValueError, render._copy_cuts_manifest, source, output)
        assert not os.path.exists(os.path.join(folder, "result.cuts.json"))


def test_the_reel_only_copies_the_current_cuts_list_with_portable_paths():
    import render
    with tempfile.TemporaryDirectory() as folder:
        project = os.path.join(folder, "3 Edited", "X")
        os.makedirs(project)
        cut_video = os.path.join(project, "x_cut.mp4")
        output = os.path.join(project, "reel_v1.mp4")
        retired = os.path.join(project, "x_cut.cortes.json")
        _write_json(retired, SAMPLE_CUTS_MANIFEST)
        render._copy_cuts_manifest(cut_video, output)
        target = os.path.join(project, "reel_v1" + CUTS_MANIFEST_SUFFIX)
        assert os.path.isfile(retired) and not os.path.exists(target)
        with open(os.path.join(project, "x_cut" + CUTS_MANIFEST_SUFFIX), "w", encoding="utf-8") as current:
            json.dump({"fuente": os.path.join("..", "..", "2 Raw", "crudo.mp4"), "transcripcion_fuente": "crudo.words.json",
                       "segmentos": [[0.0, 2.0]]}, current)
        render._copy_cuts_manifest(cut_video, output)
        with open(target, encoding="utf-8") as copied:
            manifest = json.load(copied)
        assert manifest["fuente"] == "../../2 Raw/crudo.mp4", manifest
        assert manifest["segmentos"] == [[0.0, 2.0]], manifest


# The transcript of a cut that ends with an open question (the shape cut.py writes, with the confidence of each word)
CLOSING_QUESTION_WORDS = [{"word": "Contame,", "start": 0.04, "end": 0.3, "conf": 0.97},
                          {"word": "¿qué", "start": 0.34, "end": 0.48, "conf": 0.93},
                          {"word": "harías", "start": 0.5, "end": 0.68, "conf": 0.88},
                          {"word": "vos?", "start": 0.7, "end": 0.9, "conf": 0.95}]
EARLIER_WORDS = [{"word": "otro", "start": 0.1, "end": 0.4}, {"word": "video.", "start": 0.45, "end": 0.8}]
SAMPLE_CUTS_MANIFEST = {"fuente": "crudo.mp4", "transcripcion_fuente": "crudo.words.json", "segmentos": [[0.0, 1.0]]}


def _write_json(path, data):
    with open(path, "w", encoding="utf-8") as json_file:
        json.dump(data, json_file, ensure_ascii=False)


def _read_json(path):
    with open(path, encoding="utf-8") as json_file:
        return json.load(json_file)


def test_the_rendered_reel_gets_the_transcript_of_its_input_video_and_the_verifier_reads_it():
    """M27: the reel keeps the timeline of its input video, so the render leaves the input's transcript next to the
    reel as <reel>.words.json, word for word and with its confidences. Before, only the cuts list was copied: without
    <reel>.words.json the verifier measured the ending only by volume («La cocina», 30/11/2026)."""
    import render
    from checks import default_companion, load_words
    from scenes import TalkingScene
    with tempfile.TemporaryDirectory() as folder, _cache_in(folder), contextlib.redirect_stdout(io.StringIO()):
        video = os.path.join(folder, "La cocina_cut.mp4")
        _synthetic_raw_video(video, SHORT_VIDEO_SECONDS)
        _write_json(companion_path(video, WORDS_SUFFIX), CLOSING_QUESTION_WORDS)
        timeline = FramingTimeline([(0.0, Framing(1.0, *FACE_SOURCE_POINT))])
        plan = render.ReelPlan(video_path=video, output_path=os.path.join(folder, "reel_v1.mp4"),
                               scenes=[TalkingScene(0.0, SHORT_VIDEO_SECONDS, timeline)], text_blocks=[],
                               framing_timeline=timeline, eye_tracking_start=(0.0, FACE_SOURCE_POINT),
                               defocus_intro=False)
        render.render(plan)
        transcript_path = default_companion(plan.output_path, WORDS_SUFFIX)   # the one verify_reel reads by default
        copied = _read_json(transcript_path) if transcript_path else None
        spoken = [word.text for word in load_words(transcript_path)] if transcript_path else None
    assert transcript_path and os.path.basename(transcript_path) == "reel_v1.words.json", transcript_path
    assert copied == CLOSING_QUESTION_WORDS, copied
    assert spoken == [word["word"] for word in CLOSING_QUESTION_WORDS], spoken


def test_the_approved_transcript_follows_the_render_even_when_the_source_has_earlier_words():
    """Reproduce a corrected transcript selected in the job while the original cut stays untouched."""
    import render
    from scenes import TalkingScene
    with tempfile.TemporaryDirectory() as folder, _cache_in(folder), contextlib.redirect_stdout(io.StringIO()):
        video = os.path.join(folder, "cut.mp4")
        output = os.path.join(folder, "reel_v1.mp4")
        approved = os.path.join(folder, "reviewed.words.json")
        _synthetic_raw_video(video, SHORT_VIDEO_SECONDS)
        _write_json(companion_path(video, WORDS_SUFFIX), EARLIER_WORDS)
        _write_json(approved, CLOSING_QUESTION_WORDS)
        with open(approved, "a", encoding="utf-8") as selected:
            selected.write("\n")
        timeline = FramingTimeline([(0.0, Framing(1.0, *FACE_SOURCE_POINT))])
        plan = render.ReelPlan(video_path=video, output_path=output, transcript_path=approved,
                               scenes=[TalkingScene(0.0, SHORT_VIDEO_SECONDS, timeline)], text_blocks=[],
                               framing_timeline=timeline, eye_tracking_start=(0.0, FACE_SOURCE_POINT),
                               defocus_intro=False)
        render.render(plan)
        assert _read_json(companion_path(output, WORDS_SUFFIX)) == CLOSING_QUESTION_WORDS
        with open(approved, "rb") as selected, open(companion_path(output, WORDS_SUFFIX), "rb") as copied:
            assert copied.read() == selected.read()
        assert _read_json(companion_path(video, WORDS_SUFFIX)) == EARLIER_WORDS


def test_a_reel_from_an_input_video_without_transcript_keeps_its_cuts_list_and_gets_no_transcript():
    """M27: if the input video has no <video>.words.json, the reel gets none (as before) and the render says so. A
    <reel>.words.json left from before is not deleted, but the warning names it: it may belong to another input."""
    import render
    with tempfile.TemporaryDirectory() as folder:
        cut_video = os.path.join(folder, "x_cut.mp4")
        output = os.path.join(folder, "reel_v1.mp4")
        reel_transcript = companion_path(output, WORDS_SUFFIX)
        _write_json(companion_path(cut_video, CUTS_MANIFEST_SUFFIX), SAMPLE_CUTS_MANIFEST)
        with contextlib.redirect_stdout(io.StringIO()) as first_output:
            render._copy_input_companions(cut_video, output)
        cuts_copied = os.path.exists(companion_path(output, CUTS_MANIFEST_SUFFIX))
        transcript_created = os.path.exists(reel_transcript)
        _write_json(reel_transcript, EARLIER_WORDS)
        with contextlib.redirect_stdout(io.StringIO()) as second_output:
            render._copy_input_companions(cut_video, output)
        left_alone = _read_json(reel_transcript)
    assert cuts_copied and not transcript_created
    assert "x_cut.words.json" in first_output.getvalue(), first_output.getvalue()
    assert left_alone == EARLIER_WORDS and "reel_v1.words.json" in second_output.getvalue(), second_output.getvalue()


def test_a_different_transcript_next_to_the_reel_is_replaced_with_a_warning_and_a_broken_one_is_not_copied():
    """M27: rendering again over a reel replaces its <reel>.words.json with the transcript of its input video and says
    so (the same input again says nothing). An input transcript that is not a list of words with «word», «start» and
    «end» is not copied, with a warning that names it."""
    import render
    with tempfile.TemporaryDirectory() as folder:
        cut_video = os.path.join(folder, "x_cut.mp4")
        input_transcript = companion_path(cut_video, WORDS_SUFFIX)
        output = os.path.join(folder, "reel_v1.mp4")
        reel_transcript = companion_path(output, WORDS_SUFFIX)
        _write_json(input_transcript, CLOSING_QUESTION_WORDS)
        _write_json(reel_transcript, EARLIER_WORDS)
        printed = []
        for _ in range(2):
            with contextlib.redirect_stdout(io.StringIO()) as output_text:
                render._copy_transcript(cut_video, output)
            printed.append(output_text.getvalue())
        replaced = _read_json(reel_transcript)
        broken_outputs = []
        for broken in ({"words": CLOSING_QUESTION_WORDS}, [{"word": "hola", "start": 0.1}],
                       [{"word": "hola", "start": "pronto", "end": 0.4}]):
            _write_json(input_transcript, broken)
            other_reel = os.path.join(folder, f"reel_broken_{len(broken_outputs)}.mp4")
            with contextlib.redirect_stdout(io.StringIO()) as output_text:
                render._copy_transcript(cut_video, other_reel)
            broken_outputs.append((os.path.exists(companion_path(other_reel, WORDS_SUFFIX)), output_text.getvalue()))
    assert replaced == CLOSING_QUESTION_WORDS, replaced
    assert "reel_v1.words.json" in printed[0] and printed[1] == "", printed
    assert all(not created and "x_cut.words.json" in text for created, text in broken_outputs), broken_outputs


def test_render_ends_cleanly_when_its_output_goes_through_a_pipe():
    """Claude lee la salida del render por un pipe (en Windows, cp1252): el ✔ final no puede hacerlo terminar con error
    después de haber escrito el reel o los cuadros sueltos."""
    environment = {name: value for name, value in os.environ.items() if name not in ENCODING_VARIABLES}
    with tempfile.TemporaryDirectory() as folder:
        video = os.path.join(folder, "crudo.mp4")
        _synthetic_raw_video(video, PIPE_RENDER_SECONDS)
        for output_name in ("reel.mp4", "frames"):
            output = os.path.join(folder, output_name)
            result = subprocess.run([sys.executable, "-c", RENDER_THROUGH_A_PIPE, ENGINE_FOLDER, video, output,
                                     str(PIPE_RENDER_SECONDS)], capture_output=True, env=environment,
                                    timeout=PIPE_RENDER_TIMEOUT_SECONDS)
            error_tail = result.stderr.decode("utf-8", errors="replace")[-ERROR_TAIL_CHARACTERS:]
            assert _wrote_something(output), f"{output_name}: el render no llegó a escribir nada\n{error_tail}"
            assert result.returncode == 0, \
                f"{output_name}: quedó escrito, pero el render salió con código {result.returncode}\n{error_tail}"
            assert "✔" in result.stdout.decode("utf-8", errors="replace"), f"{output_name}: el ✔ final no llegó entero"


def test_each_word_is_already_in_place_when_it_starts_to_sound_and_graphics_keep_their_time():
    """Los textos van adelantados TEXT_LEAD_SECONDS (lo que dura la entrada de una palabra): en el cuadro en que una
    palabra empieza a sonar ya está quieta en su lugar, y un poco antes de empezar a entrar no se ve. Los gráficos no se
    adelantan. En IMG_4554 (27/11/2026) Guido vio los textos desalineados con el audio: cada palabra empezaba a entrar
    con la voz y llegaba a su lugar 0,16 s después."""
    import render
    from constants import TEXT_LEAD_SECONDS
    from layout_record import LayoutRecorder
    from scenes import FrameContext, TalkingScene
    word_start = 1.0
    timeline = FramingTimeline([(0.0, Framing(1.0, *FACE_SOURCE_POINT))])
    word_block = WordBlock(build_stack([[WordSpec("hola", word_start)]], size=120, entrances=("from_right",)),
                           anchor=(200, 1200), end=2.0)
    stopwatch = StopwatchSpin(word_start, 2.0, center=(800, 600), pixel_size=6)
    plan = render.ReelPlan(video_path="", output_path="", framing_timeline=timeline,
                           eye_tracking_start=(0.0, FACE_SOURCE_POINT), scenes=[TalkingScene(0.0, 3.0, timeline)],
                           text_blocks=[word_block, stopwatch], defocus_intro=False)
    display = Image.new("RGB", CANVAS_SIZE, (128, 128, 128))
    analysis = np.full((CANVAS_SIZE[1] // 2, CANVAS_SIZE[0] // 2, 3), 128, np.uint8)

    def boxes_at(time):
        with LayoutRecorder(CANVAS_SIZE, FRAMES_PER_SECOND) as recorder:
            recorder.begin_frame(0)
            render._compose(plan, FrameContext(time, display, analysis, FACE_SOURCE_POINT), recorder)
            return {element["label"]: element["boxes"][0][1:] for element in recorder.as_dict(1)["elements"]
                    if element["kind"] != "face"}

    resting = boxes_at(word_start + 0.5)["hola"]
    at_the_voice = boxes_at(word_start)
    assert "hola" in at_the_voice, "cuando la palabra empieza a sonar ya se ve"
    assert all(abs(a - b) <= PIXEL_TOLERANCE for a, b in zip(at_the_voice["hola"], resting)), \
        ("cuando empieza a sonar ya está quieta en su lugar", at_the_voice["hola"], resting)
    assert "hola" not in boxes_at(word_start - TEXT_LEAD_SECONDS - 0.06), "antes de empezar a entrar no se ve"
    assert stopwatch.layout_label not in boxes_at(word_start - 0.04), "los gráficos no se adelantan"
    assert stopwatch.layout_label in boxes_at(word_start + 0.04)


def test_karaoke_words_are_on_screen_while_they_sound():
    """El karaoke (una palabra por vez, cada una hasta que entra la siguiente) no se adelanta: adelantado, una palabra
    corta se iba antes de sonar (en IMG_4554, «que» y «y» del celular). Mientras suena, se ve esa palabra y no otra."""
    import render
    from layout_record import LayoutRecorder
    from scenes import FrameContext, TalkingScene
    words = [WordSpec("que", 1.0), WordSpec("y", 1.16), WordSpec("listo", 1.32)]
    timeline = FramingTimeline([(0.0, Framing(1.0, *FACE_SOURCE_POINT))])
    plan = render.ReelPlan(video_path="", output_path="", framing_timeline=timeline,
                           eye_tracking_start=(0.0, FACE_SOURCE_POINT), scenes=[TalkingScene(0.0, 3.0, timeline)],
                           text_blocks=build_karaoke(words, anchor=(540, 1200), size=72, end=2.0), defocus_intro=False)
    display = Image.new("RGB", CANVAS_SIZE, (128, 128, 128))
    analysis = np.full((CANVAS_SIZE[1] // 2, CANVAS_SIZE[0] // 2, 3), 128, np.uint8)
    for word, sounding_until in zip(words, [following.start for following in words[1:]] + [2.0]):
        for time in (word.start + 0.04, sounding_until - 0.02):
            with LayoutRecorder(CANVAS_SIZE, FRAMES_PER_SECOND) as recorder:
                recorder.begin_frame(0)
                render._compose(plan, FrameContext(time, display, analysis, FACE_SOURCE_POINT), recorder)
                shown = [element["label"] for element in recorder.as_dict(1)["elements"] if element["kind"] == "text"]
            assert shown == [word.text], (time, shown)


def _ink_box(image):
    return image.getchannel("A").getbbox()


def test_pixel_props_are_whole_pixels_with_a_dark_outline_and_unknown_names_fail():
    """Each prop uses whole ink pixels and the mascot’s dark outline. An unknown name lists valid choices."""
    from pixel_assets import PIXEL_INK
    from pixel_props import PROPS, make_prop
    pixel_size = 6
    step = pixel_size // DETAIL
    for name in PROPS:
        image = make_prop(name, pixel_size)
        assert image.width % pixel_size == 0 and image.height % pixel_size == 0, name
        cells = image.resize((image.width // step, image.height // step), Image.Resampling.NEAREST)
        rebuilt = cells.resize(image.size, Image.Resampling.NEAREST)
        assert rebuilt.tobytes() == image.tobytes(), f"«{name}» tiene celdas que no son cuadrados enteros"
        colors = {color for _, color in image.getcolors(image.width * image.height)}
        assert PIXEL_INK in colors, f"«{name}» no tiene contorno oscuro"
    try:
        make_prop("unicornio", pixel_size)
    except ValueError as error:
        assert "contract" in str(error)
    else:
        raise AssertionError("un objeto que no existe tiene que fallar")


def test_the_multitas_props_show_what_is_said():
    """Multitas (14/12/2026): the PDF carries a readable «PDF» label, the ready PDF adds the green seal, the ticket has
    its red band and the arrow points down, to the button Instagram draws under the ad (no button is drawn: it is not
    part of the video)."""
    from pixel_assets import PIXEL_RED, PIXEL_WHITE, PIXEL_YELLOW
    from pixel_props import GREEN, MARGIN_CELLS, PIXEL_GLYPHS, make_prop

    pdf = make_prop("pdf_file", 1).convert("RGBA")
    label_left, label_top = MARGIN_CELLS + 3, MARGIN_CELLS + 4
    for index, letter in enumerate("PDF"):
        for row, bits in enumerate(PIXEL_GLYPHS[letter]):
            for column, bit in enumerate(bits):
                expected = PIXEL_WHITE if bit == "1" else PIXEL_RED
                assert pdf.getpixel((label_left + index * 4 + column, label_top + row)) == expected, (letter, row, column)
    ready = make_prop("pdf_ready", 1).convert("RGBA")
    assert GREEN in {color for _, color in ready.getcolors(ready.width * ready.height)}
    assert GREEN not in {color for _, color in pdf.getcolors(pdf.width * pdf.height)}
    ticket = make_prop("traffic_ticket", 1).convert("RGBA")
    assert ticket.getpixel((MARGIN_CELLS + 1, MARGIN_CELLS + 1)) == PIXEL_RED
    arrow = make_prop("arrow_down", 1).convert("RGBA")
    head_row = [arrow.getpixel((x, MARGIN_CELLS + 13)) for x in range(arrow.width)]
    tip_row = [arrow.getpixel((x, MARGIN_CELLS + 21)) for x in range(arrow.width)]
    assert head_row.count(PIXEL_YELLOW) > 4 * tip_row.count(PIXEL_YELLOW) > 0, "la flecha tiene que bajar en punta"


def test_the_official_building_has_its_columns_centered_and_evenly_spaced():
    """Feedback on #4 · gancho 3 · v9 (misaligned columns): in the official building, the columns have the same width,
    the same gap between them all and stay centered under the pediment (no wide gap on one side)."""
    from pixel_assets import PIXEL_INK
    from pixel_props import BUILDING_COLUMNS, make_prop
    image = make_prop("building", 1).convert("RGBA")
    opaque_box = image.getchannel("A").point(lambda alpha: 255 if alpha == 255 else 0).getbbox()
    middle_row = (opaque_box[1] + opaque_box[3]) // 2
    is_column = [pixel[3] == 255 and pixel[:3] != PIXEL_INK[:3]
                 for pixel in (image.getpixel((x, middle_row)) for x in range(opaque_box[0], opaque_box[2]))]
    columns = []
    for x, column_cell in enumerate(is_column):
        if column_cell and (not columns or columns[-1][1] != x - 1):
            columns.append([x, x])
        elif column_cell:
            columns[-1][1] = x
    widths = {right - left for left, right in columns}
    gaps = {columns[index + 1][0] - columns[index][1] for index in range(len(columns) - 1)}
    assert len(columns) == BUILDING_COLUMNS, columns
    assert len(widths) == 1, f"columnas de distinto ancho: {columns}"
    assert len(gaps) == 1, f"huecos desparejos entre columnas: {columns}"
    space_left, space_right = columns[0][0], len(is_column) - 1 - columns[-1][1]
    assert space_left == space_right, f"columnas corridas: {space_left} celdas a la izquierda y {space_right} a la derecha"


KITCHEN_PROPS = ("fridge", "stove", "knives", "counter", "recipe", "chef_hat", "plate", "ingredients", "kitchen")
KITCHEN_PIXEL_SIZE = 7


def test_the_kitchen_props_draw_filling_exactly_their_cells():
    """«La cocina» (2026-11-30): each kitchen prop draws at the reel's pixel size and fills exactly the cells it
    declares: nothing past its right or bottom edge gets cut, and no empty border is left. The whole kitchen is the wide
    one and shows the lit stove and the notepad with its ticks (where the AI writes down what it already did)."""
    from pixel_props import FLAME_ORANGE, GREEN_DARK, MARGIN_CELLS, PROPS, make_prop
    for name in KITCHEN_PROPS:
        assert name in PROPS, f"falta «{name}» en PROPS"
        width, height = PROPS[name].cells
        image = make_prop(name, KITCHEN_PIXEL_SIZE)
        assert image.size == ((width + 2 * MARGIN_CELLS + 1) * KITCHEN_PIXEL_SIZE,
                              (height + 2 * MARGIN_CELLS + 1) * KITCHEN_PIXEL_SIZE), (name, image.size)
        width, height = PROPS[name].native_size
        roomy_layer = Image.new("RGBA", (width + 8, height + 8), (0, 0, 0, 0))
        PROPS[name].draw(ImageDraw.Draw(roomy_layer))
        assert _ink_box(roomy_layer) == (0, 0, width, height), f"«{name}» no llena sus celdas: {_ink_box(roomy_layer)}"
    kitchen_width, kitchen_height = PROPS["kitchen"].cells
    assert kitchen_width > kitchen_height
    assert kitchen_width > max(PROPS[name].cells[0] for name in KITCHEN_PROPS if name != "kitchen")
    kitchen_colors = {color for _, color in make_prop("kitchen", 1).getcolors(kitchen_width * kitchen_height * 4)}
    assert {FLAME_ORANGE, GREEN_DARK} <= kitchen_colors, "a la cocina le falta la estufa prendida o el anotador"


SUITCASE_STATES = ("suitcase_empty", "suitcase_full", "suitcase_squeezed", "suitcase_room", "suitcase_new_client",
                   "suitcase_closed")
WEEK_PROPS = ("agenda", "alarm_clock", "phone_unread", "folder_fat", "folder_thin", "folder_client", "hours_table")


def test_the_suitcase_states_share_their_base_so_one_turns_into_the_next_without_jumping():
    """«No sos desorganizado» (2026-12-08: the suitcase is your week): every state has the same cells and the same base
    standing on the last row, so the suitcase does not move when it fills, gets pushed or closes."""
    from pixel_props import PROPS, SUITCASE_BASE_TOP, SUITCASE_CELLS
    bases = {}
    for name in SUITCASE_STATES:
        assert name in PROPS, f"falta «{name}» en PROPS"
        assert PROPS[name].cells == SUITCASE_CELLS, (name, PROPS[name].cells)
        layer = Image.new("RGBA", PROPS[name].native_size, (0, 0, 0, 0))
        PROPS[name].draw(ImageDraw.Draw(layer))
        assert _ink_box(layer)[3] == SUITCASE_CELLS[1] * DETAIL, f"«{name}» no apoya en la última fila: {_ink_box(layer)}"
        bases[name] = layer.crop((0, SUITCASE_BASE_TOP * DETAIL, *layer.size)).tobytes()
    assert len(set(bases.values())) == 1, "la base de la valija cambia de un estado a otro"


def test_the_same_folders_take_less_room_when_thin_and_leave_a_gap_for_another_client():
    """The metaphor has to be true in the drawing: the same number of folders, fat ones fill the whole suitcase, thin ones
    leave a gap and the folder of the new client fits in it."""
    from pixel_props import (SUITCASE_FAT_WIDTH, SUITCASE_FOLDERS, SUITCASE_INSIDE, SUITCASE_THIN_WIDTH,
                             suitcase_folder_lefts)
    left, right = SUITCASE_INSIDE
    fat, thin = suitcase_folder_lefts(SUITCASE_FAT_WIDTH), suitcase_folder_lefts(SUITCASE_THIN_WIDTH)
    assert len(fat) == len(thin) == SUITCASE_FOLDERS
    assert fat[0] == left and fat[-1] + SUITCASE_FAT_WIDTH - 1 == right, "las gordas tienen que llenarla de punta a punta"
    assert right - (thin[-1] + SUITCASE_THIN_WIDTH - 1) > SUITCASE_THIN_WIDTH, "las finitas no dejan lugar para otra"


def test_the_week_props_draw_filling_exactly_their_cells():
    from pixel_props import PROPS
    for name in WEEK_PROPS:
        assert name in PROPS, f"falta «{name}» en PROPS"
        width, height = PROPS[name].native_size
        roomy_layer = Image.new("RGBA", (width + 8, height + 8), (0, 0, 0, 0))
        PROPS[name].draw(ImageDraw.Draw(roomy_layer))
        assert _ink_box(roomy_layer) == (0, 0, width, height), f"«{name}» no llena sus celdas: {_ink_box(roomy_layer)}"


def test_a_pixel_prop_grows_by_whole_pixels_and_only_draws_inside_its_time():
    from prop_overlays import PixelProp
    prop = PixelProp(1.0, 2.0, "contract", (540, 700), pixel_size=6)
    sizes = {}
    for time in (0.95, 1.05, 1.5, 2.01):
        canvas = Image.new("RGBA", CANVAS_SIZE, (0, 0, 0, 0))
        prop.draw(canvas, time)
        box = _ink_box(canvas)
        sizes[time] = None if box is None else box[2] - box[0]
    assert sizes[0.95] is None and sizes[2.01] is None, "fuera de su tiempo no se dibuja"
    assert 0 < sizes[1.05] < sizes[1.5], "aparece creciendo"


def test_a_prop_sequence_changes_drawing_on_each_word():
    """El chat «cada vez más largo»: en cada momento cambia de dibujo y, con anchor="top", crece hacia abajo."""
    from prop_overlays import PixelPropSequence
    sequence = PixelPropSequence([(1.0, "chat_short"), (1.5, "chat"), (2.0, "chat_long")], 3.0, (400, 500),
                                 pixel_size=5, anchor="top")
    boxes = []
    for time in (1.4, 1.9, 2.5):
        canvas = Image.new("RGBA", CANVAS_SIZE, (0, 0, 0, 0))
        sequence.draw(canvas, time)
        boxes.append(_ink_box(canvas))
    heights = [box[3] - box[1] for box in boxes]
    assert heights[0] < heights[1] < heights[2], heights
    from prop_overlays import PROP_BOB_PX
    tops = [box[1] for box in boxes]
    assert max(tops) - min(tops) <= 2 * PROP_BOB_PX + 5, ("el borde de arriba queda quieto (salvo el flotar)", boxes)


def test_spinning_gears_turn_over_time():
    from prop_overlays import SpinningGears
    gears = SpinningGears(0.0, 3.0, (540, 900), pixel_size=5)
    frames = []
    for time in (1.0, 1.4):
        canvas = Image.new("RGBA", CANVAS_SIZE, (0, 0, 0, 0))
        gears.draw(canvas, time)
        frames.append(canvas)
    assert _ink_box(frames[0]) is not None
    assert frames[0].tobytes() != frames[1].tobytes(), "los engranajes giran"


def test_the_prompt_bubble_writes_each_word_when_it_is_said():
    from prop_overlays import PromptBubble
    words = [WordSpec("analizá", 1.0), WordSpec("este", 1.3), WordSpec("contrato", 1.6)]
    bubble = PromptBubble(0.5, 3.0, (540, 1200), words, width=500)

    def dark_pixels(time):
        canvas = Image.new("RGBA", CANVAS_SIZE, (255, 255, 255, 0))
        bubble.draw(canvas, time)
        pixels = np.asarray(canvas)
        return int(((pixels[..., 3] > 0) & (pixels[..., :3].max(axis=2) < 60)).sum())

    empty, first, all_words = dark_pixels(0.95), dark_pixels(1.1), dark_pixels(2.0)
    assert empty < first < all_words, (empty, first, all_words)


def test_the_system_scene_connects_each_part_when_it_is_named():
    """El robotito al centro y cada objeto conectado con su cable recién cuando se nombra."""
    from scenes import FrameContext
    from system_scene import CABLE_SECONDS, NODE_POP_SECONDS, SystemNode, SystemScene
    node = SystemNode(1.0, "book", (250, 500))
    scene = SystemScene(0.0, 3.0, (540, 900), [node, SystemNode(1.5, "shield", (800, 1200))], pixel_size=6)

    def region(time):
        frame = np.asarray(scene.render(FrameContext(time, None, None, None))).astype(np.int16)
        return frame[440:560, 190:310]

    before, after = region(0.9), region(node.time + CABLE_SECONDS + NODE_POP_SECONDS + 0.1)
    assert np.abs(after - before).max() > 60, "el objeto aparece cuando se conecta"


# TUSM1096 (27/11/2026): en la v1 los objetos de la escena «sistema» iban en x 260 y 820, y 640 y 1050, con
# pixel_size=8, y la diana de abajo a la derecha quedaba debajo de la columna de íconos de Instagram. La carpeta de
# arriba a la derecha pinta hasta x 944 (su imagen, con el margen transparente, llega a 960): no toca el aire del borde
# (x 950). En la v2, en x 290 y 740, con pixel_size=6. Los dos objetos de la izquierda son otros.
TUSM1096_V1_NODES, TUSM1096_V1_PIXEL_SIZE = ((260, 640), (820, 640), (260, 1050), (820, 1050)), 8
TUSM1096_V2_NODES, TUSM1096_V2_PIXEL_SIZE = ((290, 640), (740, 640), (290, 1050), (740, 1050)), 6
TUSM1096_PROPS = ("book", "folder", "checklist", "target")
TUSM1096_ROBOT_CENTER = (540, 860)
SYSTEM_TEST_SECONDS = 0.8
SYSTEM_TEST_NODE_TIME = 0.05
CARD_INK_TOLERANCE_PX = 3          # la caja de la tarjeta, contra la tinta que de verdad se pega
PHONE_EDGE_CONTRAST = 70           # el borde metálico del celular se separa del fondo claro por 80; su sombra, por menos
FOLDER_CONTRAST = 40


def _tusm1096_system_scene(centers, pixel_size):
    from system_scene import SystemNode, SystemScene
    return SystemScene(0.0, SYSTEM_TEST_SECONDS, TUSM1096_ROBOT_CENTER,
                       [SystemNode(SYSTEM_TEST_NODE_TIME, prop, center) for prop, center in zip(TUSM1096_PROPS, centers)],
                       pixel_size=pixel_size)


def _layout_of_a_scene(scene, seconds, reel):
    """Dibuja con el motor cada cuadro de una escena registrando el layout y lo deja al lado de reel (como el render).
    Devuelve cuántos cuadros son."""
    import render
    from layout_record import LayoutRecorder
    from scenes import FrameContext
    timeline = FramingTimeline([(0.0, Framing(1.0, *FACE_SOURCE_POINT))])
    plan = render.ReelPlan(video_path="", output_path="", framing_timeline=timeline,
                           eye_tracking_start=(0.0, FACE_SOURCE_POINT), scenes=[scene], text_blocks=[],
                           defocus_intro=False)
    display = Image.new("RGB", CANVAS_SIZE, (128, 128, 128))
    analysis = np.full((CANVAS_SIZE[1] // 2, CANVAS_SIZE[0] // 2, 3), 128, np.uint8)
    frame_count = round(seconds * FRAMES_PER_SECOND)
    with LayoutRecorder(CANVAS_SIZE, FRAMES_PER_SECOND) as recorder:
        for frame in range(frame_count):
            recorder.begin_frame(frame)
            render._compose(plan, FrameContext(frame / FRAMES_PER_SECOND, display, analysis, FACE_SOURCE_POINT),
                            recorder)
        recorder.write(reel, frame_count)
    return frame_count


def test_the_verifier_sees_the_system_scene_objects_that_instagram_covers():
    """TUSM1096 v1: la diana de la escena «sistema» (x 820, y 1050, pixel_size=8) quedaba debajo de la columna de íconos
    y el verificador decía «textos y gráficos adentro de la zona segura de Instagram»: el layout no traía lo que dibujan
    las escenas. Ahora el robotito y cada objeto van al layout como gráficos y el verificador avisa por la diana (y solo
    por ella); el render lo avisa antes de dibujar, con el mismo chequeo. La v2 (x 290 y 740, pixel_size=6) pasa sin
    avisos."""
    from layout_checks import check_layout, load_layout
    from results import OK, WARNING
    found = {}
    with tempfile.TemporaryDirectory() as folder:
        for version, centers, pixel_size in (("v1", TUSM1096_V1_NODES, TUSM1096_V1_PIXEL_SIZE),
                                             ("v2", TUSM1096_V2_NODES, TUSM1096_V2_PIXEL_SIZE)):
            scene = _tusm1096_system_scene(centers, pixel_size)
            reel = os.path.join(folder, f"reel_{version}.mp4")
            frame_count = _layout_of_a_scene(scene, SYSTEM_TEST_SECONDS, reel)
            graphics = {element.label for element in load_layout(os.path.splitext(reel)[0] + ".layout.json").elements
                        if element.kind == "graphic"}
            instagram = next(result for result in check_layout(reel) if result.name == "Instagram")
            before = safe_layout.warn_about_scenes([scene], frame_count, scene_at, report=lambda message: None)
            found[version] = graphics, instagram, before
    graphics, instagram, before = found["v1"]
    assert graphics == {"robotito de la escena «sistema»"} | {f"objeto pixel «{prop}» de la escena «sistema»"
                                                               for prop in TUSM1096_PROPS}, graphics
    problems = instagram.detail.splitlines()
    assert instagram.status == WARNING and len(problems) == 1, instagram
    assert "«target»" in problems[0] and "íconos" in problems[0], problems
    assert [line.removeprefix("  · aviso: ").removesuffix(safe_layout.SCENE_FIX_HINT) for line in before] == problems, \
        ("antes de dibujar avisa lo mismo que el verificador", before)
    graphics, instagram, before = found["v2"]
    assert instagram.status == OK and not before, (instagram, before)


def _union(boxes):
    return (min(box[0] for box in boxes), min(box[1] for box in boxes), max(box[2] for box in boxes),
            max(box[3] for box in boxes))


def _test_folder_scene():
    from scenes import DocumentDrop, FolderScene
    return FolderScene(0.0, 3.0, label_words=[(0.0, "nuevas")], caption="Trabajo", meta="con IA", click_time=1.6,
                       open_time=1.7, zoom_start=2.6, documents=[DocumentDrop(0.4, "doc", -110, -8),
                                                                 DocumentDrop(0.7, "pdf", 0, 4)])


def test_the_scene_parts_in_the_layout_are_where_the_scene_paints():
    """Las cajas que anotan las escenas salen de las mismas cuentas con que dibujan: la tarjeta, contra la tinta que de
    verdad pega draw_video_card (mientras entra girando, chica y transparente, y ya quieta); el celular (entrando y
    quieto) y la carpeta con sus documentos, su nombre y el cursor, contra lo que cambia sobre el fondo claro."""
    from graphics import ui_background
    from layout_record import KIND_GRAPHIC, LayoutRecorder
    from scenes import FrameContext, MapCard, PhoneScene, card_box_on_frame, draw_video_card
    display = Image.new("RGB", CANVAS_SIZE, (128, 128, 128))
    card = MapCard((540, 900), (600, 780), -2.5, 0.1, Framing(1.3, 560, 860))
    for time in (0.25, 0.35, 1.0):
        canvas = Image.new("RGBA", CANVAS_SIZE, (0, 0, 0, 255))
        with LayoutRecorder(CANVAS_SIZE, FRAMES_PER_SECOND) as recorder:
            recorder.begin_frame(0)
            with recorder.element("card", KIND_GRAPHIC, "tarjeta", canvas):
                draw_video_card(canvas, card, 1.0, FrameContext(time, display, None, FACE_SOURCE_POINT), *card.world_center)
            pasted = recorder.as_dict(1)["elements"][0]["boxes"][0][1:]
        expected = card_box_on_frame(card, time, *card.world_center)
        assert all(abs(a - b) <= CARD_INK_TOLERANCE_PX for a, b in zip(expected, pasted)), (time, expected, pasted)
    background = np.asarray(ui_background()).astype(np.int16)

    def painted(scene, time, contrast):
        frame = np.asarray(scene.render(FrameContext(time, display, None, FACE_SOURCE_POINT))).astype(np.int16)
        rows, columns = np.nonzero(np.abs(frame - background).max(axis=2) > contrast)
        return columns.min(), rows.min(), columns.max() + 1, rows.max() + 1
    phone = PhoneScene(0.0, 3.0, Framing(1.15, 540, 760), [], center=(540, 900))
    for scene, time, contrast in ((phone, 0.2, PHONE_EDGE_CONTRAST), (phone, 1.5, PHONE_EDGE_CONTRAST),
                                  (_test_folder_scene(), 2.2, FOLDER_CONTRAST)):
        recorded, drawn = _union([part.box for part in scene.layout_parts(time)]), painted(scene, time, contrast)
        assert all(abs(a - b) <= LAYOUT_TOLERANCE_PX for a, b in zip(recorded, drawn)), \
            (type(scene).__name__, time, recorded, drawn)


def test_scene_parts_leave_out_what_comes_or_goes_with_the_camera():
    """No es dónde se mira, así que no va al layout: el celular mientras la cámara entra en su pantalla, la carpeta
    mientras la cámara entra en ella, un documento mientras cae desde arriba del cuadro, el cursor hasta que llega a la
    carpeta y, en el mapa, una tarjeta que el borde del cuadro corta (la cámara está pasando). Lo quieto, sí."""
    from scenes import MapCard, MapScene, PhoneScene
    phone = PhoneScene(0.0, 3.0, Framing(1.15, 540, 760), [], center=(540, 900))
    assert [part.label for part in phone.layout_parts(1.5)] == ["celular"]
    assert phone.layout_parts(3.0 - phone.exit_seconds / 2) == [], "la cámara entra en la pantalla"
    folder = _test_folder_scene()
    assert folder.layout_parts(folder.zoom_start + 0.01) == [], "la cámara entra en la carpeta"
    assert [part.label for part in folder.layout_parts(1.2)] == ["carpeta «Trabajo»"], "el cursor todavía no llegó"
    assert [part.label for part in folder.layout_parts(2.2)] == ["carpeta «Trabajo»", "cursor de la carpeta"]
    before_the_drop, falling = folder.layout_parts(0.35)[0].box, folder.layout_parts(0.5)[0].box
    assert falling == before_the_drop, ("el documento que cae no agranda la carpeta", before_the_drop, falling)
    with tempfile.TemporaryDirectory() as cache_folder, _cache_in(cache_folder):
        card = MapCard((540, 900), (560, 700), 0.0, 0.0, Framing(1.3, 560, 860), "herramientas", 0.0)
        map_scene = MapScene(0.0, 3.0, parchment_size=(1100, 2700), seed=3, cards=[card],
                             camera_keys=[(0.0, 0, 0), (1.0, 0, 0), (2.0, 0, 700)],
                             path_points=[(0, 0), (540, 900)], path_reveals=[(0.0, 0.5)])
    assert [part.label for part in map_scene.layout_parts(0.8)] == ["tarjeta «herramientas» del mapa"]
    assert map_scene.layout_parts(2.5) == [], "la tarjeta quedó asomada arriba, cortada por el borde"


def test_readability_is_measured_on_the_frames_where_the_text_is_seen():
    """La legibilidad de lo que va detrás de la cabeza se mide contra los cuadros en que de verdad se ve el texto, que
    van adelantados como todos los textos: si no, se mediría con la máscara de la persona de 0,16 s más tarde."""
    from constants import TEXT_LEAD_SECONDS
    block = WordBlock(build_stack([[WordSpec("detrás", 1.0)]], size=120), anchor=(200, 400), end=2.0,
                      behind_subject=True)
    frames = legibility._measured_frames(None, block, 1000, None)
    assert frames[0] == int((1.0 - TEXT_LEAD_SECONDS) * FRAMES_PER_SECOND)
    assert frames[-1] <= int((2.0 - TEXT_LEAD_SECONDS) * FRAMES_PER_SECOND)


# ---------------------------------------------------------------- seguimiento de ojos (tracking.py)
TRACK_WIDTH, TRACK_HEIGHT = 270, 480        # el cuadro de seguimiento (TRACKING_SIZE)
EYE_TRACK_TOLERANCE_PX = 3                  # en píxeles del cuadro de seguimiento: 12 del crudo
SYNTHETIC_TRACK_FRAMES = 750                # 30 s: las derivas de antes aparecían en grabaciones largas
SYNTHETIC_CUTS = (250, 500)                 # en cada corte la cara aparece en otro lado
SYNTHETIC_CUT_JUMP = (46, -18)
SYNTHETIC_BLINKS = (120, 380)
BLINK_FRAMES = 4
HIDDEN_FACE_FRAMES = range(600, 640)        # 1,6 s sin la cara (fuera de cuadro)
TEST_SKIN_LEVEL = 128
# Una grabación de lejos, como #4 (~100 px del crudo de un ojo al otro): la cara de prueba a la mitad (19 px de un ojo
# al otro en el cuadro de seguimiento), con rasgos suaves, delante de dos cuadros colgados iguales; uno, al lado de la
# cabeza (adentro de la franja de siempre). La cabeza va y viene; la pared, no. Los cortes son de la misma toma.
DISTANT_FACE_SIZE = 0.5
DISTANT_FACE_CONTRAST = 0.4
DISTANT_FACE_FRAMES = 400
DISTANT_FACE_CUTS = (100, 220, 330)
DISTANT_FACE_BLINK_EVERY = 90
HANGING_PICTURES = ((140, 185), (200, 330))     # esquina de arriba a la izquierda de cada cuadro colgado
HANGING_PICTURE_SIZE = (36, 46)
HANGING_PICTURE_PHOTO = ((40, 200, 90), (180, 30, 150), (60, 220, 110), (200, 70, 20))
# Un corte de la misma toma con una mano delante de los ojos justo en el cuadro del corte, y un retrato colgado lejos
SAME_TAKE_FRAMES = 80
SAME_TAKE_CUT = 40
PORTRAIT_CENTER = (60, 70)
PORTRAIT_SIZE = (110, 130)
PORTRAIT_BACKGROUND = 200
HAND_BOX = (-60, -30, 50, 40)               # alrededor de los ojos
HAND_LEVEL = 150


def _synthetic_face_path():
    """Dónde están los ojos en cada cuadro: un vaivén suave y un salto en cada corte."""
    frames = np.arange(SYNTHETIC_TRACK_FRAMES)
    x = 135 + 38 * np.sin(2 * np.pi * frames / 170) + 8 * np.sin(2 * np.pi * frames / 37)
    y = 200 + 16 * np.sin(2 * np.pi * frames / 230 + 1.0)
    for cut in SYNTHETIC_CUTS:
        x[cut:] += SYNTHETIC_CUT_JUMP[0] * (1 if cut == SYNTHETIC_CUTS[0] else -1)
        y[cut:] += SYNTHETIC_CUT_JUMP[1]
    return np.column_stack([x, y])


def _draw_test_face(draw, center, eyes_open, size=1.0, contrast=1.0):
    """Dibuja una cara de prueba (pelo, cejas, ojos, nariz, boca y hombros) con los ojos en center. size la achica
    (con 1, de un ojo al otro hay 38 px del cuadro de seguimiento: ~150 del crudo) y contrast suaviza sus rasgos contra
    la piel (con 1, los de un dibujo; una cámara real los da mucho más suaves)."""
    x, y = center

    def box(left, top, right, bottom):
        return [x + left * size, y + top * size, x + right * size, y + bottom * size]

    def tone(level):
        return int(round(TEST_SKIN_LEVEL + (level - TEST_SKIN_LEVEL) * contrast))
    draw.rectangle([x - 90 * size, y + 105 * size, x + 90 * size, TRACK_HEIGHT], fill=35)              # hombros
    draw.ellipse(box(-52, -78, 52, 30), fill=tone(45))                                                # pelo
    draw.ellipse(box(-46, -52, 46, 88), fill=TEST_SKIN_LEVEL)                                         # cara
    for side in (-1, 1):
        draw.line(box(side * 8, -11, side * 31, -13), fill=tone(40), width=max(1, round(4 * size)))   # cejas
        if eyes_open:
            draw.ellipse(box(side * 19 - 9, -5, side * 19 + 9, 5), fill=tone(225))
            draw.ellipse(box(side * 19 - 4, -4, side * 19 + 4, 4), fill=tone(30))
        else:
            draw.line(box(side * 19 - 9, 1, side * 19 + 9, 1), fill=tone(70), width=max(1, round(2 * size)))
    draw.line(box(0, 4, -5, 30), fill=tone(95), width=max(1, round(3 * size)))                       # nariz
    draw.ellipse(box(-17, 44, 17, 54), fill=tone(70))                                                 # boca


def _with_camera_noise(image, random, brightness=1.0):
    """El cuadro gris como lo da una cámara: más claro u oscuro según brightness y con ruido."""
    pixels = np.asarray(image, np.float32) * brightness + random.normal(0, 4, (TRACK_HEIGHT, TRACK_WIDTH))
    return np.clip(pixels, 0, 255).astype(np.uint8)


def _test_wall(random):
    """La pared de las pruebas: gris, un poco más oscura abajo y con ruido."""
    rows = np.linspace(0, 1, TRACK_HEIGHT)[:, None]
    return np.clip(170 - 25 * rows + random.normal(0, 3, (TRACK_HEIGHT, TRACK_WIDTH)), 0, 255).astype(np.uint8)


def _synthetic_face_frame(center, eyes_open, brightness, random, wall):
    """Un cuadro gris de 270×480 con la cara de prueba con los ojos en center, más claro u oscuro según brightness y
    con ruido de cámara. center None: la pared sola."""
    image = Image.fromarray(wall)
    if center is not None:
        _draw_test_face(ImageDraw.Draw(image), center, eyes_open)
    return _with_camera_noise(image, random, brightness)


def _synthetic_face_frames(hide_face=False):
    """Los cuadros de una grabación de prueba: la cara se mueve, parpadea, la luz cambia y hay dos cortes."""
    random = np.random.default_rng(7)
    wall = _test_wall(random)
    path = _synthetic_face_path()
    frames = []
    for index, center in enumerate(path):
        blinking = any(blink <= index < blink + BLINK_FRAMES for blink in SYNTHETIC_BLINKS)
        hidden = hide_face and index in HIDDEN_FACE_FRAMES
        brightness = 1.0 + 0.15 * np.sin(2 * np.pi * index / 300)
        frames.append(_synthetic_face_frame(None if hidden else tuple(int(round(value)) for value in center),
                                            not blinking, brightness, random, wall))
    return frames, path


def _track_errors(track, path, skip=()):
    errors = np.hypot(*(track.centers - path).T)
    return {index: float(error) for index, error in enumerate(errors) if index not in skip}


def test_the_eye_tracking_follows_a_face_that_moves_blinks_and_jumps_at_cuts_without_drifting():
    """El seguimiento de antes iba mezclando la plantilla con lo que encontraba y se corría de los ojos a la nariz en
    las grabaciones largas (TUSM1096: 230 px a los 65 s). Ahora la plantilla es fija y se busca en todo el cuadro:
    en 30 s, con parpadeos, luz que cambia y dos cortes, el punto no se aleja de los ojos en ningún cuadro."""
    import tracking
    frames, path = _synthetic_face_frames()
    cut_frames = {cut + offset for cut in SYNTHETIC_CUTS for offset in (0, 1)}
    track = tracking.follow_eye_band(frames, 25, path[25], cut_frames)
    errors = _track_errors(track, path)
    worst = max(errors, key=errors.get)
    assert errors[worst] <= EYE_TRACK_TOLERANCE_PX, f"en el cuadro {worst} el punto quedó a {errors[worst]:.1f} px"
    assert tuple(track.centers[25]) == tuple(np.round(path[25])), "el camino pasa por el punto de arranque"
    assert tracking.doubtful_stretches(track.similarity, FRAMES_PER_SECOND) == [], "con la cara a la vista no avisa"
    assert track.band_scale == 1.0, f"una cara de cerca se sigue con la franja de siempre, no ×{track.band_scale}"


def test_the_eye_tracking_finds_the_face_again_after_a_cut_nobody_announced():
    """Si el plan no sabe de un corte (la cara salta sin que nadie lo diga), el punto no se queda donde estaba la
    cara: la vuelve a encontrar en el mismo corte."""
    import tracking
    frames, path = _synthetic_face_frames()
    track = tracking.follow_eye_band(frames, 25, path[25], cut_frames=())
    errors = _track_errors(track, path)
    worst = max(errors, key=errors.get)
    assert errors[worst] <= EYE_TRACK_TOLERANCE_PX, f"en el cuadro {worst} el punto quedó a {errors[worst]:.1f} px"


def test_the_eye_tracking_warns_where_the_face_is_hidden_and_finds_it_again():
    import render
    import tracking
    frames, path = _synthetic_face_frames(hide_face=True)
    cut_frames = {cut + offset for cut in SYNTHETIC_CUTS for offset in (0, 1)}
    track = tracking.follow_eye_band(frames, 25, path[25], cut_frames)
    stretches = tracking.doubtful_stretches(track.similarity, FRAMES_PER_SECOND)
    hidden_start, hidden_end = HIDDEN_FACE_FRAMES.start / FRAMES_PER_SECOND, HIDDEN_FACE_FRAMES.stop / FRAMES_PER_SECOND
    assert len(stretches) == 1, stretches
    start, end, lowest = stretches[0]
    assert abs(start - hidden_start) <= 0.1 and abs(end - hidden_end) <= 0.1 and lowest < tracking.DOUBTFUL_SIMILARITY
    errors = _track_errors(track, path, skip=set(HIDDEN_FACE_FRAMES))
    worst = max(errors, key=errors.get)
    assert errors[worst] <= EYE_TRACK_TOLERANCE_PX, f"en el cuadro {worst} el punto quedó a {errors[worst]:.1f} px"
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        render._warn_about_doubtful_eyes(track.similarity, 1.0)
    assert f"{hidden_start:.2f}–" in output.getvalue() and "eyes.json" in output.getvalue(), output.getvalue()


def test_the_eye_tracking_stays_still_and_warns_when_the_start_point_has_nothing_to_follow():
    """Si el punto de arranque cae en una zona pareja (una pared lisa), no hay ojos que buscar: antes el ruido de la
    FFT daba parecidos al azar y el punto saltaba a una esquina. Ahora queda quieto y el render avisa."""
    import tracking
    frames = [np.full((TRACK_HEIGHT, TRACK_WIDTH), 120, np.uint8) for _ in range(50)]
    for frame in frames[25:]:
        frame[300:, :] = 40                                  # algo cambia lejos del punto
    track = tracking.follow_eye_band(frames, 0, (135, 200), cut_frames=())
    assert np.all(track.centers == np.array([135, 200], np.float32)), track.centers[-1]
    assert tracking.doubtful_stretches(track.similarity, FRAMES_PER_SECOND) == [(1 / FRAMES_PER_SECOND, 2.0, 0.0)]


def _hanging_pictures_wall(random):
    """La pared de prueba con los cuadros colgados (marco claro con borde oscuro y la misma foto en los dos)."""
    image = Image.fromarray(_test_wall(random))
    draw = ImageDraw.Draw(image)
    photo = Image.fromarray(np.array(HANGING_PICTURE_PHOTO, np.uint8)).resize(
        (HANGING_PICTURE_SIZE[0] - 10, HANGING_PICTURE_SIZE[1] - 10), Image.NEAREST)
    for left, top in HANGING_PICTURES:
        draw.rectangle([left, top, left + HANGING_PICTURE_SIZE[0], top + HANGING_PICTURE_SIZE[1]], fill=235,
                       outline=60, width=2)
        image.paste(photo, (left + 5, top + 5))
    return np.asarray(image)


def _distant_face_frames():
    """Los cuadros de una grabación de lejos (DISTANT_FACE_*) y dónde están los ojos en cada uno."""
    random = np.random.default_rng(5)
    wall = _hanging_pictures_wall(random)
    frames_index = np.arange(DISTANT_FACE_FRAMES)
    path = np.column_stack([120 + 14 * np.sin(2 * np.pi * frames_index / 120) + 3 * np.sin(2 * np.pi * frames_index / 29),
                            210 + 5 * np.sin(2 * np.pi * frames_index / 170 + 1.0)])
    frames = []
    for index, center in enumerate(path):
        image = Image.fromarray(wall)
        _draw_test_face(ImageDraw.Draw(image), center, index % DISTANT_FACE_BLINK_EVERY >= BLINK_FRAMES,
                        size=DISTANT_FACE_SIZE, contrast=DISTANT_FACE_CONTRAST)
        frames.append(_with_camera_noise(image, random))
    return frames, path


def test_the_eye_tracking_keeps_a_distant_face_instead_of_the_pictures_on_the_wall():
    """Con la cara chica (se grabó de lejos), la franja de los ojos de siempre abarca la pared y el cuadro colgado al
    lado de la cabeza, y eso es lo que más pesa en ella: su camino se queda en la pared mientras la cabeza va y viene
    (en #4 marcaba los cuadros colgados a los 2 s y el techo de 45 a 63 s). Ahora se prueban franjas más angostas y se
    usa la del camino cuyos ojos se parecen a los del arranque con todas las franjas: el punto no se aleja de los ojos
    en ningún cuadro, y el render dice que la cara sale chica."""
    import render
    import tracking
    frames, path = _distant_face_frames()
    cut_frames = {cut + offset for cut in DISTANT_FACE_CUTS for offset in (0, 1)}
    start = tuple(int(round(value)) for value in path[25])
    widest = tracking._follow_band(frames, 25, start, cut_frames, tracking._template(frames[25], start))
    widest_errors = _track_errors(widest, path)
    assert max(widest_errors.values()) > 4 * EYE_TRACK_TOLERANCE_PX, "con la franja de siempre se pierde (así era antes)"
    track = tracking.follow_eye_band(frames, 25, path[25], cut_frames)
    errors = _track_errors(track, path)
    worst = max(errors, key=errors.get)
    assert errors[worst] <= EYE_TRACK_TOLERANCE_PX, f"en el cuadro {worst} el punto quedó a {errors[worst]:.1f} px"
    assert track.band_scale < 1.0, "se sigue con una franja más angosta que la de siempre"
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        render._report_eye_band(track)
    assert "la cara sale chica" in output.getvalue() and f"{track.band_scale * 100:.0f} %" in output.getvalue(), \
        output.getvalue()


def _same_take_cut_frames():
    """Una toma con un corte (SAME_TAKE_CUT) en el que una mano tapa los ojos, y un retrato de la misma persona con
    los ojos cerrados colgado lejos. Devuelve los cuadros y dónde están los ojos en cada uno."""
    random = np.random.default_rng(3)
    portrait = Image.new("L", PORTRAIT_SIZE, PORTRAIT_BACKGROUND)
    portrait_eyes = (PORTRAIT_SIZE[0] // 2, PORTRAIT_SIZE[1] * 6 // 13)
    _draw_test_face(ImageDraw.Draw(portrait), portrait_eyes, eyes_open=False)
    wall = Image.fromarray(_test_wall(random))
    wall.paste(portrait, (PORTRAIT_CENTER[0] - portrait_eyes[0], PORTRAIT_CENTER[1] - portrait_eyes[1]))
    frames, path = [], []
    for index in range(SAME_TAKE_FRAMES):
        center = (150 + 4 * np.sin(index / 6), 300)
        image = wall.copy()
        draw = ImageDraw.Draw(image)
        _draw_test_face(draw, center, eyes_open=True)
        if index == SAME_TAKE_CUT:
            draw.rounded_rectangle([center[0] + HAND_BOX[0], center[1] + HAND_BOX[1], center[0] + HAND_BOX[2],
                                    center[1] + HAND_BOX[3]], radius=18, fill=HAND_LEVEL)
        frames.append(_with_camera_noise(image, random))
        path.append(center)
    return frames, np.array(path)


def test_a_cut_of_the_same_take_does_not_send_the_point_to_the_wall_for_one_frame():
    """En un corte, moverse no costaba nada: si en el cuadro del corte los ojos no se veían bien (una mano delante),
    el camino se iba a lo que más se pareciera en la pared y volvía gratis en el cuadro siguiente (en #4, a los
    48,5 s, se fue 322 px por un cuadro; acá, al retrato colgado). Ahora moverse en un corte cuesta poco pero no cero:
    el punto se queda en la cara."""
    import tracking
    frames, path = _same_take_cut_frames()
    track = tracking.follow_eye_band(frames, 10, path[10], {SAME_TAKE_CUT, SAME_TAKE_CUT + 1})
    errors = _track_errors(track, path)
    to_portrait = float(np.hypot(*(track.centers[SAME_TAKE_CUT] - PORTRAIT_CENTER)))
    assert errors[SAME_TAKE_CUT] < to_portrait / 4, f"en el corte el punto fue a {tuple(track.centers[SAME_TAKE_CUT])}"
    others = {index: error for index, error in errors.items() if index != SAME_TAKE_CUT}
    worst = max(others, key=others.get)
    assert others[worst] <= EYE_TRACK_TOLERANCE_PX, f"en el cuadro {worst} el punto quedó a {others[worst]:.1f} px"


def _encode_gray_video(path, frames, scale):
    """Un video real (H.264) con esos cuadros grises agrandados scale veces (vecino más cercano)."""
    height, width = frames[0].shape
    process = subprocess.Popen([FFMPEG, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray",
                                "-s", f"{width * scale}x{height * scale}", "-r", str(FRAMES_PER_SECOND), "-i", "-",
                                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "12", "-pix_fmt", "yuv420p", path],
                               stdin=subprocess.PIPE)
    for frame in frames:
        process.stdin.write(np.ascontiguousarray(frame.repeat(scale, axis=0).repeat(scale, axis=1)).tobytes())
    process.stdin.close()
    assert process.wait() == 0, "ffmpeg no pudo armar el video de prueba"


def test_eye_tracking_a_real_video_gives_the_eyes_in_pixels_of_the_raw_video():
    """Con un video de verdad (1080×1920, H.264), el seguimiento lee los cuadros, ubica los cortes por su tiempo y
    devuelve los ojos en píxeles del crudo."""
    import tracking
    frames, path = _synthetic_face_frames()
    first, last = SYNTHETIC_CUTS[0] - 50, SYNTHETIC_CUTS[0] + 25          # 3 s con un corte a los 2 s
    scale = CANVAS_SIZE[0] // TRACK_WIDTH
    with tempfile.TemporaryDirectory() as folder:
        video = os.path.join(folder, "caras.mp4")
        _encode_gray_video(video, frames[first:last], scale)
        start = 1.0
        start_source = tuple(path[first + int(start * FRAMES_PER_SECOND)] * scale)
        track = tracking.track_eye_band_with_similarity(video, FRAMES_PER_SECOND, last - first, start, start_source,
                                                        [(SYNTHETIC_CUTS[0] - first) / FRAMES_PER_SECOND])
    errors = np.hypot(*(track.centers - path[first:last] * scale).T)
    assert track.centers.shape == (last - first, 2) and errors.max() <= EYE_TRACK_TOLERANCE_PX * scale, errors.max()


def test_measured_eyes_are_read_at_the_reel_frame_rate_and_a_short_file_is_rejected():
    import tracking
    centers = [(100.0 + index, 900.0 - index) for index in range(100)]
    with tempfile.TemporaryDirectory() as folder:
        at_fifty = os.path.join(folder, "crudo.eyes.json")
        tracking.write_eye_track(at_fifty, centers, 50, "ojos medidos a mano")
        with open(at_fifty, encoding="utf-8") as eyes_file:
            stored = json.load(eyes_file)
        at_reel_rate = tracking.load_eye_track(at_fifty, FRAMES_PER_SECOND, 50)
        with_rounding = tracking.load_eye_track(at_fifty, FRAMES_PER_SECOND, 51)
        too_short = _raises(tracking.EyeTrackError, tracking.load_eye_track, at_fifty, FRAMES_PER_SECOND, 60)
        broken = os.path.join(folder, "roto.eyes.json")
        with open(broken, "w", encoding="utf-8") as eyes_file:
            json.dump({"fps": 25, "centros": [[1, 2, 3]]}, eyes_file)
        rejected = _raises(tracking.EyeTrackError, tracking.load_eye_track, broken, FRAMES_PER_SECOND, 1)
    assert stored["fps"] == 50 and stored["descripcion"] == "ojos medidos a mano" and len(stored["centros"]) == 100
    assert at_reel_rate.shape == (50, 2) and tuple(at_reel_rate[10]) == centers[20], "a 25 cuadros, uno de cada dos"
    assert tuple(with_rounding[-1]) == centers[-1], "el último cuadro de redondeo repite el último centro"
    assert too_short and rejected


def test_a_plan_with_measured_eyes_uses_them_and_tracking_knows_the_cuts_of_the_video():
    """eye_track_path: el render usa los ojos medidos tal cual (no sigue nada). Sin eso, el seguimiento sabe dónde
    están los cortes del video aunque el plan no cambie de ángulo ahí (los lee de <video>.cuts.json)."""
    import render
    import tracking
    from scenes import TalkingScene
    timeline = FramingTimeline([(0.0, Framing(1.0, *FACE_SOURCE_POINT)), (1.5, Framing(1.2, *FACE_SOURCE_POINT))])
    with tempfile.TemporaryDirectory() as folder:
        video = os.path.join(folder, "crudo_cut.mp4")      # no hace falta que exista: no se sigue nada
        eyes = companion_path(video, EYES_SUFFIX)
        measured = [(500.0 + index, 800.0) for index in range(75)]
        tracking.write_eye_track(eyes, measured, FRAMES_PER_SECOND, "prueba")
        plan = render.ReelPlan(video_path=video, output_path=os.path.join(folder, "reel.mp4"),
                               scenes=[TalkingScene(0.0, 3.0, timeline)], text_blocks=[], framing_timeline=timeline,
                               eye_tracking_start=(0.0, FACE_SOURCE_POINT), eye_track_path=eyes)
        with contextlib.redirect_stdout(io.StringIO()):
            used = render._eye_track(plan, 75)
        with open(os.path.join(folder, "crudo_cut" + CUTS_MANIFEST_SUFFIX), "w", encoding="utf-8") as cuts_file:
            json.dump({"fuente": "crudo.mp4", "segmentos": [[0.0, 1.0], [2.0, 3.25], [4.0, 4.75]]}, cuts_file)
        cut_times = render._eye_track_cut_times(plan)
    assert np.array_equal(used, np.array(measured, np.float32))
    assert cut_times == [0.0, 1.0, 1.5, 2.25], cut_times


# Letras que el motor dibuja como gráfico, en la zona de precaución de arriba (y 108 a 215). Guido (27/11/2026):
# «ciertas letras que son gruesas y grandes, no importa si van un poco por encima del borde superior». El «LEVEL UP!»
# se mide después del estallido (las estrellas y el anillo ya se apagaron): ahí solo quedan sus letras.
LEVEL_TIME = 0.2
AFTER_THE_BURST = 1.0
LETTERS_TEST_END = 2.0
BIG_TITLE_PIXEL, SMALL_TITLE_PIXEL = 11, 4
CAUTION_LETTERS_TOP = 150
SIGN_TEXT = "UP!"   # con las letras que tiene la fuente pixel (pixel_assets.PIXEL_FONT)


def _level_up_with_title_top(title_top, title_pixel_size):
    """Un «LEVEL UP!» amarillo cuyas letras quietas empiezan en y = title_top (el título va centrado en el centro)."""
    title_height = make_pixel_text("LEVEL UP!", title_pixel_size).height
    return LevelUpBurst(0.0, LEVEL_TIME, LETTERS_TEST_END, center=(540, title_top + title_height / 2), pixel_size=7,
                        title_pixel_size=title_pixel_size)


def _instagram_after_the_burst(graphic):
    """El chequeo de Instagram del verificador sobre el layout que anota el motor desde que se apagó el estallido."""
    import render
    from layout_checks import check_layout
    from layout_record import LayoutRecorder
    from scenes import FrameContext, TalkingScene
    timeline = FramingTimeline([(0.0, Framing(1.0, *FACE_SOURCE_POINT))])
    plan = render.ReelPlan(video_path="", output_path="", framing_timeline=timeline,
                           eye_tracking_start=(0.0, FACE_SOURCE_POINT), scenes=[TalkingScene(0.0, 3.0, timeline)],
                           text_blocks=[graphic], defocus_intro=False)
    display = Image.new("RGB", CANVAS_SIZE, (128, 128, 128))
    analysis = np.full((CANVAS_SIZE[1] // 2, CANVAS_SIZE[0] // 2, 3), 128, np.uint8)
    frames = range(round(AFTER_THE_BURST * FRAMES_PER_SECOND), round(LETTERS_TEST_END * FRAMES_PER_SECOND) - 1)
    with tempfile.TemporaryDirectory() as folder:
        reel = os.path.join(folder, "reel.mp4")
        with LayoutRecorder(CANVAS_SIZE, FRAMES_PER_SECOND) as recorder:
            for frame in frames:
                recorder.begin_frame(frame)
                render._compose(plan, FrameContext(frame / FRAMES_PER_SECOND, display, analysis, FACE_SOURCE_POINT),
                                recorder)
            elements = recorder.as_dict(frames[-1] + 1)["elements"]
            recorder.write(reel, frames[-1] + 1)
        return next(result for result in check_layout(reel) if result.name == "Instagram"), elements


def test_big_colored_letters_drawn_as_a_graphic_may_use_the_caution_zone():
    """El «LEVEL UP!» pixel va al layout con sus letras aparte (un gráfico con «letters», amarillo y pesado): grande, en
    la zona de precaución es información, como un texto que se distingue; chico, o una figura pixel en el mismo lugar,
    es aviso, y arriba de y 108 nada entra. Antes las letras eran parte del gráfico y en esa zona siempre daban aviso."""
    from prop_overlays import PixelProp
    from results import INFO, WARNING
    big, elements = _instagram_after_the_burst(_level_up_with_title_top(CAUTION_LETTERS_TOP, BIG_TITLE_PIXEL))
    letters = [element for element in elements if element.get("letters")]
    assert [(element["label"], element["accent"], element["weight"]) for element in letters] == \
        [("letras «LEVEL UP!»", True, "heavy")], letters
    assert big.status == INFO and "«letras «LEVEL UP!»»" in big.detail and "se distingue" in big.detail, big
    small, _ = _instagram_after_the_burst(_level_up_with_title_top(CAUTION_LETTERS_TOP, SMALL_TITLE_PIXEL))
    assert small.status == WARNING and "se confunde con los botones" in small.detail, small
    figure = PixelProp(0.0, LETTERS_TEST_END, "target", center=(540, CAUTION_LETTERS_TOP + 60), pixel_size=4, bob=False)
    pixel_figure, _ = _instagram_after_the_burst(figure)
    assert pixel_figure.status == WARNING and "Reels Amigos" in pixel_figure.detail, pixel_figure
    too_high, _ = _instagram_after_the_burst(_level_up_with_title_top(safe_layout.CAUTION_TOP - 40, BIG_TITLE_PIXEL))
    assert too_high.status == WARNING and "barra de arriba" in too_high.detail, too_high


class _PixelSign(Overlay):
    """Un letrero de prueba hecho con las piezas del motor: letras pixel arriba (anotadas como letras) y un objeto
    pixel abajo. Sirve para ver qué hace keep_inside cuando las letras caen en la zona de precaución y lo demás no."""
    layout_label = "letrero pixel"
    LETTERS_GAP_PX = 20

    def __init__(self, start, end, letters_top, letters_pixel, color=YELLOW):
        super().__init__(start, end)
        self.letters_top, self.letters_pixel, self.color = letters_top, letters_pixel, color

    def translate(self, delta_x, delta_y):
        self.letters_top += delta_y

    def _draw(self, canvas, time):
        from layout_record import LetterLook, lettering
        from motion import paste_rgba
        from pixel_props import make_prop
        from text_layers import is_accent
        letters = make_pixel_text(SIGN_TEXT, self.letters_pixel, self.color + (255,))
        with lettering("letters", f"letras «{SIGN_TEXT}»", LetterLook(is_accent(self.color), "heavy")):
            paste_rgba(canvas, letters, 540 - letters.width / 2, self.letters_top)
        figure = make_prop("target", 4)
        paste_rgba(canvas, figure, 540 - figure.width / 2, self.letters_top + letters.height + self.LETTERS_GAP_PX)


def test_keep_inside_lets_letters_that_stand_out_into_the_caution_zone_but_not_above_it():
    """keep_inside mide las letras de un gráfico aparte, como las anota el render: grandes y de color, pueden quedarse
    en la zona de precaución (lo demás del gráfico, no); chicas, se bajan hasta 215; y nunca suben de y 108."""
    def letters_top_after(letters_top, letters_pixel):
        sign = _PixelSign(0.0, 1.0, letters_top, letters_pixel)
        safe_layout.keep_inside([sign], report=lambda message: None)
        _, letters = safe_layout.graphic_parts(sign)
        return letters[0][0][1]
    assert letters_top_after(CAUTION_LETTERS_TOP, BIG_TITLE_PIXEL) == CAUTION_LETTERS_TOP, "grande y amarilla: se queda"
    assert letters_top_after(CAUTION_LETTERS_TOP, SMALL_TITLE_PIXEL) == safe_layout.SAFE_TOP, "chica: baja a 215"
    assert letters_top_after(safe_layout.CAUTION_TOP - 30, BIG_TITLE_PIXEL) == safe_layout.CAUTION_TOP, "nunca sobre 108"
    rest, letters = safe_layout.graphic_parts(_PixelSign(0.0, 1.0, CAUTION_LETTERS_TOP, BIG_TITLE_PIXEL))
    assert letters[0][0][3] < rest[1], ("lo que no son letras se mide aparte", rest, letters)
    level_up = _level_up_with_title_top(600, BIG_TITLE_PIXEL)
    rest, letters = safe_layout.graphic_parts(level_up)
    from layout_record import ink_box

    def title_ink_height(pixel_size):
        box = ink_box(make_pixel_text("LEVEL UP!", pixel_size))
        return box[3] - box[1]
    resting, overshoot = title_ink_height(BIG_TITLE_PIXEL), title_ink_height(BIG_TITLE_PIXEL + 1)   # crece con rebote
    assert len(letters) == 1 and resting <= letters[0][0][3] - letters[0][0][1] <= overshoot, letters
    assert (letters[0][1].accent, letters[0][1].weight) == (True, "heavy"), letters
    assert rest[1] < letters[0][0][1], "las estrellas del estallido suben más que las letras: son parte del gráfico"


def test_a_scene_title_in_letters_is_judged_as_text_before_drawing_and_in_the_layout():
    """Si una escena dibuja un título o un letrero en letras, su ScenePart dice cómo son (look): antes de dibujar
    (warn_about_scenes) y en el layout se juzga como un texto en la zona de precaución. El mismo recuadro sin look es un
    gráfico y da aviso."""
    import render
    from layout_record import LayoutRecorder, LetterLook
    from scenes import FrameContext, Scene, ScenePart, visible_parts

    class TitleCardScene(Scene):
        def __init__(self, start, end, look):
            super().__init__(start, end)
            self.look = look

        def render(self, context):
            return Image.new("RGB", CANVAS_SIZE, (20, 20, 30))

        def layout_parts(self, time):
            box = (300, CAUTION_LETTERS_TOP, 780, CAUTION_LETTERS_TOP + 110)
            return visible_parts([ScenePart(self._part_id("title"), "título de la escena", box, self.look)])
    frame_count = FRAMES_PER_SECOND
    big_yellow = TitleCardScene(0.0, 1.0, LetterLook(accent=True, weight="heavy"))
    assert not safe_layout.warn_about_scenes([big_yellow], frame_count, scene_at, report=lambda message: None)
    warnings = safe_layout.warn_about_scenes([TitleCardScene(0.0, 1.0, None)], frame_count, scene_at,
                                             report=lambda message: None)
    assert len(warnings) == 1 and "Reels Amigos" in warnings[0], warnings
    timeline = FramingTimeline([(0.0, Framing(1.0, *FACE_SOURCE_POINT))])
    plan = render.ReelPlan(video_path="", output_path="", framing_timeline=timeline,
                           eye_tracking_start=(0.0, FACE_SOURCE_POINT), scenes=[big_yellow], text_blocks=[],
                           defocus_intro=False)
    with LayoutRecorder(CANVAS_SIZE, FRAMES_PER_SECOND) as recorder:
        recorder.begin_frame(0)
        render._compose(plan, FrameContext(0.5, None, None, FACE_SOURCE_POINT), recorder)
        title = recorder.as_dict(1)["elements"][0]
    assert (title["kind"], title.get("letters"), title.get("accent"), title.get("weight")) == \
        ("graphic", True, True, "heavy"), title


# Objetos pixel que no tapan la cara (M22) y la caja de la cara del tamaño de la cara (M18). Guido, con #4 (27/11/2026):
# «hay ciertos pixel art que me tapan la cara. Lo pones al costado de mi cara y podría estar más al costado».
SMALL_EYE_SPAN = 100            # px del crudo de un ojo al otro: la cara de #4 (grabó de lejos)
CLOSE_EYE_SPAN = 180            # la de EXEN6302 (de cerca)
# En #4 hay 86 px entre el comienzo de las cejas y ~99 entre los ojos: la cara de prueba lo dibuja igual
EYEBROW_HEADS_SHARE = 0.87
TEST_EYES_SOURCE = (560, 840)   # el punto entre los ojos en el crudo de prueba
TEST_FACE_ZOOM = 1.4
TEST_FACE_ON_FRAME = (560, 640)
TEST_FACE_SECONDS = 2.0
FACE_TEST_SKIN, FACE_TEST_WALL, FACE_TEST_HAIR = (200, 140, 110), (190, 195, 205), (45, 35, 30)


def _raw_face_frame(eye_span, seed, center=TEST_EYES_SOURCE):
    """Un cuadro del crudo (1080×1920, RGB) con una cara de frente con los ojos a eye_span px y el punto entre los ojos
    en center: pelo, piel, cejas con el comienzo oscuro y grueso junto a la nariz y la cola fina (como en las
    grabaciones de Guido), ojos claros, nariz, boca y ruido de cámara."""
    image = Image.new("RGB", CANVAS_SIZE, FACE_TEST_WALL)
    draw = ImageDraw.Draw(image)
    x, y = center
    unit = eye_span / 100.0
    draw.ellipse([x - 125 * unit, y - 150 * unit, x + 125 * unit, y + 60 * unit], fill=FACE_TEST_HAIR)
    draw.ellipse([x - 112 * unit, y - 120 * unit, x + 112 * unit, y + 170 * unit], fill=FACE_TEST_SKIN)
    for side in (-1, 1):
        head_x, brow_y = x + side * EYEBROW_HEADS_SHARE * eye_span / 2, y - 30 * unit
        tail_x = head_x + side * 55 * unit
        draw.polygon([(head_x, brow_y - 6 * unit), (tail_x, brow_y - 4 * unit), (tail_x, brow_y),
                      (head_x, brow_y + 6 * unit)], fill=(95, 70, 55))
        draw.ellipse([head_x - 7 * unit, brow_y - 6 * unit, head_x + 9 * unit, brow_y + 6 * unit], fill=(40, 30, 25))
        eye_x = x + side * eye_span / 2
        draw.ellipse([eye_x - 17 * unit, y - 7 * unit, eye_x + 17 * unit, y + 7 * unit], fill=(235, 230, 225))
        draw.ellipse([eye_x - 7 * unit, y - 7 * unit, eye_x + 7 * unit, y + 7 * unit], fill=(130, 150, 130))
        draw.ellipse([eye_x - 2.5 * unit, y - 2.5 * unit, eye_x + 2.5 * unit, y + 2.5 * unit], fill=(40, 40, 40))
    draw.line([(x, y + 5 * unit), (x - 8 * unit, y + 55 * unit)], fill=(170, 115, 90), width=max(1, round(4 * unit)))
    draw.ellipse([x - 30 * unit, y + 85 * unit, x + 30 * unit, y + 100 * unit], fill=(150, 80, 70))
    noise = np.random.default_rng(seed).normal(0, 3, (CANVAS_SIZE[1], CANVAS_SIZE[0], 3))
    return np.clip(np.asarray(image, np.float32) + noise, 0, 255).astype(np.uint8)


def _face_timeline(angles=((0.0, TEST_FACE_ON_FRAME),)):
    """Encuadres quietos (sin acercarse) con la cara de prueba en cada lugar pedido: [(momento, (x, y)), …]."""
    return FramingTimeline([(time, Framing(TEST_FACE_ZOOM, *where, push_per_second=0.0, source_point=TEST_EYES_SOURCE))
                            for time, where in angles])


def _face_plan(blocks, angles=((0.0, TEST_FACE_ON_FRAME),), scenes=None, video_path="", eye_track_path=None,
               eye_span_px=None):
    """Un plan con la persona hablando (o las escenas pedidas), los ojos quietos en TEST_EYES_SOURCE y esos bloques."""
    import render
    from scenes import TalkingScene
    timeline = _face_timeline(angles)
    with contextlib.redirect_stdout(io.StringIO()):
        return render.ReelPlan(video_path=video_path, output_path="", text_blocks=list(blocks),
                               scenes=scenes or [TalkingScene(0.0, TEST_FACE_SECONDS, timeline)],
                               framing_timeline=timeline, eye_tracking_start=(0.0, TEST_EYES_SOURCE),
                               defocus_intro=False, eye_track_path=eye_track_path, eye_span_px=eye_span_px)


def _still_eyes():
    """Los ojos quietos en TEST_EYES_SOURCE en todos los cuadros de la prueba."""
    return np.tile(np.array(TEST_EYES_SOURCE, np.float32), (int(TEST_FACE_SECONDS * FRAMES_PER_SECOND), 1))


def _walking_eyes(from_x, to_x, first_frame, last_frame):
    """Los ojos que se corren a lo ancho en el crudo de from_x a to_x entre esos cuadros, sin cortes (la persona se
    mueve en una misma toma)."""
    eyes = _still_eyes()
    frames = np.arange(len(eyes))
    progress = np.clip((frames - first_frame) / (last_frame - first_frame), 0, 1)
    eyes[:, 0] = from_x + (to_x - from_x) * progress
    return eyes


def _keep_off_face(plan, eye_span=SMALL_EYE_SPAN, eye_track=None):
    """face_avoidance.keep_off_face con esos ojos (quietos, si no se dicen): (decisiones, lo que avisó)."""
    from face_avoidance import keep_off_face
    eye_track = _still_eyes() if eye_track is None else eye_track
    messages = []
    decisions = keep_off_face(plan, len(eye_track), eye_track, eye_span, scene_at, report=messages.append)
    return decisions, messages


def _faces_and_boxes(plan, graphic, eye_span=SMALL_EYE_SPAN, eye_track=None):
    """({cuadro: caja de la cara}, {cuadro: caja de tinta del gráfico}) en todos los cuadros de la prueba."""
    from face_avoidance import face_boxes, ink_boxes
    eye_track = _still_eyes() if eye_track is None else eye_track
    frames = list(range(len(eye_track)))
    return (face_boxes(plan.scenes, frames, eye_track, eye_span, scene_at), ink_boxes(graphic, frames))


def _boxes_touch(first, second):
    return first[0] < second[2] and second[0] < first[2] and first[1] < second[3] and second[1] < first[3]


def test_a_small_face_gets_a_face_box_of_its_real_size_and_a_close_face_keeps_the_old_one():
    """M18: la caja de la cara suponía siempre una cara de cerca (170 px del crudo de un ojo al otro). En #4 (~100 px)
    salía ~1,7 veces más grande que la cara. Ahora se mide: una cara chica tiene la caja de su tamaño; una de cerca,
    la de siempre (TUSM1096, IMG_4554 y EXEN6302 quedan iguales), y una medida que no se puede hacer (una pared
    lisa) deja la de siempre."""
    from constants import EYE_SPAN_SOURCE_PX
    from face_size import estimate_eye_span
    from scenes import FACE_HALF_WIDTH_EYE_SPANS, TalkingScene
    small = estimate_eye_span([(_raw_face_frame(SMALL_EYE_SPAN, seed), TEST_EYES_SOURCE) for seed in range(6)])
    close = estimate_eye_span([(_raw_face_frame(CLOSE_EYE_SPAN, seed), TEST_EYES_SOURCE) for seed in range(6)])
    wall = estimate_eye_span([(np.full((CANVAS_SIZE[1], CANVAS_SIZE[0], 3), 190, np.uint8), TEST_EYES_SOURCE)] * 6)
    assert small.is_small and abs(small.in_use - SMALL_EYE_SPAN) <= 0.08 * SMALL_EYE_SPAN, small
    assert close.in_use == EYE_SPAN_SOURCE_PX and not close.is_small, close
    assert wall.in_use == EYE_SPAN_SOURCE_PX and wall.measured is None, wall
    scene = TalkingScene(0.0, 1.0, _face_timeline())
    measured_box = scene.face_box(FrameContext(0.0, None, None, TEST_EYES_SOURCE, eye_span=small.in_use))
    old_box = scene.face_box(FrameContext(0.0, None, None, TEST_EYES_SOURCE))
    drawn_face_width = 2 * 112 * SMALL_EYE_SPAN / 100 * TEST_FACE_ZOOM     # la piel de _raw_face_frame
    measured_width, old_width = measured_box[2] - measured_box[0], old_box[2] - old_box[0]
    assert abs(measured_width - drawn_face_width) <= 0.12 * drawn_face_width, (measured_width, drawn_face_width)
    assert old_width >= 1.5 * drawn_face_width, (old_width, drawn_face_width)
    assert abs(measured_width - 2 * FACE_HALF_WIDTH_EYE_SPANS * small.in_use * TEST_FACE_ZOOM) < 1e-6


def test_the_eye_span_of_the_face_box_goes_from_small_to_close_without_jumps():
    from constants import EYE_SPAN_SOURCE_PX
    from face_size import CLOSE_FACE_EYE_SPAN_PX, SMALL_FACE_EYE_SPAN_PX, face_eye_span
    assert face_eye_span(None) == EYE_SPAN_SOURCE_PX and face_eye_span(SMALL_EYE_SPAN) == SMALL_EYE_SPAN
    assert face_eye_span(CLOSE_FACE_EYE_SPAN_PX) == EYE_SPAN_SOURCE_PX == face_eye_span(CLOSE_EYE_SPAN)
    spans = [face_eye_span(measured) for measured in np.arange(SMALL_FACE_EYE_SPAN_PX - 5, CLOSE_FACE_EYE_SPAN_PX + 5, 0.5)]
    steps = np.diff(spans)
    assert (steps >= 0).all() and steps.max() < 4, ("sube sin saltos", steps.max())


def test_a_pixel_prop_beside_the_face_moves_to_the_edge_of_the_safe_area_once_and_stays_still():
    """El informe pixel al costado derecho de la cara la tapaba (gancho 3 de #4): se corre hasta el borde derecho del
    área segura (arriba de la columna de íconos se llega a x 950), una sola vez, y ya no toca la cara en ningún cuadro.
    Con el motor de antes se quedaba donde lo puso el plan."""
    from face_avoidance import FACE_MARGIN_EYE_SPANS, RIGHT
    from prop_overlays import PixelProp
    from safe_layout import UPPER_RIGHT
    report = PixelProp(0.0, TEST_FACE_SECONDS, "report", (740, 650), 7)
    plan = _face_plan([report])
    faces, before = _faces_and_boxes(plan, report)
    assert any(_boxes_touch(before[frame], faces[frame]) for frame in before), "el informe empieza tapando la cara"
    decisions, messages = _keep_off_face(plan)
    faces, after = _faces_and_boxes(plan, report)
    assert len(decisions) == 1 and decisions[0].side == RIGHT and decisions[0].warning is None, decisions
    assert report.center == (740 + decisions[0].shift, 650), ("se corrió una vez, solo a lo ancho", report.center)
    assert len(messages) == 1 and "lo corro" in messages[0] and "derecho" in messages[0], messages
    # Pegado al borde: la grilla de sus píxeles (8 px mientras rebota al entrar) lo deja a menos de una celda
    assert UPPER_RIGHT - 8 <= max(box[2] for box in after.values()) <= UPPER_RIGHT, after
    margin = FACE_MARGIN_EYE_SPANS * SMALL_EYE_SPAN * TEST_FACE_ZOOM
    assert all(after[frame][0] >= faces[frame][2] + margin for frame in after), "no toca la cara ni su margen"
    resting = [box[0] for frame, box in after.items() if 0.4 < frame / FRAMES_PER_SECOND < TEST_FACE_SECONDS - 0.2]
    assert len(set(resting)) == 1, ("quieto mientras se ve: no tiembla", set(resting))


def test_a_pixel_prop_away_from_the_face_one_left_alone_and_one_without_the_person_do_not_move():
    from prop_overlays import PixelProp, SpinningGears
    from scenes import Scene

    class WithoutThePerson(Scene):
        def render(self, context):
            return Image.new("RGB", CANVAS_SIZE, (20, 20, 30))
    away = PixelProp(0.0, TEST_FACE_SECONDS, "book", (250, 1250), 6)
    left_alone = SpinningGears(0.0, TEST_FACE_SECONDS, (700, 650), 6, avoid_face=False)
    decisions, messages = _keep_off_face(_face_plan([away, left_alone]))
    over_no_face = PixelProp(0.0, TEST_FACE_SECONDS, "report", (740, 650), 7)
    no_face_decisions, _ = _keep_off_face(_face_plan([over_no_face], scenes=[WithoutThePerson(0.0, TEST_FACE_SECONDS)]))
    assert decisions == [] and messages == [] and no_face_decisions == [], (decisions, messages, no_face_decisions)
    assert away.center == (250, 1250) and left_alone.center == (700, 650) and over_no_face.center == (740, 650)


def test_a_magnifier_moves_with_its_report_and_a_prop_that_fits_nowhere_or_sits_above_the_head_is_warned():
    """La lupa que recorre el informe se corre lo mismo que él (no se separan). Si no queda libre en ningún lugar (es
    más ancho que el lugar que hay al costado de la cara), se deja donde menos tapa y se avisa antes de dibujar; si
    tapa la cara desde arriba (no está al costado), no se corre solo: se avisa, y si solo roza una esquina de la caja
    de la cara (afuera del óvalo), se dice sin avisar (en el cuerpo de #4, la lupa de «revise» avisaba «el 0 %»)."""
    from prop_overlays import PixelProp
    report = PixelProp(0.0, TEST_FACE_SECONDS, "report", (740, 650), 7)
    magnifier = PixelProp(0.5, TEST_FACE_SECONDS, "magnifier", (700, 590), 5, move_to=(780, 720), bob=False)
    decisions, _ = _keep_off_face(_face_plan([report, magnifier]))
    assert len(decisions) == 1 and len(decisions[0].labels) == 2, decisions
    # el costado depende de por dónde pasa la lupa: con el resorte (M23) llega antes a su punto y el borde derecho le
    # deja menos lugar, así que pueden ir a cualquiera de los dos; lo que importa es que se corren juntos
    assert report.center[0] - 740 == magnifier.center[0] - 700 == decisions[0].shift != 0, (report.center, magnifier.center)
    assert magnifier.move_to == (780 + decisions[0].shift, 720), magnifier.move_to
    too_wide = PixelProp(0.0, TEST_FACE_SECONDS, "report", (600, 650), 12)   # no entra entre la cara y un borde
    plan = _face_plan([too_wide])
    faces, before = _faces_and_boxes(plan, too_wide)
    worst_before = max(_overlap(before[frame], faces[frame]) for frame in before)
    decisions, messages = _keep_off_face(plan)
    faces, after = _faces_and_boxes(plan, too_wide)
    worst_after = max(_overlap(after[frame], faces[frame]) for frame in after)
    assert len(messages) == 1 and "no entra a ningún costado" in messages[0], messages
    assert decisions[0].warning == messages[0] and worst_after < worst_before, (worst_before, worst_after)
    above = PixelProp(0.0, TEST_FACE_SECONDS, "link", (560, 470), 7)
    decisions, messages = _keep_off_face(_face_plan([above]))
    assert above.center == (560, 470) and len(messages) == 1 and "desde arriba" in messages[0], messages
    assert decisions[0].warning == messages[0], decisions
    corner = PixelProp(0.0, TEST_FACE_SECONDS, "magnifier", (760, 465), 5, bob=False)   # la esquina de arriba de la caja
    plan = _face_plan([corner])
    faces, boxes = _faces_and_boxes(plan, corner)
    assert any(_boxes_touch(boxes[frame], faces[frame]) for frame in boxes), "toca la caja de la cara"
    decisions, messages = _keep_off_face(plan)
    assert corner.center == (760, 465) and len(messages) == 1 and "roza apenas" in messages[0], messages
    assert decisions[0].warning is None and decisions[0].note == messages[0], decisions


def test_a_prop_waits_beside_the_face_and_jumps_to_the_other_side_at_the_cut_that_moves_the_face():
    """El gancho 3 de #4: el informe aparece a la derecha con la cara a la izquierda (lejos de ella) y, en el corte a
    «lo difícil», la cámara pasa la cara a la derecha. Quieto en un solo lugar no entraba en ningún costado (lo dejaba a
    la izquierda tapando el costado de la cara antes del corte). Ahora se mueve con la cara, como dijo Guido («Podés
    moverlo cuando se mueve mi cara»): queda donde lo puso el plan mientras está libre y salta al otro costado en el
    primer cuadro del ángulo nuevo, donde el corte cambia todo el cuadro. No toca la cara en ningún cuadro, queda
    quieto en cada ángulo, el plan no cambia y el recorrido sobrevive a pasar a los procesos del render."""
    from face_avoidance import CUT, LEFT, Move, ink_boxes
    from prop_overlays import PixelProp
    from safe_layout import SAFE_LEFT
    angles = ((0.0, (400, 640)), (1.0, (690, 640)))             # la cara pasa de la izquierda a la derecha
    report = PixelProp(0.0, TEST_FACE_SECONDS, "report", (800, 650), 7)
    plan = _face_plan([report], angles=angles)
    faces, before = _faces_and_boxes(plan, report)
    assert any(_boxes_touch(before[frame], faces[frame]) for frame in before), "en el segundo ángulo tapa la cara"
    decisions, messages = _keep_off_face(plan)
    faces, after = _faces_and_boxes(plan, report)
    assert len(decisions) == 1 and decisions[0].moves == [Move(1.0, LEFT, CUT)], decisions
    assert decisions[0].warning is None and decisions[0].note is None, messages
    assert len(messages) == 1 and "salta en el corte" in messages[0] and "izquierdo" in messages[0], messages
    assert report.center == (800, 650), ("el plan queda igual: se corre al dibujarlo", report.center)
    assert not any(_boxes_touch(after[frame], faces[frame]) for frame in after), "no toca la cara en ningún cuadro"
    first_angle = {after[frame][0] for frame in after if 0.4 <= frame / FRAMES_PER_SECOND < 1.0}
    second_angle = {after[frame][0] for frame in after if 1.0 <= frame / FRAMES_PER_SECOND < TEST_FACE_SECONDS - 0.2}
    assert first_angle == {before[10][0]} and len(second_angle) == 1, (first_angle, second_angle)
    assert min(second_angle) >= SAFE_LEFT and min(second_angle) < SAFE_LEFT + 8, ("al borde izquierdo", second_angle)
    copy = pickle.loads(pickle.dumps(report))
    assert ink_boxes(copy, [40]) == {40: after[40]}, "el render dibuja en otros procesos: el recorrido va con el plan"


def test_a_prop_slides_away_smoothly_when_the_face_comes_closer_in_the_same_shot():
    """Sin corte, la persona se corre hacia el objeto, y el borde de su costado está ocupado por un texto que se va
    antes (en el otro borde hay otro texto todo el tiempo): no hay un lugar libre todo su tramo. El objeto queda donde
    lo puso el plan mientras el texto está y, cuando se va, se desliza hasta el borde con un resorte (M23), antes de
    que la cara lo alcance: no toca la cara ni el texto, no salta y no tiembla (hacia afuera de a pasos chicos; el
    resorte se pasa a lo sumo un píxel del dibujo y vuelve una vez). Con el motor de antes quedaba en un solo lugar y
    tapaba la cara o pisaba un texto."""
    from face_avoidance import RIGHT, SLIDE, ink_boxes
    from prop_overlays import PixelProp
    from safe_layout import SAFE_LEFT, UPPER_RIGHT, pin
    eyes = _walking_eyes(560, 600, 25, 45)                          # la cara se corre 56 px a la derecha en el cuadro
    book = PixelProp(0.0, TEST_FACE_SECONDS, "book", (790, 650), 5, bob=False)
    leaving = pin(WordBlock(build_stack([[WordSpec("SÍ", 0.0)]], size=60), anchor=(800, 600), end=0.6),
                  right=UPPER_RIGHT, top=600)                         # en el borde, sin tocar el libro del plan
    staying = pin(WordBlock(build_stack([[WordSpec("NO", 0.0)]], size=110), anchor=(200, 600), end=TEST_FACE_SECONDS),
                  left=SAFE_LEFT, top=600)
    plan = _face_plan([book, leaving, staying])
    _, before = _faces_and_boxes(plan, book, eye_track=eyes)
    decisions, messages = _keep_off_face(plan, eye_track=eyes)
    faces, after = _faces_and_boxes(plan, book, eye_track=eyes)
    text = ink_boxes(leaving, list(after))
    assert len(decisions) == 1 and [(move.place, move.how) for move in decisions[0].moves] == [(RIGHT, SLIDE)], decisions
    assert "se desliza" in messages[0] and decisions[0].message == decisions[0].info, messages
    assert not any(_boxes_touch(after[frame], faces[frame]) for frame in after), "no toca la cara en ningún cuadro"
    assert not any(_boxes_touch(after[frame], text[frame]) for frame in text), "no pisa el texto que se va"
    lefts = [after[frame][0] for frame in sorted(after)]
    assert lefts[8] == before[8][0], ("al principio, donde lo puso el plan", lefts[8], before[8][0])
    assert UPPER_RIGHT - 5 <= after[44][2] <= UPPER_RIGHT, ("termina en el borde derecho", after[44])
    steps = np.diff(lefts[8:])
    backwards = steps[steps < 0]
    assert steps.max() <= 25 and len(backwards) <= 1 and backwards.sum() >= -5, ("hacia afuera de a pasos chicos; "
                                                                                 "vuelve a lo sumo un píxel", steps)
    assert len(set(lefts[8:])) >= 5, ("se desliza, no salta", sorted(set(lefts[8:])))


def test_a_prop_shrinks_and_grows_on_the_other_side_when_the_face_crosses_it_in_the_same_shot():
    """Sin corte, la cara pasa por donde está el objeto (de la izquierda a la derecha): deslizándose le pasaría por
    encima. Se achica hasta desaparecer, cambia de costado y vuelve a crecer del otro lado, y no toca la cara. Al
    volver a crecer rebota (un objeto de 7 px se dibuja de 8 un momento) y tampoco ahí sale del área segura: Codex,
    en el PR #29, vio que el borde se medía sin el rebote y el libro quedaba 10 px afuera en un cuadro."""
    from face_avoidance import HOP, LEFT
    from prop_overlays import PixelProp
    from safe_layout import SAFE_LEFT
    eyes = _walking_eyes(374, 720, 10, 35)                          # la cara cruza de x 300 a 784 en el cuadro
    book = PixelProp(0.0, TEST_FACE_SECONDS, "book", (820, 650), 7, bob=False)
    plan = _face_plan([book])
    decisions, messages = _keep_off_face(plan, eye_track=eyes)
    faces, after = _faces_and_boxes(plan, book, eye_track=eyes)
    assert len(decisions) == 1 and [(move.place, move.how) for move in decisions[0].moves] == [(LEFT, HOP)], decisions
    hop_frame = round(decisions[0].moves[0].time * FRAMES_PER_SECOND)
    assert hop_frame not in after, ("en el salto no se ve", hop_frame)
    assert min(box[0] for box in after.values()) >= SAFE_LEFT, ("adentro del área segura, también al rebotar", after)
    assert not any(_boxes_touch(after[frame], faces[frame]) for frame in after), "no toca la cara en ningún cuadro"
    assert after[hop_frame - 6][0] > faces[hop_frame - 6][2] and after[hop_frame + 6][2] < faces[hop_frame + 6][0]
    assert "vuelve a crecer" in messages[0], messages


def _overlap(first, second):
    return max(0, min(first[2], second[2]) - max(first[0], second[0])) * \
        max(0, min(first[3], second[3]) - max(first[1], second[1]))


def test_a_prop_is_not_moved_on_top_of_a_text_beside_the_face():
    """Si en el borde de su costado hay un texto al mismo tiempo, el objeto va al otro costado."""
    from face_avoidance import LEFT
    from prop_overlays import PixelProp
    from safe_layout import SAFE_LEFT, UPPER_RIGHT, block_box, pin
    report = PixelProp(0.0, TEST_FACE_SECONDS, "report", (740, 650), 7)
    word = pin(WordBlock(build_stack([[WordSpec("SÍ", 0.0)]], size=110), anchor=(800, 600), end=TEST_FACE_SECONDS),
               right=UPPER_RIGHT, top=600)
    plan = _face_plan([report, word])
    decisions, _ = _keep_off_face(plan)
    _, after = _faces_and_boxes(plan, report)
    text = block_box(word)
    assert decisions[0].side == LEFT and min(box[0] for box in after.values()) >= SAFE_LEFT, decisions
    assert not any(_boxes_touch(box, text) for box in after.values()), (text, after)
    # Con un texto en cada borde, queda libre de la cara aunque pise uno, y se avisa (no se deja tapando la cara)
    report = PixelProp(0.0, TEST_FACE_SECONDS, "report", (740, 650), 7)
    left_word = pin(WordBlock(build_stack([[WordSpec("NO", 0.0)]], size=110), anchor=(200, 600), end=TEST_FACE_SECONDS),
                    left=SAFE_LEFT, top=600)
    right_word = pin(WordBlock(build_stack([[WordSpec("SÍ", 0.0)]], size=110), anchor=(800, 600), end=TEST_FACE_SECONDS),
                     right=UPPER_RIGHT, top=600)
    plan = _face_plan([report, left_word, right_word])
    decisions, messages = _keep_off_face(plan)
    faces, after = _faces_and_boxes(plan, report)
    assert len(messages) == 1 and "pisa un texto" in messages[0] and decisions[0].warning == messages[0], messages
    assert not any(_boxes_touch(after[frame], faces[frame]) for frame in after), "libre de la cara"


def test_the_render_measures_a_far_face_and_keeps_a_pixel_prop_off_it_before_drawing():
    """With real footage (a test face recorded from afar) and measured eyes: the render measures the distance between
    the eyes (the face box of every frame uses it), says so and moves the report that covered it."""
    import frame_composer
    import render
    import tracking
    from prop_overlays import PixelProp
    from scenes import FACE_HALF_WIDTH_EYE_SPANS
    with tempfile.TemporaryDirectory() as folder, _cache_in(folder):
        still = os.path.join(folder, "cara.png")
        Image.fromarray(_raw_face_frame(SMALL_EYE_SPAN, seed=3)).save(still)
        video = os.path.join(folder, "crudo_cut.mp4")
        subprocess.run([FFMPEG, "-v", "error", "-y", "-loop", "1", "-i", still, "-f", "lavfi", "-i",
                        f"sine=frequency={RAW_TONE_HZ}:duration={TEST_FACE_SECONDS}", "-map", "0:v", "-map", "1:a",
                        "-r", str(FRAMES_PER_SECOND), "-t", str(TEST_FACE_SECONDS), "-c:v", "libx264", "-preset",
                        "ultrafast", "-crf", "16", "-pix_fmt", "yuv420p", "-c:a", "aac", video],
                       check=True, capture_output=True)
        eyes = companion_path(video, EYES_SUFFIX)
        frame_count = int(TEST_FACE_SECONDS * FRAMES_PER_SECOND)
        tracking.write_eye_track(eyes, [TEST_EYES_SOURCE] * frame_count, FRAMES_PER_SECOND, "prueba")
        report = PixelProp(0.0, TEST_FACE_SECONDS, "report", (740, 650), 7)
        plan = _face_plan([report], video_path=video, eye_track_path=eyes)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            frame_count, eye_track = render._prepare(plan)
        job = frame_composer.segment_job(plan, eye_track, 0, 1)
        context = frame_composer.source_still(video, 0, job.eye_centers[0], job.eye_span)
        face = plan.scenes[0].face_box(context)
    assert abs(plan.eye_span_in_use - SMALL_EYE_SPAN) <= 0.08 * SMALL_EYE_SPAN, (plan.eye_span_in_use, output.getvalue())
    assert context.eye_span == plan.eye_span_in_use, "cada cuadro usa la distancia medida"
    assert abs((face[2] - face[0]) - 2 * FACE_HALF_WIDTH_EYE_SPANS * plan.eye_span_in_use * TEST_FACE_ZOOM) < 0.01
    assert "sale chica" in output.getvalue() and "lo corro" in output.getvalue(), output.getvalue()
    assert report.center[0] > 740, report.center


STAGE_SECONDS = 3.0
STAGE_REPORT_PATH = ((0.0, (300, 900)), (1.0, (300, 900)), (2.0, (780, 700)))
STAGE_PIXEL = 8


def _stage_scene():
    from pixel_stage import ROBOT, PixelStageScene, StageActor
    report = StageActor("report", STAGE_REPORT_PATH, appear=0.2, leave=2.4, pixel_size=STAGE_PIXEL, bob=False)
    robot = StageActor(ROBOT, ((0.0, (540, 1200)),), appear=0.5, height=300, bob=False)
    return PixelStageScene(0.0, STAGE_SECONDS, [report, robot]), report, robot


def test_the_pixel_stage_moves_each_actor_along_its_path_in_whole_pixels():
    """Escena pixel a pantalla completa (regla de Guido del 27/11/2026: una animación que explique cada frase, también
    sin la cara): cada actor aparece en su momento, sigue su recorrido (quieto hasta 1 s, después hasta (780, 700), con
    un resorte que llega antes de los 2 s) y se va; siempre en píxeles enteros de su dibujo, así no se deforma."""
    from pixel_stage import POP_SECONDS
    scene, report, robot = _stage_scene()
    assert scene._sprite(report, 0.1) is None, "antes de aparecer no se ve"
    still, moving, arrived = scene._sprite(report, 0.9), scene._sprite(report, 1.25), scene._sprite(report, 2.2)
    for image, left, top in (still, moving, arrived):
        assert left % STAGE_PIXEL == 0 and top % STAGE_PIXEL == 0, (left, top)
        assert image.width % STAGE_PIXEL == 0 and image.height % STAGE_PIXEL == 0, image.size
    centers = [(left + image.width / 2, top + image.height / 2) for image, left, top in (still, moving, arrived)]
    assert abs(centers[0][0] - 300) <= STAGE_PIXEL and abs(centers[2][0] - 780) <= STAGE_PIXEL, centers
    assert centers[0][0] < centers[1][0] < centers[2][0] and centers[0][1] > centers[1][1] > centers[2][1], centers
    assert scene._sprite(report, 2.4 + POP_SECONDS + 0.01) is None, "después de irse no se ve"
    assert scene._sprite(robot, 1.0) is not None and scene._sprite(robot, 0.4) is None


def test_the_pixel_stage_paints_its_actors_and_lays_out_their_ink():
    """Lo que se pinta es lo que va al layout: la caja de cada actor coincide con la tinta que cambia contra el fondo
    (a un píxel del dibujo, por la sombra dura), y la escena no muestra a la persona."""
    scene, report, robot = _stage_scene()
    background = np.asarray(scene.render(FrameContext(0.05, None, None, None))).astype(np.int16)
    frame = np.asarray(scene.render(FrameContext(0.9, None, None, None))).astype(np.int16)
    parts = scene.layout_parts(0.9)
    assert [part.label for part in parts] == ["objeto pixel «report» de la escena pixel", "robotito de la escena pixel"]
    changed = np.abs(frame - background).max(axis=2) > 30
    for part in parts:
        x0, y0, x1, y1 = part.box
        inside = changed[y0:y1, x0:x1]
        rows, columns = np.nonzero(inside)
        assert len(rows), part
        assert columns.min() <= STAGE_PIXEL and rows.min() <= STAGE_PIXEL, (part, columns.min(), rows.min())
        assert inside.shape[1] - 1 - columns.max() <= STAGE_PIXEL * 2 and inside.shape[0] - 1 - rows.max() <= STAGE_PIXEL * 2
    outside = changed.copy()
    for part in parts:
        x0, y0, x1, y1 = part.box
        outside[max(0, y0 - STAGE_PIXEL):y1 + STAGE_PIXEL * 2, max(0, x0 - STAGE_PIXEL):x1 + STAGE_PIXEL * 2] = False
    assert not outside.any(), "no se pinta nada fuera de los actores"
    assert scene.face_box(None) is None and scene.eye_point(None) is None


def test_the_pixel_stage_warns_before_drawing_an_actor_under_instagram():
    """Un actor debajo de la columna de íconos de Instagram se avisa antes de dibujar, como en las demás escenas."""
    from pixel_stage import PixelStageScene, StageActor
    under_icons = PixelStageScene(0.0, 1.0, [StageActor("report", ((0.0, (930, 1300)),), appear=0.0, bob=False)])
    safe = PixelStageScene(0.0, 1.0, [StageActor("report", ((0.0, (540, 900)),), appear=0.0, bob=False)])
    frames = FRAMES_PER_SECOND
    warned = safe_layout.warn_about_scenes([under_icons], frames, scene_at, report=lambda message: None)
    assert warned and "«report»" in warned[0] and "íconos" in warned[0], warned
    assert safe_layout.warn_about_scenes([safe], frames, scene_at, report=lambda message: None) == []


def test_the_pixel_stage_refuses_unknown_props_and_paths_out_of_order():
    from pixel_stage import StageActor
    for broken in (lambda: StageActor("no_existe", ((0.0, (0, 0)),), appear=0.0),
                   lambda: StageActor("report", ((1.0, (0, 0)), (0.5, (10, 10))), appear=0.0),
                   lambda: StageActor("report", (), appear=0.0)):
        try:
            broken()
            raise AssertionError("tenía que fallar")
        except ValueError as error:
            assert "StageActor" in str(error) or "pixel_props" in str(error), error


def test_the_system_scene_keeps_its_background():
    """La escena «sistema» usa el fondo compartido de las escenas pixel: el mismo degradé con la grilla de puntos de
    siempre (un píxel de grilla cada GRID_STEP_CELLS píxeles del dibujo)."""
    from pixel_stage import GRID_DOT, GRID_STEP_CELLS, pixel_grid_background
    from system_scene import SystemNode, SystemScene
    scene = SystemScene(0.0, 1.0, (540, 900), [SystemNode(5.0, "book", (250, 500))], pixel_size=6)
    background = np.asarray(scene.background)
    assert np.array_equal(background, np.asarray(pixel_grid_background(6)))
    step = GRID_STEP_CELLS * 6
    assert tuple(background[step // 2, step // 2]) == GRID_DOT and tuple(background[step // 2 + 5, step // 2 + 5]) == GRID_DOT
    assert tuple(background[step // 2 + 6, step // 2]) != GRID_DOT


def test_copying_a_joined_manifest_preserves_the_original_piece_locations():
    import render
    with tempfile.TemporaryDirectory() as folder:
        versions = os.path.join(folder, "versions")
        os.mkdir(versions)
        joined = os.path.join(folder, "joined.mp4")
        target = os.path.join(versions, "edited.mp4")
        piece = {"video": "pieces/hook.mp4", "lista": "pieces/hook.cuts.json", "editorial": True}
        with open(os.path.join(folder, "joined.cuts.json"), "w", encoding="utf-8") as cuts_file:
            json.dump({"sin_cortes_verificables": "Prueba de unión", "piezas_unidas": [piece]}, cuts_file)
        render._copy_cuts_manifest(joined, target)
        with open(os.path.join(versions, "edited.cuts.json"), encoding="utf-8") as cuts_file:
            moved = json.load(cuts_file)["piezas_unidas"][0]
        assert moved == dict(piece, video="../pieces/hook.mp4", lista="../pieces/hook.cuts.json"), (
            "ERROR: al copiar la lista se perdieron las rutas de las piezas. POR QUÉ: no se encuentran los informes. "
            "CÓMO: reescribí video y lista en verification/reel_contracts.py.")


def test_map_pan_is_camera_motion_in_serial_and_parallel_renders():
    import render
    from scenes import MapScene, TalkingScene
    with tempfile.TemporaryDirectory() as folder, _cache_in(folder):
        source = os.path.join(folder, "raw.mp4")
        _synthetic_raw_video(source, SHORT_VIDEO_SECONDS)
        fixed = FramingTimeline([(0.0, Framing(1.0, *FACE_SOURCE_POINT, push_per_second=0))])
        recorded = {}
        previous = os.environ.get(render.RENDER_WORKERS_VARIABLE)
        try:
            for workers, distance in ((1, 150), (2, 150), (1, 0)):
                os.environ[render.RENDER_WORKERS_VARIABLE] = str(workers)
                scene = MapScene(0.4, SHORT_VIDEO_SECONDS, (1300, 1920), 4, [], [(0.4, 0, 0), (0.9, distance, 0)],
                                 [(100, 100)], [])
                name = os.path.join(folder, f"map-{workers}-{distance}")
                plan = render.ReelPlan(video_path=source, output_path=name + ".mp4",
                                       scenes=[TalkingScene(0.0, 0.4, fixed), scene], text_blocks=[],
                                       framing_timeline=fixed, eye_tracking_start=(0.0, FACE_SOURCE_POINT),
                                       defocus_intro=False)
                render.render(plan)
                with open(name + ".layout.json", encoding="utf-8") as layout_file:
                    recorded[workers, distance] = json.load(layout_file)["camera_motion"]
        finally:
            if previous is None:
                os.environ.pop(render.RENDER_WORKERS_VARIABLE, None)
            else:
                os.environ[render.RENDER_WORKERS_VARIABLE] = previous
        assert recorded == {(1, 150): True, (2, 150): True, (1, 0): False}, (
            f"ERROR: paneo registrado como {recorded}. POR QUÉ: la cámara puede moverse solo sobre el mapa. "
            "CÓMO: registrá el recorte de MapScene en styles/kinetic/scenes.py.")


def run_all():
    tests = [(name, function) for name, function in sorted(globals().items()) if name.startswith("test_") and callable(function)]
    failures = 0
    for name, function in tests:
        try:
            function()
            print(f"  ✔ {name}")
        except Exception:
            failures += 1
            print(f"  ✘ {name}\n{traceback.format_exc()}")
    print(f"{len(tests) - failures}/{len(tests)} pruebas pasaron")
    return failures


if __name__ == "__main__":
    sys.exit(1 if run_all() else 0)
