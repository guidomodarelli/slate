"""Chequeos de un reel terminado: formato, peso, volumen, que ningún corte se coma una palabra, que la última
palabra suene completa, y una hoja de cuadros para revisar a ojo los textos (espacios entre palabras, cortes)."""
import json
import os
import re
import subprocess
from dataclasses import dataclass

from audio_voz import analyze, load_mono, mean_db
from umbrales import (CONTACT_SHEET_COLUMNS, CONTACT_SHEET_ROWS, CONTACT_SHEET_SUFFIX, CONTACT_SHEET_TILE,
                      CUT_PROBE_SECONDS, CUTS_MANIFEST_SUFFIX, ENDING_PROBE_SECONDS, EXPECTED_SIZE, FFMPEG, FFPROBE,
                      LOUDNESS_TOLERANCE_LU, MAX_FILE_MEGABYTES, MIN_DURATION_SECONDS, MIN_END_TAIL_SECONDS,
                      MIN_LEAD_BEFORE_WORD_SECONDS, MIN_TAIL_AFTER_WORD_SECONDS, REVIEW_FOLDER, SIBILANT_EXCESS_DB,
                      SILENCE_MARGIN_DB, TARGET_LOUDNESS_LUFS, VOICE_EXCESS_DB, WARN_FILE_MEGABYTES, WORD_DECAY_DB,
                      WORD_EDGE_TOLERANCE_SECONDS)

OK = "ok"
WARNING = "aviso"
ERROR = "error"
LOUDNESS_PATTERN = re.compile(r"I:\s+(-?\d+(?:\.\d+)?) LUFS")
BYTES_PER_MEGABYTE = 1024 * 1024


@dataclass
class CheckResult:
    name: str
    status: str
    detail: str


@dataclass(frozen=True)
class Word:
    text: str
    start: float
    end: float


def load_words(path):
    with open(path, encoding="utf-8") as words_file:
        return [Word(item["word"], float(item["start"]), float(item["end"])) for item in json.load(words_file)]


def probe_video(path):
    result = subprocess.run([FFPROBE, "-v", "error", "-show_entries",
                             "stream=codec_type,width,height,r_frame_rate:format=duration,size", "-of", "json", path],
                            capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"chequeos.probe_video: ffprobe no pudo leer «{path}»: {result.stderr.strip()[:300]}")
    data = json.loads(result.stdout)
    video = next((stream for stream in data.get("streams", []) if stream.get("codec_type") == "video"), {})
    return {"width": video.get("width"), "height": video.get("height"),
            "has_audio": any(stream.get("codec_type") == "audio" for stream in data.get("streams", [])),
            "duration": float(data.get("format", {}).get("duration", 0)),
            "size_bytes": int(data.get("format", {}).get("size", 0))}


def check_format(info):
    problems = []
    if (info["width"], info["height"]) != EXPECTED_SIZE:
        problems.append(f"mide {info['width']}×{info['height']} y tiene que ser {EXPECTED_SIZE[0]}×{EXPECTED_SIZE[1]}")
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
        raise RuntimeError(f"chequeos.measure_loudness: ffmpeg no devolvió el volumen integrado de «{path}»")
    return float(matches[-1])


def check_loudness(loudness_lufs):
    detail = f"{loudness_lufs:.1f} LUFS"
    if abs(loudness_lufs - TARGET_LOUDNESS_LUFS) <= LOUDNESS_TOLERANCE_LU:
        return CheckResult("Volumen", OK, detail)
    return CheckResult("Volumen", WARNING, f"{detail}: para reels conviene {TARGET_LOUDNESS_LUFS:.0f} LUFS (normalizar con loudnorm)")


def _voice_is_on(analysis, start, end, word=None):
    """¿Se sigue escuchando la voz en ese tramo?

    Tiene que haber volumen (por encima del ruido y sin haber caído mucho respecto de la palabra) y, además,
    sonar a voz: energía en la banda de la voz o en la de las «s». Un golpe grave o el zumbido no cuentan.
    """
    level = mean_db(analysis.energy, start, end)
    word_level = mean_db(analysis.energy, word.start, word.end) if word else level
    loud = level > analysis.floor_db + SILENCE_MARGIN_DB and level > word_level - WORD_DECAY_DB
    voice_excess = mean_db(analysis.voice_band, start, end) - analysis.room_voice_db
    sibilant_excess = mean_db(analysis.sibilant_band, start, end) - analysis.room_sibilant_db
    sounds_like_voice = voice_excess >= VOICE_EXCESS_DB or sibilant_excess >= SIBILANT_EXCESS_DB
    description = f"voz +{voice_excess:.0f} dB y «s» +{sibilant_excess:.0f} dB sobre el ruido de la habitación"
    return loud and sounds_like_voice, description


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
    voice_on, description = _voice_is_on(analysis, cut - CUT_PROBE_SECONDS, cut, last)
    if not voice_on:
        return None
    if inside:
        return f"el corte en {cut:.2f} s del crudo cae en mitad de «{last.text}» ({description})"
    return (f"el corte en {cut:.2f} s del crudo deja solo {margin:.2f} s después de «{last.text}» y la palabra todavía "
            f"suena ({description}): se come el final (dejá al menos {MIN_TAIL_AFTER_WORD_SECONDS:.2f} s o cortá en silencio)")


