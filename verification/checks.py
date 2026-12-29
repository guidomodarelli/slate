"""Chequeos de un reel terminado: formato, peso, volumen, que ningún corte se coma una palabra, el ruido de la
habitación del crudo, que la última palabra suene completa, dónde quedan los textos (con el layout del motor: bordes,
encimados, zonas de Instagram, la cara), una hoja de cuadros para revisar a ojo (un cuadro por cada cambio de texto) y,
para la revisión como director, la hoja a tamaño celu y las tiras de movimiento (review_sheets.py)."""
import json
import os
import re
import subprocess
from dataclasses import dataclass

from contact_sheet import make_contact_sheet
from director_review import check_director_review
from visual_narrative.review import check_visual_release
from editorial_checks import (CHECK_NAME as LAYERS_CHECK_NAME, check_editorial_report, check_joined_editorial,
                              check_kinetic_layers, has_editorial_report, missing_layer_reason)
from editorial_lint import check_editorial_lint, is_motion_graphics_project, project_fields
from kinetic_delivery import check_delivery, check_requested_resources, project_requirements
from join_silences import CutSide, check_join_silences
from layout_checks import check_layout, layout_path_for, load_layout
from reel_contracts import (CUTS_MANIFEST_SUFFIX, MANIFEST_PIECE_DURATION_KEY,
                            MANIFEST_PIECES_KEY, MANIFEST_SEGMENTS_KEY, MANIFEST_SOURCE_KEY,
                            MANIFEST_TRANSCRIPTION_KEY, MANIFEST_UNVERIFIABLE_KEY, REEL_SIZE, TARGET_LOUDNESS_LUFS,
                            WORD_END_KEY, WORD_START_KEY, WORD_TEXT_KEY, WORDS_SUFFIX, companion_path,
                            has_kinetic_record, is_multi_source_manifest, validate_cuts_format)
from results import ERROR, INFO, OK, WARNING, CheckResult  # noqa: F401  (los usan el hook y las pruebas)
from review_sheets import make_review_sheets
from silent_piece import MUTE_LOUDNESS_LUFS, check_mark, check_piece_duration, check_reading_time, not_applicable
from sound_checks import check_listening, check_sound, has_music
from studio_lock import has_selection
from voice_origin import processed_path
from editorial_lint.direction import reel_preferences
from visual_narrative.plan import story_path
from thresholds import (CUT_PROBE_SECONDS, CUT_SIBILANT_PROBE_SECONDS, ENDING_PROBE_SECONDS, FFMPEG, FFPROBE,
                        LOUDNESS_TOLERANCE_LU, MAX_FILE_MEGABYTES, MIN_DURATION_SECONDS, MIN_END_TAIL_SECONDS,
                        MIN_LEAD_BEFORE_WORD_SECONDS, MIN_ROOM_MARGIN_DB, MIN_TAIL_AFTER_WORD_SECONDS, SIBILANT_EXCESS_DB,
                        SILENCE_MARGIN_DB, VOICE_EXCESS_DB, WARN_FILE_MEGABYTES, WORD_DECAY_DB,
                        WORD_EDGE_TOLERANCE_SECONDS)
from voice_analysis import (AFTER_THE_WORD, BEFORE_THE_WORD, analyze, closing_level_warning, is_breath, is_breath_by_timbre,
                            load_mono, mean_db, room_margin_db)

LOUDNESS_PATTERN = re.compile(r"I:\s+(-?\d+(?:\.\d+)?) LUFS")
BYTES_PER_MEGABYTE = 1024 * 1024
PREVIEW_CHARACTERS = 80
DEFAULT_SHEET_FPS = 25.0     # si ffprobe no dice los cuadros por segundo (los reels del kit van a 25)
CUTS_MANIFEST_HELP = (
    f"Cómo arreglarlo: copiá la lista de cortes del video cortado (<corte>{CUTS_MANIFEST_SUFFIX}) al lado del reel, con el "
    f"nombre del reel (<reel>{CUTS_MANIFEST_SUFFIX}). Forma: {{\"{MANIFEST_SOURCE_KEY}\": \"<crudo, relativo a la lista>\", "
    f"\"{MANIFEST_TRANSCRIPTION_KEY}\": \"<crudo>{WORDS_SUFFIX}\", \"{MANIFEST_SEGMENTS_KEY}\": [[inicio, fin], …]}}, en "
    f"segundos del crudo. Si el reel no tiene cortes, un solo tramo [0, duración del crudo]. Si se armó con clips de "
    f"varios crudos, la deja cutting/join_clips.py con la forma de varias fuentes: {{\"{MANIFEST_PIECES_KEY}\": "
    f"[{{\"{MANIFEST_SOURCE_KEY}\", \"{MANIFEST_TRANSCRIPTION_KEY}\", \"{MANIFEST_SEGMENTS_KEY}\", "
    f"\"{MANIFEST_PIECE_DURATION_KEY}\"}}, …]}}, en orden. Si no se puede, {{\"{MANIFEST_UNVERIFIABLE_KEY}\": \"<por qué>\"}}.")


