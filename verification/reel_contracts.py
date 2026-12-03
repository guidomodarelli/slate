"""Contratos entre el corte (cutting/), el motor kinético (styles/kinetic/) y el verificador (verification/): lo que
uno escribe y otro lee, escrito una sola vez. Cambiar un valor acá lo cambia para los tres.

Qué es contrato y quién lo usa:
  · Formato del reel (REEL_SIZE, 1080×1920): el motor dibuja en ese lienzo (constants.py), las zonas de Instagram
    están medidas en él (instagram_zones.py) y el verificador exige ese tamaño (checks.py: «Formato», y un video con
    otro tamaño no es un reel para el hook de subida).
  · Volumen (TARGET_LOUDNESS_LUFS, -14 LUFS integrados): desde el 28/11/2026 (M25) en dos pasadas, primero se mide
    con LOUDNORM_MEASURE_FILTER y después se aplica loudnorm_linear_filter con lo medido (una ganancia fija, sin
    bombeo). Lo corre verification/loudness_normalization.py, que usan el motor (render.py) y la unión de piezas
    (cutting/piece_join.py). LOUDNORM_FILTER, la pasada única de antes, queda de respaldo y para el A/B de la voz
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
    the single-source one). Paths use «/». Until 26/11/2026 it was named <video>.cortes.json: it is still read and,
    if both exist, the new one wins (find_cuts_manifest).
  · Transcripción (<video>.words.json): [{"word", "start", "end"}, …] en segundos, la misma forma que la del kit (la
    leen reel.py y reloop.py), más «conf» en la transcripción precisa. La escriben transcription/ (word_timing.py) y
    cutting/ (cut_words.py, la del corte); la leen el motor (transcript.Transcript), el corte y el verificador
    (checks.load_words). El motor deja la de su video de entrada al lado de cada reel, como <reel>.words.json
    (render.py: el reel tiene la misma línea de tiempo).
  · Layout del reel (<reel>.layout.json, esquema «slate.reel_layout/2»): lo escribe el motor (layout_record.py) y lo
    leen el verificador y la hoja de cuadros (layout_checks.py, contact_sheet.py). Acá están el sufijo, el esquema, los
    tipos de elemento («kind»: text, graphic, face) y los grosores de letra («weight»: heavy, bold, regular); la forma
    completa, con sus claves, está descripta en esos dos módulos. Si cambia la forma o lo que el layout promete traer,
    cambia el esquema: el /2 (27/11/2026) trae también los gráficos que dibujan las escenas (el robotito y los objetos
    de la escena «sistema», las tarjetas, el celular, la carpeta). El /1 se sigue leyendo (LEGACY_LAYOUT_SCHEMAS): el
    verificador avisa que esos gráficos no se controlaron. La cara puede traer «eyes» (LAYOUT_EYES_KEY): el punto de
    los ojos que usó el motor en cada cuadro, que la hoja de cuadros marca.
  · Ojos medidos (<video>.eyes.json): {"descripcion": "<de dónde salen>", "fps": 25, "centros": [[x, y], …]}, un
    centro de los ojos por cuadro en píxeles del crudo (1080×1920). Lo escribe quien mide los ojos (tracking.py:
    write_eye_track, o un script del plan) y lo lee el motor si el plan lo pide (ReelPlan.eye_track_path,
    tracking.load_eye_track); los planes también lo usan para encuadrar.

Cómo se importa: transcription/ y cutting/ ya tienen verification/ en su sys.path (transcription/repo_paths.py y
cutting/cutting_paths.py); el motor lo suma con styles/kinetic/kinetic_paths.py. Este módulo no importa nada del repo:
lo puede cargar cualquiera sin arrastrar el resto del verificador. Si se cambia un nombre de archivo o una clave, los
proyectos que ya están en «3 Editados» dejan de leerse: por eso el nombre viejo de la lista de cortes se sigue
aceptando.
"""
import os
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
# La pasada de una sola vez (la de antes del 28/11/2026, y la de respaldo si no se puede medir): loudnorm en su modo
# dinámico, que sube y baja la ganancia mientras suena (se oye como bombeo) y no siempre llega a -14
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
# Nombre anterior de la lista (hasta el 26/11/2026): se sigue leyendo para no romper los proyectos viejos
LEGACY_CUTS_MANIFEST_SUFFIX = ".cortes.json"
CUTS_MANIFEST_SUFFIXES = (CUTS_MANIFEST_SUFFIX, LEGACY_CUTS_MANIFEST_SUFFIX)   # en orden de preferencia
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
# to its frames). The join between two pieces is also a cut. It applies only if the list has neither «fuente» nor
# «sin_cortes_verificables»: older lists used «piezas» to describe what was joined (names or {"video", "lista"}), and
# those are still read as before.
MANIFEST_PIECES_KEY = "piezas"
MANIFEST_PIECE_DURATION_KEY = "duracion"

