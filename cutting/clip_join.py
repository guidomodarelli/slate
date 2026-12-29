"""Joins clips already cut with cutting/cut.py into a single video: a reel recorded as many separate clips.

Each clip is one piece of the video, in the given order. Besides the video, its transcript, its text and its cuts list
are written, so the joined video is edited (the kinetic engine, reel.py) and verified like any cut:

  · The video: every piece is converted to the same frame rate (the first clip's, or the requested one: a 59.94 clip
    and 60 fps clips join fine) and its sound is padded or trimmed to exactly the length of its picture, so the voice
    never drifts from the face, however many clips there are. Each piece's frames are counted on the accumulated time
    (the rounding error does not add up).
  · A piece can show the picture of another video with the voice of its clip (ClipPiece.picture_path: a take without
    voice, for example typing, with the voice of another take). If that picture is iPhone HDR (HLG or PQ), it is
    converted to SDR bt709 with the same tonemap as the cut (cut_settings.TONEMAP_FILTER).
  · The transcript (<output>.words.json): each clip's words shifted to where its piece starts.
  · The cuts list (<output>.cuts.json, contract in verification/reel_contracts.py): the multi-source form,
    {"piezas": [{"fuente", "transcripcion_fuente", "segmentos", "duracion"}, …]}, one per clip (the source is the
    voice's), so the verifier checks every cut of every clip against its raw footage and every join between clips. If
    they all come from the same raw footage, the single-source form, like a plain cut. When the frame conversion makes
    a piece shorter than its clip, the end of its last segments is trimmed by the same amount, so the list describes
    the cut that was actually made.

Nothing is left half-done: everything is built in temporary files next to the outputs and moved into place at the end,
with the cuts list last.
"""
import json
import os
import subprocess
from dataclasses import dataclass, field
from fractions import Fraction

import cutting_paths  # noqa: F401
from checks import load_cuts_manifest  # noqa: E402
from cut_manifest import discard, output_paths, publish, same_file, staging_paths  # noqa: E402
from cut_settings import (AUDIO_BITRATE, AUDIO_CODEC, CLIPS_AUDIO_SAMPLE_RATE, CLIPS_TOOL_VERSION,  # noqa: E402
                          DURATION_TOLERANCE_SECONDS, HDR_TRANSFERS, OUTPUT_PIXEL_FORMAT, PICTURE_END_MARGIN_SECONDS,
                          PIECE_DURATION_DECIMALS, SAME_LENGTH_TOLERANCE_SECONDS, SDR_COLOR_TAGS,
                          SEGMENT_DECIMALS, TIME_DECIMALS, TONEMAP_FILTER,
                          VIDEO_CODEC,
                          VIDEO_CRF, VIDEO_EXTENSION, VIDEO_PRESET)
from media_probe import MediaError, stream_durations  # noqa: E402
from piece_join import absolute_manifest_pieces  # noqa: E402
from reel_contracts import (CUTS_MANIFEST_SUFFIX, MANIFEST_PIECE_DURATION_KEY, MANIFEST_PIECES_KEY,  # noqa: E402
                            MANIFEST_SEGMENTS_KEY, MANIFEST_SOURCE_KEY, MANIFEST_TRANSCRIPTION_KEY,
                            MANIFEST_UNVERIFIABLE_KEY, WORD_CONFIDENCE_KEY, WORD_END_KEY, WORD_START_KEY,
                            WORD_TEXT_KEY, WORDS_SUFFIX, companion_path, find_cuts_manifest, relative_path)
from thresholds import FFMPEG, FFPROBE  # noqa: E402

TOOL_LABEL = f"cutting/join_clips.py {CLIPS_TOOL_VERSION}"
DESCRIPTION_KEY = "descripcion"
TOOL_KEY = "herramienta"
JOINED_CLIPS_KEY = "clips_unidos"     # which clip (and which picture) goes in each piece, informational only
ERROR_PREVIEW_CHARACTERS = 600
SDR_COLOR_OPTIONS = {"colorspace": "-colorspace", "color_primaries": "-color_primaries", "color_trc": "-color_trc",
                     "color_range": "-color_range"}
