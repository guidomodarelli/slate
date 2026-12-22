"""Arma un reel con el estilo kinético a partir de un plan (escenas, textos, transiciones y sonidos)."""
import json
import multiprocessing
import os
import pickle
import sys
import tempfile
import time as clock
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field

import numpy as np
from PIL import Image

import kinetic_paths  # noqa: F401  (suma verification/, donde está el contrato de la lista de cortes)
from constants import (ANALYSIS_SIZE, CANVAS_SIZE, CANVAS_WIDTH, COLOR_GRADE_FILTER, EYE_SPAN_SOURCE_PX,
                       FRAMES_PER_SECOND, GRAIN_STRENGTH, TRACKING_SIZE, VIDEO_CRF)
from audio_preflight import warn_before_mix
from editorial_lint.rules.story import review_words
from brand import with_plan_fonts
from fonts import current_brand_fonts, set_brand_fonts
from disk_cache import cache_key, cached_array, file_identity, source_fingerprint
from effects import defocus, idea_glitch
from face_avoidance import keep_off_face
from face_size import EyeSpan, estimate_eye_span, sample_frames
from layout_record import KIND_FACE, KIND_GRAPHIC, LayoutRecorder, element_identity
from legibility import keep_readable
from loudness_normalization import normalization_for_input
from reel_contracts import (CUTS_MANIFEST_SUFFIX, SOUND_EFFECT_ABOVE_VOICE_KEY, SOUND_EFFECT_FAMILY_KEY,
                            SOUND_EFFECT_KIND_KEY, SOUND_EFFECT_LEVEL_KEY, SOUND_EFFECT_TIME_KEY, SOUND_EFFECTS_KEY,
                            SOUND_LIGHT_LEAKS_KEY, SOUND_SCHEMA, SOUND_SUFFIX, SOUND_VOICE_REFERENCE_KEY, WORD_END_KEY,
                            WORD_START_KEY, WORD_TEXT_KEY, WORDS_SUFFIX, companion_path, find_cuts_manifest,
                            rebase_cuts_manifest)
from reel_contracts import (SOUND_MUSIC_ABOVE_VOICE_KEY, SOUND_MUSIC_END_KEY, SOUND_MUSIC_FILE_KEY, SOUND_MUSIC_KEY,
                            SOUND_MUSIC_LEVEL_KEY, SOUND_MUSIC_PAUSE_ABOVE_VOICE_KEY, SOUND_MUSIC_START_KEY)
from safe_layout import warn_about_scenes
from scenes import FrameContext, GraphicCutaway, TalkingScene
from segmentation import wall_foreground_share
from sound import MUSIC_DEFAULT_LEVEL_DB, BackgroundMusic, build_silent_soundtrack, build_soundtrack
from text_layers import BEHIND_LAYER, FRONT_LAYER, WordBlock
from tracking import doubtful_stretches, load_eye_track, track_eye_band_with_similarity
from transcript import CutList, Transcript, TranscriptError
from thresholds import KIT_FOLDER
from video_io import (FFMPEG, TRAILING_REPEAT_LIMIT, FrameEncodingError, FrameReader, FrameWriter, VideoReadError,
                      frame_filters, output_filter, probe_duration, read_frame_at)

PROGRESS_EVERY_FRAMES = 50
# Cada cuadro se dibuja aparte del anterior, así que el render reparte los cuadros entre varios procesos.
# KINETIC_WORKERS=1 dibuja en un solo proceso (como antes); por defecto, hasta 6 dejando dos núcleos libres.
RENDER_WORKERS_VARIABLE = "KINETIC_WORKERS"
MAX_DEFAULT_RENDER_WORKERS = 6
FREE_CORES = 2
FRAMES_IN_FLIGHT_PER_WORKER = 2
MAIN_MODULE_MARK = b"__main__"
STILL_READ_WORKERS = max(2, min(8, os.cpu_count() or 2))
# Los cuadros sueltos son para mirar: compresión baja, que escribe rápido y no pierde nada (PNG siempre es sin pérdida)
STILL_PNG_COMPRESSION = 1
FACE_ELEMENT_ID = "face"
FACE_LABEL = "cara"
BEHIND_ID_SUFFIX = "-behind"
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
    light_leaks: list = field(default_factory=list)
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
    silent_text: bool = False
    take_sound: str = None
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


