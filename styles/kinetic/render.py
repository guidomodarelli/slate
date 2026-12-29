"""Arma un reel con el estilo kinético a partir de un plan (escenas, textos, transiciones y sonidos)."""
import json
import os
import pickle
import sys
import time as clock
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

import kinetic_paths  # adds verification/, where the contract of the cut list lives, and the kit's tools/
import raster
import segments
import video_encoder
from constants import (ANALYSIS_SIZE, CANVAS_SIZE, CANVAS_WIDTH, COLOR_GRADE, COLOR_GRADE_FILTER, EYE_SPAN_SOURCE_PX,
                       FRAMES_PER_SECOND, GRAIN_STRENGTH, TRACKING_SIZE, VIDEO_CRF)
from reel_contracts import SOUND_MUSIC_PULSE, SOUND_OVERLAP_DB_KEY, SOUND_SPEECH_OVERLAPS_KEY
from direction_guard import (Direction, check_direction, idea_transition, planned_labels, project_identity,
                             short_shot_issues, transition_times)
from audio_preflight import warn_before_mix
from blender_stage import BlenderShot, check_blender_plan
from editorial_lint.rules.channels import channel_overlaps
from editorial_lint.rules.story import review_words
from spoken_exchanges import review_exchanges
from brand import with_plan_fonts
from studio_audio import prepare_voice
from studio_lock import has_selection
from voice_origin import STUDIO_LIFT_DB
from visual_narrative.accessibility import include_subtitles
from visual_narrative.production import before_render
from visual_narrative.plan import AUTONOMY, DIAGNOSTIC
from visual_proofs import render_proof, review_layers
from editorial_lint.context import project_fields
from reel_contracts import version_destination
from editorial_lint.direction import reel_preferences
from fonts import current_brand_fonts
from disk_cache import cache_key, cached_array, file_identity, source_fingerprint
from face_avoidance import keep_off_face
from face_size import EyeSpan, estimate_eye_span, sample_frames
from frame_composer import compose, job_at, paint, scene_at, segment_job, source_of, source_still
from layout_record import LayoutRecorder
from legibility import keep_readable
from loudness_normalization import normalization_for_input, playback_filter
from reel_contracts import (CUTS_MANIFEST_SUFFIX, SOUND_EFFECT_ABOVE_VOICE_KEY, SOUND_EFFECT_FAMILY_KEY,
                            SOUND_EFFECT_GESTURE_KEY, SOUND_EFFECT_KIND_KEY, SOUND_EFFECT_LEVEL_KEY, SOUND_EFFECT_TIME_KEY, SOUND_EFFECTS_KEY,
                            SOUND_SCHEMA, SOUND_SUFFIX, SOUND_VOICE_REFERENCE_KEY, WORD_END_KEY,
                            WORD_START_KEY, WORD_TEXT_KEY, WORDS_SUFFIX, companion_path, find_cuts_manifest,
                            rebase_cuts_manifest, selected_transcript, VIDEO_DIGEST, video_digest)
from reel_contracts import (SOUND_MUSIC_ABOVE_VOICE_KEY, SOUND_MUSIC_END_KEY, SOUND_MUSIC_FILE_KEY, SOUND_MUSIC_KEY,
                            SOUND_MUSIC_LEVEL_KEY, SOUND_MUSIC_PAUSE_ABOVE_VOICE_KEY, SOUND_MUSIC_START_KEY)
from safe_layout import warn_about_scenes
from scenes import GraphicCutaway
from segmentation import wall_foreground_share
from sound import MUSIC_DEFAULT_LEVEL_DB, BackgroundMusic, build_silent_soundtrack, build_soundtrack
from tracking import doubtful_stretches, load_eye_track, track_eye_band_with_similarity
from transcript import CutList, Transcript
from video_io import (FFMPEG, TRAILING_REPEAT_LIMIT, VideoReadError, frame_filters, output_filter, probe_duration,
                      read_frame_at)

# The render spreads segments of the reel among several processes (the kit's segments.py). KINETIC_WORKERS sets how many.
RENDER_WORKERS_VARIABLE = "KINETIC_WORKERS"
MAIN_MODULE_MARK = b"__main__"
STILL_READ_WORKERS = max(2, min(8, os.cpu_count() or 2))
# Los cuadros sueltos son para mirar: compresión baja, que escribe rápido y no pierde nada (PNG siempre es sin pérdida)
STILL_PNG_COMPRESSION = 1
# Si más de esta parte de la pared parece persona, el texto «detrás de la cabeza» probablemente no se vea
WALL_WARNING_SHARE = 0.25
# Columnas del seguimiento guardado en la caché: x e y del crudo y el parecido con la franja de los ojos
EYE_TRACK_COLUMNS = 3
MAX_LISTED_DOUBTFUL_STRETCHES = 4
# How much of the reason a transcript is not copied next to the reel goes into the warning
TRANSCRIPT_ERROR_PREVIEW = 120


