"""Contratos entre el corte (cutting/), el motor kinético (styles/kinetic/) y el verificador (verification/): lo que
uno escribe y otro lee, escrito una sola vez. Cambiar un valor acá lo cambia para los tres.

Qué es contrato y quién lo usa:
  · Formato del reel (REEL_SIZE, 1080×1920): el motor dibuja en ese lienzo (constants.py), las zonas de Instagram
    están medidas en él (instagram_zones.py) y el verificador exige ese tamaño (checks.py: «Formato», y un video con
    otro tamaño no es un reel para el hook de subida).
  · Volumen (TARGET_LOUDNESS_LUFS, -14 LUFS integrados): desde el 28/11/2026 (M25) en dos pasadas, primero se mide
    con LOUDNORM_MEASURE_FILTER y después se aplica loudnorm_linear_filter con lo medido (una ganancia fija, sin
    bombeo). Lo corre verification/loudness_normalization.py, que usan el motor (render.py) y la unión de piezas
    (cutting/piece_join.py). LOUDNORM_FILTER sirve de respaldo y para el A/B de la voz
    (cutting/voice_ab.py). El verificador avisa si el reel se aleja del objetivo (checks.py: «Volumen»).
  · Cuts list (<video>.cuts.json): written by cutting/cut.py and cutting/attach_cuts.py (cut_manifest.py); the engine
    reads it to place the plan's cuts (transcript.CutList) and copies it next to each reel with rewritten paths
    (render.py); the verifier reads it to check that no cut eats a word (checks.py). Shape:
    {"fuente": "<raw file, relative to the list>", "transcripcion_fuente": "<raw file>.words.json",
     "segmentos": [[start, end], …]} in seconds of the raw file, or {"sin_cortes_verificables": "<why>"}. Since
    3/12/2026, a video joined from clips of different raw files (cutting/join_clips.py, or pieces of different raw
    files in cutting/piece_join.py) uses the multi-source form: {"piezas": [{"fuente", "transcripcion_fuente",
    "segmentos", "duracion"}, …]}, in order, where each piece takes up «duracion» seconds of the video, one after
    another, and its «segmentos» are segments of its own raw file (manifest_pieces and cut_times_in_video read it like
    the single-source one). Paths use «/».
  · Transcripción (<video>.words.json): [{"word", "start", "end"}, …] en segundos, la misma forma que la del kit (la
    leen reel.py y reloop.py), más «conf» en la transcripción precisa. La escriben transcription/ (word_timing.py) y
    cutting/ (cut_words.py, la del corte); la leen el motor (transcript.Transcript), el corte y el verificador
    (checks.load_words). El motor deja la de su video de entrada al lado de cada reel, como <reel>.words.json
    (render.py: el reel tiene la misma línea de tiempo).
  · Layout del reel (<reel>.layout.json, esquema «slate.reel_layout/2»): lo escribe el motor (layout_record.py) y lo
    leen el verificador y la hoja de cuadros (layout_checks.py, contact_sheet.py). Acá están el sufijo, el esquema, los
    tipos de elemento («kind»: text, graphic, face) y los grosores de letra («weight»: heavy, bold, regular); la forma
    completa, con sus claves, está descripta en esos dos módulos. El layout incluye los gráficos de las escenas,
    el registro de cámara y, en la exportación, las transiciones y la huella del MP4.
    La cara puede traer «eyes» (LAYOUT_EYES_KEY), el punto de los ojos que usó el motor en cada cuadro
    y que marca la hoja de revisión.
  · Ojos medidos (<video>.eyes.json): {"descripcion": "<de dónde salen>", "fps": 25, "centros": [[x, y], …]}, un
    centro de los ojos por cuadro en píxeles del crudo (1080×1920). Lo escribe quien mide los ojos (tracking.py:
    write_eye_track, o un script del plan) y lo lee el motor si el plan lo pide (ReelPlan.eye_track_path,
    tracking.load_eye_track); los planes también lo usan para encuadrar.

Cómo se importa: transcription/ y cutting/ ya tienen verification/ en su sys.path (transcription/repo_paths.py y
cutting/cutting_paths.py); el motor lo suma con styles/kinetic/kinetic_paths.py. Este módulo no importa nada del repo:
lo puede cargar cualquiera sin arrastrar el resto del verificador.
"""
import hashlib
import os
from pathlib import Path
import re

# ── Formato del reel ──
REEL_WIDTH = 1080
REEL_HEIGHT = 1920
REEL_SIZE = (REEL_WIDTH, REEL_HEIGHT)

