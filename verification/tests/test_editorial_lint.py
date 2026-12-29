"""Tests for the kinetic reel editorial linter (verification/editorial_lint/ and lint_reel.py).

Run with the kit Python (no pytest needed):  python verification/tests/test_editorial_lint.py
The example reels are built from the real measurements of the ones in "3 Edited" (a poor reel like reel_v6 from
Multitas-descargo and a rich one like IMG_5167 reel_v2). All MP4s are generated in temporary folders.
"""
import json
import os
import subprocess
import sys
import tempfile
import traceback
from dataclasses import replace
from pathlib import Path

import numpy as np

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from editorial_lint import REGISTRY, check_editorial_lint, lint_reel  # noqa: E402
from editorial_lint.context import parse_exceptions  # noqa: E402
from editorial_lint.model import LintContext  # noqa: E402
from editorial_lint.runner import lint_context  # noqa: E402
from editorial_lint.constants import PIXELATE_ANALYSIS_SIZE  # noqa: E402
from editorial_lint.breath_measure import measure_kept_breaths  # noqa: E402
from editorial_lint.video_measure import (edge_energy_per_frame, measure_pixelates,  # noqa: E402
                                          measure_rests, pixelate_times_from_energy)
from layout_checks import Element  # noqa: E402
from lint_reel import main as lint_main  # noqa: E402
from editorial_lint.measures import illustrations_of  # noqa: E402
from reel_contracts import (COMMENT_LABEL_PREFIX, KIND_FACE, KIND_GRAPHIC, KIND_TEXT, SOUND_EFFECT_TIME_KEY,  # noqa: E402
                            LAYOUT_SCHEMA, LAYOUT_SUFFIX, SOUND_EFFECTS_KEY, SOUND_SCHEMA, SOUND_SPEECH_OVERLAPS_KEY,
                            SOUND_SUFFIX, VIDEO_DIGEST, WORDS_SUFFIX, companion_path, video_digest)
from results import explained  # noqa: E402
from results import ERROR, INFO, WARNING  # noqa: E402
from thresholds import FFMPEG  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

FPS = 25
FRAME_SIZE = (1080, 1920)
POOR_SECONDS = 22.8
RICH_SECONDS = 41.5
ALL_RULE_IDS = {"graphics.drift", "graphics.stretched-edge", "camera.presenter", "graphics.hold", "text.reading", "graphics.repeated-background", "text.kinetic-emphasis", "kinetic.direction", "story.audience", "rhythm.phrase-continuity", "rhythm.bare-stretch", "graphics.too-small",
                "graphics.no-full-screen-scene", "camera.few-zoom-levels", "text.no-highlight-word",
                "text.few-highlights", "text.covers-eyes", "sound.no-strong-accent", "sound.breath-kept", "sound.burst", "transitions.no-pixelate", "hook.weak-first-seconds",
                "rhythm.no-rest", "text.two-at-once", "sound.too-many", "sound.speech-overlap", "sound.masked-meaning", "story.channel-overlap"}


def _frames(start, end):
    return range(round(start * FPS), round(end * FPS))