@dataclass(frozen=True)
class Word:
    text: str
    start: float
    end: float


def load_words(path):
    with open(path, encoding="utf-8") as words_file:
        items = json.load(words_file)
    if not isinstance(items, list):
        raise ValueError(f"checks.load_words: «{path}» tiene que ser una lista de palabras con «{WORD_TEXT_KEY}», "
                         f"«{WORD_START_KEY}» y «{WORD_END_KEY}»")
    words = []
    for index, item in enumerate(items):
        try:
            words.append(Word(str(item[WORD_TEXT_KEY]), float(item[WORD_START_KEY]), float(item[WORD_END_KEY])))
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f"checks.load_words: la palabra {index} de «{path}» no tiene «{WORD_TEXT_KEY}», "
                             f"«{WORD_START_KEY}» y «{WORD_END_KEY}» con tiempos en segundos "
                             f"({str(item)[:PREVIEW_CHARACTERS]})") from error
    return words


def _frame_rate(text):
    """«25/1» → 25.0 (None si ffprobe no la dio)."""
    try:
        numerator, denominator = (float(part) for part in str(text).split("/"))
        return numerator / denominator if denominator else None
    except ValueError:
        return None


def probe_video(path):
    result = subprocess.run([FFPROBE, "-v", "error", "-show_entries",
                             "stream=codec_type,width,height,r_frame_rate:format=duration,size", "-of", "json", path],
                            capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"checks.probe_video: ffprobe no pudo leer «{path}»: {result.stderr.strip()[:300]}")
    data = json.loads(result.stdout)
    video = next((stream for stream in data.get("streams", []) if stream.get("codec_type") == "video"), {})
    return {"width": video.get("width"), "height": video.get("height"), "fps": _frame_rate(video.get("r_frame_rate")),
            "has_audio": any(stream.get("codec_type") == "audio" for stream in data.get("streams", [])),
            "duration": float(data.get("format", {}).get("duration", 0)),
            "size_bytes": int(data.get("format", {}).get("size", 0))}


def looks_like_reel(info):
    """Un reel es vertical 1080×1920 y tiene audio: carruseles, historias sin audio y videos horizontales no lo son."""
    return (info["width"], info["height"]) == REEL_SIZE and info["has_audio"]


def check_format(info):
    problems = []
    if (info["width"], info["height"]) != REEL_SIZE:
        problems.append(f"mide {info['width']}×{info['height']} y tiene que ser {REEL_SIZE[0]}×{REEL_SIZE[1]}")
    if not info["has_audio"]:
        problems.append("no tiene audio")
    if info["duration"] < MIN_DURATION_SECONDS:
        problems.append(f"dura {info['duration']:.1f} s")
    if problems:
        return CheckResult("Formato", ERROR, "; ".join(problems))
    return CheckResult("Formato", OK, f"{info['width']}×{info['height']}, {info['duration']:.1f} s, con audio")


def check_file_size(info):
    megabytes = info["size_bytes"] / BYTES_PER_MEGABYTE
    if megabytes > MAX_FILE_MEGABYTES:
        return CheckResult("Peso", ERROR, f"{megabytes:.0f} MB: es demasiado para revisarlo en el celu (máximo {MAX_FILE_MEGABYTES} MB)")
    if megabytes > WARN_FILE_MEGABYTES:
        return CheckResult("Peso", WARNING, f"{megabytes:.0f} MB: conviene achicarlo (más de {WARN_FILE_MEGABYTES} MB)")
    return CheckResult("Peso", OK, f"{megabytes:.0f} MB")


def measure_loudness(path):
    result = subprocess.run([FFMPEG, "-hide_banner", "-nostats", "-i", path, "-vn", "-af", "ebur128", "-f", "null", "-"],
                            capture_output=True, text=True, errors="replace")
    matches = LOUDNESS_PATTERN.findall(result.stderr)
    if not matches:
        raise RuntimeError(f"checks.measure_loudness: ffmpeg no devolvió el volumen integrado de «{path}»")
    return float(matches[-1])