# ── Transcripción (<video>.words.json) ──
WORDS_SUFFIX = ".words.json"
WORD_TEXT_KEY, WORD_START_KEY, WORD_END_KEY = "word", "start", "end"
WORD_CONFIDENCE_KEY = "conf"   # solo en la transcripción precisa (transcription/transcribe.py)
# Desde el 03/12/2026 «start» y «end» son donde empieza y termina la voz de la palabra (con 0,05 s de aire antes del
# arranque), sin contar respiraciones, ruidos de boca, chasquidos ni ruido de afuera: el silencio entre dos palabras es
# el «start» de una menos el «end» de la anterior. La forma no cambia.

# ── Pausas de un corte (<corte>.pauses.json) y marcas de la persona (<crudo>.pause_marks.json) ──
# Las escribe y las lee cutting/cut.py (inner_pauses.py); Reloop las muestra para que la persona marque cada pausa.
# <corte>.pauses.json, al lado del corte (03/12/2026):
#   {"schema": "slate.cut_pauses/1", "source": "<crudo, relativo a la lista>", "transcript": "<crudo>.words.json",
#    "motion_source": "<el video en el que se midió el movimiento: siempre el crudo de la voz>",
#    "pauses": [{"id": "<estable>", "segment": <número de tramo pedido, desde 1>,
#                "before": {"index": <i en la transcripción del crudo>, "word": "<texto>"},
#                "after": {"index": <i + 1>, "word": "<texto>"},
#                "start": <fin de la voz de «before», s del crudo>, "end": <arranque de la voz de «after»>,
#                "duration": <end - start>, "kind": "<PAUSE_KINDS>", "reasons": ["<por qué, en castellano>"],
#                "signals": {"punctuation": "<signo o null>", "motion_ratio": <x o null>,
#                            "energy_jump_db": <dB o null>, "pitch_jump_semitones": <st o null>,
#                            "closing_fall_semitones": <st o null>, "emphasis_word": <bool>,
#                            "voice_inside": <bool>},
#                "confidence": "high" | "low", "confidence_reasons": ["<por qué es baja>"],
#                "decided_by": "<PAUSE_DECIDERS>", "result_duration": <en cuánto queda, s>, "shortened": <bool>,
#                "mark": <la marca que se aplicó, tal cual está en pause_marks, o null>}, …]}
# El «id» no cambia al volver a cortar: sale del crudo y de las dos palabras (índice y texto) en la transcripción del
# crudo (pause_id). Si se vuelve a transcribir y cambian las palabras, cambia, y la marca vieja queda huérfana (cut.py
# avisa y la ignora).
# Tres capas (Guido, 03/12/2026: «sin inteligencia artificial, y al final revisás con inteligencia artificial esos
# cortes, para que el usuario tenga que decidir menos todavía»): la medición (cut.py, sin IA) clasifica cada pausa con
# una confianza («confidence»: high o low, con «confidence_reasons»: baja si una señal queda cerca de su umbral o las
# señales se contradicen); Claude la revisa en la sesión (cutting/review_pauses.py) y deja su marca; la persona ve solo
# lo que Claude marcó «needs_review» y decide en Reloop.
# <crudo>.pause_marks.json, en la carpeta del proyecto (lo escriben Reloop y cutting/review_pauses.py; cut.py lo lee):
#   {"schema": "slate.pause_marks/1", "source": "<crudo, relativo>",
#    "marks": [{"id": "<de la pausa>", "decision": "keep" | "shorten" | "ok", "author": "claude" | "<persona: guido…>",
#               "at": "<ISO 8601>", "needs_review": <bool>, "note": "<opcional>"}, …]}
# keep: respetar la pausa tal cual; shorten: achicarla a una micropausa; ok: la clasificación está bien (se corta como
# dice la clase). Hay a lo sumo una marca de Claude y una de la persona por pausa (escribir otra reemplaza la del mismo
# autor). Precedencia: la marca de la persona > la de Claude > --keep-pause > la clasificación medida; --keep-pauses
# (no achicar ninguna) gana sobre todo. Una marca de Claude nunca pisa una de la persona. needs_review: Claude tampoco
# está seguro y le toca a la persona (la decisión de esa marca se aplica igual hasta que la persona marque). La
# medición no escribe marcas.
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
# Clases de pausa: micro (corta y natural, no se toca), unintentional (una duda en el medio de la frase: se achica),
# sentence (entre oraciones o después de una coma: se acota), emphasis (antes de una palabra remarcada: se acota más
# largo), action (la persona hace algo, como cebar el mate: se respeta) y with_voice (adentro hay voz sin transcribir,
# una muletilla: no se toca, el borrador la lista aparte)
PAUSE_KIND_MICRO = "micro"
PAUSE_KIND_UNINTENTIONAL = "unintentional"
PAUSE_KIND_SENTENCE = "sentence"
PAUSE_KIND_EMPHASIS = "emphasis"
PAUSE_KIND_ACTION = "action"
PAUSE_KIND_WITH_VOICE = "with_voice"
PAUSE_KINDS = (PAUSE_KIND_MICRO, PAUSE_KIND_UNINTENTIONAL, PAUSE_KIND_SENTENCE, PAUSE_KIND_EMPHASIS, PAUSE_KIND_ACTION,
               PAUSE_KIND_WITH_VOICE)