def _scene_at(scenes, time):
    for scene in scenes:
        if scene.start <= time < scene.end:
            return scene
    return scenes[-1]


def _draw(block, index, canvas, time, layer, recorder, behind_person=False):
    """Dibuja un bloque de texto o un gráfico; si se está registrando el layout, anota dónde quedó.

    behind_person dice si lo que se dibuja queda de verdad detrás de la persona: la capa de atrás en una escena con
    máscara. En una escena sin máscara (la ventana de presentación, por ejemplo) las palabras de atrás se dibujan
    encima y cuentan como adelante, con otro id: así el chequeo de la cara las controla."""
    if recorder is None:
        block.draw(canvas, time, layer)
        return
    element_id, kind, label, scene = element_identity(block, index)
    unmasked_of = element_id + BEHIND_ID_SUFFIX if layer == BEHIND_LAYER and not behind_person else None
    with recorder.element(element_id + (BEHIND_ID_SUFFIX if behind_person else ""), kind, label, canvas,
                          behind_person=behind_person, scene=scene, unmasked_of=unmasked_of):
        block.draw(canvas, time, layer)


def _element_time(element, time):
    """El momento en que se dibuja un elemento en el cuadro de time: los textos van adelantados (WordBlock.moment_at)
    para que cada palabra termine de entrar cuando empieza a sonar; los gráficos, en su momento (sus toques ya van con
    la voz)."""
    return element.moment_at(time) if isinstance(element, WordBlock) else time


def _compose(plan, context, recorder=None):
    """Un cuadro completo: base de la escena, textos (los de atrás quedan detrás de la persona) y transiciones.
    Con recorder (un LayoutRecorder), anota dónde quedó cada texto, cada gráfico y la cara."""
    time = context.time
    scene = _scene_at(plan.scenes, time)
    canvas = scene.render(context).convert("RGBA")
    if plan.glitch_start is not None and scene.start == plan.glitch_start:
        canvas = idea_glitch(canvas, time, scene.start)
    if isinstance(scene, GraphicCutaway) and scene.speaker_corner is not None:
        from speaker_window import draw_window
        draw_window(canvas, context, scene.speaker_corner)
    visible = [(index, block) for index, block in enumerate(plan.text_blocks, 1)
               if block.is_visible(_element_time(block, time))]
    behind = [(index, block) for index, block in visible if block.has_words_behind()]
    mask = scene.subject_mask(context) if behind and scene.supports_subject_mask else None
    if behind and mask is not None:
        layered = canvas.copy()
        with (recorder.occluded_by(mask) if recorder is not None else nullcontext()):
            for index, block in behind:
                _draw(block, index, layered, _element_time(block, time), BEHIND_LAYER, recorder, behind_person=True)
        canvas = Image.composite(canvas, layered, mask)
    else:
        for index, block in behind:   # sin máscara, la capa de atrás queda encima de la persona
            _draw(block, index, canvas, _element_time(block, time), BEHIND_LAYER, recorder, behind_person=False)
    for index, block in visible:
        _draw(block, index, canvas, _element_time(block, time), FRONT_LAYER, recorder)
    if recorder is not None:
        face = scene.face_box(context)
        if face is not None:
            recorder.add_box(FACE_ELEMENT_ID, KIND_FACE, FACE_LABEL, face)
            recorder.add_eye_point(FACE_ELEMENT_ID, scene.eye_point(context))
        for part in scene.layout_parts(time):   # lo que la escena dibuja encima de su fondo (robotito, celular…)
            recorder.add_box(part.id, KIND_GRAPHIC, part.label, part.box, part.look,
                             scene=getattr(scene, "layout_scene", None))
    frame = np.asarray(canvas.convert("RGB"))
    for leak in plan.light_leaks:
        frame = leak.apply(frame, time)
    for pixelate in plan.pixelates:
        frame = pixelate.apply(frame, time)
    if plan.defocus_intro:
        frame = defocus(frame, time)
    return frame