def check_loudness(loudness_lufs):
    detail = f"{loudness_lufs:.1f} LUFS"
    if abs(loudness_lufs - TARGET_LOUDNESS_LUFS) <= LOUDNESS_TOLERANCE_LU:
        return CheckResult("Volumen", OK, detail)
    return CheckResult("Volumen", WARNING, f"{detail}: para reels conviene {TARGET_LOUDNESS_LUFS:.0f} LUFS (normalizar con loudnorm)")


def _voice_is_on(analysis, start, end, word=None, cut=None, breath_side=None):
    """¿Se sigue escuchando la voz en ese tramo?

    Tiene que sonar a voz: energía en la banda de la voz o en la de las «s». Un golpe grave o el zumbido no cuentan.
    La banda de la voz cuenta si además hay volumen (por encima del ruido y sin haber caído mucho respecto de la
    palabra): así se puede cortar en la cola que se apaga.

    cut (el segundo del corte, en uno de los dos bordes del tramo): la «s» se mide en los CUT_SIBILANT_PROBE_SECONDS
    pegados al corte (si se apagó antes, el corte no se la come) y no tiene que superar el ruido total de la
    habitación, solo el de su banda (y no haberse apagado respecto de la palabra). En una habitación ruidosa la «s»
    final de «técnicos» (EXEN6302) queda 3 dB sobre el ruido total y 24 dB sobre el de su banda: con la exigencia de
    volumen total, cortarla pasaba sin aviso. Sin cut (el final del video, con música y efectos) la «s» se mide en
    todo el tramo y pide volumen igual que la voz.
    breath_side (corte en el borde, fuera de la palabra): AFTER_THE_WORD o BEFORE_THE_WORD. Ahí unos agudos que son
    una respiración no cuentan: separada de la voz por un silencio (is_breath) o, aunque esté pegada, que suena como
    una inhalación y dura lo que dura una (is_breath_by_timbre).
    """
    level = mean_db(analysis.energy, start, end)
    word_level = mean_db(analysis.energy, word.start, word.end) if word else level
    above_room = level > analysis.floor_db + SILENCE_MARGIN_DB
    still_sounding = level > word_level - WORD_DECAY_DB
    loud = above_room and still_sounding
    voice_excess = mean_db(analysis.voice_band, start, end) - analysis.room_voice_db
    if cut is None:
        sibilant_excess = mean_db(analysis.sibilant_band, start, end) - analysis.room_sibilant_db
    else:
        sibilant_excess = mean_db(analysis.sibilant_band, *sibilant_probe_window(cut, end)) - analysis.room_sibilant_db
    description = f"voz +{voice_excess:.0f} dB y «s» +{sibilant_excess:.0f} dB sobre el ruido de la habitación"
    voiced = voice_excess >= VOICE_EXCESS_DB and loud
    hissing = sibilant_excess >= SIBILANT_EXCESS_DB and (still_sounding if cut is not None else loud)
    if not voiced and hissing and breath_side and is_breath(analysis, start, end, breath_side):
        return False, description + ", que es una respiración separada de la voz"
    if not voiced and hissing and breath_side and is_breath_by_timbre(analysis, start, end):
        return False, description + ", que es una inhalación (por cómo suena)"
    return voiced or hissing, description


def sibilant_probe_window(cut, probe_end):
    """Los CUT_SIBILANT_PROBE_SECONDS pegados al corte donde se mide la «s»: antes del corte si es una salida (la
    ventana de la voz termina en el corte) y después si es una entrada. Lo usa también la calibración
    (audit/benchmarks/verifier_margins.py), así mide lo mismo que el detector."""
    if cut >= probe_end:
        return cut - CUT_SIBILANT_PROBE_SECONDS, cut
    return cut, cut + CUT_SIBILANT_PROBE_SECONDS


def _word_at(words, cut):
    return next((word for word in words
                 if word.start + WORD_EDGE_TOLERANCE_SECONDS < cut < word.end - WORD_EDGE_TOLERANCE_SECONDS), None)


def _out_point_problem(analysis, words, cut):
    """Un final de tramo es un problema si la voz todavía suena y el corte cae en una palabra o muy pegado a ella."""
    inside = _word_at(words, cut)
    before = [word for word in words if word.start < cut]
    if not before:
        return None
    last = inside or max(before, key=lambda word: word.end)
    margin = cut - last.end
    if not inside and margin >= MIN_TAIL_AFTER_WORD_SECONDS:
        return None
    voice_on, description = _voice_is_on(analysis, cut - CUT_PROBE_SECONDS, cut, last, cut=cut,
                                         breath_side=None if inside else AFTER_THE_WORD)
    if not voice_on:
        return None
    if inside:
        return f"el corte en {cut:.2f} s del crudo cae en mitad de «{last.text}» ({description})"
    return (f"el corte en {cut:.2f} s del crudo deja solo {margin:.2f} s después de «{last.text}» y la palabra todavía "
            f"suena ({description}): se come el final (dejá al menos {MIN_TAIL_AFTER_WORD_SECONDS:.2f} s o cortá en silencio)")