# Quién decidió en cuánto queda: la clasificación, la marca de la persona o la de Claude, --keep-pause o --keep-pauses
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
LAYOUT_SUFFIX = ".layout.json"
LAYOUT_SCHEMA = "slate.reel_layout/2"
# Layouts del motor anterior al 27/11/2026: misma forma, pero sin los gráficos de las escenas (se siguen leyendo)
LEGACY_LAYOUT_SCHEMAS = ("slate.reel_layout/1",)
LAYOUT_SCHEMAS = (LAYOUT_SCHEMA,) + LEGACY_LAYOUT_SCHEMAS
KIND_TEXT, KIND_GRAPHIC, KIND_FACE = "text", "graphic", "face"
LAYOUT_KINDS = (KIND_TEXT, KIND_GRAPHIC, KIND_FACE)
# La cara puede traer, además de su caja, el punto de los ojos que usó el motor en cada cuadro ([[cuadro, x, y], …]):
# la hoja de cuadros lo marca, así un seguimiento que se corrió de los ojos se ve a ojo
LAYOUT_EYES_KEY = "eyes"
# Un gráfico que son letras (el «LEVEL UP!» en letras pixel) lleva "letters": true, con el "weight" y el "accent" de un
# texto: en la zona de precaución de arriba se juzga como un texto (instagram_zones.stands_out), no como un gráfico
LAYOUT_LETTERS_KEY = "letters"
# El grosor de la letra de cada palabra («weight»: el de su tipografía); el verificador lo usa para saber si un texto
# se distingue de la interfaz de Instagram (instagram_zones.stands_out)
WEIGHT_HEAVY, WEIGHT_BOLD, WEIGHT_REGULAR = "heavy", "bold", "regular"
LAYOUT_WEIGHTS = (WEIGHT_HEAVY, WEIGHT_BOLD, WEIGHT_REGULAR)
# ── Ojos medidos (<video>.eyes.json) ──
EYES_SUFFIX = ".eyes.json"
EYES_FPS_KEY = "fps"
EYES_CENTERS_KEY = "centros"
EYES_DESCRIPTION_KEY = "descripcion"