# ── Volumen: -14 LUFS integrados es el estándar de los reels ──
TARGET_LOUDNESS_LUFS = -14.0
LOUDNORM_TRUE_PEAK_DBTP = -1.5
LOUDNORM_RANGE_LU = 11
LOUDNORM_MAX_RANGE_LU = 50   # el máximo que acepta loudnorm para LRA
# Dynamic normalization is the fallback when the first pass cannot measure loudness.
LOUDNORM_FILTER = f"loudnorm=I={TARGET_LOUDNESS_LUFS:g}:TP={LOUDNORM_TRUE_PEAK_DBTP:g}:LRA={LOUDNORM_RANGE_LU:g}"
# Dos pasadas (M25): primero se mide con LOUDNORM_MEASURE_FILTER (imprime un JSON al final) y después se aplica
# loudnorm_linear_filter con lo medido: una sola ganancia fija para todo el reel, que lo deja en -14 sin bombeo. Lo
# corre verification/loudness_normalization.py (lo usan el motor y la unión de piezas).
# Se mide a 192 kHz (lo que usa loudnorm para el pico real) y con loudnorm en su modo lineal sin ganancia (los valores
# «medidos» de relleno solo lo ponen en ese modo): en el modo dinámico, loudnorm mide de menos, más cuanto más corto es
# el audio (medido el 28/11/2026 contra ebur128, el medidor del verificador: el gancho 1 de #4, de 6,4 s, -40,15 en vez
# de -39,78; el cuerpo, de 63 s, -36,77 en vez de -36,65; un audio de prueba de 10 s, -33,88 en vez de -33,68). Así
# medido coincide con ebur128 a la centésima que muestra.
LOUDNORM_SAMPLE_RATE = 192000
REEL_AUDIO_SAMPLE_RATE = 48000   # el sonido del reel (el motor, la unión de piezas y los efectos van a 48 kHz)
LOUDNORM_MEASURE_FILTER = (f"aresample={LOUDNORM_SAMPLE_RATE},loudnorm=I={TARGET_LOUDNESS_LUFS:g}"
                           f":TP={LOUDNORM_TRUE_PEAK_DBTP:g}:LRA={LOUDNORM_RANGE_LU:g}:measured_I={TARGET_LOUDNESS_LUFS:g}"
                           ":measured_TP=-99:measured_LRA=1:measured_thresh=-24:offset=0:linear=true:print_format=json")
# Las claves del JSON de loudnorm que hacen falta para la segunda pasada, y la que dice qué modo usó
LOUDNORM_JSON_KEYS = ("input_i", "input_tp", "input_lra", "input_thresh", "target_offset")
LOUDNORM_JSON_MODE_KEY = "normalization_type"
LOUDNORM_LINEAR_MODE = "linear"


def loudnorm_linear_filter(input_i, input_tp, input_lra, input_thresh, target_offset):
    """La segunda pasada de loudnorm con lo que midió la primera: modo lineal (una ganancia fija). loudnorm solo lo
    usa si los picos entran (input_tp + la ganancia ≤ LOUDNORM_TRUE_PEAK_DBTP); si no, vuelve al modo dinámico, por eso
    quien la arma limita antes los picos (verification/loudness_normalization.py). El rango (LRA) solo cuenta en el modo
    dinámico: si el audio tiene más que LOUDNORM_RANGE_LU, se le da el suyo para que loudnorm no descarte el lineal."""
    allowed_range = min(LOUDNORM_MAX_RANGE_LU, max(float(LOUDNORM_RANGE_LU), round(float(input_lra) + 0.1, 1)))
    return (f"loudnorm=I={TARGET_LOUDNESS_LUFS:g}:TP={LOUDNORM_TRUE_PEAK_DBTP:g}:LRA={allowed_range:g}"
            f":measured_I={float(input_i):.2f}:measured_TP={float(input_tp):.2f}:measured_LRA={float(input_lra):.2f}"
            f":measured_thresh={float(input_thresh):.2f}:offset={float(target_offset):.2f}:linear=true:print_format=json")

# ── Lista de cortes (<video>.cuts.json) ──
CUTS_MANIFEST_SUFFIX = ".cuts.json"
MANIFEST_SOURCE_KEY = "fuente"
MANIFEST_TRANSCRIPTION_KEY = "transcripcion_fuente"
MANIFEST_SEGMENTS_KEY = "segmentos"
# Única forma de subir un reel sin revisar sus cortes: decir por qué (por ejemplo, piezas de varios videos)
MANIFEST_UNVERIFIABLE_KEY = "sin_cortes_verificables"
# Las claves con rutas relativas a la lista: quien copia la lista a otra carpeta las reescribe
MANIFEST_PATH_KEYS = (MANIFEST_SOURCE_KEY, MANIFEST_TRANSCRIPTION_KEY)
# Multi-source form (3/12/2026): {"piezas": [{"fuente", "transcripcion_fuente", "segmentos", "duracion"}, …]}.
# Each piece is a clip with its raw file, its transcript and its segments (seconds of its raw file), and «duracion» is
# the seconds it takes up in the video (it can differ by a few milliseconds from the sum of its segments: it is fitted
# to its frames). The join between two pieces is also a cut.
MANIFEST_PIECES_KEY = "piezas"
MANIFEST_PIECE_DURATION_KEY = "duracion"
# What cut.py did to the audio (cutting/cut_manifest.py and cutting/cleanup.py write them): the editorial linter reads
# whether the breaths were lowered, to count only the ones the cut left at full volume. Missing means cut.py's default.
MANIFEST_OPTIONS_KEY = "opciones"
MANIFEST_LOWER_BREATHS_KEY = "bajar_respiraciones"

