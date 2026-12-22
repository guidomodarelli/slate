"""Render a short reel without a voice: one or two phrases over a take, from 7 to 15 seconds.

    python styles/kinetic/short_text.py trabajo.json

The job: input (a vertical MP4, mute or not), output (a new MP4), lines (one or two phrases) and, optional, text_zone
(top, center or bottom: the free place of the take), music, music_level_db, series_counter and comment. It uses the same
engine, type and exit codes as automatic.py. STYLE.md, «Reel corto sin voz», explains each decision.
"""
from itertools import combinations
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

import numpy as np

import kinetic_paths  # noqa: F401
from auto_eyes import detect_eyes
from auto_plan import (CAPTION_BASE, HEAVY_MAX, KEEP_WITH_NEXT, MAX_STACK_WIDTH, SERIF_MAX, TITLE_INSET, TITLE_WIDTH,
                       TITLE_LINKING_VERBS)
from automatic import refuse_existing, run_reporting
from brand import project_fonts
from console_ui import Console
from constants import CANVAS_HEIGHT, CANVAS_WIDTH, FRAMES_PER_SECOND, TEXT_LEAD_SECONDS, WHITE, YELLOW
from director.profile_data import validate_preferences
from editorial.audio import has_audio
from fonts import use_brand_fonts
from framing import Framing, FramingTimeline
from layout_checks import face_cover_share, visibility_runs
from reel_contracts import EYES_SUFFIX, WORDS_SUFFIX
from render import ReelPlan, render
from results import explained
from safe_layout import SAFE_BOTTOM, SAFE_CENTER_X, SAFE_TOP, UPPER_CENTER_X, block_box, intrusions, pin
from scenes import FrameContext, TakeScene
from screen_comment import ScreenComment, read_comment
from series_counter import SeriesCounter, read_series_counter
from silent_piece import MAX_PIECE_SECONDS, MIN_PIECE_SECONDS, reading_seconds
from text_layers import TitleLine, WordBlock, WordSpec, build_title
from thresholds import FFMPEG, FFPROBE, GRAPHIC_FACE_COVER_RATIO
from tracking import write_eye_track
from transcript import COMPARISON_PUNCTUATION
from typography import HEAVY, SERIF, fit_size, measure
from video_io import probe_duration

sys.path.append(str(Path(kinetic_paths.REPO_FOLDER) / "cutting"))
from cut_settings import HDR_TRANSFERS, SDR_COLOR_TAGS, TONEMAP_FILTER  # noqa: E402

ZONES = ("top", "center", "bottom")
MAX_LINES = 2
MAX_ROWS = 5
MIN_SERIF_SIZE = 56                 # about 20 px on a 390 px wide phone
MIN_HEAVY_SIZE = 64
SIZE_PROBE = 100
BROKEN_LINK_PENALTY = 0.75
MIN_FACE_FRAMES = 5                 # a detection shorter than this is a pattern of the background
FRAME_CENTER = (CANVAS_WIDTH / 2, CANVAS_HEIGHT / 2)
DEFAULT_EYE_SPAN = 170