# ── Sonido del reel (<reel>.sound.json, desde el 30/11/2026) ──
# El motor kinético lo deja al lado de cada reel: los destellos del plan (segundos de su pico) y cada efecto de sonido
# medido contra la voz, como quedó en la mezcla:
#   {"schema": "slate.reel_sound/1", "voice_reference_dbfs": -39.0, "light_leaks": [3.2, …],
#    "effects": [{"time": 2.0, "kind": "pop", "family": "interface", "level": "subtle", "above_voice_db": -18.0}, …]}
# voice_reference_dbfs son las partes fuertes de la voz (el percentil 90 de su volumen en ventanas de 50 ms) y
# above_voice_db, la ventana de 50 ms más fuerte del efecto menos esa referencia (negativo: por debajo de la voz). Un
# reel sin este archivo se renderizó antes de la regla (o no es del motor kinético) y no se controla.
SOUND_SUFFIX = ".sound.json"
SOUND_SCHEMA = "slate.reel_sound/1"
SOUND_VOICE_REFERENCE_KEY = "voice_reference_dbfs"
SOUND_LIGHT_LEAKS_KEY = "light_leaks"
SOUND_EFFECTS_KEY = "effects"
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
SOUND_MUSIC_FILE_KEY, SOUND_MUSIC_START_KEY, SOUND_MUSIC_END_KEY = "file", "start", "end"
SOUND_MUSIC_LEVEL_KEY, SOUND_MUSIC_ABOVE_VOICE_KEY = "level_db", "above_voice_db"
SOUND_MUSIC_PAUSE_ABOVE_VOICE_KEY = "pause_above_voice_db"

# Cada palabra de un bloque de texto del motor es text-<bloque>-<palabra> (text-0001-03: la tercera del bloque 1),
# con un sufijo si es la capa de atrás. Ids de otra forma no dicen de qué bloque son.
TEXT_WORD_ID_PATTERN = re.compile(r"^(text-\d+)-\d+")


def text_block_of(element_id):
    """El bloque de texto de una palabra del layout («text-0001-03» → «text-0001»), o None si su id no lo dice."""
    match = TEXT_WORD_ID_PATTERN.match(element_id)
    return match.group(1) if match else None


def companion_path(video_path, suffix):
    """El archivo que acompaña a un video con su mismo nombre: («reel_v5.mp4», «.cuts.json») → «reel_v5.cuts.json»."""
    return os.path.splitext(video_path)[0] + suffix


def relative_path(target, folder):
    """target relativo a folder, con «/» (sirve en Windows, Mac y Linux). En otra unidad de Windows no hay ruta
    relativa: va la ruta entera, también con «/»."""
    target, folder = os.path.abspath(target), os.path.abspath(folder)
    try:
        return os.path.relpath(target, folder).replace(os.sep, "/")
    except ValueError:
        return target.replace(os.sep, "/")


def _rebase_paths(entry, from_folder, to_folder):
    rebased = dict(entry)
    for key in MANIFEST_PATH_KEYS:
        if isinstance(rebased.get(key), str):
            rebased[key] = relative_path(os.path.normpath(os.path.join(from_folder, rebased[key])), to_folder)
    return rebased


def rebase_cuts_manifest(manifest, from_folder, to_folder):
    """The same cuts list, with its paths (MANIFEST_PATH_KEYS, also those of each piece in the multi-source form)
    relative to to_folder instead of from_folder: used by the cut when leaving it next to a reel
    (cutting/attach_cuts.py) and by the engine when copying it next to its own."""
    rebased = _rebase_paths(manifest, from_folder, to_folder)
    if is_multi_source_manifest(manifest):
        rebased[MANIFEST_PIECES_KEY] = [_rebase_paths(piece, from_folder, to_folder) if isinstance(piece, dict) else piece
                                        for piece in manifest[MANIFEST_PIECES_KEY]]
    return rebased


def is_multi_source_manifest(manifest):
    """Whether the list has the multi-source form ({"piezas": [{…}, …]}). Not if it has «fuente» or
    «sin_cortes_verificables» (there «piezas», if present, only describes what was joined)."""
    return (isinstance(manifest, dict) and MANIFEST_SOURCE_KEY not in manifest
            and MANIFEST_UNVERIFIABLE_KEY not in manifest and isinstance(manifest.get(MANIFEST_PIECES_KEY), list))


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
    """La lista de cortes que está al lado del video: <video>.cuts.json o, en proyectos anteriores, <video>.cortes.json
    (si están las dos, vale la del nombre nuevo). None si no hay ninguna."""
    for suffix in CUTS_MANIFEST_SUFFIXES:
        path = companion_path(video_path, suffix)
        if os.path.exists(path):
            return path
    return None