def _in_point_problem(analysis, words, cut):
    """Un principio de tramo es un problema si arranca con la voz ya sonando, adentro o encima de una palabra."""
    # All original samples are present at exactly zero. A positive in-point, even a
    # fraction of a frame later, still requires the full voice check below.
    if cut == 0:
        return None
    inside = _word_at(words, cut)
    after = [word for word in words if word.end > cut]
    if not after:
        return None
    first = inside or min(after, key=lambda word: word.start)
    lead = first.start - cut
    if not inside and lead >= MIN_LEAD_BEFORE_WORD_SECONDS:
        return None
    voice_on, description = _voice_is_on(analysis, cut, cut + CUT_PROBE_SECONDS, first, cut=cut,
                                         breath_side=None if inside else BEFORE_THE_WORD)
    if not voice_on:
        return None
    if inside:
        return f"el tramo que empieza en {cut:.2f} s del crudo arranca en mitad de «{first.text}» ({description})"
    return (f"el tramo que empieza en {cut:.2f} s del crudo arranca pegado a «{first.text}» con la voz sonando "
            f"({description}): se come el principio de la palabra")


def cut_point_problem(analysis, words, cut, is_start):
    """The problem of one border of a segment (its start if is_start, its end if not), exactly as find_cut_problems
    checks it, or None. cutting/cut_points.py uses it to move a tight border toward the silence before cutting."""
    return (_in_point_problem if is_start else _out_point_problem)(analysis, words, cut)


def find_cut_problems(analysis, words, segments):
    """Revisa cada tramo del corte (en segundos del crudo) contra la voz y la transcripción del crudo."""
    problems = []
    for start, end in segments:
        for problem in (_in_point_problem(analysis, words, start), _out_point_problem(analysis, words, end)):
            if problem:
                problems.append(problem)
    return problems


def _is_segment(segment):
    """Un tramo es un par [inicio, fin] de números (segundos del crudo) con inicio < fin."""
    return (isinstance(segment, (list, tuple)) and len(segment) == 2
            and all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in segment)
            and segment[0] < segment[1])


def load_cuts_manifest(path):
    """Lee la lista de cortes y revisa su forma. ValueError con lo que está mal, para mostrárselo a Claude."""
    name = os.path.basename(path)
    try:
        with open(path, encoding="utf-8") as manifest_file:
            manifest = json.load(manifest_file)
    except json.JSONDecodeError as error:
        raise ValueError(f"la lista de cortes «{name}» no es un JSON válido ({error.msg}, línea {error.lineno})") from error
    validate_cuts_format(manifest, name)
    if MANIFEST_UNVERIFIABLE_KEY in manifest:
        return manifest
    if is_multi_source_manifest(manifest):
        pieces = manifest[MANIFEST_PIECES_KEY]
        if not pieces:
            raise ValueError(f"en «{name}», «{MANIFEST_PIECES_KEY}» no puede estar vacía")
        for number, piece in enumerate(pieces, start=1):
            _check_source_entry(piece, f"la pieza {number} de «{name}»")
            duration = piece.get(MANIFEST_PIECE_DURATION_KEY)
            if not isinstance(duration, (int, float)) or isinstance(duration, bool) or duration <= 0:
                raise ValueError(f"en la pieza {number} de «{name}», «{MANIFEST_PIECE_DURATION_KEY}» tiene que ser los "
                                 "segundos que ocupa en el video (un número mayor que 0)")
        return manifest
    _check_source_entry(manifest, f"la lista de cortes «{name}»")
    return manifest


def _check_source_entry(entry, where):
    """Checks that a single-source list, or a piece of a multi-source one, has its raw file, transcript and
    segments."""
    if not isinstance(entry, dict):
        raise ValueError(f"{where} tiene que ser un objeto con «{MANIFEST_SOURCE_KEY}», «{MANIFEST_TRANSCRIPTION_KEY}» y "
                         f"«{MANIFEST_SEGMENTS_KEY}»")
    for key in (MANIFEST_SOURCE_KEY, MANIFEST_TRANSCRIPTION_KEY):
        if not isinstance(entry.get(key), str) or not entry[key].strip():
            raise ValueError(f"a {where} le falta «{key}» (una ruta relativa a la lista)")
    segments = entry.get(MANIFEST_SEGMENTS_KEY)
    if not isinstance(segments, list) or not segments or not all(_is_segment(segment) for segment in segments):
        raise ValueError(f"en {where}, «{MANIFEST_SEGMENTS_KEY}» tiene que ser una lista de pares [inicio, fin] en "
                         f"segundos del crudo, con inicio < fin (por ejemplo [[0.42, 6.6], [6.93, 13.67]])")