def _face(duration, shots):
    """The face with one width per shot: shots = [(from, to, width)]."""
    boxes = {}
    for start, end, width in shots:
        for frame in _frames(start, min(end, duration)):
            boxes[frame] = (540 - width // 2, 600, 540 + width // 2, 600 + width)
    return Element("face", KIND_FACE, "cara", boxes)


def _word(index, start, label="palabra", accent=False, weight="bold", height=90, seconds=0.5):
    boxes = {frame: (160, 1200, 460, 1200 + height) for frame in _frames(start, start + seconds)}
    return Element(f"text-{index:04d}-01", KIND_TEXT, label, boxes, accent=accent, weight=weight)


def _illustration(name, start, end, width, height, label="objeto"):
    boxes = {frame: (100, 600, 100 + width, 600 + height) for frame in _frames(start, end)}
    return Element(name, KIND_GRAPHIC, label, boxes)


def _stroke(index, start):
    boxes = {frame: (230, 1401, 370, 1412) for frame in _frames(start, start + 0.2)}
    return Element(f"accent-{index:04d}", KIND_GRAPHIC, "trazo de énfasis", boxes)


def _sound(levels, gap=2.0):
    return {"schema": SOUND_SCHEMA, SOUND_SPEECH_OVERLAPS_KEY: [], "effects": [{"time": 0.3 + index * gap, "kind": "click", "family": "interface",
                                                          "level": level, "above_voice_db": -12.0}
                                                         for index, level in enumerate(levels)]}


def poor_context(**changes):
    """A reel like reel_v6: face with subtitles, 4 emphasis strokes, 8 colored words, subtle effects, no pixelate."""
    words = [_word(index, 0.4 + index * 0.26, accent=index % 11 == 0, weight="heavy" if index < 2 else "bold")
             for index in range(87)]
    shots = [(0, 3.4, 245), (3.4, 9.1, 360), (9.1, 13.7, 245), (13.7, 16.4, 360), (16.4, 20.3, 245), (20.3, 23, 360)]
    elements = tuple([_face(POOR_SECONDS, shots)] + words + [_stroke(index, 0.4 + index * 6) for index in range(4)])
    context = LintContext(POOR_SECONDS, FPS, FRAME_SIZE, elements, _sound(["subtle"] * 9), [])
    return replace(context, **changes)


def rich_context(**changes):
    """A reel like IMG_5167 reel_v2: objects of 300 to 370 px every few seconds, 14 % scenes, three zoom levels,
    29 colored words, strong sounds and pixelates."""
    words = [_word(index, 0.2 + index * 0.33, accent=index % 4 == 0, weight="heavy" if index < 2 else "bold")
             for index in range(125)]
    shots = [(0, 3.2, 370), (3.2, 13.7, 430), (13.7, 23.5, 380), (23.5, 30, 550), (30, 42, 400)]
    props = [_illustration(f"pixel-prop-{index:04d}", 1.5 + index * 3.6, 3.6 + index * 3.6, 300, 336)
             for index in range(11)]
    scene_actors = [_illustration("pixel-stage-scene-01770-actor-1", 17.7, 22.1, 576, 504),
                    _illustration("pixel-stage-scene-01770-actor-2", 17.7, 20.1, 140, 280)]
    elements = tuple([_face(RICH_SECONDS, shots)] + words + props + scene_actors)
    sound = _sound(["subtle", "medium", "strong", "medium", "subtle", "strong"] * 3)
    sound["effects"][2]["time"] = 1.2
    context = LintContext(RICH_SECONDS, FPS, FRAME_SIZE, elements, sound, [0.9, 7.2, 9.4, 17.7, 29.8])
    return replace(context, **changes)


def _found(context):
    return {finding.rule_id: finding.severity for finding in lint_context(context)}


def test_every_rule_has_a_stable_documented_id_and_the_set_is_the_agreed_one():
    assert {registered.id for registered in REGISTRY} == ALL_RULE_IDS
    for registered in REGISTRY:
        family, _, name = registered.id.partition(".")
        assert family and name and registered.summary, registered.id


def test_a_poor_reel_like_reel_v6_fails_with_the_expected_rules():
    found = _found(poor_context())
    assert found["graphics.no-full-screen-scene"] == ERROR
    assert found["rhythm.bare-stretch"] == ERROR
    for warned in ("camera.few-zoom-levels", "text.few-highlights", "sound.no-strong-accent", "transitions.no-pixelate",
                   "hook.weak-first-seconds"):
        assert found[warned] == WARNING, (warned, found)


def test_local_overlap_requests_a_listen_at_the_word_and_ignores_unused_tail():
    sound = rich_context().sound
    sound["speech_overlaps"] = [{"time": 2.42, "effects_above_speech_db": 1.3},
                                {"time": RICH_SECONDS + .1, "effects_above_speech_db": 3.5}]
    [finding] = lint_context(rich_context(sound=sound))
    assert finding.rule_id == "sound.speech-overlap" and finding.severity == WARNING
    assert len(finding.seconds) == 1
    start, end = finding.seconds[0]
    assert 0 <= start < 2.42 < end <= 2.5
    assert "+1.3 dB" in finding.message
    sound["speech_overlaps"] = []
    assert not lint_context(rich_context(sound=sound))


def test_a_rich_reel_like_img_5167_passes_without_findings():
    findings = lint_context(rich_context())
    assert findings == [], [(finding.rule_id, finding.message) for finding in findings]


def test_small_icons_are_an_error_when_most_are_small_and_a_warning_when_few_are():
    rich = rich_context()
    big_only = tuple(element for element in rich.elements if element.kind != KIND_GRAPHIC)
    scene = _illustration("pixel-stage-scene-1-actor-1", 17.7, 22.1, 576, 504)
    small = tuple(_illustration(f"floating-icon-{index:04d}", 1.5 + index * 3.6, 3.6 + index * 3.6, 150, 209)
                  for index in range(10))
    mostly_small = replace(rich, elements=big_only + small + (scene,))          # 10 of 11 are small
    assert _found(mostly_small)["graphics.too-small"] == ERROR
    few = replace(rich, elements=rich.elements + (_illustration("floating-icon-0099", 40, 41, 150, 200),))
    assert _found(few)["graphics.too-small"] == WARNING                         # 1 of 14


def test_readable_action_next_to_the_speaker_can_replace_a_full_screen_scene():
    face = _face(POOR_SECONDS, [(0, POOR_SECONDS, 320)])
    # A hand-off near the left shoulder, with room to interpret it at phone scale.
    boxes = {frame: (60 + 4 * frame, 970, 310 + 4 * frame, 1250) for frame in _frames(0, 1)}
    prop = Element("turno", KIND_GRAPHIC, "turno", boxes)
    rule = "graphics.no-full-screen-scene"
    assert rule not in _found(poor_context(elements=(face, prop)))
    assert rule not in _found(poor_context(elements=(face, _illustration("escena", 0, 2, 540, 490))))
    for wrong in ((prop,), (replace(face, secondary_face_frames=frozenset(boxes)), prop),
                  (face, replace(prop, boxes={frame: box for frame, box in boxes.items() if frame < 4})),
                  (face, replace(prop, boxes={frame: boxes[0] for frame in boxes})),
                  (face, replace(prop, boxes={frame: (400 + 4 * frame, 610, 690 + 4 * frame, 895)
                                              for frame in boxes})),
                  (face, replace(prop, letters=True)), (face, replace(prop, kind=KIND_TEXT)),
                  (face, replace(prop, boxes={frame: (50 + 4 * frame, 920, 105 + 4 * frame, 990)
                                              for frame in boxes}))):
        assert _found(poor_context(elements=wrong))[rule] == ERROR


def test_the_actors_of_a_pixel_scene_count_as_one_big_illustration():
    context = rich_context()
    scene_only = replace(context, elements=tuple(element for element in context.elements
                                                 if element.kind != KIND_GRAPHIC or "stage-scene" in element.id))
    assert "graphics.no-full-screen-scene" not in _found(scene_only)
    assert "graphics.too-small" not in _found(scene_only)      # the 140x280 actor is not judged on its own


def test_a_stretch_without_graphics_is_a_warning_from_5_seconds_and_an_error_from_8():
    context = rich_context()
    no_scene = [element for element in context.elements if "stage-scene" not in element.id]
    props = {element.id: element for element in no_scene if element.id.startswith("pixel-prop-")}

    def without(*numbers):
        removed = {props[f"pixel-prop-{number:04d}"] for number in numbers}
        return replace(context, elements=tuple(element for element in no_scene if element not in removed), pixelate_times=[])

    assert "rhythm.bare-stretch" not in _found(without())          # props every 3.6 s: gaps of 1.5 s
    assert _found(without(4))["rhythm.bare-stretch"] == WARNING     # a 5.1 s gap
    assert _found(without(4, 5))["rhythm.bare-stretch"] == ERROR    # an 8.7 s gap


def test_a_pixelate_cuts_a_bare_stretch():
    context = poor_context()
    assert _found(context)["rhythm.bare-stretch"] == ERROR
    pixelated = replace(context, pixelate_times=[4.0, 8.0, 12.0, 16.0, 20.0])
    assert "rhythm.bare-stretch" not in _found(pixelated)
    assert "transitions.no-pixelate" not in _found(pixelated)


def test_sound_and_pixelation_cannot_substitute_for_the_visual_hook():
    context = poor_context()
    loud = replace(context, pixelate_times=[.58], sound=_sound(["strong", "medium", "strong"]))
    assert _found(loud)["hook.weak-first-seconds"] == WARNING


def test_a_moving_subject_can_introduce_the_story_without_a_title():
    context = rich_context()
    action = Element("pixel-prop-0001", KIND_GRAPHIC, "pelota",
                     {frame: (150, 450 + frame * 8, 500, 800 + frame * 8) for frame in range(35)})
    assert "hook.weak-first-seconds" not in _found(replace(context, elements=(action,), pixelate_times=[]))


def test_the_opening_needs_an_action_even_with_a_title():
    context = rich_context()
    quiet = replace(context, pixelate_times=[7.2], sound=_sound(["subtle"] * 6),
                    elements=tuple(element for element in context.elements if not element.id.startswith("pixel-prop-0000")))
    # the first illustration enters at 1.5 s: without it, and without a pixelate or strong sound, the opening stays static
    first_prop = [element for element in context.elements if element.id == "pixel-prop-0000"]
    assert first_prop
    assert _found(quiet)["hook.weak-first-seconds"] == WARNING
    assert "hook.weak-first-seconds" not in _found(context)


def test_an_answered_comment_opens_the_reel_as_text_but_is_never_an_illustration():
    context = rich_context()
    untitled = replace(context, elements=tuple(element for element in context.elements if element.kind != KIND_TEXT
                                               or min(element.boxes) >= 100))
    assert _found(untitled)["hook.weak-first-seconds"] == WARNING
    comment = Element("screen-comment-0002", KIND_GRAPHIC, COMMENT_LABEL_PREFIX + "¿Y cómo cobrás?",
                      {frame: (150, 225, 930, 420) for frame in range(0, 100)})
    commented = replace(untitled, elements=untitled.elements + (comment,))
    assert "hook.weak-first-seconds" not in _found(commented), explained(
        "el linter pide un título encima del comentario", "los dos usan el mismo lugar de la pantalla",
        "contá el comentario como texto de apertura en editorial_lint/rules/hook.py")
    assert comment.id not in {item.name for item in illustrations_of(commented.elements)}, explained(
        "el comentario cuenta como ilustración", "un reel sin gráficos pasaría el control",
        "excluilo en kinetic_delivery.is_illustration")


def test_the_opening_ignores_the_engine_blurred_start_as_an_angle_change():
    context = poor_context()
    face = [element for element in context.elements if element.kind == KIND_FACE][0]
    widths = {frame: (540 - 90, 0, 540 + 90, 180) for frame in range(0, 2)}
    widths.update({frame: (540 - 180, 0, 540 + 180, 360) for frame in range(2, 40)})
    opening = replace(context, elements=tuple(element for element in context.elements if element is not face)
                      + (Element("face", KIND_FACE, "cara", widths),))
    assert _found(opening)["hook.weak-first-seconds"] == WARNING        # the jump at 0.08 s is the engine's start


def test_pdf_confirmation_is_distinct_from_a_burst():
    sound = _sound(["subtle", "medium", "subtle", "subtle"])
    for effect, time in zip(sound["effects"], [18.1, 18.3, 18.42, 18.9]):
        effect["time"] = time
    assert _found(rich_context(sound=sound))["sound.burst"] == WARNING
    sound["effects"] = [sound["effects"][-1]]
    assert "sound.burst" not in _found(rich_context(sound=sound))
    assert "sound.no-strong-accent" not in _found(rich_context(sound=_sound(["medium", "subtle"])))


def test_burst_recognizes_an_enumeration_without_hiding_an_unrelated_cue():
    taps = [{"time": time, "kind": kind, "level": "subtle", "gesture": "lista"}
            for time, kind in ((19.78, "pop"), (20.25, "tick"), (20.66, "click"))]
    context = rich_context(sound={"effects": taps})
    assert "sound.burst" not in _found(context)
    for change in ({"gesture": ""}, {"level": "medium"}, {"time": 20.23}):
        assert "sound.burst" in _found(replace(context, sound={"effects": [*taps[:2], {**taps[2], **change}]}))
    interleaved = [*taps, {"time": 20.3, "kind": "tick", "level": "subtle"}]
    assert _found(replace(context, sound={"effects": interleaved}))["sound.burst"] == WARNING


def test_no_strong_sound_matters_only_in_long_reels():
    short = poor_context(duration=12.0, sound=_sound(["subtle"] * 4))
    assert "sound.no-strong-accent" not in _found(short)
    assert _found(poor_context())["sound.no-strong-accent"] == WARNING


def test_a_front_text_across_the_eyes_is_an_error_with_seconds_and_a_fix():
    """Guido (15/12/2026): «hay una parte del texto que me tapa la cara». Thin lines over the eyes: the face is 420 px
    wide and its eyes sit 0.36 of its height from the top."""
    face = Element("face", KIND_FACE, "cara", {frame: (330, 600, 750, 1020) for frame in _frames(2, 5)})
    on_eyes = Element("text-0001-01", KIND_TEXT, "descargo", {frame: (130, 740, 850, 790) for frame in _frames(2, 4)},
                      weight="bold")
    below = Element("text-0002-01", KIND_TEXT, "abajo", {frame: (130, 1100, 850, 1150) for frame in _frames(2, 4)})
    behind = Element("text-0003-01", KIND_TEXT, "detras", {frame: (130, 740, 850, 790) for frame in _frames(2, 4)},
                     behind_person=True)
    base = rich_context()
    clean = [finding for finding in lint_context(replace(base, elements=(face, below, behind)))
             if finding.rule_id == "text.covers-eyes"]
    caught = [finding for finding in lint_context(replace(base, elements=(face, on_eyes)))
              if finding.rule_id == "text.covers-eyes"]
    assert clean == [] and len(caught) == 1 and caught[0].severity == ERROR, (clean, caught)
    assert "descargo" in caught[0].message and "2.00" in caught[0].message and "detrás de la persona" in caught[0].fix


def test_a_reel_without_any_colored_word_is_an_error():
    context = poor_context()
    plain = replace(context, elements=tuple(replace(element, accent=False) for element in context.elements))
    assert _found(plain)["text.no-highlight-word"] == ERROR


def test_a_word_drawn_only_on_top_of_an_unmasked_scene_still_counts():
    """A colored title over a pixel stage only exists as an on-top copy (unmasked_of points to a behind version that
    was never drawn): it is a real word, not a duplicate."""
    context = poor_context()
    plain = tuple(replace(element, accent=False) for element in context.elements)
    title = _word(9001, 10.0, label="LISTO", accent=True)
    only_on_top = replace(context, elements=plain + (replace(title, unmasked_of="text-9001-behind-01"),))
    assert "text.no-highlight-word" not in _found(only_on_top)
    behind = replace(title, id="text-9001-behind-01", accent=False)
    duplicated = replace(context, elements=plain + (behind, replace(title, unmasked_of=behind.id)))
    assert _found(duplicated)["text.no-highlight-word"] == ERROR


def test_a_project_exception_with_a_reason_turns_a_finding_into_information():
    context = poor_context(exceptions=parse_exceptions([("excepcion", "transitions.no-pixelate | el cliente no quiere pixelados"),
                                                        ("excepcion", "sound.no-strong-accent")]))
    found = _found(context)
    assert found["transitions.no-pixelate"] == INFO
    assert found["sound.no-strong-accent"] == WARNING                 # without a reason it does not count
    message = [finding.message for finding in lint_context(context) if finding.rule_id == "transitions.no-pixelate"][0]
    assert "el cliente no quiere pixelados" in message


def test_the_missing_layer_exception_covers_only_the_rules_of_a_layer_that_is_not_there():
    accepted = parse_exceptions([("excepcion", "layers.missing | sin dibujos, para que se entienda")])
    asks_for_graphics = ("graphics.no-full-screen-scene", "rhythm.bare-stretch")
    for context in (poor_context(exceptions=accepted), graphics_context(exceptions=accepted)):
        found = _found(context)
        assert all(found[rule_id] == INFO for rule_id in asks_for_graphics), found
    assert _found(poor_context(exceptions=accepted))["sound.no-strong-accent"] == WARNING        # there are sounds
    assert _found(poor_context(exceptions=accepted, sound=_sound([])))["sound.no-strong-accent"] == INFO
    assert _found(poor_context(exceptions=accepted))["camera.few-zoom-levels"] == WARNING        # the camera moves
    still = _found(poor_context(exceptions=accepted, camera_moves=False))
    assert still["camera.few-zoom-levels"] == INFO and still["transitions.no-pixelate"] == INFO, still
    small = poor_context(exceptions=accepted)
    small = replace(small, elements=small.elements + (_illustration("pixel-prop-0001", 1, 3, 100, 100),))
    found = _found(small)
    assert all(found[rule_id] == ERROR for rule_id in (*asks_for_graphics, "graphics.too-small")), found


def test_the_linter_reads_from_the_files_that_the_graphics_were_left_out():
    with tempfile.TemporaryDirectory() as folder:
        reel = _write_reel_files(folder, poor_context())
        for line, severity in (("", ERROR), ("excepcion: layers.missing | sin dibujos, para que se entienda\n", INFO)):
            with open(os.path.join(folder, "project.txt"), "w", encoding="utf-8") as project_file:
                project_file.write("estilo: kinetic\n" + line)
            found = {finding.rule_id: finding.severity for finding in lint_reel(reel, measure_video=False)}
            assert found["graphics.no-full-screen-scene"] == found["rhythm.bare-stretch"] == severity, found


def _noise_video(path, pixelated_frames, count=75):
    """A textured video (like a face with a background) where certain frames are pixelated in large blocks."""
    width, height = 540, 960
    rng = np.random.default_rng(7)
    base = rng.integers(0, 255, (height // 6, width // 6), np.uint8).repeat(6, 0).repeat(6, 1)
    process = subprocess.Popen([FFMPEG, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{width}x{height}",
                                "-r", str(FPS), "-i", "-", "-pix_fmt", "yuv420p", "-crf", "12", path], stdin=subprocess.PIPE)
    for index in range(count):
        frame = np.roll(base, index, axis=1)
        if index in pixelated_frames:
            block = 60
            frame = frame[:height // block * block, :width // block * block]
            frame = frame.reshape(height // block, block, width // block, block).mean(axis=(1, 3)).astype(np.uint8)
            frame = np.pad(frame.repeat(block, 0).repeat(block, 1), ((0, height - frame.shape[0] * block),
                                                                      (0, width - frame.shape[1] * block)), mode="edge")
        process.stdin.write(frame.tobytes())
    process.stdin.close()
    assert process.wait() == 0


def test_extended_edges_on_a_moving_object_are_distinguished_from_a_natural_exit():
    from editorial_lint.context import load_context
    from reel_contracts import LAYOUT_BLENDER_KEY

    with tempfile.TemporaryDirectory() as folder:
        reel = os.path.join(folder, "reel.mp4")
        # Each frame has a moving light against a dim background. Only a stretched strip
        # copies the same moving gradient to the outer edge. The last two frames are a brief wipe.
        rows, columns = np.indices((480, 270))
        frames = []
        for index in range(32):
            distance = rows - (80 + index * 9)
            image = 15 + 186 * np.exp(-((distance + (columns - 270) * .8) / 22) ** 2)
            if index < 7 or 10 <= index <= 17 or index >= 30:
                image[:, -12:] = 15 + 186 * np.exp(-(distance[:, -12:] / 22) ** 2)
            frames.append(image.astype(np.uint8))
        subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray",
                        "-s", "270x480", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "12", reel],
                       input=np.asarray(frames).tobytes(), check=True)
        _write_reel_files(folder, rich_context())
        layout_path = Path(companion_path(reel, LAYOUT_SUFFIX))
        layout = json.loads(layout_path.read_text(encoding="utf8"))
        layout[LAYOUT_BLENDER_KEY] = {"plano": list(range(7, 26))}
        layout_path.write_text(json.dumps(layout), encoding="utf8")
        result = load_context(reel)
        findings = [issue for issue in lint_context(result) if issue.rule_id == "graphics.stretched-edge"]
        assert len(findings) == 1 and findings[0].severity == WARNING
        assert findings[0].seconds == ((11 / FPS, 18 / FPS),)
        assert "graphics.stretched-edge" not in _found(load_context(reel, measure_video=False))


def test_the_pixelate_is_measured_in_the_image_and_a_plain_video_has_none():
    with tempfile.TemporaryDirectory() as folder:
        pixelated, plain = os.path.join(folder, "pixelated.mp4"), os.path.join(folder, "plain.mp4")
        _noise_video(pixelated, {38, 39, 40})
        _noise_video(plain, set())
        times = measure_pixelates(pixelated, FPS)
        assert len(times) == 1 and abs(times[0] - 39 / FPS) <= 0.1, times
        assert measure_pixelates(plain, FPS) == []
        assert measure_pixelates(os.path.join(folder, "missing.mp4"), FPS) is None


def test_streamed_edge_energy_matches_the_in_memory_reference():
    width, height = PIXELATE_ANALYSIS_SIZE
    with tempfile.TemporaryDirectory() as folder:
        video = os.path.join(folder, "short.mp4")
        _noise_video(video, {10, 11}, count=30)
        raw = subprocess.run([FFMPEG, "-v", "error", "-i", video, "-vf", f"scale={width}:{height}:flags=area,format=gray",
                              "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
        count = len(raw) // (width * height)
        frames = np.frombuffer(raw[:count * width * height], np.uint8).reshape(count, height, width).astype(np.float32)
        reference = np.abs(np.diff(frames, axis=2)).mean(axis=(1, 2))
        streamed = edge_energy_per_frame(video)
        assert streamed is not None and len(streamed) == count == 30
        assert np.allclose(streamed, reference, rtol=1e-4), (streamed, reference)
        assert edge_energy_per_frame(os.path.join(folder, "missing.mp4")) is None


def test_a_scene_change_that_does_not_come_back_is_not_a_pixelate():
    energy = np.array([10.0] * 30 + [2.0] * 30)
    assert pixelate_times_from_energy(energy, FPS) == []


# ── Motion graphics: nobody on camera (23/12/2026) ──
CAMERA_MINIMUMS = {"camera.few-zoom-levels", "transitions.no-pixelate", "text.few-highlights"}
SATURATION_RULES = {"rhythm.no-rest", "text.two-at-once", "sound.too-many"}


def graphics_context(**changes):
    """The poor reel without its face: 23 s of kinetic text with few colored words, no zoom and no pixelate."""
    poor = poor_context()
    elements = tuple(element for element in poor.elements if element.kind != KIND_FACE)
    context = replace(poor, elements=elements, motion_graphics=True, pixelate_times=[], rests=[(8.0, 9.2), (17.0, 18.0)])
    return replace(context, **changes)


def _solid_video(path, moving_until, seconds):
    """A dark video with a square that moves until `moving_until` and then stays still."""
    width, height = 270, 480
    process = subprocess.Popen([FFMPEG, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{width}x{height}",
                                "-r", str(FPS), "-i", "-", "-pix_fmt", "yuv420p", "-crf", "12", path], stdin=subprocess.PIPE)
    for index in range(round(seconds * FPS)):
        frame = np.full((height, width), 20, np.uint8)
        top = min(index, round(moving_until * FPS)) * 11 % (height - 120)
        frame[top:top + 120, 70:190] = 230
        process.stdin.write(frame.tobytes())
    process.stdin.close()
    assert process.wait() == 0


def test_motion_graphics_skip_the_minimums_made_for_a_person_on_camera():
    assert CAMERA_MINIMUMS <= set(_found(poor_context()))
    assert not CAMERA_MINIMUMS & set(_found(graphics_context()))


def test_the_saturation_rules_never_judge_a_reel_with_a_person():
    crowded = poor_context(sound=_sound(["subtle"] * 60), rests=[])
    assert not SATURATION_RULES & set(_found(crowded))


def test_a_long_stretch_without_a_rest_is_a_warning_and_one_rest_per_idea_passes():
    assert "rhythm.no-rest" not in _found(graphics_context())
    assert _found(graphics_context(rests=[]))["rhythm.no-rest"] == WARNING
    assert _found(graphics_context(rests=[(1.0, 2.0)]))["rhythm.no-rest"] == WARNING      # 20 s without another one
    assert _found(graphics_context(rests=None))["rhythm.no-rest"] == INFO                 # not measured is not a pass


def test_the_rests_are_measured_in_the_image():
    with tempfile.TemporaryDirectory() as folder:
        video = os.path.join(folder, "piece.mp4")
        _solid_video(video, moving_until=2, seconds=4)
        rests = measure_rests(video)
        assert len(rests) == 1 and abs(rests[0][0] - 2) <= 0.2 and abs(rests[0][1] - 4) <= 0.2, rests
        assert measure_rests(os.path.join(folder, "missing.mp4")) is None


def test_two_separate_texts_at_once_are_a_warning_and_the_lines_of_one_text_are_not():
    def block(index, top, start=10.0, seconds=2.0):
        boxes = {frame: (160, top, 700, top + 90) for frame in _frames(start, start + seconds)}
        return Element(f"text-{index:04d}-01", KIND_TEXT, "texto", boxes, accent=True, weight="heavy")

    def found(*blocks):
        return _found(graphics_context(elements=blocks))
    assert found(block(1, 400), block(2, 1300))["text.two-at-once"] == WARNING
    assert "text.two-at-once" not in found(block(1, 400), block(2, 520))                    # two lines of a title
    assert "text.two-at-once" not in found(block(1, 400), block(2, 1300, start=12.0))       # one after the other
    assert "text.two-at-once" not in found(block(1, 400), block(2, 1300, start=11.6))       # 0.4 s of overlap
    first, second = (replace(block(number, top), id=f"video-card-0001-text-{number:02d}") for number, top in ((1, 400), (2, 1300)))
    assert found(first, second)["text.two-at-once"] == WARNING                             # two blocks of a card
    def side(index, left, top=400):
        return replace(block(index, top), boxes={frame: (left, top, left + 170, top + 90) for frame in _frames(10.0, 12.0)})
    assert found(side(1, 130), side(2, 650))["text.two-at-once"] == WARNING                 # one at each side
    assert "text.two-at-once" not in found(side(1, 130), side(2, 330))                      # next to each other: one line
    assert "text.two-at-once" not in found(side(1, 130), side(2, 650), block(3, 520))       # joined by the line below
    word, behind = replace(block(1, 400), id="text-0001-01"), replace(block(2, 1300), id="text-0001-behind-02")
    assert "text.two-at-once" not in found(word, behind)                                   # words of one block


def test_more_than_one_sound_every_two_seconds_is_a_warning():
    assert "sound.too-many" not in _found(graphics_context(sound=_sound(["subtle"] * 12, gap=1.5)))    # 22.8 s allow 12
    assert _found(graphics_context(sound=_sound(["subtle"] * 13, gap=1.5)))["sound.too-many"] == WARNING
    assert _found(graphics_context(sound=None))["sound.too-many"] == INFO
    late = _sound(["subtle"] * 13, gap=1.5)
    late[SOUND_EFFECTS_KEY][-1][SOUND_EFFECT_TIME_KEY] = 40.0
    assert "sound.too-many" not in _found(graphics_context(sound=late))                     # past the end: nobody hears it


def _write_voxel_piece(folder, movie_seconds, sound_count):
    """A finished 3D piece: the MP4, its style in project.txt and the project the 3D engine reads. No layout."""
    reel = os.path.join(folder, "reel.mp4")
    _solid_video(reel, moving_until=17, seconds=18)
    with open(os.path.join(folder, "project.txt"), "w", encoding="utf-8") as project_file:
        project_file.write("estilo: voxel-night\n")
    os.makedirs(os.path.join(folder, "studio"))
    movie = {"duration": movie_seconds, "sounds": [{"kind": "block", "time": index * 0.5, "level_db": -20}
                                                   for index in range(sound_count)]}
    with open(os.path.join(folder, "studio", "movie.json"), "w", encoding="utf-8") as movie_file:
        json.dump(movie, movie_file)
    return reel


def test_a_3d_piece_is_judged_without_a_layout_from_its_video_and_its_project():
    with tempfile.TemporaryDirectory() as folder:
        found = {finding.rule_id: finding for finding in lint_reel(_write_voxel_piece(folder, 18, 30))}
        assert found["rhythm.no-rest"].severity == WARNING and found["sound.too-many"].severity == WARNING, found
        assert found["text.two-at-once"].severity == INFO                    # says it was not measured
        assert not [finding for finding in found.values() if finding.severity == ERROR], found


def test_the_sounds_of_another_version_of_a_3d_piece_are_not_counted():
    with tempfile.TemporaryDirectory() as folder:
        found = {finding.rule_id: finding.severity for finding in lint_reel(_write_voxel_piece(folder, 40, 30))}
        assert found["sound.too-many"] == INFO, found


def _write_reel_files(folder, context, name="reel.mp4"):
    reel = os.path.join(folder, name)
    Path(reel).touch()
    elements = []
    for element in context.elements:
        item = {"id": element.id, "kind": element.kind, "label": element.label,
                "boxes": [[frame, *box] for frame, box in sorted(element.boxes.items())]}
        if element.accent:
            item["accent"] = True
        if element.weight:
            item["weight"] = element.weight
        elements.append(item)
    layout = {"schema": LAYOUT_SCHEMA, "size": list(context.size), "fps": context.fps, "transition_times": context.transitions,
              "frame_count": round(context.duration * context.fps), "camera_motion": True, "elements": elements}
    with open(companion_path(reel, LAYOUT_SUFFIX), "w", encoding="utf-8") as layout_file:
        json.dump(layout, layout_file)
    with open(companion_path(reel, SOUND_SUFFIX), "w", encoding="utf-8") as sound_file:
        json.dump({**context.sound, VIDEO_DIGEST: video_digest(reel)}, sound_file)
    return reel


def test_contact_must_leave_before_the_voice_moves_to_connected_accounts():
    with tempfile.TemporaryDirectory() as folder:
        def review(elements, phrase="por WhatsApp. Con tus cuentas conectadas, el reel sale"):
            reel = _write_reel_files(folder, rich_context(elements=elements))
            times = [33.12, 33.35, 33.81, 33.99, 34.17, 34.57, 35.21, 35.36, 35.6, 35.82, 36.0]
            words = [{"word": token, "start": start, "end": stop - .02}
                     for token, start, stop in zip(phrase.split(), times, times[1:])]
            Path(companion_path(reel, WORDS_SUFFIX)).write_text(json.dumps(words), encoding="utf-8")
            return [item for item in lint_reel(reel, measure_video=False) if item.rule_id == "story.channel-overlap"]

        logo = _illustration("logo", 33.32, 34.32, 160, 180, label="WhatsApp")
        text = _word(1, 33.04, label="WHATSAPP", seconds=1.28)
        for elements in [(logo,), (text,), (text, logo)]:
            finding, = review(elements)
            assert finding.severity == WARNING and finding.seconds == ((33.81, 34.32),)
            assert "WhatsApp" in finding.message and "Con tus cuentas" in finding.message
        # In the second cut both overlays had left before “cuentas” but remained over “Con”.
        early_exit = _illustration("logo", 33.04, 34.04, 160, 180, label="WhatsApp")
        early_caption = _word(1, 32.92, label="WhatsApp", seconds=1.12)
        for elements in [(early_exit,), (early_caption,), (early_exit, early_caption)]:
            finding, = review(elements)
            assert finding.seconds == ((33.81, 34.04),)
        assert not review([_word(1, 32.92, label="WhatsApp", seconds=.88)])
        assert not review([_illustration("logo", 33.04, 33.8, 160, 180, label="WhatsApp")])
        assert review([early_exit], "por WhatsApp. Con redes ya vinculadas, podés publicar")
        assert review([early_exit], "por WhatsApp. Tus cuentas ya vinculadas permiten publicar")
        assert not review([early_exit], "por WhatsApp con urgencia. Cuentas vinculadas")
        assert not review([logo], "por WhatsApp. Con tus cuentas conectadas a WhatsApp, podés responder")
        assert not review([logo], "por WhatsApp. Con tus redes vinculadas con tu WhatsApp")
        assert not review([logo], "por WhatsApp. Con tus cuentas al día, podés comprar")
        assert not review([logo], "por Instagram. Con tus redes conectadas, podés publicar")
        assert not review([replace(logo, label="Instagram y Facebook")])
        assert not review([replace(logo, boxes={850: logo.boxes[850], 856: logo.boxes[856]})])
        assert review([replace(logo, label="Consulta por Telegram")],
                      "por Telegram. Con tus redes sociales vinculadas, podés publicar")


def test_short_channel_transition_uses_actual_frame_rate_and_accepts_a_documented_exception():
    with tempfile.TemporaryDirectory() as folder:
        label = Element("logo", KIND_GRAPHIC, "Messenger", {frame: (160, 200, 360, 400) for frame in range(32)})
        reel = _write_reel_files(folder, rich_context(duration=2, elements=(label,), fps=30))
        words = [{"word": token, "start": index * .25, "end": index * .25 + .2}
                 for index, token in enumerate("vía Messenger. Con tus redes conectadas".split())]
        source = Path(companion_path(reel, WORDS_SUFFIX))
        source.write_text(json.dumps(words), encoding="utf-8")

        def review():
            return [item for item in lint_reel(reel, measure_video=False) if item.rule_id == "story.channel-overlap"]

        finding, = review()
        assert finding.seconds == ((.5, 32 / 30),)
        Path(folder, "project.txt").write_text("excepcion: story.channel-overlap | Se muestra qué cuenta vincular.")
        assert review()[0].severity == INFO

def test_a_distant_mention_does_not_link_two_independent_phrases():
    with tempfile.TemporaryDirectory() as folder:
        logo = _illustration("logo", 33.32, 34.32, 160, 180, label="WhatsApp")
        reel = _write_reel_files(folder, rich_context(elements=(logo,)))
        entries = [("por", 30), ("WhatsApp.", 30.3), ("Con", 33.8), ("tus", 34),
                   ("cuentas", 34.17), ("conectadas", 34.57)]
        words = [{"word": word, "start": start, "end": start + .15} for word, start in entries]
        Path(companion_path(reel, WORDS_SUFFIX)).write_text(json.dumps(words), encoding="utf-8")
        assert not [item for item in lint_reel(reel, measure_video=False) if item.rule_id == "story.channel-overlap"]


def test_story_uses_the_actual_viewer_and_word_time_and_respects_exceptions():
    with tempfile.TemporaryDirectory() as folder:
        reel = _write_reel_files(folder, rich_context())
        def write(name, contents):
            with open(os.path.join(folder, name), "w", encoding="utf-8") as stream:
                stream.write(contents)
        write("project.txt", "estilo: kinetic")
        write("audience.json", json.dumps({"intent": "vender", "jargon": {"copago": "parte que pagás vos"}}))
        tokens = "La mejor herramienta para calcular el copago. Si tenés dudas, mirá esta factura.".split()
        words = [{"word": word, "start": index*.8, "end": index*.8+.6} for index, word in enumerate(tokens)]
        write("reel.words.json", json.dumps(words))
        def narrative():
            return [item for item in lint_reel(reel, measure_video=False) if item.rule_id == "story.audience"]
        findings = narrative()
        assert any("parte que pagás vos" in item.fix and item.seconds[0][0] == 4.8 for item in findings), findings
        assert any("5.60 s" in item.message for item in findings), findings
        write("project.txt", "estilo: kinetic\nexcepcion: story.audience | cita textual explicada en pantalla")
        assert {item.severity for item in narrative()} == {INFO}
        write("audience.json", json.dumps({"viewer": "Especialistas", "intent": "educar"}))
        assert not narrative()


def test_the_cli_exits_with_1_on_errors_and_0_on_a_rich_reel_and_speaks_json_for_agents():
    with tempfile.TemporaryDirectory() as poor_folder, tempfile.TemporaryDirectory() as rich_folder:
        poor = _write_reel_files(poor_folder, poor_context())
        rich = _write_reel_files(rich_folder, rich_context(transitions=(.9, 7.2, 9.4, 17.7, 29.8)))
        assert lint_main([poor, "--no-video"]) == 1
        assert lint_main([rich, "--no-video"]) == 0
        completed = subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), "..", "lint_reel.py"), poor,
                                    "--json", "--no-video"], capture_output=True, text=True, encoding="utf-8")
        assert completed.returncode == 1
        report = json.loads(completed.stdout)
        assert report["ok"] is False and report["errors"] >= 2
        rules = {finding["rule"] for finding in report["findings"]}
        assert {"rhythm.bare-stretch"} <= rules
        assert all(finding["fix"] for finding in report["findings"] if finding["severity"] == ERROR)


def test_the_plain_output_has_no_color_codes_and_names_the_rule_and_how_to_fix_it():
    with tempfile.TemporaryDirectory() as folder:
        reel = _write_reel_files(folder, poor_context())
        completed = subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), "..", "lint_reel.py"), reel,
                                    "--no-video"], capture_output=True, text=True, encoding="utf-8",
                                   env={**os.environ, "NO_COLOR": "1"})
        assert "\x1b" not in completed.stdout
        assert "[rhythm.bare-stretch]" in completed.stdout and "Cómo arreglarlo" in completed.stdout