def _video_cut_times(video_path):
    """Dónde cae cada corte del video de entrada, según su lista de cortes (<video>.cuts.json): ahí la cara puede
    saltar aunque el plan no cambie de ángulo. Sin lista (o con una sin cortes verificables), ninguno."""
    try:
        return list(CutList.load_for(video_path).boundaries)
    except TranscriptError:
        return []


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


def _eye_track(plan, frame_count):
    """El seguimiento de ojos de todo el video, en píxeles del crudo (un centro por cuadro).

    Con plan.eye_track_path se usan esos ojos medidos. Si no, se siguen desde plan.eye_tracking_start (tracking.py) y
    se avisa si hay tramos dudosos. El seguimiento se guarda en la caché en disco: la segunda corrida con el mismo
    video, el mismo punto de arranque y los mismos cortes lo lee en milisegundos (idéntico) en vez de recalcularlo."""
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


def _prepare(plan):
    """Lo que se hace antes de dibujar: cuántos cuadros hay, avisar si un gráfico de una escena cae en una zona de
    Instagram (safe_layout.warn_about_scenes), el seguimiento de ojos, el tamaño de la cara (face_size.py: la caja de
    la cara usa la distancia entre los ojos de verdad si se grabó de lejos), que los textos de detrás de la persona se
    lleguen a leer (legibility.py: los sube o los pasa adelante si la cabeza los tapa siempre) y que los gráficos que
    van al costado de la cara no la tapen (face_avoidance.py: los corre hacia el costado del área segura y, si la cara
    se mueve, los mueve con ella: saltan en los cortes del plan y del video, y en una misma toma se deslizan)."""
    duration = probe_duration(plan.video_path)
    frame_count = int(duration * FRAMES_PER_SECOND)
    from kinetic_graphics import prepare_graphics
    for scene in plan.scenes:
        if isinstance(scene, GraphicCutaway):
            scene.speaker_corner = None
    prepare_graphics(plan.text_blocks, premium=plan.premium)
    warn_about_scenes(plan.scenes, frame_count, _scene_at)
    _warn_if_the_wall_breaks_the_mask(plan, frame_count)
    print("[1/3] Siguiendo tus ojos cuadro a cuadro…", flush=True)
    eye_track = _eye_track(plan, frame_count)
    plan.eye_span_in_use = _measure_eye_span(plan, frame_count, eye_track).in_use
    keep_readable(plan, frame_count, eye_track,
                  lambda frame_index: _read_still(plan.video_path, frame_index, ANALYSIS_SIZE), _scene_at)
    keep_off_face(plan, frame_count, eye_track, plan.eye_span_in_use, _scene_at,
                  video_cut_times=_video_cut_times(plan.video_path))
    _prepare_cutaways(plan, frame_count)
    from composition import check_split_layout
    check_split_layout(plan, frame_count, eye_track, _scene_at)
    return frame_count, eye_track


def _prepare_cutaways(plan, frame_count):
    from constants import PIXELATE_HALF_SECONDS
    from speaker_window import place_windows
    place_windows(plan, frame_count)
    plan.glitch_start = None
    if plan.idea_glitch:
        for scene in plan.scenes:
            if not isinstance(scene, GraphicCutaway) or scene.start <= 0:
                continue
            if not any(abs(event.time - scene.start) <= 1 / FRAMES_PER_SECOND for event in plan.sound_events):
                continue
            if all(
                abs(effect.peak_time - scene.start) > PIXELATE_HALF_SECONDS + 2 / FRAMES_PER_SECOND
                for effect in plan.pixelates
            ):
                plan.glitch_start = scene.start
                break