# ── Project folder layout (15/12/2026): one folder per version ──
# 3 Edited/<project>/
#   project.txt, plan scripts (*.py)     what the project is and how it is edited
#   cuts/                              transcripts and cuts of the raw files (<raw>.words.json, <raw>_cut.mp4 and their
#                                        .cuts.json/.pauses.json/.eyes.json, <raw>.pause_marks.json)
#   v<N>/                                one version: reel_v<N>.mp4 with ALL its companions (.cuts.json, .words.json,
#                                        .layout.json, .sound.json, .eyes.json, .director.json, .job.json, reel_v<N>.work/)
#                                        and its review/ folder (contact sheets)
#   <piece>/v<N>/                        the same for a project with several pieces (hook-1/v12/reel_v12.mp4)
#   pieces/v<N>/                         hook1_v<N>.mp4, body_v<N>.mp4… of version N, with their companions
# The file keeps the name reel_v<N>.mp4 (it is unique when shared or uploaded). A version folder can also be named
# v10b (a variant of 10): it counts as number 10.
PROFILE_TOKEN = r"[a-z0-9][a-z0-9_-]*"
PROFILE_PATTERN = re.compile(rf"{PROFILE_TOKEN}(?:/{PROFILE_TOKEN})?")


def profile_folder(root, profile):
    """Resolve one owner or owner/project under a fixed root, without following directory links."""
    if not isinstance(profile, str) or not PROFILE_PATTERN.fullmatch(profile):
        raise ValueError("Indicá una persona o persona/proyecto con nombres en minúsculas, números, - o _.")
    owner, _, project = profile.partition("/")
    base = Path(root)
    path = base / owner
    if project:
        from folder_layout import folder_for
        path = folder_for(path, "perfil", "proyectos") / project
    if base.is_symlink() or path.resolve() != base.resolve() / path.relative_to(base):
        raise ValueError(f"Revisá el enlace del perfil {profile}.")
    return path


def profile_file(root, profile, filename):
    """Personal settings are sibling files. Project settings stay inside the project folder."""
    folder = profile_folder(root, profile)
    path = folder / filename if "/" in profile else folder.with_name(profile + "." + filename)
    if path.is_symlink():
        raise ValueError(f"Revisá el enlace a {path.name} en la ficha de {profile}.")
    return path


EDITED_FOLDER = "3 Edited"
CUTS_FOLDER = "cuts"
CUT_SUFFIX = "_cut"
PIECES_FOLDER = "pieces"
WORK_SUFFIX = ".work"           # the private folder of a version rendered by auto_edit.py (reel_v3.work)
VERSION_FOLDER_PATTERN = re.compile(r"v(\d+)[a-z]*")
PROJECT_FILENAME = "project.txt"
PROJECT_SEARCH_LEVELS = 3       # the version folder and two above it (hook-1/v12 -> hook-1 -> Multitas-descargo)


def is_version_folder_name(name):
    """Whether a folder is named like a version: v12, v3, v10b."""
    return VERSION_FOLDER_PATTERN.fullmatch(name) is not None


def unique_fields(pairs):
    """Never silently replace a pending observation with another entry for the same criterion."""
    fields = {}
    for name, value in pairs:
        if name in fields:
            raise ValueError(f"campo duplicado «{name}»")
        fields[name] = value
    return fields


def version_destination(reel_path):
    """Resolve a private director attempt to the version that owns its approved resources."""
    destination = Path(reel_path).absolute()
    stage = destination.parent
    work = stage.parent.parent
    if (stage.name.startswith("attempt-") and stage.parent.name.startswith("render-")
            and work.name == destination.with_suffix(WORK_SUFFIX).name):
        return work.parent / destination.name
    return destination


def versioned_reel(video):
    if not is_version_folder_name(video.parent.name) or EDITED_FOLDER not in video.parts:
        return False
    # Only a folder inside a project holds intermediate pieces. Projects can have any source stem.
    group = video.parent.parent
    return group.name != PIECES_FOLDER or group.parent.name == EDITED_FOLDER


def next_version_number(project_folder):
    """The next free version of a project folder: one more than the highest version folder (v12, v10b). 1 for a folder
    with no versions or that does not exist."""
    taken = [0]
    if os.path.isdir(project_folder):
        for entry in os.scandir(project_folder):
            match = VERSION_FOLDER_PATTERN.fullmatch(entry.name) if entry.is_dir() else None
            if match:
                taken.append(int(match.group(1)))
    return max(taken) + 1


def find_project_file(folder):
    return next(project_files(folder), None)


def project_files(folder):
    """Applicable project files, nearest first: its own or, going up at most
    PROJECT_SEARCH_LEVELS levels, the one of its project (v12 -> hook-1, cuts -> the project). Never the folders
    above «3 Edited»."""
    folder = os.path.abspath(folder)
    for level in range(PROJECT_SEARCH_LEVELS):
        at_root = os.path.basename(folder) == EDITED_FOLDER
        if level and at_root:   # A video saved directly in the edited folder may use its own file.
            break
        path = os.path.join(folder, PROJECT_FILENAME)
        if os.path.isfile(path):
            yield path
        parent = os.path.dirname(folder)
        if at_root or parent == folder:
            break
        folder = parent
    return None