def _cuts_of_pieces(manifest, folder):
    """The «Cortes» check for the multi-source form: every segment of every piece is checked against its raw file and
    its transcript, as with a single source (the start and end of each piece too: that is the join with the next
    piece). Each problem names the piece, its raw file and the second of the video where it falls.
    Returns (result, [(raw file, analysis of its voice), …], [CutSide, …] in the reel's order)."""
    problems, analyses, offset, segment_count, sides = [], [], 0.0, 0, []
    # Decoding and analysing a whole raw is expensive: pieces cut from the same raw share one analysis.
    analysis_by_source = {}
    for number, piece in enumerate(manifest[MANIFEST_PIECES_KEY], start=1):
        source = os.path.normpath(os.path.join(folder, piece[MANIFEST_SOURCE_KEY]))
        words = load_words(os.path.normpath(os.path.join(folder, piece[MANIFEST_TRANSCRIPTION_KEY])))
        source_key = os.path.normcase(source)
        analysis = analysis_by_source.get(source_key)
        if analysis is None:
            analysis = analysis_by_source[source_key] = analyze(load_mono(source))
            analyses.append((os.path.basename(source), analysis))
        elapsed = offset
        for start, end in piece[MANIFEST_SEGMENTS_KEY]:
            segment_count += 1
            where = f"pieza {number} («{os.path.basename(source)}»)"
            in_problem = _in_point_problem(analysis, words, start)
            if in_problem:
                problems.append(f"{where}, en el segundo {elapsed:.2f} del video: {in_problem}")
            elapsed += end - start
            sides.append(CutSide(f"la pieza {number} («{os.path.basename(source)}»)", source_key, analysis, start, end,
                                 elapsed))
            out_problem = _out_point_problem(analysis, words, end)
            if out_problem:
                problems.append(f"{where}, en el segundo {elapsed:.2f} del video: {out_problem}")
        offset += float(piece[MANIFEST_PIECE_DURATION_KEY])
    pieces = len(manifest[MANIFEST_PIECES_KEY])
    if problems:
        return CheckResult("Cortes", ERROR, "\n".join(problems)), analyses, sides
    return CheckResult("Cortes", OK, f"{segment_count} tramos de {pieces} piezas ({pieces - 1} uniones): ninguna "
                                     "palabra cortada al principio ni al final"), analyses, sides


def _cuts_and_analyses(manifest_path):
    """(result of «Cortes», [(raw file, analysis of its voice), …], [CutSide, …]); both lists empty if no raw file
    was read."""
    if os.path.exists(manifest_path):
        try:
            manifest = load_cuts_manifest(manifest_path)
        except ValueError:
            manifest = None
        if is_multi_source_manifest(manifest):
            return _cuts_of_pieces(manifest, os.path.dirname(os.path.abspath(manifest_path)))
    result, analysis, sides = _cuts_with_source(manifest_path)
    return result, [] if analysis is None else [(None, analysis)], sides


def _cuts_with_source(manifest_path):
    """(result of «Cortes», analysis of the raw file's voice or None if the raw file was not read, [CutSide, …]).
    Single source only; the multi-source form is checked by _cuts_of_pieces."""
    if not os.path.exists(manifest_path):
        return CheckResult("Cortes", ERROR, f"no está la lista de cortes «{os.path.basename(manifest_path)}» al lado del reel: "
                                            f"sin ella no puedo revisar que ningún corte se coma una palabra.\n{CUTS_MANIFEST_HELP}"), None, []
    try:
        manifest = load_cuts_manifest(manifest_path)
    except ValueError as error:
        return CheckResult("Cortes", ERROR, f"{error}.\n{CUTS_MANIFEST_HELP}"), None, []
    if MANIFEST_UNVERIFIABLE_KEY in manifest:
        return CheckResult("Cortes", WARNING, f"cortes sin revisar: {manifest[MANIFEST_UNVERIFIABLE_KEY]}"), None, []
    folder = os.path.dirname(os.path.abspath(manifest_path))
    source = os.path.normpath(os.path.join(folder, manifest[MANIFEST_SOURCE_KEY]))
    words = load_words(os.path.normpath(os.path.join(folder, manifest[MANIFEST_TRANSCRIPTION_KEY])))
    segments = manifest[MANIFEST_SEGMENTS_KEY]
    analysis = analyze(load_mono(source))
    problems = find_cut_problems(analysis, words, segments)
    sides, elapsed = [], 0.0
    for start, end in segments:
        elapsed += end - start
        sides.append(CutSide(f"«{os.path.basename(source)}»", os.path.normcase(source), analysis, start, end, elapsed))
    if problems:
        return CheckResult("Cortes", ERROR, "\n".join(problems)), analysis, sides
    return (CheckResult("Cortes", OK, f"{len(segments)} tramos: ninguna palabra cortada al principio ni al final"),
            analysis, sides)


