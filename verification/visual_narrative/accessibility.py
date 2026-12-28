"""Attach selectable captions without re-encoding audio or video."""
import json
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from editorial_lint.constants import CAPTION_CONCEPTS
from thresholds import WORD_EDGE_TOLERANCE_SECONDS
from .plan import number

LINE_LENGTH = 35
MAX_SECONDS = 3.4
SHORT_SECONDS = 1.1
CUE_COST = 1.5
SPLIT_PAUSE_SECONDS = .55
CONNECTIONS = frozenset("a al con de del el en la las lo los o para por que sin su sus tu tus un una y".split())


def _clock(seconds):
    minutes, remainder = divmod(round(seconds * 1000), 60000)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{remainder // 1000:02},{remainder % 1000:03}"


def _protected(tokens):
    """Keep units of meaning together across cue and line boundaries."""
    boundaries = set()
    for phrase in CAPTION_CONCEPTS:
        group = phrase.split()
        for index in range(len(tokens) - len(group) + 1):
            if tokens[index:index + len(group)] == group:
                boundaries.update(range(index + 1, index + len(group)))
    return boundaries


def _lines(words, tokens, start, stop, protected):
    text = " ".join(words[start:stop])
    if len(text) <= LINE_LENGTH or stop - start == 1:
        return text
    choices = []
    for middle in range(start + 1, stop):
        if middle in protected:
            continue
        left, right = " ".join(words[start:middle]), " ".join(words[middle:stop])
        if max(len(left), len(right)) <= LINE_LENGTH:
            cost = abs(len(left) - len(right)) + 20 * (tokens[middle - 1] in CONNECTIONS)
            if right.startswith(("¿", "¡")):
                cost -= LINE_LENGTH
            choices.append((cost, left + "\n" + right))
    return min(choices)[1] if choices else None


def _validate_timings(transcript, duration):
    previous_end = 0
    if not number(duration) or duration <= 0 or not transcript:
        raise ValueError("Revisá la duración de la pieza y la transcripción para subtítulos.")
    for index, entry in enumerate(transcript, 1):
        if not isinstance(entry, dict) or not isinstance(entry.get("word"), str) or len(entry["word"].split()) != 1:
            raise ValueError(f"Revisá la palabra {index} de la transcripción.")
        start, end = entry.get("start"), entry.get("end")
        if (not number(start) or not number(end) or not 0 <= start < end <= duration + WORD_EDGE_TOLERANCE_SECONDS
                or start < previous_end - WORD_EDGE_TOLERANCE_SECONDS):
            raise ValueError(f"Revisá el intervalo de la palabra {index} antes de componer los subtítulos.")
        previous_end = end


def _seconds(code):
    match = re.fullmatch(r"(\d{2,}):([0-5]\d):([0-5]\d),(\d{3})", code)
    if not match:
        raise ValueError(f"Revisá la marca de tiempo de subtítulos {code[:16]}.")
    hours, minutes, seconds, milliseconds = map(int, match.groups())
    return ((hours * 60 + minutes) * 60 + seconds) + milliseconds / 1000


def verify_subtitles(text, transcript, duration):
    """Accept manual regrouping, but require the same speech, synced and easy to read."""
    _validate_timings(transcript, duration)
    words = [entry["word"].strip() for entry in transcript]
    protected = _protected([re.sub(r"\W+", "", word.casefold()) for word in words])
    offset = 0
    previous_end = 0
    for block in re.split(r"\n\s*\n", text.strip().replace("\r\n", "\n")):
        parts = block.splitlines()
        if not 3 <= len(parts) <= 4 or not parts[0].isdigit() or parts[1].count(" --> ") != 1:
            raise ValueError("Revisá el formato SRT y limitá cada intervención a dos líneas.")
        start, end = map(_seconds, parts[1].split(" --> "))
        first = offset
        for line in parts[2:]:
            current = line.split()
            if not current or current != words[offset:offset + len(current)]:
                raise ValueError(f"El subtítulo de {start:g} s difiere de la transcripción accesible.")
            if len(line) > LINE_LENGTH and len(current) > 1:
                raise ValueError(f"Dividí el subtítulo de {start:g} s en líneas más cortas.")
            if offset in protected and (offset != first or
                    transcript[offset]["start"] - transcript[offset - 1]["end"] < SPLIT_PAUSE_SECONDS):
                raise ValueError(f"En {start:g} s mantené unido el concepto en un solo renglón.")
            offset += len(current)
        last_word_end = transcript[offset - 1]["end"]
        if (not previous_end <= start < end <= duration + .001
                or abs(start - transcript[first]["start"]) > WORD_EDGE_TOLERANCE_SECONDS
                or end < last_word_end - WORD_EDGE_TOLERANCE_SECONDS
                or end > max(last_word_end, start + SHORT_SECONDS) + SPLIT_PAUSE_SECONDS
                or (offset - first > 1 and end - start > MAX_SECONDS + WORD_EDGE_TOLERANCE_SECONDS)):
            raise ValueError(f"Revisá la sincronía del subtítulo de {start:g} s con la voz.")
        previous_end = end
    if offset != len(words):
        raise ValueError("Falta el final de la transcripción accesible.")


def subtitles(transcript, duration):
    """Place cue boundaries at pauses and punctuation, preserving every word in order."""
    _validate_timings(transcript, duration)
    words = [entry["word"].strip() for entry in transcript]
    tokens = [re.sub(r"\W+", "", word.casefold()) for word in words]
    protected = _protected(tokens)
    count = len(words)
    choices = {count: (0, None, None)}
    for start in reversed(range(count)):
        begin = transcript[start]["start"]
        if start in protected and transcript[start]["start"] - transcript[start - 1]["end"] < SPLIT_PAUSE_SECONDS:
            continue
        for stop in range(start + 1, count + 1):
            previous = transcript[stop - 1]
            span = previous["end"] - begin
            if stop > start + 1 and (span > MAX_SECONDS or
                    previous["start"] - transcript[stop - 2]["end"] >= SPLIT_PAUSE_SECONDS):
                break
            if stop not in choices:
                continue
            lines = _lines(words, tokens, start, stop, protected)
            if not lines:
                continue
            cost = CUE_COST + abs(span - 2.1) + 4 * max(0, SHORT_SECONDS - span)
            cost += 3 * (tokens[stop - 1] in CONNECTIONS)
            if stop < count and tokens[stop].endswith(("ar", "er", "ir")) and tokens[stop - 1] in (
                    "necesita", "necesitás", "puede", "podés", "quiero", "querés", "debe", "debería"):
                cost += 2
            if words[stop - 1].endswith((".", "?", "!")):
                cost -= 1.6
            elif words[stop - 1].endswith(","):
                # A pause after the condition keeps the request together on one screen.
                cost -= CUE_COST
            cost += 4 * sum(word.endswith((".", "?", "!")) for word in words[start:stop - 1])
            cost += choices[stop][0]
            if start not in choices or cost < choices[start][0]:
                choices[start] = cost, stop, lines
    index = 0
    captions = []
    while index < count:
        if index not in choices:
            raise ValueError(f"Revisá la duración y el texto de la frase en {transcript[index]['start']} s.")
        _, stop, lines = choices[index]
        start = transcript[index]["start"]
        limit = transcript[stop]["start"] if stop < count else duration
        end = min(duration, limit, max(transcript[stop - 1]["end"], start + SHORT_SECONDS))
        if not 0 <= start < end:
            raise ValueError(f"Intervalo de subtítulo inválido en {start} s.")
        captions.append(f"{len(captions) + 1}\n{_clock(start)} --> {_clock(end)}\n{lines}\n")
        index = stop
    return "\n".join(captions)


def _children(file, bounds, wanted):
    """Walk only immediate children in a flat MP4 freshly generated by FFmpeg."""
    position, end = bounds
    while position < end:
        file.seek(position)
        size = int.from_bytes(file.read(4), "big")
        tag = file.read(4)
        if size == 1:
            size = int.from_bytes(file.read(8), "big")
        payload = file.tell()
        if position + size < payload or position + size > end:
            raise ValueError(f"Contenedor de subtítulos inválido en el byte {position}")
        if tag == wanted:
            yield payload, position + size
        position += size


def _optional_track(movie):
    """FFmpeg enables single tracks even when disposition=0.

    Clear only the temporary subtitle's track_enabled flag. This preserves
    samples, timings, atom sizes, and all audio and video tracks.
    """
    with movie.open("r+b") as file:
        movie_box, = _children(file, (0, movie.stat().st_size), b"moov")
        for track in _children(file, movie_box, b"trak"):
            media, = _children(file, track, b"mdia")
            handler, = _children(file, media, b"hdlr")
            file.seek(handler[0] + 8)
            if file.read(4) not in (b"sbtl", b"text", b"subt"):
                continue
            header, = _children(file, track, b"tkhd")
            offset = header[0] + 3
            if offset >= header[1]:
                break
            file.seek(offset)
            flags = file.read(1)[0]
            file.seek(offset)
            file.write(bytes([flags & ~1]))
            return
    raise ValueError("No se encontró la pista opcional en el MP4 recién generado.")


def captions_path(video):
    """Keep matching external subtitles away from player sidecar discovery."""
    return Path(video).parent / "review" / Path(video).with_suffix(".srt").name


def include_subtitles(video, transcript, duration, ffmpeg):
    """Mux the transcript into a new draft before hashing the export."""
    output = Path(video)
    source = json.loads(Path(transcript).read_text(encoding="utf-8"))
    with TemporaryDirectory(dir=output.parent) as folder:
        track = Path(folder) / "acceso.srt"
        movie = Path(folder) / output.name
        track.write_text(subtitles(source, duration), encoding="utf-8")
        subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-i", str(output), "-i", str(track),
                        "-map", "0:v:0", "-map", "0:a:0", "-map", "1:s:0", "-c", "copy", "-c:s", "mov_text",
                        "-metadata:s:s:0", "language=spa", "-disposition:s:0", "0", "-movflags", "+faststart",
                        str(movie)], check=True)
        _optional_track(movie)
        captions_path(output).parent.mkdir(exist_ok=True)
        track.replace(captions_path(output))
        movie.replace(output)
