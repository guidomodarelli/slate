"""Une piezas ya renderizadas en un reel: un gancho y el cuerpo de un video con varios ganchos grabados.

El cuerpo se renderiza una sola vez y se une a cada gancho (AGENTS.md, «Videos con varios ganchos»). Además del
video, se juntan lo que acompaña a cada pieza, para que el reel unido se verifique y se suba como cualquier otro:

  · The cuts list (<piece>.cuts.json, contract in verification/reel_contracts.py): the segments of every piece in
    order, if they come from the same raw file. From different raw files, the multi-source form ({"piezas": […]}, each piece
    with its raw file, its transcript, its segments and how long it lasts in the reel), so the verifier still checks
    every cut. If any of them cannot be verified, the reel gets {"sin_cortes_verificables": "<why>"} and a warning.
  · El layout (<pieza>.layout.json, «slate.reel_layout/2»): los elementos de cada pieza, con sus cuadros corridos a
    donde empieza la pieza en el reel y sus ids renumerados para que no se pisen («text-0003-02» de la pieza 2 pasa a
    ser «text-20003-02»: el bloque de texto se sigue leyendo igual). La cara de todas las piezas es un solo elemento.
    Cada pieza kinética debe traer los informes de su propia exportación.
  · El registro de sonido (<pieza>.sound.json, «slate.reel_sound/3»). Los destellos y los efectos
    de cada pieza corridos a donde empieza en el reel, así el verificador ve también dos «boom» pegados en la unión.
    Cada efecto ya viene medido contra la voz de su pieza, así que la referencia de la voz del reel queda en null.
    La música de fondo de cada pieza se corre a su lugar.
  · La transcripción (<pieza>.words.json, o la que se pase): las palabras de cada pieza corridas a su lugar. Es la que
    usa Reloop (reloop.py upload --transcript) para no volver a transcribir.

El video se une con el filtro concat de ffmpeg: cada pieza se recorta o se completa para que su sonido dure lo mismo
que su video (así no se corre la sincronía en la unión) y el reel entero se normaliza al volumen de los reels en dos
pasadas (verification/loudness_normalization.py, M25): primero se mide el sonido unido y después se le aplica una
ganancia fija, la misma que usa el motor.
"""
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
from dataclasses import dataclass, field
from fractions import Fraction

import cutting_paths  # noqa: F401
from checks import load_cuts_manifest  # noqa: E402
from editorial_checks import check_joined_editorial, has_editorial_report  # noqa: E402
from results import ERROR, WARNING  # noqa: E402
from cut_settings import (AUDIO_BITRATE, AUDIO_CODEC, JOIN_AUDIO_SAMPLE_RATE, JOIN_BACKUP_SUFFIX,  # noqa: E402
                          JOIN_FRAME_TOLERANCE, JOIN_ID_PREFIX, JOIN_TOOL_VERSION, JOIN_VIDEO_CRF, OUTPUT_PIXEL_FORMAT,
                          PIECE_DURATION_DECIMALS,
                          SEGMENT_DECIMALS, TIME_DECIMALS, VIDEO_CODEC, VIDEO_PRESET)
from reel_contracts import video_digest
from layout_checks import read_layout_record
from sound_checks import load_sound_record
from piece_voice import stage_voice
from studio_match import verify_mix
from voice_origin import JOINED_AUDIO, processed_path
from visual_narrative.accessibility import captions_path, include_subtitles
from visual_narrative.production import before_render
from reel_contracts import LAYOUT_BLENDER_KEY, LAYOUT_HYPERFRAMES, LAYOUT_SECONDARY_FACE, LAYOUT_UNSTABLE, TRANSITIONS, VIDEO_DIGEST
from loudness_normalization import MODE_ONE_PASS, LoudnessError, plan_normalization, run_measurement  # noqa: E402
from reel_contracts import (CUTS_MANIFEST_SUFFIX, LAYOUT_CAMERA_KEY, LAYOUT_EYES_KEY, LAYOUT_SCHEMA, LAYOUT_SUFFIX,  # noqa: E402
                            MANIFEST_PIECE_DURATION_KEY, MANIFEST_PIECES_KEY, MANIFEST_SEGMENTS_KEY,
                            MANIFEST_SOURCE_KEY, MANIFEST_TRANSCRIPTION_KEY, MANIFEST_UNVERIFIABLE_KEY,
                            is_multi_source_manifest, manifest_pieces, SOUND_EFFECT_GESTURE_KEY, SOUND_EFFECT_TIME_KEY,
                            SOUND_EFFECTS_KEY, SOUND_OVERLAP_END_KEY, SOUND_OVERLAP_START_KEY, SOUND_SPEECH_OVERLAPS_KEY,
                            SOUND_LIGHT_LEAKS_KEY, SOUND_SCHEMA, SOUND_SUFFIX, SOUND_VOICE_REFERENCE_KEY,
                            WORD_CONFIDENCE_KEY, WORD_END_KEY, WORD_START_KEY, WORD_TEXT_KEY, WORDS_SUFFIX,
                            companion_path, find_cuts_manifest, has_kinetic_record, relative_path)