def _probe(path):
    result = subprocess.run(
        [FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height,color_transfer:stream_side_data=rotation:format=duration", "-of", "json", path],
        capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"short_text: ffprobe no pudo leer «{path}»: {result.stderr.strip()[:300]}")
    data = json.loads(result.stdout)
    if not data.get("streams"):
        raise ValueError(explained(f"«{path}» no tiene video", "el texto va encima de una toma", "elegí un MP4 vertical en input"))
    stream = data["streams"][0]
    width, height = stream["width"], stream["height"]
    if any(abs(int(item.get("rotation", 0))) % 180 == 90 for item in stream.get("side_data_list", ())):
        width, height = height, width
    return width, height, float(data["format"]["duration"]), stream.get("color_transfer") in HDR_TRANSFERS


def _read_lines(job):
    lines = job.get("lines")
    if (not isinstance(lines, list) or not 1 <= len(lines) <= MAX_LINES
            or not all(isinstance(line, str) and line.replace("*", "").strip() for line in lines)):
        raise ValueError(explained("lines no trae una o dos frases", "el texto es lo único que cuenta la pieza",
                                   'escribí lines como ["primera frase", "segunda frase"]'))
    return [" ".join(line.replace("*", "").split()) for line in lines]


def _read_music(job):
    level = job.get("music_level_db")
    if level is not None:
        validate_preferences({"music_level_db": level})
    music = job.get("music")
    if music is not None and (not isinstance(music, str) or not Path(music).is_file() or not has_audio(music)):
        raise ValueError(explained(f"music no es un archivo con sonido ({music!r})", "la pieza saldría muda",
                                   "indicá la ruta de un tema o sacá music"))
    return music, level


def schedule(phrases, seconds):
    """[(phrase, start, end)]: every phrase gets its reading time, and what is left is shared in proportion."""
    needed = [reading_seconds(phrase) for phrase in phrases]
    if sum(needed) > seconds + 1e-6:
        listed = " + ".join(f"{value:.1f}" for value in needed)
        raise ValueError(explained(
            f"leer el texto se tarda {sum(needed):.1f} s ({listed}) y la pieza dura {seconds:.1f} s",
            "sin voz, lo que no se llega a leer se pierde",
            f"acortá las frases o usá una toma más larga (se aprovechan hasta {MAX_PIECE_SECONDS:g} s)"))
    limits = np.cumsum([0, *needed]) * seconds / sum(needed)
    limits = [round(limit * FRAMES_PER_SECOND) / FRAMES_PER_SECOND for limit in limits]
    return list(zip(phrases, limits, limits[1:]))


def _rows(text, width):
    """The words split in rows: the last one in heavy type and the ones before it in serif, as large as they fit."""
    words = text.split()
    tokens = [word.strip(COMPARISON_PUNCTUATION).casefold() for word in words]
    space = 0.2
    lengths = {style: np.cumsum([0, *(measure(word, style, SIZE_PROBE) / SIZE_PROBE + space for word in words)])
               for style in (SERIF, HEAVY)}

    def size(style, first, stop, limit):
        return min(limit, width / (lengths[style][stop] - lengths[style][first] - space))
    best = None
    for count in range(1, min(MAX_ROWS, len(words)) + 1):
        for breaks in combinations(range(1, len(words)), count - 1):
            edges = (0, *breaks, len(words))
            heavy = size(HEAVY, edges[-2], len(words), HEAVY_MAX)
            serif = min((size(SERIF, *row, SERIF_MAX) for row in zip(edges[:-2], edges[1:-1])), default=SERIF_MAX)
            fits = min(heavy / MIN_HEAVY_SIZE, serif / MIN_SERIF_SIZE)
            broken = sum(tokens[edge - 1] in KEEP_WITH_NEXT | TITLE_LINKING_VERBS for edge in breaks)
            score = (min(heavy / HEAVY_MAX, serif / SERIF_MAX) * BROKEN_LINK_PENALTY ** broken, -count)
            if fits >= 1 and (best is None or score > best[0]):
                best = score, [" ".join(words[first:stop]) for first, stop in zip(edges, edges[1:])]
    if best is None:
        raise ValueError(explained(f"«{text[:60]}…» no entra en pantalla con una letra que se lea",
                                   "en el celular quedaría ilegible", "acortá la frase o partila en dos"))
    return best[1]


def phrase_block(text, start, end, seconds, zone):
    """A phrase as a title of the engine, in its zone of the safe area. The first and last frames show it whole."""
    width = TITLE_WIDTH if zone == "top" else MAX_STACK_WIDTH
    rows = _rows(text, width)
    entrance = start + TEXT_LEAD_SECONDS if start else 0
    lines = [TitleLine("heavy" if row is rows[-1] else "serif",
                       [WordSpec(word, entrance, YELLOW if row is rows[-1] else WHITE) for word in row.split()])
             for row in rows]
    serif = fit_size(rows[:-1], SERIF, width, SERIF_MAX) if len(rows) > 1 else SERIF_MAX
    # The last phrase stays until the video ends. The others leave at their limit, counting their fade.
    leaves = end if end < seconds else seconds + 1
    block = WordBlock(build_title(lines, width, heavy_max_size=HEAVY_MAX, serif_size=serif), (0, 0), leaves, exit_style="fade")
    if zone == "top":
        pin(block, top=SAFE_TOP + TITLE_INSET, center_x=UPPER_CENTER_X)
    elif zone == "bottom":
        pin(block, bottom=CAPTION_BASE, center_x=SAFE_CENTER_X)
    else:
        pin(block, top=0, center_x=SAFE_CENTER_X)
        height = block_box(block)[3]
        pin(block, top=round((SAFE_TOP + SAFE_BOTTOM - height) / 2))
    if intrusions(block_box(block)):
        raise ValueError(explained(f"«{text[:60]}…» no entra en la zona segura", "la interfaz de Instagram la taparía",
                                   "acortá la frase o partila en dos"))
    return block


def choose_zone(slots, zone, faces, seconds):
    """(blocks, zone): the requested zone, or the next free one if a phrase would cover the face there."""
    for candidate in (zone, *(other for other in ("top", "bottom", "center") if other != zone)):
        blocks = [phrase_block(text, start, end, seconds, candidate) for text, start, end in slots]
        boxes = [(block_box(block), start, end) for block, (_, start, end) in zip(blocks, slots)]
        if all(face_cover_share(box, face) < GRAPHIC_FACE_COVER_RATIO for box, start, end in boxes
               for frame, face in faces.items() if start <= frame / FRAMES_PER_SECOND < end):
            return blocks, candidate
    raise ValueError(explained("el texto tapa la cara en las tres zonas (top, center y bottom)",
                               "la cara ocupa casi todo el cuadro y no hay lugar libre",
                               "usá una toma más abierta o acortá las frases"))


def read_job(path):
    """The validated job: everything that can be known before measuring faces or drawing."""
    job = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(job, dict):
        raise ValueError("El trabajo tiene que ser un objeto JSON con input, output y lines.")
    for key in ("input", "output"):
        if not isinstance(job.get(key), str) or not job[key]:
            raise ValueError(f"Indicá la ruta del archivo en {key}.")
    zone = job.get("text_zone", ZONES[0])
    if zone not in ZONES:
        raise ValueError(explained(f"text_zone dice {zone!r}", "es el lugar libre de la toma donde va el texto",
                                   f"elegí {', '.join(ZONES)}"))
    lines = _read_lines(job)
    comment, counter = read_comment(job), read_series_counter(job)
    if not Path(job["input"]).is_file():
        raise ValueError(f"No existe la toma «{job['input']}». Revisá input.")
    refuse_existing(Path(job["output"]))
    music, level = _read_music(job)
    width, height, duration, is_hdr = _probe(job["input"])
    if width >= height:
        raise ValueError(explained(f"la toma mide {width}×{height}", "el reel es vertical y habría que recortarla",
                                   "usá una toma vertical en input"))
    frames = int(min(duration, MAX_PIECE_SECONDS) * FRAMES_PER_SECOND + 1e-6)
    if duration < MIN_PIECE_SECONDS:
        raise ValueError(explained(f"la toma dura {duration:.1f} s y la pieza va de {MIN_PIECE_SECONDS:g} s a "
                                   f"{MAX_PIECE_SECONDS:g} s", "con menos no se llega a leer el texto", "usá una toma más larga"))
    seconds = frames / FRAMES_PER_SECOND
    slots = schedule([*([comment] if comment else []), *lines], seconds)
    return dict(input=job["input"], output=Path(job["output"]), zone=zone, slots=slots, comment=comment, counter=counter,
                music=music, level=level, seconds=seconds, prepare=is_hdr or duration > MAX_PIECE_SECONDS, is_hdr=is_hdr)


def _prepared_take(job, folder):
    """The first seconds of a long take, and an iPhone HDR one in BT.709 like the cuts. The original is only read."""
    if not job["prepare"]:
        return job["input"]
    target = folder / "take.mp4"
    filters = [f"fps={FRAMES_PER_SECOND}"] + ([TONEMAP_FILTER] if job["is_hdr"] else [])
    tags = [part for key, value in SDR_COLOR_TAGS.items() for part in (f"-{key}", value)] if job["is_hdr"] else []
    result = subprocess.run([FFMPEG, "-v", "error", "-i", job["input"], "-t", f"{job['seconds']:.3f}", "-an", "-vf",
                             ",".join(filters), "-c:v", "libx264", "-preset", "fast", "-crf", "12", *tags, str(target)],
                            capture_output=True, text=True, errors="replace")
    if result.returncode != 0:
        raise RuntimeError(f"short_text: ffmpeg no pudo preparar «{job['input']}»: {result.stderr.strip()[-300:]}")
    return str(target)


def _faces(take, progress):
    """(eye centers per frame, eye span, frames with a face). A take without a person has none, and that is fine."""
    # The renderer counts the frames from the length of this same file: the track needs one center for each.
    centers, spans = detect_eyes(take, probe_duration(take), progress)
    found = [index for index, center in enumerate(centers) if center is not None]
    visible = {frame for first, last in visibility_runs(found) if last - first + 1 >= MIN_FACE_FRAMES
               for frame in range(first, last + 1)}
    if not visible:
        return None, DEFAULT_EYE_SPAN, visible
    frames = sorted(visible)
    track = np.stack([np.interp(range(len(centers)), frames, [centers[frame][axis] for frame in frames]) for axis in (0, 1)], 1)
    return track, float(np.median(spans)), visible


def build_plan(job, take, track, span, visible):
    """(the plan, the zone where the text ended up)."""
    seconds = job["seconds"]
    timeline = FramingTimeline([(0, Framing(1, *FRAME_CENTER, source_point=FRAME_CENTER, push_per_second=0))])
    scene = TakeScene(0, math.inf, timeline, visible)
    faces = {frame: scene.face_box(FrameContext(frame / FRAMES_PER_SECOND, None, None, tuple(track[frame]), eye_span=span))
             for frame in visible}
    slots, extras = list(job["slots"]), []
    if job["comment"]:
        _, _, end = slots.pop(0)
        comment = ScreenComment(job["comment"], end)
        comment.check_faces({frame: face for frame, face in faces.items() if frame / FRAMES_PER_SECOND < end})
        extras.append(comment)
    blocks, zone = choose_zone(slots, job["zone"], faces, seconds)
    if job["counter"]:
        counter = SeriesCounter(job["counter"], seconds)
        counter.keep_off(faces)
        extras.append(counter)
    plan = ReelPlan(
        video_path=take, output_path=str(job["output"]), scenes=[scene], text_blocks=[*blocks, *extras],
        framing_timeline=timeline, eye_tracking_start=(0, FRAME_CENTER), eye_span_px=span, defocus_intro=False,
        music_path=job["music"], music_level_db=job["level"], opening_text=slots[0][0], silent_text=True,
        take_sound=job["input"] if has_audio(job["input"]) else None)
    return plan, zone


def compose(console, arguments):
    if len(arguments) != 1:
        raise ValueError("Uso: python styles/kinetic/short_text.py trabajo.json")
    job = read_job(Path(arguments[0]))
    output = job["output"]
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as folder, \
            use_brand_fonts(project_fonts(str(output), job["input"])):
        console.step(1, 3, "Toma")
        with console.spinner("Buscando una cara para no taparla") as spinner:
            take = _prepared_take(job, Path(folder))
            track, span, visible = _faces(take, spinner.update)
        console.status("ok", f"{job['seconds']:.1f} s, " + (f"cara en {len(visible)} cuadros" if visible else "sin una cara a la vista"))
        console.step(2, 3, "Texto en pantalla")
        plan, zone = build_plan(job, take, track, span, visible)
        if zone != job["zone"]:
            console.status("warn", f"El texto tapaba la cara en «{job['zone']}». Va en «{zone}».")
        for text, start, end in job["slots"]:
            console.status("ok", f"{start:.1f}–{end:.1f} s · «{text}» (leerla lleva {reading_seconds(text):.1f} s)")
        if visible:
            plan.eye_track_path = str(output.with_suffix(EYES_SUFFIX))
            write_eye_track(plan.eye_track_path, track, FRAMES_PER_SECOND, "Punto entre los ojos medido con YuNet.")
        console.step(3, 3, "Render")
        render(plan)
    output.with_suffix(WORDS_SUFFIX).write_text("[]", encoding="utf-8")
    console.summary("ok", "Reel corto sin voz renderizado", [str(output)])


def main(arguments):
    console = Console()
    console.header("Reel corto sin voz", "", "Texto en pantalla")
    return run_reporting(console, lambda: compose(console, arguments))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