@dataclass
class ReelPlan:
    """Todo lo que define un reel: de qué video sale, qué escenas tiene y qué pasa en cada momento.

    eye_tracking_start es (segundo, (x, y)): dónde están los ojos (el punto entre los dos, en píxeles del crudo) en un
    cuadro donde se ven de frente; el motor los sigue desde ahí en todo el video. eye_track_path, opcional, es un
    <video>.eyes.json con los ojos ya medidos (contrato en verification/reel_contracts.py): si está, se usa tal cual y
    no se sigue nada (para un video donde el seguimiento avisó tramos dudosos y se midieron a mano).

    eye_span_px, opcional, es la distancia entre los centros de los ojos en píxeles del crudo: con ella se arma la caja
    de la cara (el chequeo «tapa la cara» y los gráficos que se corren para no taparla) y los recuadros de los ojos. Sin
    ella, el render la mide (face_size.py): si la cara sale chica (se grabó más lejos) usa la medida; si no, la de una
    cara de cerca, como siempre. eye_span_in_use es la que quedó (la completa el render antes de dibujar).

    pixelates is a list of effects.Pixelate, one per cut that gets the pixelate transition (Guido, 03/12/2026: the
    transitions come back; the cuts between angles of a TalkingScene always get their zoom blur). music_path, optional,
    is a background track (any audio file ffmpeg reads) that plays under the voice for the whole reel, ducked while the
    voice sounds; music_level_db is where its loud parts sit relative to the loud parts of the voice (sound.py,
    MUSIC_DEFAULT_LEVEL_DB: -20 dB).

    silent_text marks a short piece without a voice (short_text.py): nothing is measured against speech, the layout says
    so for the verifier, take_sound is the file whose sound is heard (None if the take is mute) and music_level_db can be
    None (sound.silent_mix). Without eye_track_path, such a take has no face to follow."""
    video_path: str
    output_path: str
    scenes: list
    text_blocks: list
    framing_timeline: object
    eye_tracking_start: tuple
    pixelates: list = field(default_factory=list)
    sound_events: list = field(default_factory=list)
    defocus_intro: bool = True
    eye_track_path: str = None
    eye_span_px: float = None
    music_path: str = None
    music_level_db: float = MUSIC_DEFAULT_LEVEL_DB
    premium: bool = False
    speaker_window: bool = True
    idea_glitch: bool = True
    brand_fonts: dict = field(default_factory=current_brand_fonts, repr=False)
    transcript_path: str = None
    opening_text: str = ""
    duck_effects: bool = False
    playback_lift_db: float | None = None
    silent_text: bool = False
    take_sound: str = None
    baseline: Direction = None
    hyperframes_used: bool = field(default=False, init=False)
    glitch_start: float = field(default=None, init=False, repr=False)
    eye_span_in_use: float = field(default=None, init=False, repr=False)


def _eye_span_of(plan):
    """La distancia entre los ojos (píxeles del crudo) con que se arma la caja de la cara de este plan."""
    return plan.eye_span_in_use or plan.eye_span_px or EYE_SPAN_SOURCE_PX