from reel_contracts import EDITORIAL_SUFFIX, JOINED_EDITORIAL_KEY, JOINED_PIECES_KEY  # noqa: E402
from reel_contracts import SOUND_MUSIC_END_KEY, SOUND_MUSIC_KEY, SOUND_MUSIC_START_KEY  # noqa: E402
from thresholds import FFMPEG, FFPROBE  # noqa: E402

FACE_ELEMENT_ID = "face"
NUMBERED_ID_PATTERN = re.compile(r"^(.*?-)(\d+)(.*)$")
FRAME_KEYS = ("boxes", "visible", LAYOUT_UNSTABLE, LAYOUT_EYES_KEY, LAYOUT_SECONDARY_FACE)     # listas cuyo primer valor es el número de cuadro
DESCRIPTION_KEY = "descripcion"
TOOL_KEY = "herramienta"
TOOL_LABEL = f"cutting/join_pieces.py {JOIN_TOOL_VERSION}"
ERROR_PREVIEW_CHARACTERS = 600


class JoinError(ValueError):
    """Las piezas no se pueden unir así: el mensaje dice qué pasa y qué hacer."""


@dataclass(frozen=True)
class PieceVideo:
    """Una pieza renderizada: su video y lo que se midió de él."""
    path: str
    width: int
    height: int
    fps: Fraction
    frames: int
    has_audio: bool

    @property
    def duration(self):
        return float(self.frames / self.fps)


@dataclass
class JoinResult:
    """Lo que se escribió (rutas) y lo que hay que contarle a la persona (avisos)."""
    video: str
    cuts: str
    layout: str = None
    words: str = None
    sound: str = None
    duration: float = 0.0
    segments: int = 0
    warnings: list = field(default_factory=list)
    loudness: str = ""      # cómo quedó el volumen (loudness_normalization.LoudnessPlan.describe)


def _run(command, step):
    result = subprocess.run(command, capture_output=True)
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="replace").strip()[-ERROR_PREVIEW_CHARACTERS:]
        raise JoinError(f"piece_join: {os.path.basename(command[0])} falló al {step}: {detail}")
    return result.stdout


def probe_piece(path):
    """El tamaño, los cuadros por segundo y la cantidad de cuadros del video de una pieza (contando paquetes, que es
    exacto), y si tiene sonido."""
    if not os.path.isfile(path):
        raise JoinError(f"no encuentro la pieza «{path}»")
    output = _run([FFPROBE, "-v", "error", "-count_packets", "-show_entries",
                   "stream=codec_type,width,height,r_frame_rate,nb_read_packets", "-of", "json", path],
                  f"leer «{os.path.basename(path)}»")
    streams = json.loads(output).get("streams", [])
    video = next((stream for stream in streams if stream.get("codec_type") == "video"), None)
    if video is None:
        raise JoinError(f"«{os.path.basename(path)}» no tiene video")
    return PieceVideo(path, int(video["width"]), int(video["height"]), Fraction(video["r_frame_rate"]),
                      int(video["nb_read_packets"]), any(stream.get("codec_type") == "audio" for stream in streams))


def check_compatible(pieces):
    """Todas las piezas tienen que tener el mismo tamaño, los mismos cuadros por segundo y sonido."""
    first = pieces[0]
    for piece in pieces:
        name = os.path.basename(piece.path)
        if not piece.has_audio:
            raise JoinError(f"«{name}» no tiene sonido: las piezas de un reel salen del motor con tu voz")
        if (piece.width, piece.height) != (first.width, first.height):
            raise JoinError(f"«{name}» mide {piece.width}×{piece.height} y «{os.path.basename(first.path)}» "
                            f"{first.width}×{first.height}: renderizalas con el mismo motor")
        if piece.fps != first.fps:
            raise JoinError(f"«{name}» va a {float(piece.fps):g} cuadros por segundo y «{os.path.basename(first.path)}» "
                            f"a {float(first.fps):g}: renderizalas con el mismo motor")