MONO_LAYOUT, STEREO_LAYOUT = "mono", "stereo"
# Frames repeated at the end of each piece before trimming it: if one is missing when going from 59.94 to 60, nothing
# drifts
PAD_FRAMES = 2


class ClipJoinError(ValueError):
    """The clips cannot be joined this way: the message says what is wrong and what to do. usage: the request itself
    is wrong (exit 2)."""

    def __init__(self, message, usage=False):
        super().__init__(message)
        self.usage = usage


@dataclass(frozen=True)
class VideoInfo:
    """What was measured from a video: size, frame rate, frames (counting packets, which is exact), whether it is HDR,
    the channels of its first audio track (0 if it has none) and how long its video track lasts by its timestamps
    (timed_seconds: 0 if ffprobe did not report it)."""
    path: str
    width: int
    height: int
    fps: Fraction
    frames: int
    color_transfer: str
    audio_channels: int
    timed_seconds: float = 0.0
    pixel_aspect: Fraction = Fraction(1)
    rotation: int = 0

    @property
    def display_size(self):
        """Match FFmpeg's auto-rotation and express the first clip in even, square pixels."""
        width = 2 * max(1, round(self.width * self.pixel_aspect / 2))
        height = 2 * max(1, round(self.height / 2))
        return (height, width) if self.rotation % 180 == 90 else (width, height)

    @property
    def duration(self):
        """Frames divided by the frame rate: exact for the constant frame rate clips that cut.py writes."""
        return float(self.frames / self.fps)

    @property
    def playback_duration(self):
        """How long the video track really plays, from its timestamps. A variable frame rate take (iPhone) can have
        fewer packets than its nominal rate suggests, so frames / fps would undercount it."""
        return self.timed_seconds or self.duration

    @property
    def is_hdr(self):
        return self.color_transfer in HDR_TRANSFERS


@dataclass(frozen=True)
class ClipPiece:
    """One piece of the video: the cut clip (its voice, its transcript and its cuts list) and, if requested, another
    video the picture comes from, starting at picture_start seconds (None: from the end, PICTURE_END_MARGIN_SECONDS
    before it)."""
    clip_path: str
    picture_path: str = None
    picture_start: float = 0.0


@dataclass
class ClipJoinResult:
    """What was written (paths), how each piece turned out and what the person has to be told (warnings)."""
    outputs: dict
    duration: float
    fps: Fraction
    pieces: list
    words: int
    verifiable: bool
    warnings: list = field(default_factory=list)


def _run(command, step):
    result = subprocess.run(command, capture_output=True)
    if result.returncode != 0:
        detail = result.stderr.decode("utf-8", errors="replace").strip()[-ERROR_PREVIEW_CHARACTERS:]
        raise ClipJoinError(f"clip_join: {os.path.basename(command[0])} falló al {step}: {detail}")
    return result.stdout


def parse_frame_rate(text):
    """«60», «59.94» or «60000/1001» → Fraction. ValueError if it is not a positive number."""
    rate = Fraction(str(text).replace(",", ".")).limit_denominator(1001)
    if rate <= 0:
        raise ValueError(f"los cuadros por segundo tienen que ser más que 0 (vino «{text}»)")
    return rate


def probe_video(path):
    """VideoInfo of path (ffprobe). ClipJoinError if it does not exist or has no video."""
    if not os.path.isfile(path):
        raise ClipJoinError(f"no encuentro «{path}»", usage=True)
    output = _run([FFPROBE, "-v", "error", "-count_packets", "-show_entries",
                   "stream=codec_type,codec_name,width,height,r_frame_rate,nb_read_packets,color_transfer,channels,duration"
                   ",sample_aspect_ratio:stream_side_data=rotation:format=duration", "-of", "json", path], f"leer «{os.path.basename(path)}»")
    probed = json.loads(output)
    streams = probed.get("streams", [])
    video = next((stream for stream in streams if stream.get("codec_type") == "video" and stream.get("codec_name")), None)
    if video is None:
        raise ClipJoinError(f"«{os.path.basename(path)}» no tiene una pista de video que ffmpeg sepa leer")
    audio = next((stream for stream in streams if stream.get("codec_type") == "audio" and stream.get("codec_name")), None)
    timed_seconds = _float_or_zero(video.get("duration")) or _float_or_zero(probed.get("format", {}).get("duration"))
    aspect = video.get("sample_aspect_ratio", "N/A")
    pixel_aspect = Fraction(1) if aspect in ("0:1", "N/A") else Fraction(aspect.replace(":", "/"))
    rotation = next((item["rotation"] for item in video.get("side_data_list", []) if "rotation" in item), 0)
    return VideoInfo(path, int(video["width"]), int(video["height"]), Fraction(video["r_frame_rate"]),
                     int(video.get("nb_read_packets") or 0), video.get("color_transfer") or "",
                     int(audio.get("channels") or 1) if audio else 0, timed_seconds, pixel_aspect, rotation)