def _frames(plan, frame_count, eye_track):
    display_reader = FrameReader(plan.video_path, CANVAS_SIZE, FRAMES_PER_SECOND, COLOR_GRADE_FILTER)
    analysis_reader = FrameReader(plan.video_path, ANALYSIS_SIZE, FRAMES_PER_SECOND)
    try:
        for frame_index in range(frame_count):
            display = Image.fromarray(display_reader.read())
            analysis = analysis_reader.read()
            yield frame_index, FrameContext(frame_index / FRAMES_PER_SECOND, display, analysis, tuple(eye_track[frame_index]),
                                            eye_span=_eye_span_of(plan))
    finally:
        display_reader.close()
        analysis_reader.close()


def _copy_cuts_manifest(video_path, output_path):
    """Si el video de entrada trae su lista de cortes (<video>.cuts.json, o <video>.cortes.json en proyectos
    anteriores), la deja junto al reel como <reel>.cuts.json: el verificador la usa para revisar que ningún corte se
    coma el final de una palabra. Las rutas se escriben con «/», que sirve en Windows, Mac y Linux."""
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


def _copy_transcript(video_path, output_path):
    """Leaves the transcript of the input video (<video>.words.json) next to the reel as <reel>.words.json.

    The reel keeps the timeline of its input video (it starts at the same moment and has the same frames), so every
    word keeps its times. The verifier reads it by default to check that the last word sounds complete and that the
    reel ends with the closing question, and it is the one to pass to «reloop.py upload --transcript». Without a
    transcript next to the input video nothing is written, as before; a transcript that does not have the shape of the
    contract (reel_contracts.py: [{"word", "start", "end"}, …]) is not copied either. Both cases are reported."""
    source = companion_path(video_path, WORDS_SUFFIX)
    target = companion_path(output_path, WORDS_SUFFIX)
    if not os.path.exists(source):
        stale = (f"; ojo: al lado del reel quedó «{os.path.basename(target)}» de antes, que puede no ser la de este reel"
                 if os.path.exists(target) else "")
        print(f"  · aviso: no hay «{os.path.basename(source)}»: el reel sale sin su transcripción y el verificador "
              f"mide el final solo por volumen{stale}", flush=True)
        return
    words = _read_transcript(source)
    if words is not None:
        _write_reel_companion(target, words, source)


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


def _write_reel_companion(target, data, source):
    """Writes data as JSON next to the reel (target). A different file already there is replaced, because the reel
    was just rendered from this input video and the old file no longer describes it, and the output says so."""
    replaced = _differs_from_file(target, data)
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


def _copy_input_companions(video_path, output_path):
    """Leaves next to the reel the files of its input video that describe the reel too: its cuts list and its
    transcript."""
    _copy_cuts_manifest(video_path, output_path)
    _copy_transcript(video_path, output_path)


def _music_record(soundtrack):
    """The "music" entry of the sound record (one track for the whole reel), or an empty list without music."""
    music = soundtrack.music
    if music is None:
        return []
    return [{SOUND_MUSIC_FILE_KEY: music.file, SOUND_MUSIC_START_KEY: 0.0, SOUND_MUSIC_END_KEY: music.duration,
             SOUND_MUSIC_LEVEL_KEY: music.level_db, SOUND_MUSIC_ABOVE_VOICE_KEY: music.above_voice_db,
             SOUND_MUSIC_PAUSE_ABOVE_VOICE_KEY: music.pause_above_voice_db}]


