"""Pruebas de comportamiento del motor kinético (encuadre, textos animados, transiciones, máscara y sonido).

Correr con el Python del kit (no necesita pytest):  python Estilos/estilo_kinetico/tests/test_estilo_kinetico.py
Si pytest está instalado, también las encuentra:     python -m pytest Estilos/estilo_kinetico/tests
"""
import os
import sys
import traceback

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from constants import BLOCK_EXIT_SECONDS, CANVAS_SIZE, FACE_SOURCE_POINT, WHITE, WORD_SPACE_EM, YELLOW  # noqa: E402
from effects import LightLeak, Pixelate  # noqa: E402
from framing import Framing, FramingTimeline, apply_framing, coverage_zoom, map_point  # noqa: E402
from segmentation import person_mask  # noqa: E402
from sound import SoundEvent, click, impact, whoosh  # noqa: E402
from text_layers import (BEHIND_LAYER, FRONT_LAYER, TitleLine, WordBlock, WordSpec, build_karaoke,  # noqa: E402
                         build_stack, build_title)

PIXEL_TOLERANCE = 2
FLOAT_TOLERANCE = 1e-6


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


def test_light_leak_peaks_at_its_time_and_disappears_away_from_it():
    leak = LightLeak(5.0)
    assert abs(leak.intensity(5.0) - 1.0) < FLOAT_TOLERANCE
    assert leak.intensity(4.0) == 0.0 and leak.intensity(6.0) == 0.0
    assert leak.intensity(4.95) < leak.intensity(4.99)
    frame = np.full((CANVAS_SIZE[1], CANVAS_SIZE[0], 3), 60, np.uint8)
    assert leak.apply(frame, 5.0).mean() > frame.mean() + 80
    assert leak.apply(frame, 7.0) is frame


def test_pixelate_only_acts_near_its_peak():
    gradient = np.tile(np.arange(CANVAS_SIZE[0], dtype=np.uint8)[None, :, None], (CANVAS_SIZE[1], 1, 3))
    pixelate = Pixelate(2.0)
    assert pixelate.apply(gradient, 3.0) is gradient
    assert len(np.unique(pixelate.apply(gradient, 2.0)[0, :, 0])) < len(np.unique(gradient[0, :, 0]))


def test_person_mask_separates_a_saturated_person_from_a_grey_wall():
    analysis = np.full((960, 540, 3), 120, np.uint8)
    analysis[260:960, 170:370] = (200, 40, 40)
    analysis[150:260, 190:350] = (60, 45, 35)
    mask = np.asarray(person_mask(analysis, (540, 600)), dtype=np.float32) / 255
    assert mask[1400, 540] > 0.9
    assert mask[400, 540] > 0.9
    assert mask[400, 100] < 0.1 and mask[1400, 1000] < 0.1


def test_synthesized_sounds_are_stereo_and_bounded():
    for sound in (whoosh(), impact(), click()):
        assert sound.ndim == 2 and sound.shape[1] == 2
        assert np.isfinite(sound).all() and np.abs(sound).max() <= 1.5


def test_sound_event_uses_default_gain_and_rejects_unknown_kinds():
    assert SoundEvent(1.0, "whoosh").gain_db < 0
    assert _raises(ValueError, SoundEvent, 1.0, "explosion")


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