# ── Transcripción (<video>.words.json) ──
STORY_SUFFIX = ".story.json"
WORDS_SUFFIX = ".words.json"
WORD_TEXT_KEY, WORD_START_KEY, WORD_END_KEY = "word", "start", "end"
WORD_CONFIDENCE_KEY = "conf"   # solo en la transcripción precisa (transcription/transcribe.py)
# Since 03/12/2026 «start» and «end» are where the word's voice starts and ends (with 0.05 s of air before the onset),
# not counting breaths, mouth noises, clicks or outside noise: the silence between two words is the «start» of one
# minus the «end» of the previous one. The shape does not change.

# ── Pauses of a cut (<cut>.pauses.json) and the person's marks (<raw>.pause_marks.json) ──
# cutting/cut.py writes and reads them (inner_pauses.py); Reloop shows them so the person can mark each pause.
# <cut>.pauses.json, next to the cut (03/12/2026):
#   {"schema": "slate.cut_pauses/1", "source": "<raw, relative to the list>", "transcript": "<raw>.words.json",
#    "motion_source": "<the video the motion was measured on: always the voice's raw file>",
#    "pauses": [{"id": "<stable>", "segment": <number of the requested segment, from 1>,
#                "before": {"index": <i in the raw file's transcript>, "word": "<text>"},
#                "after": {"index": <i + 1>, "word": "<text>"},
#                "start": <end of the voice of «before», s of the raw>, "end": <onset of the voice of «after»>,
#                "duration": <end - start>, "kind": "<PAUSE_KINDS>", "reasons": ["<why, in Spanish>"],
#                "signals": {"punctuation": "<mark or null>", "motion_ratio": <x or null>,
#                            "energy_jump_db": <dB or null>, "pitch_jump_semitones": <st or null>,
#                            "closing_fall_semitones": <st or null>, "emphasis_word": <bool>,
#                            "voice_inside": <bool>},
#                "confidence": "high" | "low", "confidence_reasons": ["<why it is low>"],
#                "decided_by": "<PAUSE_DECIDERS>", "result_duration": <resulting length, s>, "shortened": <bool>,
#                "mark": <the applied mark, as it is in pause_marks, or null>}, …]}
# The «id» does not change when cutting again: it comes from the raw file and the two words (index and text) in the
# raw file's transcript (pause_id). If it is transcribed again and the words change, it changes, and the old mark is
# orphaned (cut.py warns and ignores it).
# Three layers (Guido, 03/12/2026: «sin inteligencia artificial, y al final revisás con inteligencia artificial esos
# cortes, para que el usuario tenga que decidir menos todavía»): the measurement (cut.py, without AI) classifies each
# pause with a confidence («confidence»: high or low, with «confidence_reasons»: low if a signal is close to its
# threshold or the signals contradict each other); Claude reviews it in the session (cutting/review_pauses.py) and
# leaves its mark; the person only sees what Claude marked «needs_review» and decides in Reloop.
# <raw>.pause_marks.json, in the project folder (written by Reloop and cutting/review_pauses.py; read by cut.py):
#   {"schema": "slate.pause_marks/1", "source": "<raw, relative>",
#    "marks": [{"id": "<of the pause>", "decision": "keep" | "shorten" | "ok", "author": "claude" | "<person: guido…>",
#               "at": "<ISO 8601>", "needs_review": <bool>, "note": "<optional>"}, …]}
# keep: keep the pause as is; shorten: shorten it to a micro pause; ok: the classification is right (cut as the kind
# says). There is at most one Claude mark and one person mark per pause (writing another replaces the same author's).
# Precedence: the person's mark > Claude's > --keep-pause > the measured classification; --keep-pauses (shorten none)
# beats everything. A Claude mark never overrides one from the person. needs_review: Claude is not sure either and it
# is up to the person (that mark's decision still applies until the person marks it). The measurement writes no marks.
PAUSES_SUFFIX = ".pauses.json"
PAUSES_SCHEMA = "slate.cut_pauses/1"
PAUSE_MARKS_SUFFIX = ".pause_marks.json"
PAUSE_MARKS_SCHEMA = "slate.pause_marks/1"
PAUSES_SCHEMA_KEY = "schema"
PAUSES_SOURCE_KEY = "source"
PAUSES_TRANSCRIPT_KEY = "transcript"
PAUSES_MOTION_SOURCE_KEY = "motion_source"
PAUSES_LIST_KEY = "pauses"
PAUSE_ID_KEY = "id"
PAUSE_SEGMENT_KEY = "segment"
PAUSE_BEFORE_KEY, PAUSE_AFTER_KEY = "before", "after"
PAUSE_WORD_INDEX_KEY, PAUSE_WORD_TEXT_KEY = "index", "word"
PAUSE_START_KEY, PAUSE_END_KEY, PAUSE_DURATION_KEY = "start", "end", "duration"
PAUSE_KIND_KEY = "kind"
PAUSE_REASONS_KEY = "reasons"
PAUSE_SIGNALS_KEY = "signals"
PAUSE_DECIDED_BY_KEY = "decided_by"
PAUSE_RESULT_DURATION_KEY = "result_duration"
PAUSE_SHORTENED_KEY = "shortened"
PAUSE_MARK_KEY = "mark"
# Pause kinds: micro (short and natural, left alone), unintentional (a hesitation in the middle of the phrase:
# shortened), sentence (between sentences or after a comma: capped), emphasis (before a stressed word: capped longer),
# action (the person does something, like preparing the mate: kept) and with_voice (untranscribed voice inside, a
# filler: left alone, the draft lists it separately)
PAUSE_KIND_MICRO = "micro"
PAUSE_KIND_UNINTENTIONAL = "unintentional"
PAUSE_KIND_SENTENCE = "sentence"
PAUSE_KIND_EMPHASIS = "emphasis"
PAUSE_KIND_ACTION = "action"
PAUSE_KIND_WITH_VOICE = "with_voice"
PAUSE_KINDS = (PAUSE_KIND_MICRO, PAUSE_KIND_UNINTENTIONAL, PAUSE_KIND_SENTENCE, PAUSE_KIND_EMPHASIS, PAUSE_KIND_ACTION,
               PAUSE_KIND_WITH_VOICE)