def write_sound_record(output_path, light_leaks, soundtrack):
    """Deja al lado del reel su <reel>.sound.json (contrato en verification/reel_contracts.py): los destellos del plan y
    cada efecto de sonido medido contra la voz en la mezcla. Con él, el verificador controla que no vuelvan los
    destellos, que los efectos de interfaz no sobresalgan de la voz y que los «boom» no se amontonen (sound_checks.py).
    Devuelve su ruta."""
    record = {"schema": SOUND_SCHEMA,
              SOUND_VOICE_REFERENCE_KEY: None if soundtrack.voice_reference_dbfs is None
              else round(float(soundtrack.voice_reference_dbfs), 1),
              SOUND_LIGHT_LEAKS_KEY: [round(float(leak.peak_time), 3) for leak in light_leaks],
              SOUND_EFFECTS_KEY: [{SOUND_EFFECT_TIME_KEY: round(float(effect.time), 3),
                                   SOUND_EFFECT_KIND_KEY: effect.kind, SOUND_EFFECT_FAMILY_KEY: effect.family,
                                   SOUND_EFFECT_LEVEL_KEY: effect.level,
                                   SOUND_EFFECT_ABOVE_VOICE_KEY: effect.above_voice_db}
                                  for effect in soundtrack.effects],
              SOUND_MUSIC_KEY: _music_record(soundtrack)}
    path = companion_path(output_path, SOUND_SUFFIX)
    with open(path, "w", encoding="utf-8") as record_file:
        json.dump(record, record_file, ensure_ascii=False, indent=1)
    return path


def render_workers():
    """Cuántos procesos dibujan los cuadros: KINETIC_WORKERS, o hasta 6 dejando dos núcleos libres."""
    configured = os.environ.get(RENDER_WORKERS_VARIABLE, "").strip()
    if configured:
        try:
            return max(1, int(configured))
        except ValueError:
            print(f"  · aviso: {RENDER_WORKERS_VARIABLE}=«{configured}» no es un número; uso los procesos de siempre",
                  flush=True)
    return max(1, min(MAX_DEFAULT_RENDER_WORKERS, (os.cpu_count() or 1) - FREE_CORES))


_worker_plan = None


def _start_worker(plan_bytes):
    global _worker_plan
    _use_utf8_output()
    _worker_plan = pickle.loads(plan_bytes)
    set_brand_fonts(_worker_plan.brand_fonts)


def _draw_in_worker(frame_index, display, analysis, eye_center):
    """Un cuadro dibujado en un proceso aparte, con las cajas de su layout (que el proceso principal junta)."""
    context = FrameContext(frame_index / FRAMES_PER_SECOND, Image.fromarray(display), analysis, eye_center,
                           eye_span=_eye_span_of(_worker_plan))
    with LayoutRecorder(CANVAS_SIZE, FRAMES_PER_SECOND) as recorder:
        recorder.begin_frame(frame_index)
        frame = _compose(_worker_plan, context, recorder)
        return frame, recorder.as_dict(frame_index + 1)["elements"], recorder.first_transforms


@contextmanager
def _without_main_script():
    """En Windows cada proceso nuevo vuelve a correr el script principal (el plan): armaría todo otra vez e imprimiría
    sus avisos una vez por proceso. Mientras arrancan se le esconde la ruta del script; el plan les llega ya armado."""
    main = sys.modules.get("__main__")
    saved = main.__dict__.pop("__file__", None) if main is not None else None
    try:
        yield
    finally:
        if saved is not None:
            main.__file__ = saved


def _raw_frames(plan, frame_count, eye_track):
    display_reader = FrameReader(plan.video_path, CANVAS_SIZE, FRAMES_PER_SECOND, COLOR_GRADE_FILTER)
    analysis_reader = FrameReader(plan.video_path, ANALYSIS_SIZE, FRAMES_PER_SECOND)
    try:
        for frame_index in range(frame_count):
            yield frame_index, display_reader.read(), analysis_reader.read(), tuple(eye_track[frame_index])
    finally:
        display_reader.close()
        analysis_reader.close()