def check_cuts(manifest_path):
    """Que ningún corte se coma una palabra. Sin lista de cortes es un error: sin ella no se puede revisar nada."""
    return _cuts_and_analyses(manifest_path)[0]


def check_room_tone(analysis, source_name=None):
    """Cuánto está la voz del crudo sobre el ruido de la habitación (S2). Con menos de MIN_ROOM_MARGIN_DB el ruido se
    escucha en las pausas y el chequeo de cortes tiene menos margen: con un soplido 15 dB debajo de la voz, el corte
    de «profesión» de la v2 ya no se detecta (auditoría, hallazgo 11). EXEN6302 está a 12 dB; IMG_4554, a 26."""
    margin = room_margin_db(analysis)
    if margin is None:
        return CheckResult("Ruido", WARNING, "no encontré voz en el crudo para medir el ruido de la habitación")
    source_label = f"del crudo más ruidoso («{source_name}»)" if source_name else "del crudo"
    detail = f"la voz {source_label} está {margin:.0f} dB sobre el ruido de la habitación"
    if margin >= MIN_ROOM_MARGIN_DB:
        return CheckResult("Ruido", OK, detail)
    return CheckResult("Ruido", WARNING, f"{detail} (conviene {MIN_ROOM_MARGIN_DB:.0f} dB o más): en las pausas se escucha el "
                                         f"ruido y el chequeo de cortes tiene menos margen (un soplido o un eco pueden tapar "
                                         f"una palabra cortada). Escuchá los cortes y, si se puede, limpiá la voz o grabá en "
                                         f"un lugar más silencioso")


def check_cuts_and_room(manifest_path):
    """The cuts check and, if the raw file could be read, the long pauses at the cuts («Pausas», join_silences.py) and
    the room tone one. With clips of several raw files, the room tone is the one of the raw file with the smallest
    margin between voice and room (the most audible one)."""
    cuts, analyses, sides = _cuts_and_analyses(manifest_path)
    if not analyses:
        return [cuts]
    results = [cuts, check_join_silences(sides, manifest_path)]
    if len(analyses) == 1:
        return results + [check_room_tone(analyses[0][1], analyses[0][0])]
    measured = [(room_margin_db(analysis), name, analysis) for name, analysis in analyses]
    measured = [entry for entry in measured if entry[0] is not None]
    if not measured:
        return results + [check_room_tone(analyses[0][1], analyses[0][0])]
    _, name, analysis = min(measured, key=lambda entry: entry[0])
    return results + [check_room_tone(analysis, name)]


def find_ending_problems(analysis, duration, words):
    """El video tiene que terminar con la última palabra completa y un poco de aire."""
    problems = []
    last = max(words, key=lambda word: word.end) if words else None
    voice_on, description = _voice_is_on(analysis, duration - ENDING_PROBE_SECONDS, duration, last)
    if voice_on:
        problems.append(f"el video termina con la voz sonando en los últimos {ENDING_PROBE_SECONDS * 1000:.0f} ms "
                        f"({description}): la última palabra queda cortada")
    if last:
        remaining = duration - last.end
        if remaining < MIN_END_TAIL_SECONDS:
            problems.append(f"la última palabra («{last.text}») termina a {remaining:.2f} s del final: dejá al menos "
                            f"{MIN_END_TAIL_SECONDS:.2f} s")
    return problems


def check_ending(reel_path, duration, words_path):
    words = load_words(words_path) if words_path and os.path.exists(words_path) else []
    analysis = analyze(load_mono(reel_path))
    problems = find_ending_problems(analysis, duration, words)
    if problems:
        return CheckResult("Final", ERROR, "\n".join(problems))
    detail = "la última palabra suena completa"
    if not words:
        return CheckResult("Final", WARNING, detail + " (medido solo por volumen: no hay transcripción del reel)")
    warning = closing_level_warning(analysis.energy, words)
    if warning:
        return CheckResult("Final", WARNING, f"{detail}. {warning}")
    return CheckResult("Final", OK, detail)