def _audio_chain(index, piece):
    """El sonido de una pieza, recortado o completado para que dure lo mismo que su video."""
    seconds = f"{piece.duration:.6f}"
    return (f"[{index}:a:0]aresample={JOIN_AUDIO_SAMPLE_RATE},atrim=0:{seconds},asetpts=PTS-STARTPTS,"
            f"apad=whole_dur={seconds}[a{index}]")


def _inputs(pieces):
    return [argument for piece in pieces for argument in ("-i", piece.path)]


def joined_loudness(pieces):
    """Cómo dejar el sonido unido en -14 LUFS (loudness_normalization.LoudnessPlan): mide solo el sonido de las piezas
    unidas (sin decodificar el video) con la cadena que pide plan_normalization. Si ffmpeg no puede medirlo, JoinError
    (así join_pieces.py lo informa como cualquier otra falla de la unión, también con --json)."""
    audio_labels = "".join(f"[a{index}]" for index in range(len(pieces)))

    def measure(chain):
        graph = ";".join([_audio_chain(index, piece) for index, piece in enumerate(pieces)]
                         + [f"{audio_labels}concat=n={len(pieces)}:v=0:a=1[joined]", f"[joined]{chain}[measured]"])
        return run_measurement([FFMPEG, "-hide_banner", "-nostats", *_inputs(pieces), "-filter_complex", graph,
                                "-map", "[measured]", "-f", "null", "-"],
                               f"el sonido unido de {len(pieces)} piezas")
    try:
        return plan_normalization(measure)
    except LoudnessError as error:
        raise JoinError(f"piece_join: no pude medir el volumen del sonido unido de "
                        f"{', '.join(os.path.basename(piece.path) for piece in pieces)}: {error}") from error


def join_media(pieces, output_path, loudness=None):
    """Une video y sonido (filtro concat) en output_path: el sonido de cada pieza dura lo mismo que su video y el reel
    entero queda en el volumen de los reels (-14 LUFS), con loudness (un LoudnessPlan; si no se pasa, se mide acá).
    Devuelve el LoudnessPlan usado."""
    loudness = loudness or joined_loudness(pieces)
    chains, pairs = [], ""
    for index, piece in enumerate(pieces):
        chains.append(f"[{index}:v:0]setpts=PTS-STARTPTS,format={OUTPUT_PIXEL_FORMAT}[v{index}]")
        chains.append(_audio_chain(index, piece))
        pairs += f"[v{index}][a{index}]"
    inputs = _inputs(pieces)
    graph = ";".join(chains + [f"{pairs}concat=n={len(pieces)}:v=1:a=1[video][joined]",
                               f"[joined]{loudness.audio_filter},aresample={JOIN_AUDIO_SAMPLE_RATE}[audio]"])
    _run([FFMPEG, "-v", "error", "-y", *inputs, "-filter_complex", graph, "-map", "[video]", "-map", "[audio]",
          "-c:v", VIDEO_CODEC, "-crf", str(JOIN_VIDEO_CRF), "-preset", VIDEO_PRESET, "-pix_fmt", OUTPUT_PIXEL_FORMAT,
          "-c:a", AUDIO_CODEC, "-b:a", AUDIO_BITRATE, "-ar", str(JOIN_AUDIO_SAMPLE_RATE), "-movflags", "+faststart",
          "-f", "mp4", output_path], "unir el video y el sonido")
    return loudness


# ---------------------------------------------------------------- lista de cortes
def _rounded_segments(segments):
    return [[round(float(start), SEGMENT_DECIMALS), round(float(end), SEGMENT_DECIMALS)] for start, end in segments]