def _plan_for_workers(plan, workers):
    """El plan empaquetado para los otros procesos, o None si hay que dibujar en uno solo (un proceso pedido, o un
    plan con piezas propias del script principal, que los otros procesos no conocen)."""
    if workers <= 1:
        return None
    try:
        plan_bytes = pickle.dumps(plan, protocol=pickle.HIGHEST_PROTOCOL)
    except (pickle.PicklingError, TypeError, AttributeError) as error:
        print(f"  · aviso: el plan no se puede repartir entre procesos ({error}); dibujo en uno solo", flush=True)
        return None
    if MAIN_MODULE_MARK in plan_bytes:
        print("  · aviso: el plan usa clases o funciones definidas en el mismo plan; dibujo en un solo proceso", flush=True)
        return None
    return plan_bytes


def _progress(frame_index, frame_count, started):
    if frame_index % PROGRESS_EVERY_FRAMES == 0:
        print(f"      {frame_index:4d}/{frame_count} cuadros · {clock.time() - started:5.0f} s", flush=True)


def _draw_sequentially(plan, frame_count, eye_track, writer, recorder, started):
    for frame_index, context in _frames(plan, frame_count, eye_track):
        recorder.begin_frame(frame_index)
        writer.write(_compose(plan, context, recorder))
        _progress(frame_index, frame_count, started)


def _draw_in_parallel(plan_bytes, workers, plan, frame_count, eye_track, writer, recorder, started):
    """Reparte los cuadros entre procesos y los escribe en orden. Nunca hay más de unos pocos cuadros en vuelo: el
    video no se carga entero en memoria."""
    with _without_main_script():
        pool = multiprocessing.get_context("spawn").Pool(workers, initializer=_start_worker, initargs=(plan_bytes,))
    try:
        pending = deque()
        for frame_index, display, analysis, eye_center in _raw_frames(plan, frame_count, eye_track):
            pending.append((frame_index, pool.apply_async(_draw_in_worker, (frame_index, display, analysis, eye_center))))
            while len(pending) >= workers * FRAMES_IN_FLIGHT_PER_WORKER:
                _write_next(pending, writer, recorder, frame_count, started)
        while pending:
            _write_next(pending, writer, recorder, frame_count, started)
        pool.close()
    finally:
        pool.terminate()
        pool.join()


def _write_next(pending, writer, recorder, frame_count, started):
    frame_index, result = pending.popleft()
    frame, elements, transforms = result.get()
    for track, transform in transforms.items():
        recorder.record_camera(transform, track)
    writer.write(frame)
    recorder.merge(elements)
    _progress(frame_index, frame_count, started)


def _prime_scenes(plan, frame_count, eye_track):
    """Lo que una escena guarda de un cuadro fijo se arma antes de dibujar, igual en un proceso o en varios."""
    def frame_at(time):
        return min(frame_count - 1, int(round(time * FRAMES_PER_SECOND)))

    def read_display(time):
        return Image.fromarray(_read_still(plan.video_path, frame_at(time), CANVAS_SIZE, COLOR_GRADE_FILTER))

    def eye_center_at(time):
        return tuple(eye_track[frame_at(time)])
    for scene in plan.scenes:
        if hasattr(scene, "prime"):
            scene.prime(read_display, eye_center_at)


def _draw_attempt(plan, frame_count, eye_track, audio_path, audio_filter, workers, plan_bytes, started,
                  device_args, video_args, destination):
    """Restart both readers and the layout from frame zero for every encoding attempt."""
    with LayoutRecorder(CANVAS_SIZE, FRAMES_PER_SECOND) as recorder, FrameWriter(
        destination, CANVAS_SIZE, FRAMES_PER_SECOND, audio_path, VIDEO_CRF, GRAIN_STRENGTH,
        audio_filter, device_args=device_args, video_args=video_args
    ) as writer:
        if plan_bytes:
            _draw_in_parallel(plan_bytes, workers, plan, frame_count, eye_track, writer, recorder, started)
        else:
            _draw_sequentially(plan, frame_count, eye_track, writer, recorder, started)
    return recorder