def _float_or_zero(text):
    """ffprobe's «2.950000» → 2.95; missing or «N/A» → 0.0."""
    try:
        return max(float(text), 0.0)
    except (TypeError, ValueError):
        return 0.0


def frame_boundaries(durations, fps):
    """Where each piece starts and ends, in video frames, counted on the accumulated time: [0, b1, b2, …]."""
    boundaries, elapsed = [0], 0.0
    for duration in durations:
        elapsed += duration
        boundaries.append(int(round(elapsed * fps)))
    return boundaries


def output_target(output):
    """(folder, name without extension) of --output: «3 Edited/skill/skill_cut.mp4» or without «.mp4»."""
    base, extension = os.path.splitext(os.path.abspath(output))
    if extension and extension.lower() != VIDEO_EXTENSION:
        raise ClipJoinError(f"--output tiene que ser un {VIDEO_EXTENSION} (vino «{os.path.basename(output)}»)", usage=True)
    return os.path.dirname(base), os.path.basename(base)


def _load_words(path, clip_name):
    if not os.path.isfile(path):
        raise ClipJoinError(f"«{clip_name}» no tiene su transcripción al lado («{os.path.basename(path)}»): cortalo con "
                            "cutting/cut.py, que la deja junto al clip")
    try:
        with open(path, encoding="utf-8") as words_file:
            words = json.load(words_file)
        return [{**word, WORD_START_KEY: float(word[WORD_START_KEY]), WORD_END_KEY: float(word[WORD_END_KEY])}
                for word in words]
    except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError) as error:
        raise ClipJoinError(f"no pude leer la transcripción «{os.path.basename(path)}» de «{clip_name}»: {error}") from error


def _load_manifest(clip_path):
    name = os.path.basename(clip_path)
    manifest_path = find_cuts_manifest(clip_path)
    if manifest_path is None:
        raise ClipJoinError(f"«{name}» no tiene su lista de cortes («{os.path.basename(companion_path(clip_path, CUTS_MANIFEST_SUFFIX))}»"
                            "): cortalo con cutting/cut.py, que la deja junto al clip")
    try:
        return load_cuts_manifest(manifest_path), manifest_path
    except ValueError as error:
        raise ClipJoinError(f"la lista de cortes de «{name}» no se puede usar: {error}") from error


def shifted_words(words, offset, duration):
    """The words of a piece shifted by offset seconds, without going past its duration (a word that starts after the
    end of the piece is left out; one that ends after it is trimmed)."""
    moved = []
    for word in words:
        if word[WORD_START_KEY] >= duration:
            continue
        item = {WORD_TEXT_KEY: word[WORD_TEXT_KEY],
                WORD_START_KEY: round(word[WORD_START_KEY] + offset, TIME_DECIMALS),
                WORD_END_KEY: round(min(word[WORD_END_KEY], duration) + offset, TIME_DECIMALS)}
        if WORD_CONFIDENCE_KEY in word:
            item[WORD_CONFIDENCE_KEY] = word[WORD_CONFIDENCE_KEY]
        moved.append(item)
    return moved


def _picture_start(piece, picture, duration):
    """The second of the picture video the piece is taken from, measured on its timestamps (playback_duration: an
    iPhone take has a variable frame rate). ClipJoinError if it is too short to cover the voice."""
    name = os.path.basename(piece.picture_path)
    available = picture.playback_duration
    start = available - duration - PICTURE_END_MARGIN_SECONDS if piece.picture_start is None else piece.picture_start
    if start < 0 or start + duration > available + 1e-6:
        raise ClipJoinError(f"«{name}» dura {available:.2f} s y no alcanza para cubrir los {duration:.2f} s de la "
                            f"voz de «{os.path.basename(piece.clip_path)}» desde el segundo {max(start, 0):.2f}: elegí "
                            "otro inicio (o «final»)", usage=True)
    return start