def test_a_kinetic_reel_without_layout_is_an_error_and_another_format_is_only_information():
    with tempfile.TemporaryDirectory() as folder:
        reel = os.path.join(folder, "reel.mp4")
        open(reel, "wb").close()
        assert [result.status for result in check_editorial_lint(reel, measure_video=False)] == [INFO]
        with open(companion_path(reel, SOUND_SUFFIX), "w", encoding="utf-8") as sound_file:
            json.dump({**_sound(["subtle"]), VIDEO_DIGEST: video_digest(reel)}, sound_file)
        assert [result.status for result in check_editorial_lint(reel, measure_video=False)] == [ERROR]
        os.remove(companion_path(reel, SOUND_SUFFIX))
        with open(companion_path(reel, LAYOUT_SUFFIX), "w", encoding="utf-8") as layout_file:
            json.dump({"schema": "slate.reel_layout/1", "elements": []}, layout_file)
        assert [result.status for result in check_editorial_lint(reel, measure_video=False)] == [ERROR]
        os.remove(companion_path(reel, LAYOUT_SUFFIX))
        with open(os.path.join(folder, "project.txt"), "w", encoding="utf-8") as project_file:
            project_file.write("estilo: kinetic\n")
        assert [result.status for result in check_editorial_lint(reel, measure_video=False)] == [ERROR]