def _export_video(plan, frame_count, encode):
    """Keep drawing errors distinct from encoder failures, including on kits predating the selector."""
    tools = os.path.join(KIT_FOLDER, "tools")
    if not os.path.isfile(os.path.join(tools, "video_encoder.py")):
        with tempfile.TemporaryDirectory(dir=os.path.dirname(os.path.abspath(plan.output_path))) as folder:
            destination = os.path.join(folder, "reel.mp4")
            encode([], None, destination)
            os.replace(destination, plan.output_path)
        return "libx264"

    if tools not in sys.path:
        sys.path.append(tools)
    import video_encoder

    def attempt(device_args, video_args, destination):
        try:
            encode(device_args, video_args, destination)
        except FrameEncodingError as error:
            raise video_encoder.EncodingError(str(error)) from error

    return video_encoder.export(ffmpeg=FFMPEG, source=plan.video_path, size=CANVAS_SIZE,
                                fps=FRAMES_PER_SECOND, frame_count=frame_count, crf=VIDEO_CRF,
                                decode_filter=frame_filters(CANVAS_SIZE, FRAMES_PER_SECOND, COLOR_GRADE_FILTER),
                                video_filter=output_filter(GRAIN_STRENGTH), output=plan.output_path, render=attempt)


def review_plan(plan):
    """Check the approved caption file and the actual headline, independently of the source sidecar."""
    words = plan.transcript_path or companion_path(plan.video_path, WORDS_SUFFIX)
    return review_words(plan.output_path, words, plan.opening_text)


def _mix_voice(plan, audio_path):
    music = BackgroundMusic(plan.music_path, plan.music_level_db) if plan.music_path else None
    with_music = " y la música de fondo" if music else ""
    print(f"[2/3] Mezclando tu voz con los efectos de sonido{with_music}…", flush=True)
    soundtrack = build_soundtrack(plan.video_path, plan.sound_events, audio_path, music, duck_effects=plan.duck_effects)
    if soundtrack.music is not None:
        pauses = soundtrack.music.pause_above_voice_db
        in_pauses = f", {pauses:+.1f} dB en las pausas" if pauses is not None else ""
        print(f"  · música «{soundtrack.music.file}»: {soundtrack.music.above_voice_db:+.1f} dB de la voz mientras "
              f"hablás{in_pauses}", flush=True)
    return soundtrack


def _mix_silent_piece(plan, frame_count, audio_path):
    print("[2/3] Armando el sonido de la pieza sin voz…", flush=True)
    return build_silent_soundtrack(plan.take_sound, frame_count / FRAMES_PER_SECOND, audio_path, plan.music_path,
                                   plan.music_level_db)