def _plan(pieces, fps):
    """Measures the clips and prepares, for each piece, what is needed to join it."""
    planned = []
    for number, piece in enumerate(pieces, start=1):
        clip = probe_video(piece.clip_path)
        name = os.path.basename(piece.clip_path)
        if not clip.audio_channels:
            raise ClipJoinError(f"«{name}» no tiene sonido: los clips salen de cutting/cut.py con tu voz")
        if not clip.frames:
            raise ClipJoinError(f"«{name}» no tiene cuadros de video")
        picture = probe_video(piece.picture_path) if piece.picture_path else None
        planned.append({"number": number, "piece": piece, "clip": clip, "picture": picture,
                        "words": _load_words(companion_path(piece.clip_path, WORDS_SUFFIX), name),
                        "manifest": _load_manifest(piece.clip_path)})
    fps = fps or planned[0]["clip"].fps
    boundaries = frame_boundaries([item["clip"].duration for item in planned], float(fps))
    for item, first, last in zip(planned, boundaries, boundaries[1:]):
        item["frames"] = last - first
        item["offset"] = float(first / fps)
        item["duration"] = float((last - first) / fps)
        if item["frames"] <= 0:
            raise ClipJoinError(f"«{os.path.basename(item['piece'].clip_path)}» dura menos de un cuadro a {fps} cuadros "
                                "por segundo")
        if item["picture"] is not None:
            item["picture_start"] = _picture_start(item["piece"], item["picture"], item["duration"])
    return planned, fps


def _filter_graph(planned, fps, size, layout):
    """One video chain and one audio chain per piece, each exactly as long as its frames, and the join (concat)."""
    chains, labels, input_index = [], [], 0
    sample_boundaries = [int(round(item["offset"] * CLIPS_AUDIO_SAMPLE_RATE)) for item in planned]
    total = planned[-1]["offset"] + planned[-1]["duration"]
    sample_boundaries.append(int(round(total * CLIPS_AUDIO_SAMPLE_RATE)))
    for position, item in enumerate(planned):
        source = item["picture"] or item["clip"]
        video_input = input_index
        audio_input = input_index + (1 if item["picture"] is not None else 0)
        input_index = audio_input + 1
        tonemap = TONEMAP_FILTER + "," if source.is_hdr else ""
        chains.append(f"[{video_input}:v:0]{tonemap}fps={fps},scale={size[0]}:{size[1]}:"
                      f"force_original_aspect_ratio=decrease:force_divisible_by=2:reset_sar=1,"
                      f"pad={size[0]}:{size[1]}:(ow-iw)/2:(oh-ih)/2:color=black,"
                      f"format={OUTPUT_PIXEL_FORMAT},tpad=stop_mode=clone:stop={PAD_FRAMES},"
                      f"trim=end_frame={item['frames']},setpts=PTS-STARTPTS[v{position}]")
        samples = sample_boundaries[position + 1] - sample_boundaries[position]
        chains.append(f"[{audio_input}:a:0]aresample={CLIPS_AUDIO_SAMPLE_RATE},aformat=sample_fmts=fltp:"
                      f"channel_layouts={layout},apad,atrim=end_sample={samples},asetpts=PTS-STARTPTS[a{position}]")
        labels.append(f"[v{position}][a{position}]")
    chains.append("".join(labels) + f"concat=n={len(planned)}:v=1:a=1[video][audio]")
    return ";".join(chains)


def _inputs(planned):
    inputs = []
    for item in planned:
        if item["picture"] is not None:
            inputs += ["-ss", f"{item['picture_start']:.6f}", "-i", item["picture"].path]
        inputs += ["-i", item["clip"].path]
    return inputs