def absolute_manifest_pieces(manifest, manifest_folder, duration):
    """The pieces of one piece's cuts list (one, or several if it already came from clips of several raw files), with
    absolute paths. The piece takes up duration seconds of the reel (its video's): with several, the last one absorbs
    the difference."""
    pieces = []
    for piece in manifest_pieces(manifest):
        pieces.append({MANIFEST_SOURCE_KEY: os.path.normpath(os.path.join(manifest_folder, piece[MANIFEST_SOURCE_KEY])),
                       MANIFEST_TRANSCRIPTION_KEY: os.path.normpath(os.path.join(manifest_folder,
                                                                                 piece[MANIFEST_TRANSCRIPTION_KEY])),
                       MANIFEST_SEGMENTS_KEY: _rounded_segments(piece[MANIFEST_SEGMENTS_KEY]),
                       MANIFEST_PIECE_DURATION_KEY: float(piece[MANIFEST_PIECE_DURATION_KEY])})
    if duration is not None:
        others = sum(piece[MANIFEST_PIECE_DURATION_KEY] for piece in pieces[:-1])
        pieces[-1][MANIFEST_PIECE_DURATION_KEY] = max(duration - others, 0.0)
    return pieces


def merge_cuts(piece_paths, reel_path, durations=None):
    """(cuts list of the reel, warnings). The segments of every piece in order, with paths relative to the reel.

    If they share a raw file and the source durations are exact, the single-source form (as always); otherwise the multi-source form, with
    how long each piece lasts in the reel (durations, in seconds, one per piece; without them, the sum of its
    segments)."""
    reel_folder = os.path.dirname(os.path.abspath(reel_path))
    durations = durations or [None] * len(piece_paths)
    pieces, unverifiable, described, multi_source = [], [], [], False
    for path, duration in zip(piece_paths, durations):
        name = os.path.basename(path)
        manifest_path = find_cuts_manifest(path)
        if manifest_path is None:
            raise JoinError(f"«{name}» no tiene su lista de cortes («{os.path.basename(companion_path(path, CUTS_MANIFEST_SUFFIX))}»"
                            "): renderizala desde un video cortado con cutting/cut.py, que la deja al lado")
        try:
            manifest = load_cuts_manifest(manifest_path)
        except ValueError as error:
            raise JoinError(f"la lista de cortes de «{name}» no se puede usar: {error}") from error
        described.append({"video": relative_path(path, reel_folder), "lista": relative_path(manifest_path, reel_folder)})
        if has_editorial_report(path):
            described[-1][JOINED_EDITORIAL_KEY] = True
        if MANIFEST_UNVERIFIABLE_KEY in manifest:
            unverifiable.append(f"«{name}»: {manifest[MANIFEST_UNVERIFIABLE_KEY]}")
            continue
        multi_source = multi_source or is_multi_source_manifest(manifest)
        pieces += absolute_manifest_pieces(manifest, os.path.dirname(os.path.abspath(manifest_path)), duration)
    if unverifiable:
        reason = "unido de piezas que no se pueden revisar (" + "; ".join(unverifiable) + ")"
        return {MANIFEST_UNVERIFIABLE_KEY: reason, JOINED_PIECES_KEY: described, TOOL_KEY: TOOL_LABEL}, [reason]
    sources = {os.path.normcase(piece[MANIFEST_SOURCE_KEY]) for piece in pieces}
    transcriptions = {os.path.normcase(piece[MANIFEST_TRANSCRIPTION_KEY]) for piece in pieces}
    # Flatten only when source spans preserve every rendered boundary.
    needs_offsets = any(round(sum(end - start for start, end in piece[MANIFEST_SEGMENTS_KEY]),
                              PIECE_DURATION_DECIMALS) != round(piece[MANIFEST_PIECE_DURATION_KEY], PIECE_DURATION_DECIMALS)
                        for piece in pieces)
    if multi_source or needs_offsets or len(sources) > 1 or len(transcriptions) > 1:
        names = ", ".join(sorted({os.path.basename(piece[MANIFEST_SOURCE_KEY]) for piece in pieces}))
        return ({DESCRIPTION_KEY: f"Piezas que forman {os.path.basename(reel_path)}, en orden, con sus duraciones "
                                  f"({names}): cada una con los tramos de su crudo y los segundos que ocupa en el reel.",
                 MANIFEST_PIECES_KEY: [{MANIFEST_SOURCE_KEY: relative_path(piece[MANIFEST_SOURCE_KEY], reel_folder),
                                        MANIFEST_TRANSCRIPTION_KEY: relative_path(piece[MANIFEST_TRANSCRIPTION_KEY], reel_folder),
                                        MANIFEST_SEGMENTS_KEY: piece[MANIFEST_SEGMENTS_KEY],
                                        MANIFEST_PIECE_DURATION_KEY: round(piece[MANIFEST_PIECE_DURATION_KEY], PIECE_DURATION_DECIMALS)}
                                       for piece in pieces],
                 JOINED_PIECES_KEY: described, TOOL_KEY: TOOL_LABEL}, [])
    segments = [segment for piece in pieces for segment in piece[MANIFEST_SEGMENTS_KEY]]
    return ({DESCRIPTION_KEY: f"Tramos del crudo que forman {os.path.basename(reel_path)}, en orden (segundos del crudo): "
                              "los de cada pieza unida, una detrás de otra.",
             MANIFEST_SOURCE_KEY: relative_path(pieces[0][MANIFEST_SOURCE_KEY], reel_folder),
             MANIFEST_TRANSCRIPTION_KEY: relative_path(pieces[0][MANIFEST_TRANSCRIPTION_KEY], reel_folder),
             MANIFEST_SEGMENTS_KEY: segments, JOINED_PIECES_KEY: described, TOOL_KEY: TOOL_LABEL}, [])