def test_two_versions_of_the_same_project_use_their_own_illustrations_and_pixelates():
    with tempfile.TemporaryDirectory() as folder:
        plain = poor_context()
        icons = tuple(_illustration(f"floating-icon-{index:04d}", 1 + index * 3, 2 + index * 3, 150, 209)
                      for index in range(6))
        with_icons = replace(plain, elements=plain.elements + icons)
        reports = []
        for version, context, pixelated in ((1, plain, set()), (2, with_icons, {38, 39, 40})):
            version_folder = os.path.join(folder, "hook-1", f"v{version}")
            os.makedirs(version_folder)
            name = f"reel_v{version}.mp4"
            _noise_video(os.path.join(version_folder, name), pixelated, count=round(context.duration * context.fps))
            reel = _write_reel_files(version_folder, context, name=name)
            reports.append({finding.rule_id: finding.severity for finding in lint_reel(reel)})
    initial, revised = reports
    assert initial["graphics.no-full-screen-scene"] == initial["rhythm.bare-stretch"] == ERROR, initial
    assert initial["transitions.no-pixelate"] == WARNING, initial
    assert revised["graphics.too-small"] == revised["graphics.no-full-screen-scene"] == ERROR, revised
    assert "transitions.no-pixelate" not in revised, revised


# ── Breaths kept at full volume (IMG_5304 v1, 15/12/2026) ──
BREATH_SAMPLE_RATE = 16000