def _canvas(planned, size):
    """Fit mixed takes on the target canvas. Keep a same-aspect join at its native resolution."""
    if size is None:
        return planned[0]["clip"].display_size
    if (not isinstance(size, (tuple, list)) or len(size) != 2
            or any(type(dimension) is not int or dimension <= 0 or dimension % 2 for dimension in size)):
        raise ClipJoinError("El tamaño de la unión debe indicar ancho y alto con dos enteros pares positivos.",
                            usage=True)
    sources = [(item["picture"] or item["clip"]).display_size for item in planned]
    if all(width * size[1] == height * size[0] for width, height in sources):
        return sources[0]
    return size


def _write_media(planned, fps, path, size):
    layout = STEREO_LAYOUT if any(item["clip"].audio_channels > 1 for item in planned) else MONO_LAYOUT
    color = []
    for key, value in SDR_COLOR_TAGS.items():
        color += [SDR_COLOR_OPTIONS[key], value]
    _run([FFMPEG, "-v", "error", "-y", *_inputs(planned), "-filter_complex", _filter_graph(planned, fps, size, layout),
          "-map", "[video]", "-map", "[audio]", "-c:v", VIDEO_CODEC, "-crf", str(VIDEO_CRF), "-preset", VIDEO_PRESET,
          "-pix_fmt", OUTPUT_PIXEL_FORMAT, *color, "-c:a", AUDIO_CODEC, "-b:a", AUDIO_BITRATE,
          "-ar", str(CLIPS_AUDIO_SAMPLE_RATE), "-movflags", "+faststart", "-f", "mp4", path], "unir el video y el sonido")


def trim_pieces_end(pieces, seconds, clip_name):
    """The manifest pieces of one clip with their last seconds removed from the end of their segments: the frame
    conversion made the piece shorter than its clip and its sound was trimmed to match, so the list has to describe the
    cut that was actually made (the verifier checks that new end). Segments left without length are dropped.
    ClipJoinError if the trim would leave the last piece without segments."""
    remaining = round(seconds, SEGMENT_DECIMALS)
    if remaining <= 0:
        return pieces
    last = pieces[-1]
    segments = [list(segment) for segment in last[MANIFEST_SEGMENTS_KEY]]
    while segments and remaining > 0:
        start, end = segments[-1]
        length = end - start
        if length > remaining:
            segments[-1] = [start, round(end - remaining, SEGMENT_DECIMALS)]
            remaining = 0
        else:
            segments.pop()
            remaining = round(remaining - length, SEGMENT_DECIMALS)
    if not segments:
        raise ClipJoinError(f"«{clip_name}» queda sin voz al pasarlo a estos cuadros por segundo: elegí otro --fps")
    return pieces[:-1] + [{**last, MANIFEST_SEGMENTS_KEY: segments}]


def _lasts_its_segments(piece):
    """Does the piece take up in the video exactly what its segments add up to (the single-source form assumes so)?"""
    segments_length = sum(end - start for start, end in piece[MANIFEST_SEGMENTS_KEY])
    return abs(piece[MANIFEST_PIECE_DURATION_KEY] - segments_length) <= SAME_LENGTH_TOLERANCE_SECONDS