def _in_point_problem(analysis, words, cut):
    """Un principio de tramo es un problema si arranca con la voz ya sonando, adentro o encima de una palabra."""
    inside = _word_at(words, cut)
    after = [word for word in words if word.end > cut]
    if not after:
        return None
    first = inside or min(after, key=lambda word: word.start)
    lead = first.start - cut
    if not inside and lead >= MIN_LEAD_BEFORE_WORD_SECONDS:
        return None
    voice_on, description = _voice_is_on(analysis, cut, cut + CUT_PROBE_SECONDS, first)
    if not voice_on:
        return None
    if inside:
        return f"el tramo que empieza en {cut:.2f} s del crudo arranca en mitad de «{first.text}» ({description})"
    return (f"el tramo que empieza en {cut:.2f} s del crudo arranca pegado a «{first.text}» con la voz sonando "
            f"({description}): se come el principio de la palabra")


def find_cut_problems(analysis, words, segments):
    """Revisa cada tramo del corte (en segundos del crudo) contra la voz y la transcripción del crudo."""
    problems = []
    for start, end in segments:
        for problem in (_in_point_problem(analysis, words, start), _out_point_problem(analysis, words, end)):
            if problem:
                problems.append(problem)
    return problems


def check_cuts(manifest_path):
    if not manifest_path or not os.path.exists(manifest_path):
        return CheckResult("Cortes", WARNING, "no hay lista de cortes (<reel>.cortes.json): no pude revisar que ningún corte se coma una palabra")
    with open(manifest_path, encoding="utf-8") as manifest_file:
        manifest = json.load(manifest_file)
    folder = os.path.dirname(os.path.abspath(manifest_path))
    source = os.path.normpath(os.path.join(folder, manifest["fuente"]))
    words = load_words(os.path.normpath(os.path.join(folder, manifest["transcripcion_fuente"])))
    segments = manifest["segmentos"]
    problems = find_cut_problems(analyze(load_mono(source)), words, segments)
    if problems:
        return CheckResult("Cortes", ERROR, "\n".join(problems))
    return CheckResult("Cortes", OK, f"{len(segments)} tramos: ninguna palabra cortada al principio ni al final")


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
    problems = find_ending_problems(analyze(load_mono(reel_path)), duration, words)
    if problems:
        return CheckResult("Final", ERROR, "\n".join(problems))
    detail = "la última palabra suena completa"
    if not words:
        return CheckResult("Final", WARNING, detail + " (medido solo por volumen: no hay transcripción del reel)")
    return CheckResult("Final", OK, detail)


def make_contact_sheet(reel_path, duration):
    """Grilla de cuadros parejos de todo el video, para revisar a ojo espacios entre palabras y textos cortados."""
    folder = os.path.join(os.path.dirname(os.path.abspath(reel_path)), REVIEW_FOLDER)
    os.makedirs(folder, exist_ok=True)
    output = os.path.join(folder, os.path.splitext(os.path.basename(reel_path))[0] + CONTACT_SHEET_SUFFIX)
    frames = CONTACT_SHEET_COLUMNS * CONTACT_SHEET_ROWS
    width, height = CONTACT_SHEET_TILE
    video_filter = (f"fps={frames / max(duration, 0.1):.6f},scale={width}:{height},"
                    f"tile={CONTACT_SHEET_COLUMNS}x{CONTACT_SHEET_ROWS}")
    result = subprocess.run([FFMPEG, "-v", "error", "-y", "-i", reel_path, "-vf", video_filter, "-frames:v", "1",
                             "-update", "1", output], capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"chequeos.make_contact_sheet: ffmpeg no pudo armar la hoja de «{reel_path}»: {result.stderr.strip()[:300]}")
    return output


def default_companion(reel_path, suffix):
    """Archivo que acompaña al reel con el mismo nombre (por ejemplo reel_v5.cortes.json)."""
    path = os.path.splitext(reel_path)[0] + suffix
    return path if os.path.exists(path) else None


def verify_reel(reel_path, transcription_path=None, cuts_path=None, on_step=None):
    """Corre todos los chequeos. on_step(nombre) se llama antes de cada uno (para mostrar el avance)."""
    transcription_path = transcription_path or default_companion(reel_path, ".words.json")
    cuts_path = cuts_path or default_companion(reel_path, CUTS_MANIFEST_SUFFIX)
    notify = on_step or (lambda name: None)
    results = []
    notify("Formato y peso")
    info = probe_video(reel_path)
    results += [check_format(info), check_file_size(info)]
    notify("Volumen")
    results.append(check_loudness(measure_loudness(reel_path)))
    notify("Final del audio")
    results.append(check_ending(reel_path, info["duration"], transcription_path))
    notify("Cortes")
    results.append(check_cuts(cuts_path))
    notify("Hoja de cuadros")
    sheet = make_contact_sheet(reel_path, info["duration"])
    results.append(CheckResult("Cuadros", OK, f"hoja para revisar a ojo los textos: {sheet}"))
    return results, sheet