# ---------------------------------------------------------------- layout
def renumber_id(element_id, piece_index):
    """El id de un elemento de la pieza piece_index (desde 1) en el reel unido. La pieza 1 queda igual; en las demás,
    el primer número lleva delante el de la pieza («text-0003-02» → «text-20003-02» en la pieza 2), así el bloque de
    texto (verification/reel_contracts.text_block_of) se sigue leyendo igual y no se pisa con el de otra pieza."""
    if piece_index == 1 or element_id == FACE_ELEMENT_ID:
        return element_id
    match = NUMBERED_ID_PATTERN.match(element_id)
    if match is None:
        return f"{JOIN_ID_PREFIX}{piece_index}-{element_id}"
    return f"{match.group(1)}{piece_index}{match.group(2)}{match.group(3)}"


def _shifted(entries, offset):
    return [[entry[0] + offset, *entry[1:]] for entry in entries]


def merge_layouts(pieces):
    """Preserve frame offsets and require a complete layout for every kinetic piece."""
    paths = [companion_path(piece.path, LAYOUT_SUFFIX) for piece in pieces]
    missing = [os.path.basename(path) for path in paths if not os.path.isfile(path)]
    if missing:
        if any(has_kinetic_record(piece.path) for piece in pieces):
            raise JoinError(f"Falta {', '.join(missing)}. Volvé a exportar cada pieza kinética con sus informes.")
        return None, [f"sin layout en {', '.join(missing)}: el reel sale sin layout y el verificador no revisa dónde caen "
                      "los textos (solo la hoja de cuadros)"]
    elements, face, offset = [], None, 0
    hyperframes = True
    camera_motion = False
    transitions = []
    blender = {}
    for index, (piece, path) in enumerate(zip(pieces, paths), 1):
        name = os.path.basename(piece.path)
        try:
            layout = read_layout_record(path)
        except (OSError, ValueError) as error:
            raise JoinError(f"no pude leer el layout de «{name}»: {error}") from error
        if layout["size"] != [piece.width, piece.height] or float(layout["fps"]) != float(piece.fps):
            raise JoinError(f"el layout de «{name}» no es de ese video (tamaño o cuadros por segundo distintos)")
        if abs(layout["frame_count"] - piece.frames) > JOIN_FRAME_TOLERANCE:
            raise JoinError(f"el layout de «{name}» tiene {layout['frame_count']} cuadros y el video {piece.frames}: "
                            "no es de ese render")
        if not layout.get(VIDEO_DIGEST):
            raise JoinError(f"Falta «{VIDEO_DIGEST}» en el layout de «{name}». Renderizá la pieza de nuevo.")
        if layout[VIDEO_DIGEST] != video_digest(piece.path):
            raise JoinError(f"El layout de «{name}» pertenece a otra exportación. Renderizá la pieza de nuevo.")
        for label, frames in layout.get(LAYOUT_BLENDER_KEY, {}).items():
            shifted = [frame + offset for frame in frames if frame < piece.frames]
            if shifted:
                if label in blender:
                    raise JoinError(f"Se repite el plano de Blender «{label}» en «{name}». Cambiá la escena.")
                blender[label] = shifted
        transitions.extend(offset / float(piece.fps) + time for time in layout[TRANSITIONS])
        hyperframes = hyperframes and layout.get(LAYOUT_HYPERFRAMES) is True
        camera_motion = camera_motion or layout[LAYOUT_CAMERA_KEY]
        for element in layout["elements"]:
            moved = dict(element)
            for key in FRAME_KEYS:
                if isinstance(moved.get(key), list):
                    moved[key] = _shifted(moved[key], offset)
            if moved.get("id") == FACE_ELEMENT_ID:
                if face is None:
                    face = moved
                    elements.append(face)
                else:
                    for key in ("boxes", LAYOUT_EYES_KEY, LAYOUT_SECONDARY_FACE):
                        if moved.get(key):
                            face[key] = face.get(key, []) + moved[key]
                continue
            moved["id"] = renumber_id(moved["id"], index)
            if isinstance(moved.get("unmasked_of"), str):
                moved["unmasked_of"] = renumber_id(moved["unmasked_of"], index)
            elements.append(moved)
        offset += piece.frames
    first = pieces[0]
    return ({"schema": LAYOUT_SCHEMA, "size": [first.width, first.height], "fps": float(first.fps),
             "frame_count": offset, "elements": elements, TRANSITIONS: transitions, LAYOUT_BLENDER_KEY: blender,
             LAYOUT_HYPERFRAMES: hyperframes, LAYOUT_CAMERA_KEY: camera_motion}, [])