# Who decided the resulting length: the classification, the person's or Claude's mark, --keep-pause or --keep-pauses
PAUSE_DECIDED_BY_CLASSIFIER = "classifier"
PAUSE_DECIDED_BY_PERSON_MARK = "person_mark"
PAUSE_DECIDED_BY_CLAUDE_MARK = "claude_mark"
PAUSE_DECIDED_BY_KEEP_PAUSE = "keep_pause"
PAUSE_DECIDED_BY_KEEP_PAUSES = "keep_pauses"
PAUSE_DECIDERS = (PAUSE_DECIDED_BY_CLASSIFIER, PAUSE_DECIDED_BY_PERSON_MARK, PAUSE_DECIDED_BY_CLAUDE_MARK,
                  PAUSE_DECIDED_BY_KEEP_PAUSE, PAUSE_DECIDED_BY_KEEP_PAUSES)
PAUSE_CONFIDENCE_KEY = "confidence"
PAUSE_CONFIDENCE_REASONS_KEY = "confidence_reasons"
PAUSE_CONFIDENCE_HIGH = "high"
PAUSE_CONFIDENCE_LOW = "low"
PAUSE_MARKS_KEY = "marks"
PAUSE_MARK_DECISION_KEY = "decision"
PAUSE_MARK_AUTHOR_KEY = "author"
PAUSE_MARK_AT_KEY = "at"
PAUSE_MARK_NEEDS_REVIEW_KEY = "needs_review"
PAUSE_MARK_NOTE_KEY = "note"
PAUSE_MARK_AUTHOR_CLAUDE = "claude"
PAUSE_MARK_KEEP = "keep"
PAUSE_MARK_SHORTEN = "shorten"
PAUSE_MARK_OK = "ok"
PAUSE_MARK_DECISIONS = (PAUSE_MARK_KEEP, PAUSE_MARK_SHORTEN, PAUSE_MARK_OK)
PAUSE_ID_HASH_CHARACTERS = 10


def pause_id(raw_name, before_index, before_text, after_text):
    """The stable id of the pause between word before_index and the next one of the raw file raw_name (its file
    name, without folders): the first PAUSE_ID_HASH_CHARACTERS hex characters of the SHA-1 of
    «<raw_name>|<before_index>|<before_text>|<after_text>» (texts as they are in the transcript), prefixed with «p».
    Re-cutting the same raw with the same transcript gives the same id."""
    import hashlib
    key = f"{raw_name}|{before_index}|{before_text}|{after_text}"
    return "p" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:PAUSE_ID_HASH_CHARACTERS]