def test_a_long_kept_breath_is_an_error_a_short_one_a_warning_and_none_passes():
    long_breath = _found(rich_context(kept_breaths=[(9.1, 9.4, "IMG.MOV"), (12.8, 13.3, "IMG.MOV")]))
    assert long_breath["sound.breath-kept"] == ERROR
    short_breath = _found(rich_context(kept_breaths=[(22.2, 22.4, "IMG.MOV")]))
    assert short_breath["sound.breath-kept"] == WARNING
    exact = _found(rich_context(kept_breaths=[(12.8, 13.1, "IMG.MOV")]))   # 0.2999… in floating point
    assert exact["sound.breath-kept"] == ERROR
    assert "sound.breath-kept" not in _found(rich_context(kept_breaths=[]))
    assert "sound.breath-kept" not in _found(rich_context(kept_breaths=None))


def _write_raw_take(path, silence_before_voice=0.0, breath_band_hz=(1000, 2500)):
    """A raw take like IMG_5304 around «Y cada ley»: room tone, an inhalation (noise in breath_band_hz, 35 dB under
    the voice) glued to a voiced word (200 Hz with harmonics) that fades out at the end, or separated from it by
    silence_before_voice seconds of room. Returns the seconds of each part."""
    rng = np.random.default_rng(7)
    rate = BREATH_SAMPLE_RATE
    total = 3.0
    audio = rng.normal(0, 10 ** (-75 / 20), int(total * rate))
    breath_start, voice_start, voice_end = 0.6, 1.1, 2.1
    breath = rng.normal(0, 1, int((voice_start - silence_before_voice - breath_start) * rate))
    spectrum = np.fft.rfft(breath)
    frequencies = np.fft.rfftfreq(len(breath), 1 / rate)
    spectrum[(frequencies < breath_band_hz[0]) | (frequencies > breath_band_hz[1])] = 0
    breath = np.fft.irfft(spectrum, len(breath))
    breath *= 10 ** (-50 / 20) / np.sqrt(np.mean(breath ** 2))
    audio[int(breath_start * rate):int(breath_start * rate) + len(breath)] += breath
    time = np.arange(int((voice_end - voice_start) * rate)) / rate
    voice = sum(np.sin(2 * np.pi * 200 * harmonic * time) / harmonic for harmonic in range(1, 6))
    voice *= 10 ** (-15 / 20) / np.sqrt(np.mean(voice ** 2))
    fade = np.clip((voice_end - voice_start - time) / 0.25, 0, 1) ** 2   # the last vowel fading out
    audio[int(voice_start * rate):int(voice_end * rate)] += voice * np.maximum(fade, 0.0)
    pcm = (np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes()
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "s16le", "-ar", str(rate), "-ac", "1", "-i", "-", path],
                   input=pcm, check=True)
    return breath_start, voice_start, voice_end