# ---------------------------------------------------------------- sonido
def _sound_records(pieces):
    records = []
    for piece in pieces:
        try:
            record, path = load_sound_record(piece.path)
        except ValueError as error:
            raise JoinError(f"no pude unir el sonido de «{os.path.basename(piece.path)}»: {error}") from error
        if record is None:
            raise JoinError(f"Falta «{os.path.basename(path)}». Volvé a exportar la pieza kinética con su mezcla.")
        records.append(record)
    return records


def merge_sound_records(pieces, records=None):
    """Shift effects and music using the same authenticated records as the voice assembly."""
    records = _sound_records(pieces) if records is None else records
    effects, leaks, music, offset = [], [], [], 0.0
    overlaps = []
    for index, (piece, record) in enumerate(zip(pieces, records, strict=True), 1):
        leaks += [round(float(time) + offset, TIME_DECIMALS) for time in record.get(SOUND_LIGHT_LEAKS_KEY, [])]
        for peak in record[SOUND_SPEECH_OVERLAPS_KEY]:
            time = peak[SOUND_EFFECT_TIME_KEY]
            if 0 <= time < piece.duration:
                overlaps.append({**peak, **{key: round(peak[key] + offset, TIME_DECIMALS) for key in (
                    SOUND_EFFECT_TIME_KEY, SOUND_OVERLAP_START_KEY, SOUND_OVERLAP_END_KEY)}})
        for effect in record.get(SOUND_EFFECTS_KEY, []):
            shifted = dict(effect)
            shifted[SOUND_EFFECT_TIME_KEY] = round(float(effect[SOUND_EFFECT_TIME_KEY]) + offset, TIME_DECIMALS)
            # The same name (or file) can recur. Only taps within this occurrence share a gesture.
            gesture = effect.get(SOUND_EFFECT_GESTURE_KEY)
            if isinstance(gesture, str) and gesture.strip():
                shifted[SOUND_EFFECT_GESTURE_KEY] = f"{index}/{gesture}"
            effects.append(shifted)
        for track in record.get(SOUND_MUSIC_KEY) or []:
            music.append({**track, SOUND_MUSIC_START_KEY: round(float(track[SOUND_MUSIC_START_KEY]) + offset, TIME_DECIMALS),
                          SOUND_MUSIC_END_KEY: round(float(track[SOUND_MUSIC_END_KEY]) + offset, TIME_DECIMALS)})
        offset += piece.duration
    joined = {"schema": SOUND_SCHEMA, SOUND_VOICE_REFERENCE_KEY: None, SOUND_EFFECTS_KEY: effects,
              SOUND_SPEECH_OVERLAPS_KEY: overlaps, SOUND_MUSIC_KEY: music}
    if leaks:
        # Preserve evidence of forbidden effects so the final delivery check can block them.
        joined[SOUND_LIGHT_LEAKS_KEY] = leaks
    return joined