def merge_manifests(planned, output_folder, video_name):
    """(cuts list of the joined video, warnings). One piece per clip, with the voice's source and what it takes up in
    the video; if every clip comes from the same raw footage, the single-source form."""
    pieces, unverifiable = [], []
    for item in planned:
        manifest, manifest_path = item["manifest"]
        if MANIFEST_UNVERIFIABLE_KEY in manifest:
            unverifiable.append(f"«{os.path.basename(item['clip'].path)}»: {manifest[MANIFEST_UNVERIFIABLE_KEY]}")
            continue
        clip_pieces = absolute_manifest_pieces(manifest, os.path.dirname(os.path.abspath(manifest_path)), item["duration"])
        # The sound of the piece is trimmed to its frames: whatever the clip loses at the end is lost from its segments
        pieces += trim_pieces_end(clip_pieces, item["clip"].duration - item["duration"],
                                  os.path.basename(item["clip"].path))
    described = [{"clip": relative_path(item["clip"].path, output_folder),
                  **({"imagen": relative_path(item["picture"].path, output_folder),
                      "imagen_desde": round(item["picture_start"], 3)} if item["picture"] is not None else {})}
                 for item in planned]
    if unverifiable:
        reason = "unido de clips que no se pueden revisar (" + "; ".join(unverifiable) + ")"
        return {MANIFEST_UNVERIFIABLE_KEY: reason, JOINED_CLIPS_KEY: described, TOOL_KEY: TOOL_LABEL}, [reason]
    sources = {os.path.normcase(piece[MANIFEST_SOURCE_KEY]) for piece in pieces}
    transcriptions = {os.path.normcase(piece[MANIFEST_TRANSCRIPTION_KEY]) for piece in pieces}
    if (len(sources) == 1 and len(transcriptions) == 1 and len(pieces) == len(planned)
            and all(_lasts_its_segments(piece) for piece in pieces)):
        # All from the same raw footage and each piece as long as its segments: the segments one after another, like a
        # plain cut (the usual form). A piece the frame conversion made longer keeps the pieces form, which carries its
        # real length, so the joins stay where they are in the video
        return ({DESCRIPTION_KEY: f"Tramos del crudo que forman {video_name}, en orden (segundos del crudo): los de "
                                  "cada clip unido, uno detrás de otro.",
                 MANIFEST_SOURCE_KEY: relative_path(pieces[0][MANIFEST_SOURCE_KEY], output_folder),
                 MANIFEST_TRANSCRIPTION_KEY: relative_path(pieces[0][MANIFEST_TRANSCRIPTION_KEY], output_folder),
                 MANIFEST_SEGMENTS_KEY: [segment for piece in pieces for segment in piece[MANIFEST_SEGMENTS_KEY]],
                 JOINED_CLIPS_KEY: described, TOOL_KEY: TOOL_LABEL}, [])
    return ({DESCRIPTION_KEY: f"Piezas que forman {video_name}, en orden: cada una con los tramos de su crudo (el de la "
                              "voz) y los segundos que ocupa en el video.",
             MANIFEST_PIECES_KEY: [{MANIFEST_SOURCE_KEY: relative_path(piece[MANIFEST_SOURCE_KEY], output_folder),
                                    MANIFEST_TRANSCRIPTION_KEY: relative_path(piece[MANIFEST_TRANSCRIPTION_KEY], output_folder),
                                    MANIFEST_SEGMENTS_KEY: piece[MANIFEST_SEGMENTS_KEY],
                                    MANIFEST_PIECE_DURATION_KEY: round(piece[MANIFEST_PIECE_DURATION_KEY], PIECE_DURATION_DECIMALS)}
                                   for piece in pieces],
             JOINED_CLIPS_KEY: described, TOOL_KEY: TOOL_LABEL}, [])


def _write_json(path, data):
    with open(path, "w", encoding="utf-8") as output_file:
        json.dump(data, output_file, ensure_ascii=False, indent=1)
        output_file.write("\n")


def _protected_inputs(pieces):
    """(what it is, path) of everything the join reads and must never overwrite, not even with --force: each clip with
    its transcript and cuts list, each picture take, and the raw files and raw transcripts its cuts lists point to
    (like cut.py, which never writes over its raw file or its transcript)."""
    protected = []
    for piece in pieces:
        name = os.path.basename(piece.clip_path)
        protected += [(f"el clip «{name}»", piece.clip_path),
                      (f"la transcripción de «{name}»", companion_path(piece.clip_path, WORDS_SUFFIX))]
        if piece.picture_path:
            protected.append((f"la toma «{os.path.basename(piece.picture_path)}»", piece.picture_path))
        manifest_path = find_cuts_manifest(piece.clip_path)
        if manifest_path is None:
            continue   # _plan says it is missing, with how to make it
        protected.append((f"la lista de cortes de «{name}»", manifest_path))
        try:
            manifest = load_cuts_manifest(manifest_path)
        except ValueError:
            continue   # _plan says why it cannot be used
        if MANIFEST_UNVERIFIABLE_KEY in manifest:
            continue
        for raw_piece in absolute_manifest_pieces(manifest, os.path.dirname(os.path.abspath(manifest_path)), None):
            protected += [(f"el crudo «{os.path.basename(raw_piece[MANIFEST_SOURCE_KEY])}»", raw_piece[MANIFEST_SOURCE_KEY]),
                          (f"la transcripción del crudo «{os.path.basename(raw_piece[MANIFEST_SOURCE_KEY])}»",
                           raw_piece[MANIFEST_TRANSCRIPTION_KEY])]
    return protected