def default_companion(reel_path, suffix):
    """Archivo que acompaña al reel con el mismo nombre (por ejemplo reel_v5.words.json), si existe."""
    path = companion_path(reel_path, suffix)
    return path if os.path.exists(path) else None


def _readable_layout(layout_path):
    """El layout del reel si se puede leer (si no, None: el chequeo «Layout» ya avisa qué tiene mal)."""
    if not os.path.exists(layout_path):
        return None
    try:
        return load_layout(layout_path)
    except ValueError:
        return None


def _sheet_timing(info, layout):
    """(cuadros por segundo, cantidad de cuadros, tamaño) del reel: los del layout si está, si no los del video."""
    if layout is not None:
        return layout.fps, layout.frame_count, layout.size
    fps = info["fps"] or DEFAULT_SHEET_FPS
    return fps, max(1, int(info["duration"] * fps)), (info["width"], info["height"])


def _contact_sheet(reel_path, info, layout_path, words):
    """La hoja de cuadros con el layout si se puede leer (si no, con la transcripción o cuadros parejos)."""
    layout = _readable_layout(layout_path)
    fps, frame_count, size = _sheet_timing(info, layout)
    if layout is not None:
        return make_contact_sheet(reel_path, fps, frame_count, size, layout=layout)
    return make_contact_sheet(reel_path, fps, frame_count, size, words=words)


def check_director_sheets(reel_path, info, layout_path, cuts_path, sheet_frames):
    """La hoja a tamaño celu (los cuadros de la hoja de cuadros, a 360 px) y las tiras de movimiento, para la revisión
    como director (AGENTS.md): un resultado con dónde quedaron y qué mirar."""
    layout = _readable_layout(layout_path)
    fps, frame_count, size = _sheet_timing(info, layout)
    sheets = make_review_sheets(reel_path, fps, frame_count, size, sheet_frames, layout, cuts_path)
    motion = (f"{sheets.strips} tiras de movimiento (cada entrada, movimiento rápido, escena y corte, cuadro por cuadro): "
              f"{', '.join(sheets.motion_pages)}") if sheets.strips else "sin tiras de movimiento (no hay layout ni cortes)"
    return CheckResult("Director", INFO, f"para revisar como director (AGENTS.md, «Revisión como director»): hoja a "
                                         f"tamaño celu, {', '.join(sheets.phone_pages)}; {motion}. Mirá también letras "
                                         f"de títulos comidas por la máscara y objetos que tapan la cara")


def _check_silent_loudness(reel_path):
    """A mute take without music has no volume to measure. With any sound it goes at the usual one."""
    loudness = measure_loudness(reel_path)
    try:
        music = has_music(reel_path)
    except (OSError, ValueError) as error:
        return CheckResult("Volumen", ERROR, str(error))
    if loudness <= MUTE_LOUDNESS_LUFS and not music:
        return not_applicable("Volumen", "la toma es muda y no lleva música")
    return check_loudness(loudness)


def _silent_piece_results(reel_path, info, layout, notify):
    """The checks of a piece marked as silent: the ones of the voice are named as not applicable, never as passed."""
    notify("Volumen")
    results = [_check_silent_loudness(reel_path)]
    notify("Lectura y duración")
    results += [check_reading_time(layout), check_piece_duration(info["duration"])]
    results += [not_applicable("Final", "no hay última palabra"),
                not_applicable("Cortes", "no hay palabras que un corte se pueda comer"),
                not_applicable("Ruido", "no hay voz con la que compararlo"),
                not_applicable("Sonido", "no hay voz contra la que medir la música, y no lleva efectos")]
    notify("Textos y zonas de Instagram")
    results += check_layout(reel_path, layout_path_for(reel_path), (info["width"], info["height"]))
    results += check_requested_resources(layout, project_requirements(reel_path)[1])
    results += [not_applicable(LAYERS_CHECK_NAME, "las cuatro capas acompañan lo que se dice"),
                not_applicable("Linter editorial", "mide el ritmo de un reel hablado")]
    return results