# ---------------------------------------------------------------- transcripción
def merge_words(pieces, words_paths):
    """(palabras del reel o None, avisos). words_paths: una por pieza (None busca <pieza>.words.json al lado)."""
    merged, offset, missing = [], 0.0, []
    for piece, path in zip(pieces, words_paths):
        path = path or companion_path(piece.path, WORDS_SUFFIX)
        if not os.path.exists(path):
            missing.append(os.path.basename(piece.path))
            offset += piece.duration
            continue
        try:
            with open(path, encoding="utf-8") as words_file:
                words = json.load(words_file)
        except (OSError, json.JSONDecodeError) as error:
            raise JoinError(f"no pude leer la transcripción «{os.path.basename(path)}»: {error}") from error
        for word in words:
            moved = {WORD_TEXT_KEY: word[WORD_TEXT_KEY],
                     WORD_START_KEY: round(float(word[WORD_START_KEY]) + offset, TIME_DECIMALS),
                     WORD_END_KEY: round(float(word[WORD_END_KEY]) + offset, TIME_DECIMALS)}
            if WORD_CONFIDENCE_KEY in word:
                moved[WORD_CONFIDENCE_KEY] = word[WORD_CONFIDENCE_KEY]
            merged.append(moved)
        offset += piece.duration
    if missing:
        return None, [f"sin transcripción de {', '.join(missing)}: el reel sale sin <reel>.words.json (pasala con "
                      "--transcripcion, o Reloop la vuelve a transcribir)"]
    return merged, []


# ---------------------------------------------------------------- todo junto
def _write_json(path, data, compact=False):
    with open(path, "x", encoding="utf-8") as output_file:
        if compact:
            json.dump(data, output_file, ensure_ascii=False, separators=(",", ":"))
        else:
            json.dump(data, output_file, ensure_ascii=False, indent=1)
    return path


def output_paths(reel_path):
    return {"video": reel_path, "cuts": companion_path(reel_path, CUTS_MANIFEST_SUFFIX),
            "layout": companion_path(reel_path, LAYOUT_SUFFIX), "words": companion_path(reel_path, WORDS_SUFFIX),
            "sound": companion_path(reel_path, SOUND_SUFFIX), "editorial": companion_path(reel_path, EDITORIAL_SUFFIX),
            "voice": str(processed_path(reel_path)), "captions": str(captions_path(reel_path))}


def _restore(published, backups):
    """Saca lo nuevo que llegó a publicarse y devuelve a su lugar lo de antes. Si algo de antes no se puede devolver,
    JoinError dice dónde quedó su copia (nunca se borra)."""
    for path in published:
        if os.path.exists(path):
            os.remove(path)
    stuck = []
    for path, backup in backups.items():
        try:
            os.replace(backup, path)
        except OSError:
            stuck.append(f"«{os.path.basename(backup)}» → «{os.path.basename(path)}»")
    if stuck:
        raise JoinError("no pude devolver el reel de antes a su lugar; sus archivos quedaron como copia: "
                        + ", ".join(stuck) + ". Renombralos a mano")


def publish(staged, targets):
    """Pone en su lugar lo que se armó en temporales (staged: clave → temporal; targets: clave → destino).

    Con --force, lo de antes (el video, la lista de cortes, el layout, la transcripción y el registro de sonido) primero se aparta como copia
    (JOIN_BACKUP_SUFFIX), el video último: si no se puede apartar (por ejemplo, está abierto en un reproductor de
    Windows) o algo falla después, también un Ctrl+C, todo vuelve a quedar como estaba, nunca un reel viejo con la
    lista o el layout de otro. Lo nuevo se publica con la lista de cortes última (si está, el reel está entero), y las
    copias se borran recién cuando todo quedó en su lugar."""
    for key in ("voice", "captions"):
        path = Path(targets[key])
        if path.is_symlink() or path.parent.is_symlink() or path.parent.parent.is_symlink():
            raise JoinError("La voz y los subtítulos necesitan una carpeta de revisión sin enlaces.")
        if key in staged:
            path.parent.mkdir(parents=True, exist_ok=True)
    backups, published = {}, []
    try:
        for key in ("cuts", "layout", "words", "sound", "editorial", "voice", "captions", "video"):
            path = targets[key]
            if os.path.exists(path):
                backup = path + JOIN_BACKUP_SUFFIX
                if os.path.exists(backup):
                    os.remove(backup)   # una copia vieja de un intento anterior que ya terminó
                os.replace(path, backup)
                backups[path] = backup
        for key in ("layout", "words", "sound", "voice", "captions", "video", "cuts"):
            if key in staged:
                os.replace(staged[key], targets[key])
                published.append(targets[key])
    except BaseException:
        _restore(published, backups)
        raise
    for backup in backups.values():
        os.remove(backup)