def join_clips(pieces, output, fps=None, force=False, on_step=None, *, size=None):
    """Joins the pieces (ClipPiece, in order) into output and writes its transcript, its text and its cuts list next
    to it.

    fps: the video frame rate (Fraction; by default, the first clip's). on_step(name) is called when each step starts.
    size: optional (width, height) for the final format. If all pictures match its aspect, keep the first
    picture resolution. Otherwise fit each entire picture with centered margins on the requested canvas.
    Returns ClipJoinResult."""
    step = on_step or (lambda name: None)
    if not pieces:
        raise ClipJoinError("hace falta al menos un clip", usage=True)
    folder, base = output_target(output)
    outputs = output_paths(folder, base)
    for label, path in _protected_inputs(pieces):
        clash = next((output_path for output_path in outputs.values() if same_file(output_path, path)), None)
        if clash:
            raise ClipJoinError(f"la salida «{os.path.basename(clash)}» sería {label}: la unión pisaría lo que lee (ni "
                                "con --force). Elegí otro nombre con --output", usage=True)
    if not force and any(os.path.exists(path) for path in outputs.values()):
        raise ClipJoinError(f"ya hay un «{os.path.basename(outputs['video'])}» (o su lista, transcripción o texto): no se "
                            "pisa; usá otro nombre o --force si es para reemplazarlo", usage=True)
    step("Revisando los clips")
    planned, fps = _plan(pieces, fps)
    size = _canvas(planned, size)
    cuts, warnings = merge_manifests(planned, folder, os.path.basename(outputs["video"]))
    words = [word for item in planned for word in shifted_words(item["words"], item["offset"], item["duration"])]
    total = planned[-1]["offset"] + planned[-1]["duration"]
    os.makedirs(folder, exist_ok=True)
    staged = staging_paths(outputs)
    try:
        step(f"Uniendo {len(planned)} clips (video y sonido)")
        _write_media(planned, fps, staged["video"], size)
        try:
            video_seconds, audio_seconds = stream_durations(staged["video"])
        except MediaError as error:
            raise ClipJoinError(f"no pude medir lo que se escribió: {error}") from error
        if abs(video_seconds - total) > DURATION_TOLERANCE_SECONDS or abs(audio_seconds - total) > DURATION_TOLERANCE_SECONDS:
            raise ClipJoinError(f"el video unido dura {video_seconds:.3f} s de imagen y {audio_seconds:.3f} s de sonido, y "
                                f"tenía que durar {total:.3f} s: no se escribió nada")
        step("Guardando la transcripción y la lista de cortes")
        _write_json(staged["words"], words)
        with open(staged["txt"], "w", encoding="utf-8") as text_file:
            text_file.write(" ".join(str(word[WORD_TEXT_KEY]) for word in words) + "\n")
        from voice_pacing import natural_pacing
        if len(planned) > 1 and natural_pacing(staged["video"]):
            from phrase_continuity import join_warnings
            seams = [item["offset"] for item in planned[1:]]
            warnings.extend(message for _, message in join_warnings(staged["video"], seams))
        _write_json(staged["cuts"], cuts)
        publish(staged, outputs)
    except BaseException:
        discard(staged)
        raise
    described = [{"clip": item["clip"].path, "imagen": item["picture"].path if item["picture"] is not None else None,
                  "imagen_desde": round(item["picture_start"], 3) if item["picture"] is not None else None,
                  "inicio": round(item["offset"], PIECE_DURATION_DECIMALS),
                  "duracion": round(item["duration"], PIECE_DURATION_DECIMALS), "cuadros": item["frames"],
                  "cuadros_por_segundo_del_clip": str(item["clip"].fps),
                  "hdr_a_sdr": (item["picture"] or item["clip"]).is_hdr}
                 for item in planned]
    return ClipJoinResult(outputs, total, fps, described, len(words), MANIFEST_UNVERIFIABLE_KEY not in cuts, warnings)