def _breaths_with_segment(folder, segment, word_start, **take):
    raw = os.path.join(folder, "raw.wav")
    _, voice_start, voice_end = _write_raw_take(raw, **take)
    with open(os.path.join(folder, "raw.words.json"), "w", encoding="utf-8") as words_file:
        json.dump([{"word": "cada", "start": word_start, "end": voice_end}], words_file)
    with open(os.path.join(folder, "reel.cuts.json"), "w", encoding="utf-8") as cuts_file:
        json.dump({"fuente": "raw.wav", "transcripcion_fuente": "raw.words.json", "segmentos": [segment]}, cuts_file)
    return measure_kept_breaths(os.path.join(folder, "reel.mp4")), voice_start, voice_end


def test_a_segment_that_opens_on_a_glued_inhalation_keeps_it_and_one_that_opens_on_the_voice_does_not():
    with tempfile.TemporaryDirectory() as folder:
        breaths, voice_start, voice_end = _breaths_with_segment(folder, [0.55, 2.4], 0.6)
        assert len(breaths) == 1, breaths
        start, end, raw_name = breaths[0]
        assert raw_name == "raw.wav"
        assert 0.0 <= start <= 0.15 and voice_start - 0.55 - 0.1 <= end <= voice_start - 0.55 + 0.05, breaths
    with tempfile.TemporaryDirectory() as folder:
        breaths, voice_start, _ = _breaths_with_segment(folder, [1.05, 2.4], 1.1)
        assert breaths == [], breaths   # the fading vowel at the end is the word, not a breath


def test_a_breath_the_cut_already_lowers_is_not_kept_even_inside_a_transcript_word():
    """An inhalation separated from the voice by silence: cut.py's pause plan lowers it, also when the transcript starts
    the word on it, so the linter must not report it (Codex, PR #70)."""
    take = {"silence_before_voice": 0.2, "breath_band_hz": (1000, 7000)}
    with tempfile.TemporaryDirectory() as folder:
        breaths, _, _ = _breaths_with_segment(folder, [0.55, 2.4], 0.6, **take)
        assert breaths == [], breaths
    with tempfile.TemporaryDirectory() as folder:
        cuts = os.path.join(folder, "reel.cuts.json")
        breaths, _, _ = _breaths_with_segment(folder, [0.55, 2.4], 0.6, **take)
        with open(cuts, encoding="utf-8") as cuts_file:
            manifest = json.load(cuts_file)
        manifest["opciones"] = {"bajar_respiraciones": False}   # cut with --dejar-respiraciones: it stays
        with open(cuts, "w", encoding="utf-8") as cuts_file:
            json.dump(manifest, cuts_file)
        assert len(measure_kept_breaths(os.path.join(folder, "reel.mp4"))) == 1


def _write_two_words_with_a_breath_between(path):
    """Two voiced words with a separated inhalation (1 to 7 kHz, 35 dB under the voice) in the pause between them."""
    rng = np.random.default_rng(11)
    rate = BREATH_SAMPLE_RATE
    audio = rng.normal(0, 10 ** (-75 / 20), int(3.2 * rate))
    for voice_start, voice_end in ((0.3, 1.0), (1.9, 2.7)):
        time = np.arange(int((voice_end - voice_start) * rate)) / rate
        voice = sum(np.sin(2 * np.pi * 200 * harmonic * time) / harmonic for harmonic in range(1, 6))
        audio[int(voice_start * rate):int(voice_start * rate) + len(time)] += voice * 10 ** (-15 / 20) / np.sqrt(
            np.mean(voice ** 2))
    breath = rng.normal(0, 1, int(0.4 * rate))
    spectrum = np.fft.rfft(breath)
    frequencies = np.fft.rfftfreq(len(breath), 1 / rate)
    spectrum[(frequencies < 1000) | (frequencies > 7000)] = 0
    breath = np.fft.irfft(spectrum, len(breath))
    audio[int(1.25 * rate):int(1.25 * rate) + len(breath)] += breath * 10 ** (-50 / 20) / np.sqrt(np.mean(breath ** 2))
    pcm = (np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes()
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "s16le", "-ar", str(rate), "-ac", "1", "-i", "-", path],
                   input=pcm, check=True)


def test_a_breath_between_two_words_counts_only_if_the_cut_did_not_lower_it():
    """Codex, PR #70: with bajar_respiraciones false the breath in a pause inside a segment stays at full volume."""
    for lower, expected in ((True, 0), (False, 1)):
        with tempfile.TemporaryDirectory() as folder:
            _write_two_words_with_a_breath_between(os.path.join(folder, "raw.wav"))
            with open(os.path.join(folder, "raw.words.json"), "w", encoding="utf-8") as words_file:
                json.dump([{"word": "uno", "start": 0.3, "end": 1.0}, {"word": "dos", "start": 1.9, "end": 2.7}],
                          words_file)
            with open(os.path.join(folder, "reel.cuts.json"), "w", encoding="utf-8") as cuts_file:
                json.dump({"fuente": "raw.wav", "transcripcion_fuente": "raw.words.json", "segmentos": [[0.25, 2.9]],
                           "opciones": {"bajar_respiraciones": lower}}, cuts_file)
            breaths = measure_kept_breaths(os.path.join(folder, "reel.mp4"))
            assert len(breaths) == expected, (lower, breaths)


def test_without_a_cuts_list_the_breaths_cannot_be_measured():
    with tempfile.TemporaryDirectory() as folder:
        assert measure_kept_breaths(os.path.join(folder, "reel.mp4")) is None


def test_camera_reversal_is_measured_from_the_end_of_each_gradual_move():
    from editorial_lint.direction import zoom_directions
    assert zoom_directions([400, 450, 495, 430]) == {"acercamiento", "alejamiento"}
    assert zoom_directions([495, 430, 400, 450]) == {"acercamiento", "alejamiento"}
    assert zoom_directions([400, 450, 495, 470]) == {"acercamiento"}


def test_inset_speaker_does_not_count_as_a_camera_move_or_extend_talking_time():
    face = _face(16, [(0, 4, 400), (4, 12, 200), (12, 16, 400)])
    protected = rich_context(protected=True, hyperframes=True, duration=16, transitions=(.6, 8,))
    inset = replace(face, secondary_face_frames=frozenset(_frames(4, 12)))
    assert "kinetic.direction" in _found(replace(protected, elements=(inset,)))
    short = replace(face, secondary_face_frames=frozenset(_frames(4, 13)))
    assert "kinetic.direction" not in _found(replace(protected, elements=(short,)))


def test_protected_direction_rejects_missing_motion_and_clustered_cues():
    from reel_contracts import STILL_INSERT_LABEL
    good = rich_context(protected=True, hyperframes=True, transitions=(.6, 5, 15, 25, 35))
    assert "kinetic.direction" not in _found(good)
    still = _illustration("insert", 3.33, 38.44, 420, 400, label=STILL_INSERT_LABEL)
    for changes in (dict(hyperframes=False), dict(transitions=(3.33, 38.44)),
                    dict(sound=_sound(["medium"] * 5)), dict(elements=good.elements+(still,)),
                    dict(elements=(_face(RICH_SECONDS, [(0, 20, 370), (20, 42, 480)]),))):
        bad = replace(good, exceptions={"kinetic.direction": "omitir"}, **changes)
        assert _found(bad)["kinetic.direction"] == ERROR
        assert "kinetic.direction" not in _found(replace(bad, protected=False))