def join_pieces(piece_paths, reel_path, words_paths=None, force=False, on_step=None):
    """Une las piezas en reel_path y deja al lado su lista de cortes, su layout y su transcripción.

    on_step(nombre) se llama al empezar cada paso (para mostrar el avance). Nada queda a medias: todo se escribe en
    temporales y se pone en su lugar al final, con la lista de cortes última (si está, el reel está entero)."""
    step = on_step or (lambda name: None)
    if len(piece_paths) < 2:
        raise JoinError("hacen falta al menos dos piezas (por ejemplo, el gancho y el cuerpo)")
    if words_paths is not None and len(words_paths) != len(piece_paths):
        raise JoinError(f"pasaste {len(words_paths)} transcripciones para {len(piece_paths)} piezas: una por pieza, en "
                        "el mismo orden")
    targets = output_paths(reel_path)
    reel_key = os.path.normcase(os.path.abspath(reel_path))
    if any(os.path.normcase(os.path.abspath(path)) == reel_key for path in piece_paths):
        raise JoinError("el reel no puede ser una de las piezas: elegí otro nombre con --salida")
    if not force and any(os.path.exists(path) for path in targets.values()):
        raise JoinError(f"ya hay un «{os.path.basename(reel_path)}» (o su lista, layout o transcripción): las versiones "
                        "no se pisan; usá otro nombre (reel_h1_v2.mp4) o --force si es para reemplazarlo")
    step("Revisando las piezas")
    pieces = [probe_piece(path) for path in piece_paths]
    check_compatible(pieces)
    cuts, warnings = merge_cuts(piece_paths, reel_path, [piece.duration for piece in pieces])
    for finding in check_joined_editorial(cuts, targets["cuts"], sum(piece.duration for piece in pieces)):
        if finding.status == ERROR:
            raise JoinError(finding.detail)
        if finding.status == WARNING:
            warnings.append(finding.detail)
    layout, layout_warnings = merge_layouts(pieces)
    words, words_warnings = merge_words(pieces, words_paths or [None] * len(pieces))
    records = _sound_records(pieces) if layout is not None else None
    sound = merge_sound_records(pieces, records) if records is not None else None
    warnings += layout_warnings + words_warnings
    os.makedirs(os.path.dirname(os.path.abspath(reel_path)), exist_ok=True)
    step("Uniendo el video y el sonido")
    duration = sum(piece.duration for piece in pieces)
    with tempfile.TemporaryDirectory(dir=Path(reel_path).parent) as folder:
        attempt = output_paths(os.path.join(folder, os.path.basename(reel_path)))
        staged = {"video": attempt["video"]}
        if words is not None:
            staged["words"] = _write_json(attempt["words"], words)
        try:
            story = (pieces[0].height > pieces[0].width
                     and before_render(reel_path, attempt["words"], duration))
            evidence = stage_voice(pieces, records, cuts, targets, staged, words_paths)
        except (OSError, RuntimeError, ValueError) as error:
            raise JoinError(f"No pude verificar el relato y la locución de las piezas. {error}") from error
        loudness = join_media(pieces, staged["video"])
        try:
            if story:
                include_subtitles(staged["video"], staged["words"], duration, FFMPEG)
                staged["captions"] = attempt["captions"]
            if "voice" in staged:
                verify_mix(staged["video"], staged["voice"])
        except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as error:
            raise JoinError(f"No pude validar los subtítulos y la voz del montaje. {error}") from error
        if loudness.mode == MODE_ONE_PASS:
            warnings.append(f"volumen: {loudness.describe()}")
        step("Guardando la lista de cortes, el layout y la transcripción")
        if layout is not None:
            layout[VIDEO_DIGEST] = video_digest(staged["video"])
            staged["layout"] = _write_json(attempt["layout"], layout, compact=True)
            sound.update(evidence)
            sound[VIDEO_DIGEST] = layout[VIDEO_DIGEST]
            staged["sound"] = _write_json(attempt["sound"], sound)
        elif evidence:
            cuts[JOINED_AUDIO] = {**evidence, VIDEO_DIGEST: video_digest(staged["video"])}
        staged["cuts"] = _write_json(attempt["cuts"], cuts)
        publish(staged, targets)
    segments = sum(len(piece[MANIFEST_SEGMENTS_KEY]) for piece in manifest_pieces(cuts))
    return JoinResult(targets["video"], targets["cuts"], targets["layout"] if layout is not None else None,
                      targets["words"] if words is not None else None, targets["sound"] if sound is not None else None,
                      duration, segments, warnings, loudness.describe())