# ── Layout del reel (<reel>.layout.json) ──
EDITORIAL_SUFFIX = ".editorial.json"
JOINED_PIECES_KEY = "piezas_unidas"
JOINED_PATH_KEYS = ("video", "lista")
JOINED_EDITORIAL_KEY = "editorial"
# Leave space between spoken beats, graphic entrances and transition effects.
KINETIC_SOUND_GAP_SECONDS = 1.5
ACCENT_LABEL = "trazo de énfasis"
# The comment a reel answers (styles/kinetic/screen_comment.py) is a graphic whose layout label carries its text. It is
# text to read, not an illustration.
COMMENT_LABEL_PREFIX = "comentario: "
VIDEO_DIGEST = "video_sha256"
TRANSITIONS = "transition_times"
SCENE_LINK = " → "
LAYOUT_SUFFIX = ".layout.json"
LAYOUT_CAMERA_KEY = "camera_motion"
LAYOUT_BLENDER_KEY = "blender_frames"
LAYOUT_UNSTABLE = "unstable_frames"
LAYOUT_SECONDARY_FACE = "secondary_face_frames"
LAYOUT_HYPERFRAMES = "hyperframes"
STILL_INSERT_LABEL = "imagen de apoyo"
CLIP_INSERT_LABEL = "video de apoyo"
LAYOUT_SCHEMA = "slate.reel_layout/2"
# The face box the engine writes in the layout (scenes._face_box_around) and the eye band the verifier derives from it
# (eye_band_box), both in eye spans (the distance between the eyes): the box goes half a face to each side, the forehead
# above and the chin below (measured by eye on EXEN6302). Written once: the engine draws the box with these numbers and
# the verifier finds the eyes inside it with the same ones.
FACE_HALF_WIDTH_EYE_SPANS = 1.1
FACE_ABOVE_EYES_EYE_SPANS = 0.9
FACE_BELOW_EYES_EYE_SPANS = 1.6
# The eye band: a strip across both eyes, half a span above and below the eye line is too wide (it reaches the brows
# and the nose), so it is EYE_BAND_HALF_HEIGHT_EYE_SPANS each way, and EYE_BAND_HALF_WIDTH_EYE_SPANS to each side of
# the center (the eyes sit at 0,5 spans from it, so 0,75 covers both eyes with their outer corners).
EYE_BAND_HALF_HEIGHT_EYE_SPANS = 0.30
EYE_BAND_HALF_WIDTH_EYE_SPANS = 0.75


def eye_band_box(face):
    """The strip over the eyes (x0, y0, x1, y1) inside a layout face box (x0, y0, x1, y1): the eye span is the box's
    height over FACE_ABOVE + FACE_BELOW, the eyes are at the box's center x and FACE_ABOVE spans under its top."""
    span = (face[3] - face[1]) / (FACE_ABOVE_EYES_EYE_SPANS + FACE_BELOW_EYES_EYE_SPANS)
    center_x = (face[0] + face[2]) / 2
    eye_y = face[1] + FACE_ABOVE_EYES_EYE_SPANS * span
    return (center_x - EYE_BAND_HALF_WIDTH_EYE_SPANS * span, eye_y - EYE_BAND_HALF_HEIGHT_EYE_SPANS * span,
            center_x + EYE_BAND_HALF_WIDTH_EYE_SPANS * span, eye_y + EYE_BAND_HALF_HEIGHT_EYE_SPANS * span)


KIND_TEXT, KIND_GRAPHIC, KIND_FACE = "text", "graphic", "face"
LAYOUT_KINDS = (KIND_TEXT, KIND_GRAPHIC, KIND_FACE)
# La cara puede traer, además de su caja, el punto de los ojos que usó el motor en cada cuadro ([[cuadro, x, y], …]):
# la hoja de cuadros lo marca, así un seguimiento que se corrió de los ojos se ve a ojo
LAYOUT_EYES_KEY = "eyes"
# Un gráfico que son letras (el «LEVEL UP!» en letras pixel) lleva "letters": true, con el "weight" y el "accent" de un
# texto: en la zona de precaución de arriba se juzga como un texto (instagram_zones.stands_out), no como un gráfico
LAYOUT_LETTERS_KEY = "letters"
# A short piece without a voice («texto_corto», styles/kinetic/short_text.py) says so with "silent_text": true. The
# layout is tied to its MP4 (VIDEO_DIGEST) and the transcript next to it is [], so the verifier can tell it from a
# spoken reel that lost its voice, which keeps failing.
LAYOUT_SILENT_KEY = "silent_text"
# El grosor de la letra de cada palabra («weight»: el de su tipografía); el verificador lo usa para saber si un texto
# se distingue de la interfaz de Instagram (instagram_zones.stands_out)
WEIGHT_HEAVY, WEIGHT_BOLD, WEIGHT_REGULAR = "heavy", "bold", "regular"
LAYOUT_WEIGHTS = (WEIGHT_HEAVY, WEIGHT_BOLD, WEIGHT_REGULAR)
# ── Ojos medidos (<video>.eyes.json) ──
EYES_SUFFIX = ".eyes.json"
EYES_FPS_KEY = "fps"
EYES_CENTERS_KEY = "centros"
EYES_DESCRIPTION_KEY = "descripcion"