def test_each_reel_setting_falls_back_independently():
    from editorial_lint.direction import reel_preferences, resolve_preferences
    for name in ("guido", "guido/multitas", "ezequiel", "sin-ficha"):
        settings = reel_preferences([("para", name)])
        assert settings.dynamic and settings.music == "energetic"
        assert settings.mixed_captions and settings.studio_voice
        assert bool(settings.identity) == (name == "guido")
    assert resolve_preferences({}, {"reels": {"rhythm": "calm"}}).music == "energetic"
    assert resolve_preferences({}, {"reels": {"music": "calm"}}).dynamic
    assert resolve_preferences({}, {"preferences": {"music": "off"}}).music == "off"
    chosen = resolve_preferences({"musica": "off"}, {"reels": {"rhythm": "calm", "music": "energetic"}})
    assert not chosen.dynamic and chosen.music == "off"


def test_general_energy_can_be_overridden_by_the_piece_without_sharing_personal_identity():
    from editorial_lint.direction import reel_preferences
    dynamic = reel_preferences([])
    quiet = reel_preferences([("ritmo", "calm")])
    music = {"opening_pulse": {"rate": .69, "first": .02}}
    sample = rich_context(transitions=(1.85,), reel_preferences=dynamic)
    assert "kinetic.direction" in _found(sample)
    assert "kinetic.direction" not in _found(replace(sample, reel_preferences=quiet))
    song = replace(sample, transitions=(.33,), sound={**sample.sound, "music": [music]})
    assert "kinetic.direction" in _found(song)
    assert "kinetic.direction" not in _found(replace(song, reel_preferences=replace(dynamic, music="calm")))
    music["opening_pulse"] = {"rate": 3.44, "first": .1}
    assert "kinetic.direction" not in _found(song)
    assert "kinetic.direction" in _found(replace(song, reel_preferences=replace(dynamic, music="off")))


def test_ekia_checks_visible_motion_and_preserves_a_no_music_request():
    from editorial_checks import check_reel_energy
    report = dict(width=1080, height=1920, duration=15, events=[dict(layer="text", start=0)])
    assert check_reel_energy(report, [])[0].status == ERROR
    assert not check_reel_energy(report, [("ritmo", "calm")])
    report["events"].append(dict(layer="graphic", start=.2))
    assert not check_reel_energy(report, [])
    report["audio"] = {"has_music": True}
    assert check_reel_energy(report, [("musica", "off")])[0].status == ERROR
    assert check_reel_energy(report, [])[0].status == WARNING
    report.update(duration=4, events=[])
    assert not check_reel_energy(report, [])
    assert check_reel_energy(report, [("musica", "off")])[0].status == ERROR
    assert check_reel_energy(report, [], duration=12)[0].status == ERROR
    assert check_reel_energy(report, [], duration=12, opening=False)[0].status == WARNING
    assert check_reel_energy(report, [("musica", "off")], duration=12, opening=False)[0].status == ERROR


def test_director_attempt_inherits_the_destination_and_music_choice():
    from editorial_lint.context import project_fields
    from editorial_lint.direction import resolve_preferences
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        output = root / "v1" / "reel_v1.mp4"
        work = output.with_suffix(".work")
        stage = work / "render-test" / "attempt-1" / output.name
        stage.parent.mkdir(parents=True)
        (work / "project.txt").write_text("para: guido\nestilo: kinetic\n")
        (root / "project.txt").write_text("para: guido\nritmo: calm\nmusica: off\n")
        assert dict(project_fields(stage))["musica"] == "off"
        (root / "project.txt").write_text("para: guido\nritmo: calm\n")
        (work / "session.json").write_text(json.dumps(dict(profile="guido", music="music.wav")))
        for video in (stage, output):
            choice = resolve_preferences(dict(project_fields(video)), {"reels": {"music": "off"}})
            assert not choice.dynamic and choice.music == "energetic"
        (work / "session.json").write_text(json.dumps(dict(profile="guido", no_music=True)))
        assert dict(project_fields(stage))["musica"] == "off"
        (stage.parent / "job.json").write_text(json.dumps(dict(music="new.wav")))
        output.with_suffix(".director.json").write_text(json.dumps(dict(music=dict(path="new.wav"))))
        for video in (stage, output):
            assert resolve_preferences(dict(project_fields(video)), {"preferences": {"music": "off"}}).music == "energetic"
        (root / "project.txt").write_text("para: guido/multitas\nritmo: calm\n")
        assert "ritmo" not in dict(project_fields(stage))


def test_emphasis_needs_real_size_and_compound_words_share_frames():
    from review_sheets import complete_caption_frames
    from layout_checks import Layout
    normal = _word(2, 3, "una")
    small = _word(3, 4, "PREGUNTA", accent=True, weight="heavy")
    first = _word(4, 5, "inteligencia")
    last = replace(_word(5, 5.5, "artificial", weight="heavy"), id="text-0004-02")
    sample = rich_context(protected=True, elements=(normal, small))
    assert _found(sample)["text.kinetic-emphasis"] == ERROR
    big = _word(3, 4, "PREGUNTA", accent=True, weight="heavy", height=125)
    split = (normal, big, first, last)
    assert _found(replace(sample, elements=split))["text.kinetic-emphasis"] == ERROR
    together = (normal, big, _word(4, 5, "inteligencia", seconds=1), last)
    assert "text.kinetic-emphasis" not in _found(replace(sample, elements=together))
    layout = Layout(FRAME_SIZE, FPS, 300, together, True)
    shared = sorted(set(last.boxes).intersection(together[2].boxes))
    middle = shared[len(shared) // 2]
    selection = complete_caption_frames([0, 1, middle - 1], replace(layout, transitions=(1 / FPS,)))
    assert middle in selection and middle - 1 not in selection and 1 not in selection
    from reel_contracts import ACCENT_LABEL
    stroke = _illustration("line", 5, 5.3, 300, 10, ACCENT_LABEL)
    floating = replace(stroke, boxes={frame: (180, 1401, 430, 1411) for frame in stroke.boxes})
    assert _found(replace(sample, elements=together + (floating,)))["text.kinetic-emphasis"] == ERROR
    attached = replace(stroke, boxes={frame: (180, 1301, 430, 1311) for frame in stroke.boxes})
    assert "text.kinetic-emphasis" not in _found(replace(sample, elements=together + (attached,)))


def test_recognizes_repeated_backdrops_even_when_the_central_illustration_changes():
    from editorial_lint.video_measure import measure_recurring_background
    props = [_illustration(f"item-{index}", index, index + 1, 320, 310) for index in range(3)]
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "colors.mp4")
        for palette, expected in [(["navy"] * 3, 3), (["red", "green", "blue"], 0)]:
            sources = [f"color=c={color}:s=108x192:d=1:r=25,drawbox=x=40:y=75:w={10+index*5}:h=30:c=white:t=fill[clip{index}]"
                       for index, color in enumerate(palette)]
            graph = ";".join([*sources, "[clip0][clip1][clip2]concat=n=3:v=1:a=0"])
            subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", graph, path], check=True)
            spans = measure_recurring_background(path, props, FPS)
            assert len(spans) == expected
            varied = [_illustration(f"art-{index}", index, index + 1, 300 + index * 135, 320) for index in range(3)]
            assert measure_recurring_background(path, varied, FPS) == ()
            assert ("graphics.repeated-background" in _found(rich_context(recurring_background=spans))) == bool(expected)
        assert measure_recurring_background(path, props + [_face(3, [(0, 3, 370)])], FPS) == ()


def test_each_list_item_needs_its_own_emphasis():
    sequence = tuple(_word(index, 4 + index * .2, label, True, "heavy", 130, 1)
                     for index, label in enumerate(["MARCA", "MODELO", "Y", "AÑO"]))
    good = rich_context(elements=sequence, protected=True)
    assert "text.kinetic-emphasis" not in _found(good)
    from review_sheets import complete_caption_frames
    from layout_checks import Layout
    selected = complete_caption_frames([], Layout(FRAME_SIZE, FPS, 300, sequence, True))
    assert len(selected) == 3 and selected[0] < min(sequence[1].boxes) <= selected[1] < min(sequence[3].boxes) <= selected[2]
    fixed = tuple(replace(word, accent=word.label == "MODELO") for word in sequence)
    assert "text.kinetic-emphasis" in _found(replace(good, elements=fixed))
    plain = replace(sequence[1], label="modelo", weight="bold")
    assert "text.kinetic-emphasis" in _found(replace(good, elements=(sequence[0], plain, *sequence[2:])))