@with_plan_fonts
def render(plan):
    _use_utf8_output()
    started = clock.time()
    for issue in review_plan(plan):
        print(f"  · {issue['code']} en {issue['time']:.2f} s · {issue['advice']}", flush=True)
    if not plan.silent_text:
        warn_before_mix(plan.video_path, _video_cut_times(plan.video_path), plan.sound_events)
    frame_count, eye_track = _prepare(plan)
    _prime_scenes(plan, frame_count, eye_track)
    audio_path = os.path.splitext(plan.output_path)[0] + ".mezcla.wav"
    soundtrack = _mix_silent_piece(plan, frame_count, audio_path) if plan.silent_text else _mix_voice(plan, audio_path)
    loudness = normalization_for_input(["-i", audio_path], f"la mezcla de «{os.path.basename(plan.output_path)}»", FFMPEG)
    print(f"  · volumen: {loudness.describe()}", flush=True)
    workers = render_workers()
    plan_bytes = _plan_for_workers(plan, workers)
    in_parallel = f" en {workers} procesos" if plan_bytes else ""
    print(f"[3/3] Dibujando {frame_count} cuadros{in_parallel}…", flush=True)
    completed = None

    def encode(device_args, video_args, destination):
        nonlocal completed
        completed = _draw_attempt(plan, frame_count, eye_track, audio_path, loudness.audio_filter, workers,
                                  plan_bytes, started, device_args, video_args, destination)

    codec = _export_video(plan, frame_count, encode)
    print(f'  · codificador de video: {codec}', flush=True)
    transitions = [effect.peak_time for effect in plan.pixelates]
    if plan.glitch_start is not None:
        transitions.append(plan.glitch_start)
    transitions.extend(moment for scene in plan.scenes if isinstance(scene, TalkingScene)
                       for moment in scene.timeline.cut_times() if scene.start <= moment < scene.end)
    layout_path = completed.write(plan.output_path, frame_count, transitions=transitions, silent_text=plan.silent_text)
    os.remove(audio_path)
    if not plan.silent_text:
        _copy_input_companions(plan.video_path, plan.output_path)
    sound_path = write_sound_record(plan.output_path, plan.light_leaks, soundtrack)
    measured = "el sonido de la pieza" if plan.silent_text else "destellos, efectos de sonido y música medidos contra la voz"
    print(f"  · {measured}: {os.path.basename(sound_path)}", flush=True)
    print(f"  · dónde quedó cada texto y cada gráfico: {os.path.basename(layout_path)}", flush=True)
    print(f"✔ {plan.output_path} ({clock.time() - started:.0f} s)", flush=True)


def _read_still(video_path, frame_index, size, extra_filter=None):
    """El cuadro pedido buscándolo directo. Los últimos cuadros pueden no existir (el render los completa repitiendo
    el último, por redondeo): en ese caso se toma el anterior, como hace FrameReader."""
    first_error = None
    for candidate in range(frame_index, max(0, frame_index - TRAILING_REPEAT_LIMIT) - 1, -1):
        try:
            return read_frame_at(video_path, candidate, size, FRAMES_PER_SECOND, extra_filter)
        except VideoReadError as error:
            first_error = first_error or error
    raise first_error


@with_plan_fonts
def render_stills(plan, times, output_folder):
    """Cuadros sueltos en PNG para revisar el diseño sin renderizar todo el video.

    Cada cuadro se busca directo en el video (no se decodifica todo lo anterior) y el seguimiento de ojos sale de la
    caché: 5 cuadros tardan unos segundos en vez de medio minuto. Son los mismos cuadros que en el render, salvo el
    tramado de la viñeta (hasta 1 nivel de 255, que no se ve)."""
    _use_utf8_output()
    os.makedirs(output_folder, exist_ok=True)
    frame_count, eye_track = _prepare(plan)
    _prime_scenes(plan, frame_count, eye_track)
    wanted = {min(frame_count - 1, int(round(time * FRAMES_PER_SECOND))): time for time in times}
    # Cada cuadro es un ffmpeg aparte: se piden todos a la vez (son procesos, no compiten por el GIL).
    with ThreadPoolExecutor(max_workers=STILL_READ_WORKERS) as pool:
        displays = {index: pool.submit(_read_still, plan.video_path, index, CANVAS_SIZE, COLOR_GRADE_FILTER)
                    for index in wanted}
        analyses = {index: pool.submit(_read_still, plan.video_path, index, ANALYSIS_SIZE) for index in wanted}
        paths = []
        for frame_index in sorted(wanted):
            context = FrameContext(frame_index / FRAMES_PER_SECOND, Image.fromarray(displays[frame_index].result()),
                                   analyses[frame_index].result(), tuple(eye_track[frame_index]),
                                   eye_span=_eye_span_of(plan))
            path = os.path.join(output_folder, f"cuadro_{wanted[frame_index]:06.2f}.png")
            Image.fromarray(_compose(plan, context)).save(path, compress_level=STILL_PNG_COMPRESSION)
            paths.append(path)
    print(f"✔ {len(paths)} cuadros en {output_folder}", flush=True)
    return paths