def _use_utf8_output():
    """Claude lee la salida del render por un pipe, que en Windows es cp1252 y no tiene el ✔: sin esto, el render
    termina con código 1 después de haber escrito el reel. Se hace al renderizar (no al importar) para no cambiarle la
    salida a quien solo importa el motor."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def _compose(plan, context, recorder=None):
    """The frame (RGB) of any moment of the plan, without spreading anything: for the stills."""
    return compose(job_at(plan, [context.time], []), context, recorder)[..., :3]


def _video_cut_times(video_path):
    """Dónde cae cada corte del video de entrada, según su lista de cortes (<video>.cuts.json): ahí la cara puede
    saltar aunque el plan no cambie de ángulo. Sin lista (o con una sin cortes verificables), ninguno."""
    path = find_cuts_manifest(video_path)
    if path is None:
        return []
    cuts = CutList.load(path, allow_unverifiable=True)
    return cuts.boundaries if cuts is not None else []


def _eye_track_cut_times(plan):
    """Los momentos en que la cara puede aparecer en otro lado: los cortes del video, los cambios de ángulo y el
    comienzo de cada escena."""
    return sorted(set(_video_cut_times(plan.video_path) + plan.framing_timeline.cut_times()
                      + [scene.start for scene in plan.scenes]))


def _warn_about_doubtful_eyes(similarity, start_time):
    """Avisa los tramos en que el punto de los ojos se parece poco a tus ojos del arranque (pudo haberse perdido)."""
    stretches = doubtful_stretches(similarity, FRAMES_PER_SECOND)
    if not stretches:
        return
    listed = ", ".join(f"{start:.2f}–{end:.2f} s (parecido {lowest:.2f})"
                       for start, end, lowest in stretches[:MAX_LISTED_DOUBTFUL_STRETCHES])
    more = f" y {len(stretches) - MAX_LISTED_DOUBTFUL_STRETCHES} más" if len(stretches) > MAX_LISTED_DOUBTFUL_STRETCHES else ""
    print(f"  · aviso: en {listed}{more} no encuentro bien tus ojos (no se parecen a los del {start_time:g} s: cara "
          "tapada, de perfil o fuera de cuadro). Mirá el punto de los ojos en la hoja de cuadros del verificador; si "
          "se corrió, medilos y pasáselos al plan en un <video>.eyes.json (eye_track_path).", flush=True)


def _report_eye_band(track):
    """Si el seguimiento tuvo que usar una franja de los ojos más angosta que la de siempre (la cara sale chica: se
    grabó más lejos), lo dice, para que se mire el punto de los ojos en la hoja de cuadros."""
    if track.band_scale < 1.0:
        print(f"  · ojos: la cara sale chica (se grabó más lejos): los sigo con una franja más angosta, el "
              f"{track.band_scale * 100:.0f} % de la de siempre. Mirá el punto de los ojos en la hoja de cuadros.",
              flush=True)


def _fully_animated(plan):
    """An audio-only carrier must never acquire a presenter window or a face measurement."""
    return bool(plan.scenes) and all(
        isinstance(scene, BlenderShot) and not scene.use_footage and not scene.speaker_cutaway
        for scene in plan.scenes
    ) and not any(block.has_words_behind() for block in plan.text_blocks)


def _eye_track(plan, frame_count):
    """El seguimiento de ojos de todo el video, en píxeles del crudo (un centro por cuadro).

    Con plan.eye_track_path se usan esos ojos medidos. Si no, se siguen desde plan.eye_tracking_start (tracking.py) y
    se avisa si hay tramos dudosos. El seguimiento se guarda en la caché en disco: la segunda corrida con el mismo
    video, el mismo punto de arranque y los mismos cortes lo lee en milisegundos (idéntico) en vez de recalcularlo."""
    if _fully_animated(plan):
        # The compositor always takes a coordinate pair. A cutaway never exposes it as eye data.
        return np.zeros((frame_count, 2), dtype=np.float32)
    if plan.eye_track_path:
        print(f"  · ojos: uso los medidos en «{os.path.basename(plan.eye_track_path)}»", flush=True)
        return load_eye_track(plan.eye_track_path, FRAMES_PER_SECOND, frame_count)
    if plan.silent_text:
        return np.tile(np.float32(plan.eye_tracking_start[1]), (frame_count, 1))
    cut_times = _eye_track_cut_times(plan)
    start_time, start_center = plan.eye_tracking_start
    key = cache_key(file_identity(plan.video_path), FRAMES_PER_SECOND, frame_count, start_time, tuple(start_center),
                    tuple(cut_times), TRACKING_SIZE, CANVAS_WIDTH, EYE_TRACK_COLUMNS,
                    source_fingerprint("tracking", "video_io"))

    def follow():
        track = track_eye_band_with_similarity(plan.video_path, FRAMES_PER_SECOND, frame_count, start_time,
                                               start_center, cut_times)
        _report_eye_band(track)
        return np.column_stack([track.centers, track.similarity]).astype(np.float32)
    stored = cached_array("eye_track", key, follow)
    _warn_about_doubtful_eyes(stored[:, 2], start_time)
    return np.ascontiguousarray(stored[:, :2])


def _warn_if_the_wall_breaks_the_mask(plan, frame_count):
    """Si hay textos detrás de la persona y la pared del fondo tiene color, la máscara no los va a poder separar:
    se avisa antes de dibujar (el reel se hace igual)."""
    if not any(block.has_words_behind() for block in plan.text_blocks):
        return
    start_time, _ = plan.eye_tracking_start
    frame_index = min(frame_count - 1, int(round(start_time * FRAMES_PER_SECOND)))
    share = wall_foreground_share(_read_still(plan.video_path, frame_index, ANALYSIS_SIZE))
    if share > WALL_WARNING_SHARE:
        print(f"  · aviso: la pared del fondo tiene color o está oscura (el {share * 100:.0f} % de los costados parece "
              "persona): el texto «detrás de la cabeza» puede no verse. Mirá los cuadros; si se pierde, ponelo adelante.",
              flush=True)


def _measure_eye_span(plan, frame_count, eye_track):
    """La distancia entre los ojos de la caja de la cara (face_size.EyeSpan): la del plan (eye_span_px) o la medida en
    cuadros del crudo con el punto de los ojos del seguimiento. La medida queda en la caché en disco (la segunda
    corrida con el mismo video y los mismos ojos no lee ningún cuadro). Si la cara sale chica, lo dice."""
    if plan.eye_span_px:
        return EyeSpan(float(plan.eye_span_px), float(plan.eye_span_px))
    frames = sample_frames(frame_count)
    centers = tuple(tuple(round(float(value), 1) for value in eye_track[index]) for index in frames)
    key = cache_key(file_identity(plan.video_path), FRAMES_PER_SECOND, frame_count, centers, CANVAS_SIZE,
                    source_fingerprint("face_size", "video_io"))

    def measure():
        with ThreadPoolExecutor(max_workers=STILL_READ_WORKERS) as pool:
            stills = list(pool.map(lambda index: _read_still(plan.video_path, index, CANVAS_SIZE), frames))
        span = estimate_eye_span(zip(stills, centers))
        return np.array([span.in_use, np.nan if span.measured is None else span.measured])
    in_use, measured = cached_array("eye_span", key, measure)
    span = EyeSpan(float(in_use), None if np.isnan(measured) else float(measured))
    if span.is_small:
        print(f"  · cara: sale chica (se grabó más lejos): de un ojo al otro hay ~{span.measured:.0f} px del crudo "
              f"(de cerca, ~{EYE_SPAN_SOURCE_PX}). La caja de la cara usa {span.in_use:.0f}: mirala en la hoja de "
              "cuadros (si no cae en la cara, pasale la distancia al plan con eye_span_px).", flush=True)
    return span


def _frame_count(plan):
    return int(probe_duration(plan.video_path) * FRAMES_PER_SECOND)


def _prepare(plan, *, video_cut_times=None):
    """Lo que se hace antes de dibujar: cuántos cuadros hay, avisar si un gráfico de una escena cae en una zona de
    Instagram (safe_layout.warn_about_scenes), el seguimiento de ojos, el tamaño de la cara (face_size.py: la caja de
    la cara usa la distancia entre los ojos de verdad si se grabó de lejos), que los textos de detrás de la persona se
    lleguen a leer (legibility.py: los sube o los pasa adelante si la cabeza los tapa siempre) y que los gráficos que
    van al costado de la cara no la tapen (face_avoidance.py: los corre hacia el costado del área segura y, si la cara
    se mueve, los mueve con ella: saltan en los cortes del plan y del video, y en una misma toma se deslizan)."""
    if video_cut_times is None:
        video_cut_times = _video_cut_times(plan.video_path)
    frame_count = _frame_count(plan)
    from kinetic_graphics import prepare_graphics
    for scene in plan.scenes:
        if isinstance(scene, GraphicCutaway):
            scene.speaker_corner = None
    plan.hyperframes_used = prepare_graphics(plan.text_blocks, premium=plan.premium)
    if not plan.hyperframes_used and not plan.silent_text and project_identity(plan.output_path):
        raise ValueError("HyperFrames no generó entradas animadas. Revisá los textos antes de exportar.")
    warn_about_scenes(plan.scenes, frame_count, scene_at)
    _warn_if_the_wall_breaks_the_mask(plan, frame_count)
    animated = _fully_animated(plan)
    print("[1/3] Revisando las escenas animadas…" if animated else "[1/3] Siguiendo tus ojos cuadro a cuadro…",
          flush=True)
    eye_track = _eye_track(plan, frame_count)
    plan.eye_span_in_use = EYE_SPAN_SOURCE_PX if animated else _measure_eye_span(plan, frame_count, eye_track).in_use
    keep_readable(plan, frame_count, eye_track,
                  lambda frame_index: _read_still(plan.video_path, frame_index, ANALYSIS_SIZE), scene_at)
    keep_off_face(plan, frame_count, eye_track, plan.eye_span_in_use, scene_at,
                  video_cut_times=video_cut_times)
    _prepare_cutaways(plan, frame_count)
    from composition import check_split_layout
    check_split_layout(plan, frame_count, eye_track, scene_at)
    return frame_count, eye_track


def _prepare_cutaways(plan, frame_count):
    from speaker_window import place_windows
    place_windows(plan, frame_count)
    plan.glitch_start = idea_transition(plan)


def _copy_cuts_manifest(video_path, output_path):
    """Copy the input cuts list next to the reel with paths relative to its new location."""
    source = find_cuts_manifest(video_path)
    if source is None:
        print(f"  · aviso: no hay «{os.path.basename(companion_path(video_path, CUTS_MANIFEST_SUFFIX))}»; el verificador "
              "no va a poder revisar los cortes", flush=True)
        return
    with open(source, encoding="utf-8") as manifest_file:
        manifest = json.load(manifest_file)
    target = companion_path(output_path, CUTS_MANIFEST_SUFFIX)
    # Con la misma reescritura que el corte: si el reel queda en otra unidad de Windows, va la ruta entera
    manifest = rebase_cuts_manifest(manifest, os.path.dirname(os.path.abspath(source)),
                                    os.path.dirname(os.path.abspath(target)))
    _write_reel_companion(target, manifest, source)


def _copy_transcript(video_path, output_path, *, transcript_path=None):
    """Leave the selected transcript next to the reel as <reel>.words.json.

    The reel keeps the timeline of its input video (it starts at the same moment and has the same frames), so every
    word keeps its times. The verifier reads it by default to check that the last word sounds complete, and it is the
    one to pass to «reloop.py upload --transcript». Missing or malformed transcripts are reported without
    substituting a different source."""
    source = selected_transcript(video_path, transcript_path)
    target = companion_path(output_path, WORDS_SUFFIX)
    if not os.path.exists(source):
        stale = (f"; ojo: al lado del reel quedó «{os.path.basename(target)}» de antes, que puede no ser la de este reel"
                 if os.path.exists(target) else "")
        print(f"  · aviso: no hay «{os.path.basename(source)}»: el reel sale sin su transcripción y el verificador "
              f"mide el final solo por volumen{stale}", flush=True)
        return
    words = _read_transcript(source)
    if words is not None and (not os.path.exists(target) or not os.path.samefile(source, target)):
        _write_reel_companion(target, words, source, verbatim=True)


def _read_transcript(path):
    """The words of a <video>.words.json as they are written (with «conf» and any other key), or None, with a
    warning, if it cannot be read or is not the list of words the engine reads (transcript.Transcript)."""
    try:
        with open(path, encoding="utf-8") as words_file:
            words = json.load(words_file)
        if not isinstance(words, list):
            raise TypeError(f"es un {type(words).__name__}, no una lista")
        Transcript(words, os.path.basename(path))
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"  · aviso: no copio «{os.path.basename(path)}» al lado del reel: no es una lista de palabras con "
              f"«{WORD_TEXT_KEY}», «{WORD_START_KEY}» y «{WORD_END_KEY}» ({type(error).__name__}: "
              f"{str(error)[:TRANSCRIPT_ERROR_PREVIEW]})", flush=True)
        return None
    return words


def _write_reel_companion(target, data, source, *, verbatim=False):
    """Writes data as JSON next to the reel (target). A different file already there is replaced, because the reel
    was just rendered from this input video and the old file no longer describes it, and the output says so."""
    replaced = _differs_from_file(target, data)
    if verbatim:
        # Preserve the selected byte representation of the transcript, including JSON formatting.
        snapshot = Path(source).read_bytes()
        if json.loads(snapshot) != data:
            raise ValueError("La transcripción cambió durante la exportación. Revisá la sincronía del montaje.")
        Path(target).write_bytes(snapshot)
    else:
        with open(target, "w", encoding="utf-8") as companion_file:
            json.dump(data, companion_file, ensure_ascii=False, indent=1)
    if replaced:
        print(f"  · aviso: ya había un «{os.path.basename(target)}» distinto al lado del reel; lo reemplacé por el de "
              f"«{os.path.basename(source)}», que es el de este reel", flush=True)


def _differs_from_file(path, data):
    """True if path exists and does not hold data (a file that cannot be read as JSON counts as different)."""
    if not os.path.exists(path):
        return False
    try:
        with open(path, encoding="utf-8") as existing_file:
            return json.load(existing_file) != data
    except (OSError, ValueError):
        return True


def _copy_input_companions(video_path, output_path, *, transcript_path=None):
    """Leaves next to the reel the files of its input video that describe the reel too: its cuts list and its
    transcript."""
    _copy_cuts_manifest(video_path, output_path)
    _copy_transcript(video_path, output_path, transcript_path=transcript_path)


def _music_record(soundtrack):
    """The "music" entry of the sound record (one track for the whole reel), or an empty list without music."""
    music = soundtrack.music
    if music is None:
        return []
    return [{**({SOUND_MUSIC_PULSE: music.opening_pulse} if music.opening_pulse else {}),
             SOUND_MUSIC_FILE_KEY: music.file, SOUND_MUSIC_START_KEY: 0.0, SOUND_MUSIC_END_KEY: music.duration,
             SOUND_MUSIC_LEVEL_KEY: music.level_db, SOUND_MUSIC_ABOVE_VOICE_KEY: music.above_voice_db,
             SOUND_MUSIC_PAUSE_ABOVE_VOICE_KEY: music.pause_above_voice_db}]


def write_sound_record(output_path, soundtrack):
    """Write the measured effects and background music next to the finished reel."""
    record = {"schema": SOUND_SCHEMA, VIDEO_DIGEST: video_digest(output_path),
              SOUND_VOICE_REFERENCE_KEY: None if soundtrack.voice_reference_dbfs is None
              else round(float(soundtrack.voice_reference_dbfs), 1),
              SOUND_EFFECTS_KEY: [{SOUND_EFFECT_TIME_KEY: round(float(effect.time), 3),
                                   SOUND_EFFECT_KIND_KEY: effect.kind, SOUND_EFFECT_FAMILY_KEY: effect.family,
                                   SOUND_EFFECT_LEVEL_KEY: effect.level,
                                   SOUND_EFFECT_ABOVE_VOICE_KEY: effect.above_voice_db,
                                   **({SOUND_EFFECT_GESTURE_KEY: effect.gesture} if effect.gesture else {})}
                                  for effect in soundtrack.effects],
              SOUND_SPEECH_OVERLAPS_KEY: soundtrack.speech_overlaps,
              SOUND_MUSIC_KEY: _music_record(soundtrack)}
    record.update(soundtrack.voice_record)
    path = companion_path(output_path, SOUND_SUFFIX)
    with open(path, "w", encoding="utf-8") as record_file:
        json.dump(record, record_file, ensure_ascii=False, indent=1)
    return path


def render_workers(plan):
    """How many processes draw the segments: KINETIC_WORKERS or what the kit picks for these cores. A plan with pieces of
    the main script itself, unknown to the other processes, is drawn in a single one."""
    configured = os.environ.get(RENDER_WORKERS_VARIABLE, "").strip()
    if configured and (not configured.isdigit() or int(configured) < 1):
        raise ValueError(f"{RENDER_WORKERS_VARIABLE} admite un número de procesos desde 1 (dice «{configured}»).")
    workers = int(configured) if configured else segments.default_workers()
    try:
        plan_bytes = pickle.dumps(plan)
    except (pickle.PicklingError, TypeError, AttributeError) as error:
        raise ValueError("ERROR: el plan tiene una pieza que no se puede guardar ni mandar a otro proceso "
                         f"({error}). POR QUÉ: cada tramo del reel se dibuja por separado a partir del plan. CÓMO: "
                         "cambiá la función lambda, o la definida adentro de otra, por una con nombre propio en el "
                         "archivo del plan.") from error
    if MAIN_MODULE_MARK in plan_bytes:
        print("  · aviso: el plan usa clases o funciones definidas en el mismo plan; dibujo en un solo proceso", flush=True)
        return 1
    return workers


def _prime_scenes(plan, frame_count, eye_track):
    """Lo que una escena guarda de un cuadro fijo se arma antes de dibujar, igual en un proceso o en varios."""
    def frame_at(time):
        return min(frame_count - 1, int(round(time * FRAMES_PER_SECOND)))

    def read_display(time):
        return source_still(plan.video_path, frame_at(time)).display

    def eye_center_at(time):
        return tuple(eye_track[frame_at(time)])
    for scene in plan.scenes:
        if hasattr(scene, "prime"):
            scene.prime(read_display, eye_center_at)


def _draw_attempt(plan, frame_count, eye_track, audio_path, audio_filter, workers, device_args, video_args, destination):
    """A complete attempt with one encoder. Returns the layout of every frame."""
    started = clock.time()

    def progress(done):
        print(f"      {done:4d}/{frame_count} cuadros · {clock.time() - started:5.0f} s", flush=True)
    reports = segments.render(
        partial(segment_job, plan, eye_track), paint, source_of(plan.video_path), frame_count,
        audio_inputs=["-i", audio_path],
        audio_args=["-map", "1:a", "-af", audio_filter, "-c:a", "aac", "-b:a", "192k", "-ar", "48000"],
        output=destination, device_args=device_args, video_args=video_args,
        code=[kinetic_paths.ENGINE_FOLDER, kinetic_paths.VERIFICATION_FOLDER], workers=workers, progress=progress)
    recorder = LayoutRecorder(CANVAS_SIZE, FRAMES_PER_SECOND)
    for elements, transforms, moved, blender in reports:
        for name, frames in blender.items():
            recorder.blender.setdefault(name, set()).update(frames)
        for track, transform in transforms.items():
            recorder.record_camera(transform, track)
        recorder.camera_motion |= moved
        recorder.merge(elements)
    return recorder


def _export_video(plan, frame_count, encode):
    return video_encoder.export(ffmpeg=FFMPEG, source=plan.video_path, size=CANVAS_SIZE,
                                fps=FRAMES_PER_SECOND, frame_count=frame_count, crf=VIDEO_CRF,
                                decode_filter=frame_filters(CANVAS_SIZE, FRAMES_PER_SECOND, COLOR_GRADE_FILTER),
                                video_filter=output_filter(GRAIN_STRENGTH), output=plan.output_path, render=encode)


def review_plan(plan):
    """Check the selected words against the headline and visible channel in this edit."""
    words = selected_transcript(plan.video_path, plan.transcript_path)
    issues = review_words(plan.output_path, words, plan.opening_text)
    issues.extend(short_shot_issues(plan))
    if not plan.silent_text:
        issues.extend(review_exchanges(words))
        for finding in channel_overlaps(words, planned_labels(plan), FRAMES_PER_SECOND):
            issues.append({"code": finding.rule_id, "time": finding.seconds[0][0] if finding.seconds else 0,
                           "advice": f"{finding.message} {finding.fix}"})
    return issues


def _announce_review(plan):
    for issue in review_plan(plan):
        print(f"  · {issue['code']} en {issue['time']:.2f} s · {issue['advice']}", flush=True)


def _mix_sound(plan, audio_path, dialogue):
    """The mix of the reel and its loudness. It only reads the plan, so it runs while the graphics are prepared."""
    if plan.silent_text:
        soundtrack = build_silent_soundtrack(plan.take_sound, _frame_count(plan) / FRAMES_PER_SECOND, audio_path,
                                             plan.music_path, plan.music_level_db)
    else:
        music = BackgroundMusic(plan.music_path, plan.music_level_db) if plan.music_path else None
        soundtrack = build_soundtrack(dialogue, plan.sound_events, audio_path, music,
                                      duck_effects=plan.duck_effects, rests=reel_preferences(project_fields(plan.output_path)).rests)
    return soundtrack, normalization_for_input(["-i", audio_path], f"la mezcla de «{os.path.basename(plan.output_path)}»", FFMPEG)


def _announce_sound(plan):
    with_music = " y la música de fondo" if plan.music_path else ""
    print("[2/3] Armando el sonido de la pieza sin voz…" if plan.silent_text else
          f"[2/3] Mezclando tu voz con los efectos de sonido{with_music}…", flush=True)


def _report_sound(plan, soundtrack, loudness):
    if not plan.silent_text and soundtrack.music is not None:
        pauses = soundtrack.music.pause_above_voice_db
        in_pauses = f", {pauses:+.1f} dB en las pausas" if pauses is not None else ""
        print(f"  · música «{soundtrack.music.file}»: {soundtrack.music.above_voice_db:+.1f} dB de la voz mientras "
              f"hablás{in_pauses}", flush=True)
    print(f"  · volumen: {loudness.describe()}", flush=True)


def _review_copy(plan, story, mode, variants, frame_count, eye_track, workers):
    try:
        filtered = review_layers(plan, story, mode, variants)
        render_proof(filtered, frame_count, eye_track, workers, mode)
    except (OSError, ValueError, RuntimeError) as error:
        if mode != DIAGNOSTIC:
            raise
        print(f"  · aviso: diagnóstico sin palabras pendiente. {error}", flush=True)


@with_plan_fonts
def render(plan, *, proofs=(), replacements=None):
    """Include only approved review passes. Unapproved renders never start implicitly."""
    if not isinstance(proofs, (list, tuple)) or any(mode not in (AUTONOMY, DIAGNOSTIC) for mode in proofs):
        raise ValueError("Las pruebas admitidas son autonomy e independence.")
    check_direction(plan)
    check_blender_plan(plan)
    with TemporaryDirectory(prefix="kinetic-") as folder:
        _render(plan, os.path.join(folder, "mix.wav"), proofs, replacements or {})


def _render(plan, audio_path, proofs, replacements):
    _use_utf8_output()
    started = clock.time()
    destination = version_destination(plan.output_path)
    transcript = selected_transcript(plan.video_path, plan.transcript_path)
    story = before_render(destination, transcript, _frame_count(plan) / FRAMES_PER_SECOND, silent=plan.silent_text)
    fields = project_fields(plan.output_path)
    dialogue = None
    if not plan.silent_text:
        scoped = bool(story or dict(fields).get("para") or has_selection(destination))
        dialogue = prepare_voice(plan.video_path, plan.output_path, transcript,
                                 enabled=scoped and reel_preferences(fields).studio_voice)
    _announce_review(plan)
    video_cut_times = _video_cut_times(plan.video_path)
    if not plan.silent_text:
        warn_before_mix(plan.video_path, video_cut_times, plan.sound_events, transcript_path=plan.transcript_path)
    wait_for_table = raster.start_color_table(COLOR_GRADE)
    with ThreadPoolExecutor(1) as mixer:
        sound = mixer.submit(_mix_sound, plan, audio_path, dialogue)
        frame_count, eye_track = _prepare(plan, video_cut_times=video_cut_times)
        _prime_scenes(plan, frame_count, eye_track)
        _announce_sound(plan)
        soundtrack, loudness = sound.result()
    _report_sound(plan, soundtrack, loudness)
    lift = plan.playback_lift_db
    if lift is None:
        lift = STUDIO_LIFT_DB if dialogue and dialogue.all_human else 0.0
    audio_filter = playback_filter(loudness, lift)
    if lift:
        print(f"  · volumen de escucha: +{lift:g} dB con control de picos", flush=True)
    for peak in soundtrack.speech_overlaps:
        print(f"  · Revisá la voz en {peak[SOUND_EFFECT_TIME_KEY]:.3f} s. Los efectos juntos quedan a "
              f"{peak[SOUND_OVERLAP_DB_KEY]:+.1f} dB de ese tramo. Escuchá la palabra con y sin efectos.", flush=True)
    workers = render_workers(plan)
    for mode in (AUTONOMY, DIAGNOSTIC):
        if mode in proofs:
            _review_copy(plan, story, mode, replacements.get(mode), frame_count, eye_track, workers)
    in_parallel = f" en {workers} procesos" if workers > 1 else ""
    print(f"[3/3] Dibujando {frame_count} cuadros{in_parallel}…", flush=True)
    wait_for_table()
    completed = None

    def encode(device_args, video_args, destination):
        nonlocal completed
        completed = _draw_attempt(plan, frame_count, eye_track, audio_path, audio_filter, workers,
                                  device_args, video_args, destination)

    codec = _export_video(plan, frame_count, encode)
    if not plan.silent_text and story:
        include_subtitles(plan.output_path, transcript, frame_count / FRAMES_PER_SECOND, FFMPEG)
    print(f'  · codificador de video: {codec}', flush=True)
    layout_path = completed.write(plan.output_path, frame_count, transitions=transition_times(plan),
                                  hyperframes=plan.hyperframes_used, silent_text=plan.silent_text)
    if not plan.silent_text:
        _copy_input_companions(plan.video_path, plan.output_path, transcript_path=plan.transcript_path)
    sound_path = write_sound_record(plan.output_path, soundtrack)
    measured = "el sonido de la pieza" if plan.silent_text else "efectos de sonido y música medidos contra la voz"
    print(f"  · {measured}: {os.path.basename(sound_path)}", flush=True)
    print(f"  · dónde quedó cada texto y cada gráfico: {os.path.basename(layout_path)}", flush=True)
    print(f"✔ {plan.output_path} ({clock.time() - started:.0f} s)", flush=True)


def _read_still(video_path, frame_index, size):
    """El cuadro pedido buscándolo directo. Los últimos cuadros pueden no existir (el render los completa repitiendo
    el último, por redondeo): en ese caso se toma el anterior, como hace FrameReader."""
    first_error = None
    for candidate in range(frame_index, max(0, frame_index - TRAILING_REPEAT_LIMIT) - 1, -1):
        try:
            return read_frame_at(video_path, candidate, size, FRAMES_PER_SECOND)
        except VideoReadError as error:
            first_error = first_error or error
    raise first_error


@with_plan_fonts
def render_stills(plan, times, output_folder):
    """Stills in PNG to review the design without rendering the whole video.

    Each frame is sought directly in the video (nothing before it is decoded) and the eye tracking comes from the cache:
    5 frames take a few seconds instead of half a minute. They are the same frames as in the render."""
    check_direction(plan)
    check_blender_plan(plan)
    _use_utf8_output()
    _announce_review(plan)
    os.makedirs(output_folder, exist_ok=True)
    frame_count, eye_track = _prepare(plan)
    _prime_scenes(plan, frame_count, eye_track)
    wanted = {min(frame_count - 1, int(round(time * FRAMES_PER_SECOND))): time for time in times}
    # Cada cuadro es un ffmpeg aparte: se piden todos a la vez (son procesos, no compiten por el GIL).
    with ThreadPoolExecutor(max_workers=STILL_READ_WORKERS) as pool:
        frames = {index: pool.submit(source_still, plan.video_path, index, tuple(eye_track[index]), _eye_span_of(plan))
                  for index in wanted}
        paths = []
        for frame_index in sorted(wanted):
            path = os.path.join(output_folder, f"cuadro_{wanted[frame_index]:06.2f}.png")
            Image.fromarray(_compose(plan, frames[frame_index].result())).save(path, compress_level=STILL_PNG_COMPRESSION)
            paths.append(path)
    print(f"✔ {len(paths)} cuadros en {output_folder}", flush=True)
    return paths