# ── Kinetic mix record (<reel>.sound.json) ──
# The reference is the 90th percentile of 50 ms voice windows. Each above_voice_db measures the effect's loudest
# 50 ms relative to that reference. The effects list can be empty when the plan calls for a quiet mix.
# Every record is tied to the media bytes with VIDEO_DIGEST. Only an explicit empty list states no overlaps.
SOUND_SUFFIX = ".sound.json"
SOUND_SCHEMA = "slate.reel_sound/3"
SOUND_VOICE_REFERENCE_KEY = "voice_reference_dbfs"
SOUND_LIGHT_LEAKS_KEY = "light_leaks"  # A reported leak blocks delivery, including in a joined piece.
SOUND_EFFECTS_KEY = "effects"
# Simultaneous RMS of the entire effects bus and the unprocessed speech in the same window.
# The time is the centre of the worst window in each continuous collision, in reel seconds. The collision also states
# where it starts and ends, because its worst window can sit next to the word that got lost.
SOUND_SPEECH_OVERLAPS_KEY = "speech_overlaps"
SOUND_OVERLAP_DB_KEY = "effects_above_speech_db"
SOUND_OVERLAP_START_KEY, SOUND_OVERLAP_END_KEY = "start", "end"
SOUND_OVERLAP_WINDOWS_KEY = "window_db"
SOUND_LEVEL_HOP_SECONDS = .01
SOUND_LEVEL_WINDOW_SECONDS = .05
SOUND_EFFECT_GESTURE_KEY = "gesture"
SOUND_EFFECT_TIME_KEY, SOUND_EFFECT_KIND_KEY, SOUND_EFFECT_FAMILY_KEY = "time", "kind", "family"
SOUND_EFFECT_LEVEL_KEY, SOUND_EFFECT_ABOVE_VOICE_KEY = "level", "above_voice_db"
# Dos familias (Guido, 30/11/2026): los «boom» («accent»: el golpe grave y el whoosh), que pueden ir fuertes pero de vez
# en cuando, y los de interfaz o aparición («interface»), que van sutiles, por debajo de la voz
SOUND_FAMILY_ACCENT, SOUND_FAMILY_INTERFACE = "accent", "interface"
SOUND_FAMILY_OF_KIND = {"whoosh": SOUND_FAMILY_ACCENT, "impact": SOUND_FAMILY_ACCENT,
                        "soft_whoosh": SOUND_FAMILY_INTERFACE, "click": SOUND_FAMILY_INTERFACE,
                        "chime": SOUND_FAMILY_INTERFACE, "pop": SOUND_FAMILY_INTERFACE, "tick": SOUND_FAMILY_INTERFACE}
# La intensidad que pide el plan para cada efecto (según lo que se dice en ese momento)
SOUND_LEVEL_SUBTLE, SOUND_LEVEL_MEDIUM, SOUND_LEVEL_STRONG = "subtle", "medium", "strong"
SOUND_LEVELS = (SOUND_LEVEL_SUBTLE, SOUND_LEVEL_MEDIUM, SOUND_LEVEL_STRONG)
# Background music (since 03/12/2026, optional): "music" is a list of tracks, one per stretch of the reel that has its
# own music (one for a rendered reel; one per piece in a reel joined by join_pieces.py), each measured in the mix like
# the effects:
#   "music": [{"file": "tema.mp3", "start": 0.0, "end": 37.2, "level_db": -20.0, "above_voice_db": -20.0,
#              "pause_above_voice_db": -15.0}]
# file is the track's file name (no folders: the record travels between machines), start and end are reel seconds,
# level_db is what the plan asked for, above_voice_db is the music's loud parts (90th percentile of its 50 ms windows)
# while the voice sounds minus the loud parts of the voice, and pause_above_voice_db the same in the pauses (null if the
# reel has none). A record without the key has no music.
SOUND_MUSIC_KEY = "music"
SOUND_MUSIC_PULSE = "opening_pulse"
SOUND_MUSIC_FILE_KEY, SOUND_MUSIC_START_KEY, SOUND_MUSIC_END_KEY = "file", "start", "end"
SOUND_MUSIC_LEVEL_KEY, SOUND_MUSIC_ABOVE_VOICE_KEY = "level_db", "above_voice_db"
SOUND_MUSIC_PAUSE_ABOVE_VOICE_KEY = "pause_above_voice_db"

# The back layer changes the drawing id, never the word's place in the caption.
BEHIND_ID_SUFFIX = "-behind"
TEXT_WORD_ID_PATTERN = re.compile(rf"^(text-\d+)(?:{BEHIND_ID_SUFFIX})?-(\d+)(?:-|$)")


def text_word_id(element_id):
    """Collapse layer variants, preserving a distinct identity for each word in the sentence."""
    match = TEXT_WORD_ID_PATTERN.match(element_id)
    return f"{match[1]}-{match[2]}" if match else element_id


def text_block_of(element_id):
    """El bloque de texto de una palabra del layout («text-0001-03» → «text-0001»), o None si su id no lo dice."""
    match = TEXT_WORD_ID_PATTERN.match(element_id)
    return match.group(1) if match else None


def companion_path(video_path, suffix):
    """El archivo que acompaña a un video con su mismo nombre: («reel_v5.mp4», «.cuts.json») → «reel_v5.cuts.json»."""
    return os.path.splitext(video_path)[0] + suffix