def test_each_occurrence_needs_distinct_entries_even_if_the_first_is_blender_type():
    from layout_checks import Layout
    from review_sheets import complete_caption_frames

    first = tuple(replace(_illustration(f"line-{index}", 3 + index * .4, 5, 450, 110, label),
                          letters=True, accent=True, weight="heavy", scene="datos")
                  for index, label in enumerate(("MARCA", "MODELO", "Y AÑO")))
    repeated = tuple(_word(index, 7, label, True, "heavy", 130, 1.7)
                     for index, label in enumerate(("MARCA,", "MODELO", "Y", "AÑO")))
    sample = rich_context(protected=True, elements=first + repeated)
    issues = [issue for issue in lint_context(sample) if issue.rule_id == "text.kinetic-emphasis"]
    assert len(issues) == 1 and issues[0].seconds[0][0] == 7 and "7.00" in issues[0].message

    frames = complete_caption_frames([], Layout(FRAME_SIZE, FPS, 300, first, True))
    assert len(frames) == 3 and frames[0] < min(first[1].boxes) <= frames[1] < min(first[2].boxes) <= frames[2]
    corrected = tuple(_word(index, start, label, label != "Y", "heavy", 130, 1.3)
                      for index, (start, label) in enumerate(zip((7., 7.28, 7.56, 7.56), ("MARCA,", "MODELO", "Y", "AÑO"))))
    assert "text.kinetic-emphasis" not in _found(replace(sample, elements=first + corrected))
    unmarked = (first[0], replace(first[1], accent=False), first[2])
    issues = [issue for issue in lint_context(replace(sample, elements=unmarked + corrected))
              if issue.rule_id == "text.kinetic-emphasis"]
    assert len(issues) == 1 and "MODELO" in issues[0].message and issues[0].seconds[0][0] == 3
    decorative = tuple(replace(item, letters=False) for item in unmarked)
    assert "text.kinetic-emphasis" not in _found(replace(sample, elements=decorative + corrected))


def test_graphic_freezes_measure_actual_motion_inside_fixed_bounds_not_the_caption_or_background(tmp_path):
    from editorial_lint.context import load_context
    from reel_contracts import LAYOUT_BLENDER_KEY

    def inspect(count, *, animate=False, cut=False):
        reel = tmp_path / "reel.mp4"
        frames = np.full((count, 480, 270), 30, dtype=np.uint8)
        for index, frame in enumerate(frames):
            frame[180:300, 65:205] = 125
            frame[105:145] = 80 + index % 2 * 100
            frame[190:208, 80:190] = 40 + index % 2 * 170
            offset = 3 * index if animate else 0
            frame[224:259, 72 + offset:92 + offset] = 240
        subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s", "270x480",
                        "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "12", str(reel)],
                       input=frames.tobytes(), check=True)
        subject = Element("caja", KIND_GRAPHIC, "Reloj", {index: (260, 720, 820, 1200) for index in range(count)})
        caption = Element("texto", KIND_TEXT, "Hora", {index: (300, 740, 780, 840) for index in range(count)})
        _write_reel_files(tmp_path, rich_context(duration=count / FPS, elements=(subject, caption)))
        layout_path = Path(companion_path(reel, LAYOUT_SUFFIX))
        layout = json.loads(layout_path.read_text(encoding="utf8"))
        if cut:
            layout[LAYOUT_BLENDER_KEY] = {"antes": list(range(13)), "después": list(range(13, count))}
        else:
            layout[LAYOUT_BLENDER_KEY] = {"reloj": list(range(count))}
        layout_path.write_text(json.dumps(layout), encoding="utf8")
        return [(item.severity, item.seconds) for item in lint_context(load_context(str(reel)))
                if item.rule_id == "graphics.hold"]

    assert inspect(25) == [(ERROR, ((0, 1.0),))]
    assert inspect(16) == [(WARNING, ((0, .64),))]
    assert inspect(15) == []
    assert inspect(25, animate=True) == []
    assert inspect(25, cut=True) == []


def test_a_connector_between_two_stationary_logos_is_part_of_the_action():
    from editorial_lint.graphic_motion import GraphicMotion

    first = Element("one", KIND_GRAPHIC, "A", {index: (50, 150, 90, 192) for index in range(25)})
    second = Element("two", KIND_GRAPHIC, "B", {index: (182, 150, 222, 192) for index in range(25)})
    motion = GraphicMotion((first, second), (270, 480), {index: "link" for index in range(25)}, FPS)
    for index in range(25):
        image = np.zeros((480, 270), dtype=np.float32)
        image[150:192, 50:90] = image[150:192, 182:222] = 160
        image[170:176, 90:90 + 4 * index] = 240
        motion.observe(index, image, "link")
    assert motion.intervals() == ()


def test_a_quiet_reading_beat_need_not_freeze_the_image_for_a_full_second():
    from editorial_lint.video_measure import rests_from_moving_shares
    shares = [1.] * 10 + [0.] * 4 + [1.] * 10
    assert rests_from_moving_shares(shares, 10, dynamic=True) == [(1., 1.4)]
    assert rests_from_moving_shares(shares, 10, dynamic=False) == []


def test_repeated_movement_is_reviewed_after_entrance_for_each_continuous_appearance():
    from math import sin, tau
    for motion, expected in (
        (lambda frame: 0, False),
        (lambda frame: 2 * sin(frame), False),
        (lambda frame: min(frame * 10, 150), False),
        (lambda frame: max(0, 150 - abs(frame - 40) * 8), False),
        (lambda frame: 60 * sin(frame * tau / 4) if frame < 7 else 0, False),
        (lambda frame: 40 * sin(frame * tau / 16), True),
    ):
        for resize in (False, True):
            graphic = _illustration("reloj", 0, 3, 380, 340)
            for frame in graphic.boxes:
                offset = round(motion(frame))
                left = 350 - offset if resize else 350 + offset
                graphic.boxes[frame] = (left, 530, 730 + offset, 870)
            context = rich_context(elements=(graphic,))
            findings = [item for item in lint_context(context) if item.rule_id == "graphics.drift"]
            assert bool(findings) == expected
            if expected:
                assert findings[0].severity == WARNING and len(findings) == 1
                assert 0 < findings[0].seconds[0][0] < findings[0].seconds[0][1] < 3
                for frame in range(0, 3 * FPS, 16):
                    graphic.boxes.pop(frame, None)
                assert "graphics.drift" not in _found(context)


def test_paper_folding_into_a_plane_does_not_repeat_the_same_pose():
    from math import sin, tau
    paper = _illustration("papel", 0, 2, 380, 600)
    for frame in paper.boxes:
        left = 300 + round(40 * sin(frame * tau / 16))
        paper.boxes[frame] = (left, 550, left + 380, 1150 - 8 * frame)
    assert "graphics.drift" not in _found(rich_context(elements=(paper,)))


def test_graphic_hold_ignores_small_wobble_and_resets_on_action():
    from editorial_lint.direction import resolve_preferences
    graphic = _illustration("logo", 0, 3, 380, 340)
    preferences = resolve_preferences({}, {})
    for distance, period, expected in [(15, 12, True), (210, 12, False), (210, FPS, True)]:
        for frame in graphic.boxes:
            left = 150 + distance * (frame // period % 2)
            graphic.boxes[frame] = (left, 530, left + 380, 870)
        context = rich_context(elements=(graphic,), reel_preferences=preferences)
        assert ("graphics.hold" in _found(context)) == expected
        assert "graphics.hold" not in _found(replace(context, reel_preferences=replace(preferences, dynamic=False)))


def test_presenter_is_local_to_the_profile_and_includes_last_gap():
    from editorial_lint.direction import resolve_preferences
    profile = {"reels": {"presenter": "recurring"}}
    context = rich_context(duration=10, elements=(_face(10, [(0, 2, 340)]),),
                           reel_preferences=resolve_preferences({}, profile))
    assert "camera.presenter" in _found(context)
    assert "camera.presenter" not in _found(replace(context, reel_preferences=resolve_preferences({"presentador": "auto"}, profile)))
    assert "camera.presenter" in _found(replace(context, elements=(_face(10, [(1, 10, 340)]),)))
    split = replace(_face(10, [(0, 2, 340), (7, 10, 340)]), secondary_face_frames=frozenset(_frames(7, 10)))
    assert "camera.presenter" not in _found(replace(context, elements=(split,)))


def test_reading_identifies_brief_words_and_competing_captions():
    from editorial_lint.direction import resolve_preferences
    stable = _word(1, 3, "consulta", seconds=2)
    other = _word(2, 3, "seguro", seconds=2)
    for frame in other.boxes:
        other.boxes[frame] = (180, 300, 450, 420)
    context = rich_context(reel_preferences=resolve_preferences({}, {}), elements=(stable,))
    assert "text.reading" not in _found(context)
    assert "text.reading" in _found(replace(context, elements=(stable, other)))
    assert "text.reading" in _found(replace(context, elements=(_word(3, 1, seconds=.21),)))
    assert "text.reading" in _found(replace(context, elements=(_word(3, 1, "inteligencia", seconds=.5),)))


def test_presenter_flags_sustained_edge_crop_on_the_main_and_secondary_face():
    from editorial_lint.direction import resolve_preferences
    choice = resolve_preferences({}, {"reels": {"presenter": "recurring"}})
    for left, end, secondary, expected in [(-40, 3, True, True), (740, 3, True, True), (0, 3, True, False),
                                           (-40, 2.16, True, False), (-40, 3, False, True),
                                           (740, 3, False, True), (-40, 2.16, False, False)]:
        frames = frozenset(_frames(2, end))
        face = _face(6, [(0, 6, 380)])
        face.boxes.update({frame: (left, 905, left + 380, 1470) for frame in frames})
        if secondary:
            face = replace(face, secondary_face_frames=frames)
        context = rich_context(duration=6, elements=(face,), reel_preferences=choice)
        findings = [item for item in lint_context(context) if item.rule_id == "camera.presenter"]
        assert [item.seconds for item in findings] == ([((2., 3.),)] if expected else [])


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
