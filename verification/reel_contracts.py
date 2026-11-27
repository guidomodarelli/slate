"""Contratos entre el corte (cutting/), el motor kinético (styles/kinetic/) y el verificador (verification/): lo que
uno escribe y otro lee, escrito una sola vez. Cambiar un valor acá lo cambia para los tres.

Qué es contrato y quién lo usa:
  · Formato del reel (REEL_SIZE, 1080×1920): el motor dibuja en ese lienzo (constants.py), las zonas de Instagram
    están medidas en él (instagram_zones.py) y el verificador exige ese tamaño (checks.py: «Formato», y un video con
    otro tamaño no es un reel para el hook de subida).
  · Volumen (TARGET_LOUDNESS_LUFS, -14 LUFS integrados, y LOUDNORM_FILTER, el filtro que lo deja ahí): el motor
    normaliza el reel con el filtro (render.py), el A/B de la voz se escucha igual (cutting/voice_ab.py) y el
    verificador avisa si el reel se aleja del objetivo (checks.py: «Volumen»).
  · Lista de cortes (<video>.cuts.json): la escriben cutting/cut.py y cutting/attach_cuts.py (cut_manifest.py); el
    motor la lee para ubicar los cortes del plan (transcript.CutList) y la copia al lado de cada reel con las rutas
    reescritas (render.py); el verificador la lee para revisar que ningún corte se coma una palabra (checks.py). Forma:
    {"fuente": "<crudo, relativo a la lista>", "transcripcion_fuente": "<crudo>.words.json",
     "segmentos": [[inicio, fin], …]} en segundos del crudo, o {"sin_cortes_verificables": "<por qué>"}. Las rutas van
    con «/». Hasta el 26/11/2026 se llamaba <video>.cortes.json: se sigue leyendo y, si están las dos, vale la nueva
    (find_cuts_manifest).
  · Transcripción (<video>.words.json): [{"word", "start", "end"}, …] en segundos, la misma forma que la del kit (la
    leen reel.py y doom.py), más «conf» en la transcripción precisa. La escriben transcription/ (word_timing.py) y
    cutting/ (cut_words.py, la del corte); la leen el motor (transcript.Transcript), el corte y el verificador
    (checks.load_words).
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
LOUDNORM_FILTER = f"loudnorm=I={TARGET_LOUDNESS_LUFS:g}:TP={LOUDNORM_TRUE_PEAK_DBTP:g}:LRA={LOUDNORM_RANGE_LU:g}"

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

# ── Transcripción (<video>.words.json) ──
WORDS_SUFFIX = ".words.json"
WORD_TEXT_KEY, WORD_START_KEY, WORD_END_KEY = "word", "start", "end"
WORD_CONFIDENCE_KEY = "conf"   # solo en la transcripción precisa (transcription/transcribe.py)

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


def rebase_cuts_manifest(manifest, from_folder, to_folder):
    """La misma lista de cortes, con sus rutas (MANIFEST_PATH_KEYS) relativas a to_folder en vez de from_folder: la
    usan el corte al dejarla junto a un reel (cutting/attach_cuts.py) y el motor al copiarla junto al suyo."""
    rebased = dict(manifest)
    for key in MANIFEST_PATH_KEYS:
        if isinstance(rebased.get(key), str):
            rebased[key] = relative_path(os.path.normpath(os.path.join(from_folder, rebased[key])), to_folder)
    return rebased


def find_cuts_manifest(video_path):
    """La lista de cortes que está al lado del video: <video>.cuts.json o, en proyectos anteriores, <video>.cortes.json
    (si están las dos, vale la del nombre nuevo). None si no hay ninguna."""
    for suffix in CUTS_MANIFEST_SUFFIXES:
        path = companion_path(video_path, suffix)
        if os.path.exists(path):
            return path
    return None