def video_digest(path):
    """Identify the exact export even when two versions have the same duration."""
    digest = hashlib.sha256()
    with open(path, "rb") as video:
        for chunk in iter(lambda: video.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def selected_transcript(video_path, selected=None):
    """Use the transcript selected by the job on the same timeline as the recorded take."""
    return selected or companion_path(video_path, WORDS_SUFFIX)


def has_kinetic_record(video_path):
    """Either report identifies a kinetic export, even when separated from its project."""
    return any(os.path.isfile(companion_path(video_path, suffix)) for suffix in (LAYOUT_SUFFIX, SOUND_SUFFIX))


def relative_path(target, folder):
    """target relativo a folder, con «/» (sirve en Windows, Mac y Linux). En otra unidad de Windows no hay ruta
    relativa: va la ruta entera, también con «/»."""
    target, folder = os.path.abspath(target), os.path.abspath(folder)
    try:
        return os.path.relpath(target, folder).replace(os.sep, "/")
    except ValueError:
        return target.replace(os.sep, "/")


def _rebase_paths(entry, from_folder, to_folder, keys=MANIFEST_PATH_KEYS):
    rebased = dict(entry)
    for key in keys:
        if isinstance(rebased.get(key), str):
            rebased[key] = relative_path(os.path.normpath(os.path.join(from_folder, rebased[key])), to_folder)
    return rebased


def rebase_cuts_manifest(manifest, from_folder, to_folder):
    """The same cuts list, with its paths (MANIFEST_PATH_KEYS, also those of each piece in the multi-source form)
    relative to to_folder instead of from_folder: used by the cut when leaving it next to a reel
    (cutting/attach_cuts.py) and by the engine when copying it next to its own."""
    validate_cuts_format(manifest)
    rebased = _rebase_paths(manifest, from_folder, to_folder)
    if isinstance(manifest.get(JOINED_PIECES_KEY), list):
        rebased[JOINED_PIECES_KEY] = [
            _rebase_paths(piece, from_folder, to_folder, JOINED_PATH_KEYS) if isinstance(piece, dict) else piece
            for piece in manifest[JOINED_PIECES_KEY]]
    if is_multi_source_manifest(manifest):
        rebased[MANIFEST_PIECES_KEY] = [_rebase_paths(piece, from_folder, to_folder) if isinstance(piece, dict) else piece
                                        for piece in manifest[MANIFEST_PIECES_KEY]]
    return rebased


def is_multi_source_manifest(manifest):
    """Whether the list has ordered pieces from multiple sources."""
    return isinstance(manifest, dict) and isinstance(manifest.get(MANIFEST_PIECES_KEY), list)


def validate_cuts_format(manifest, name="lista de cortes"):
    """Keep source segments at a single level so copying and checking use the same timeline."""
    if not isinstance(manifest, dict):
        raise ValueError(f"«{name}» debe ser un objeto JSON con los tramos del video")
    if MANIFEST_UNVERIFIABLE_KEY in manifest:
        reason = manifest[MANIFEST_UNVERIFIABLE_KEY]
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError(f"en «{name}», «{MANIFEST_UNVERIFIABLE_KEY}» tiene que decir por qué no se pueden revisar los cortes")
        if MANIFEST_SEGMENTS_KEY in manifest:
            raise ValueError(f"en «{name}», los tramos son incompatibles con «{MANIFEST_UNVERIFIABLE_KEY}»")
    if MANIFEST_PIECES_KEY in manifest:
        conflicting = (MANIFEST_SOURCE_KEY, MANIFEST_TRANSCRIPTION_KEY, MANIFEST_SEGMENTS_KEY, MANIFEST_UNVERIFIABLE_KEY)
        if any(key in manifest for key in conflicting) or not is_multi_source_manifest(manifest):
            raise ValueError(f"en «{name}», «{MANIFEST_PIECES_KEY}» solo admite una lista de fuentes con sus propios "
                             "tramos, sin mezclarla con otro formato de cortes")


def _segments_length(segments):
    return sum(float(end) - float(start) for start, end in segments)


def manifest_pieces(manifest):
    """The pieces of an already validated cuts list, in order: [{"fuente", "transcripcion_fuente", "segmentos",
    "duracion"}, …]. A single-source list is one piece that lasts the sum of its segments; one without verifiable cuts
    has no pieces ([])."""
    if not isinstance(manifest, dict) or MANIFEST_UNVERIFIABLE_KEY in manifest:
        return []
    if is_multi_source_manifest(manifest):
        return [dict(piece) for piece in manifest[MANIFEST_PIECES_KEY]]
    segments = manifest.get(MANIFEST_SEGMENTS_KEY) or []
    return [{MANIFEST_SOURCE_KEY: manifest.get(MANIFEST_SOURCE_KEY),
             MANIFEST_TRANSCRIPTION_KEY: manifest.get(MANIFEST_TRANSCRIPTION_KEY),
             MANIFEST_SEGMENTS_KEY: segments, MANIFEST_PIECE_DURATION_KEY: _segments_length(segments)}]


def cut_times_in_video(manifest):
    """The seconds of the video where each cut falls, in order: those inside each piece (where each segment but the
    last one ends) and the joins between pieces. The end of the video is not a cut. With the single-source form it
    gives the same as adding up the segments one after another, as always."""
    times, offset = [], 0.0
    for piece in manifest_pieces(manifest):
        elapsed = offset
        for start, end in piece[MANIFEST_SEGMENTS_KEY][:-1]:
            elapsed += float(end) - float(start)
            times.append(elapsed)
        offset += float(piece[MANIFEST_PIECE_DURATION_KEY])
        times.append(offset)
    return times[:-1]


def find_cuts_manifest(video_path):
    """Return the cuts list next to the video, or None if missing."""
    path = companion_path(video_path, CUTS_MANIFEST_SUFFIX)
    return path if os.path.isfile(path) else None