def _spoken_reel_results(reel_path, info, transcription_path, cuts_path, notify):
    """Every check of a reel with a voice."""
    results = []
    notify("Volumen")
    results.append(check_loudness(measure_loudness(reel_path)))
    notify("Destellos y efectos de sonido")
    public_render = has_editorial_report(reel_path)
    layout_path = layout_path_for(reel_path)
    kinetic, required = project_requirements(reel_path)
    kinetic = kinetic or has_kinetic_record(reel_path)
    if public_render:
        results += check_editorial_report(reel_path, transcription_path)
    if kinetic or not public_render:
        results += check_sound(reel_path, required=kinetic)
    if story_path(reel_path).is_file() or has_selection(reel_path) or processed_path(reel_path).exists():
        studio = reel_preferences(project_fields(reel_path)).studio_voice
        results.append(check_listening(reel_path, studio_enabled=studio, editorial=public_render and not kinetic))
    notify("Final del audio")
    results.append(check_ending(reel_path, info["duration"], transcription_path))
    notify("Cortes")
    cut_results = check_cuts_and_room(cuts_path)
    results += cut_results
    piece_checks = []
    manifest = None
    if cut_results[0].status != ERROR:
        manifest = load_cuts_manifest(cuts_path)
        piece_checks = check_joined_editorial(manifest, cuts_path, info["duration"])
        results += piece_checks
    notify("Textos y zonas de Instagram")
    layout = None
    if kinetic or not public_render:
        results += check_layout(reel_path, layout_path, (info["width"], info["height"]))
        layout = _readable_layout(layout_path)
        if kinetic and (layout is not None or not os.path.isfile(layout_path)):
            results += check_delivery(reel_path, layout, manifest, required,
                                      layers_optional=missing_layer_reason(reel_path) is not None)
        if layout is not None:
            results.append(check_kinetic_layers(reel_path, layout))
        elif not kinetic and not piece_checks:
            results.append(CheckResult(LAYERS_CHECK_NAME, WARNING,
                                       "No hay informes que permitan comprobar las cuatro capas. Revisá a mano el "
                                       "texto animado, la cámara, los gráficos animados y el sonido antes de entregar."))
    notify("Linter editorial")
    motion_graphics = is_motion_graphics_project(project_fields(reel_path))
    if motion_graphics or layout is not None:
        # Without a readable layout, «Dirección kinética» and «Layout» already give the error. A 3D piece never has one.
        results += check_editorial_lint(reel_path)
    return results


def verify_reel(reel_path, transcription_path=None, cuts_path=None, on_step=None, director_sheets=True):
    """Corre todos los chequeos. on_step(nombre) se llama antes de cada uno (para mostrar el avance).

    La lista de cortes es la de cuts_path o, si no se pasa, la que está al lado del reel. Si no
    existe, el chequeo de cortes da error. Los textos y las zonas se controlan con <reel>.layout.json si está. Con
    director_sheets (lo de siempre al verificar a mano) arma además la hoja a tamaño celu y las tiras de movimiento; el
    hook de subida no las pide (no cambian si se sube o no, y tardan unos segundos).
    Devuelve (resultados, ruta de la primera página de la hoja de cuadros)."""
    transcription_path = transcription_path or default_companion(reel_path, WORDS_SUFFIX)
    cuts_path = cuts_path or companion_path(reel_path, CUTS_MANIFEST_SUFFIX)
    notify = on_step or (lambda name: None)
    results = []
    notify("Formato y peso")
    info = probe_video(reel_path)
    results += [check_format(info), check_file_size(info)]
    layout_path = layout_path_for(reel_path)
    words = load_words(transcription_path) if transcription_path and os.path.exists(transcription_path) else None
    layout = _readable_layout(layout_path)
    mark = check_mark(reel_path, layout, words) if layout is not None and layout.silent_text else None
    if mark is not None:
        results.append(mark)
    if mark is not None and mark.status == OK:
        results += _silent_piece_results(reel_path, info, layout, notify)
    else:
        results += _spoken_reel_results(reel_path, info, transcription_path, cuts_path, notify)
    notify("Hoja de cuadros")
    sheet = _contact_sheet(reel_path, info, layout_path, words)
    pages = ", ".join(sheet.pages)
    eyes = (", y la cara con el punto de los ojos que usó el motor en magenta (si no cae entre los ojos, el seguimiento "
            "se perdió)") if sheet.marks_eyes else ""
    results.append(CheckResult("Cuadros", OK, f"{len(sheet.frames)} cuadros (uno por cada cambio de texto) para revisar a "
                                              f"ojo, con las zonas de Instagram en rojo y la de precaución de arriba en "
                                              f"amarillo{eyes}: {pages}"))
    if director_sheets:
        notify("Hoja a tamaño celu y tiras de movimiento")
        results.append(check_director_sheets(reel_path, info, layout_path, cuts_path, sheet.frames))
    if mark is None or mark.status != OK:
        results.extend(check_director_review(reel_path, info["duration"], layout=layout, words=words or []))
    results.extend(check_visual_release(reel_path, info["duration"], layout, words or [],
                                        silent=mark is not None and mark.status == OK))
    return results, sheet.pages[0]
