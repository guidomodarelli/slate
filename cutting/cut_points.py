"""Dónde va cada corte: en silencio, sin restos de la frase anterior y sin comerse ninguna palabra.

Para cada tramo pedido por texto:
- **Inicio:** un poco antes de la primera palabra (IN_LEAD_SECONDS antes de su inicio, que ya trae aire antes de la
  voz medida), nunca antes de que termine lo anterior: la palabra previa (con la cola de su «s») o una muletilla que el
  modelo no escribió.
- **Fin:** OUT_TAIL_SECONDS después de la última palabra, el aire que el verificador da por seguro. Si en el crudo
  sigue algo antes (otra palabra, una muletilla, una respiración), el corte va en el silencio que queda antes.
- Los dos bordes se corren al cuadro más cercano que respete eso, así el audio y el video cortan juntos.

Al final se pasan los tramos por el mismo chequeo del verificador (`checks.find_cut_problems`): si alguno se come una
palabra, no se corta nada y se dice cuál.
"""
import math
from dataclasses import dataclass

import cutting_paths  # noqa: F401
from checks import Word as CheckedWord, find_cut_problems  # noqa: E402
from cut_settings import (IN_LEAD_SECONDS, MIN_IN_LEAD_SECONDS, MIN_OUT_TAIL_SECONDS, NEIGHBOR_GUARD_SECONDS,  # noqa: E402
                          OUT_TAIL_SECONDS)
from segment_requests import TimeRequest  # noqa: E402
from settings import MIN_ONSET_RUN_SECONDS  # noqa: E402
from thresholds import ENERGY_WINDOW_SECONDS, MIN_END_TAIL_SECONDS  # noqa: E402
from word_timing import drop_short_runs  # noqa: E402

SNAP_EPSILON = 1e-9


class PlacementError(ValueError):
    """Un corte no se puede ubicar sin comerse una palabra: el mensaje dice dónde y qué probar."""


@dataclass(frozen=True)
class PlacedSegment:
    """Un tramo ya ubicado, en segundos del crudo. lead y tail: aire antes de la primera palabra y después de la
    última (None si se pidió por tiempos). aligned: si los bordes quedaron en cuadros del video."""
    start: float
    end: float
    request: object
    first_index: int = None
    last_index: int = None
    lead: float = None
    tail: float = None
    aligned: bool = True

    @property
    def duration(self):
        return self.end - self.start


@dataclass(frozen=True)
class PlacementMasks:
    """Por ventana de 10 ms: dónde suena algo (voz o respiración) y dónde se habla, sin los chasquidos."""
    not_silent: list
    speech: list


def ignore_clicks(masks, min_sound_seconds=MIN_ONSET_RUN_SECONDS):
    """Saca de las máscaras los ruiditos más cortos que min_sound_seconds (un chasquido de labios), como hace la
    transcripción: si no, un chasquido de 20 ms a 0,1 s de la palabra (EXEN6302, 6,42 s) deja el tramo sin aire."""
    windows = max(1, int(round(min_sound_seconds / ENERGY_WINDOW_SECONDS)))
    return PlacementMasks(drop_short_runs(masks.not_silent, windows), drop_short_runs(masks.speech, windows))


def _decimal(value):
    return f"{value:.2f}".replace(".", ",")


def _window(seconds):
    return int(math.floor(seconds / ENERGY_WINDOW_SECONDS + SNAP_EPSILON))


def run_end_after(mask, seconds):
    """Si suena algo justo antes de seconds, dónde termina ese sonido; si no, seconds."""
    index = _window(seconds) - 1
    if index < 0 or index >= len(mask) or not mask[index]:
        return seconds
    while index < len(mask) and mask[index]:
        index += 1
    return max(seconds, index * ENERGY_WINDOW_SECONDS)


def run_start_before(mask, seconds):
    """Si en seconds ya suena algo, dónde empezó ese sonido; si no, seconds."""
    index = _window(seconds)
    if index >= len(mask) or not mask[max(index, 0)]:
        return seconds
    while index > 0 and mask[index - 1]:
        index -= 1
    return min(seconds, index * ENERGY_WINDOW_SECONDS)


def next_onset(mask, seconds, limit):
    """El primer momento desde seconds en que vuelve a sonar algo (o limit si no vuelve antes)."""
    for index in range(max(0, _window(seconds)), min(len(mask), _window(limit) + 1)):
        if mask[index]:
            return min(limit, index * ENERGY_WINDOW_SECONDS)
    return limit


def last_sound_end(mask, start, end):
    """Dónde termina lo último que suena entre start y end (None si no suena nada)."""
    last = None
    for index in range(max(0, _window(start)), min(len(mask), _window(end))):
        if mask[index]:
            last = (index + 1) * ENERGY_WINDOW_SECONDS
    return last


def snap_to_frame(seconds, frames_per_second, lower, upper, prefer_earlier):
    """El borde de cuadro más cercano a seconds dentro de [lower, upper], hacia el lado preferido. Si ninguno entra,
    (seconds, False)."""
    earlier = math.floor(seconds * frames_per_second + SNAP_EPSILON) / frames_per_second
    later = math.ceil(seconds * frames_per_second - SNAP_EPSILON) / frames_per_second
    for candidate in ((earlier, later) if prefer_earlier else (later, earlier)):
        if lower - SNAP_EPSILON <= candidate <= upper + SNAP_EPSILON:
            return candidate, True
    return seconds, False


def is_silent_at(mask, seconds):
    """¿No suena nada en la ventana de 10 ms donde cae seconds?"""
    index = _window(seconds)
    return index < 0 or index >= len(mask) or not mask[index]


def latest_silence(mask, lower, upper):
    """El último momento en silencio entre lower y upper (el principio de su ventana o lower), o None."""
    for index in range(min(len(mask) - 1, _window(upper)), max(-1, _window(lower) - 1), -1):
        if not mask[index]:
            return max(lower, index * ENERGY_WINDOW_SECONDS)
    return None


def earliest_silence(mask, lower, upper):
    """El primer momento en silencio entre lower y upper (el principio de su ventana o lower), o None."""
    for index in range(max(0, _window(lower)), min(len(mask), _window(upper) + 1)):
        if not mask[index]:
            return min(upper, max(lower, index * ENERGY_WINDOW_SECONDS))
    return None


def snap_to_silent_frame(seconds, frames_per_second, lower, upper, mask, prefer_earlier=True):
    """Como snap_to_frame, pero el borde de cuadro también tiene que caer en silencio; si ninguno, (seconds, False)."""
    earlier = math.floor(seconds * frames_per_second + SNAP_EPSILON) / frames_per_second
    later = math.ceil(seconds * frames_per_second - SNAP_EPSILON) / frames_per_second
    for candidate in ((earlier, later) if prefer_earlier else (later, earlier)):
        if lower - SNAP_EPSILON <= candidate <= upper + SNAP_EPSILON and is_silent_at(mask, candidate):
            return candidate, True
    return seconds, False


def place_start(words, index, masks, frames_per_second):
    """Inicio del tramo que arranca en words[index]."""
    word = words[index]
    previous_end = words[index - 1].end if index > 0 else 0.0
    # Si la voz de la palabra ya suena antes del inicio que dio el modelo, el tramo arranca antes de esa voz
    onset = max(previous_end, run_start_before(masks.speech, word.start))
    upper = onset - MIN_IN_LEAD_SECONDS
    # Voz sin transcribir entre las dos palabras (una muletilla): lo que suena después de que termina la anterior
    previous_voice_end = run_end_after(masks.speech, previous_end) if index > 0 else previous_end
    filler_end = last_sound_end(masks.speech, previous_voice_end, onset) or (
        previous_voice_end if previous_voice_end > previous_end else None)
    word_lower = max(previous_end, filler_end or 0.0) + (NEIGHBOR_GUARD_SECONDS if index > 0 or filler_end else 0.0)
    # La cola de la palabra anterior (una «s» que se apaga) tampoco va: si no deja lugar, alcanza con el fin medido
    tail_lower = run_end_after(masks.not_silent, previous_end) + NEIGHBOR_GUARD_SECONDS if index > 0 else word_lower
    lower = tail_lower if tail_lower <= upper else word_lower
    if lower > upper:
        before = f"«{words[index - 1].text}»" if index > 0 else "el principio del crudo"
        raise PlacementError(f"«{word.text}» ({_decimal(word.start)} s) arranca pegada a {before}: no hay silencio para "
                             "empezar el tramo sin restos de lo anterior. Empezá el tramo una palabra antes o después")
    start = min(max(onset - IN_LEAD_SECONDS, lower), upper)
    if not is_silent_at(masks.not_silent, start):
        # Entre la palabra anterior y esta suena algo (una respiración): el borde va en el último silencio antes
        silent = latest_silence(masks.not_silent, lower, start)
        if silent is None:
            before = f"«{words[index - 1].text}»" if index > 0 else "el principio del crudo"
            raise PlacementError(f"entre {before} y «{word.text}» ({_decimal(word.start)} s) no hay silencio para empezar "
                                 "el tramo (suena algo, como una respiración, pegado a la palabra): empezá el tramo una "
                                 "palabra antes o después, o pedilo con --tiempos")
        start = silent
    return snap_to_silent_frame(start, frames_per_second, lower, upper, masks.not_silent)


def place_end(words, index, masks, frames_per_second, duration, is_last):
    """Fin del tramo que termina en words[index]. El último tramo deja también el aire que pide el final del video."""
    word = words[index]
    next_start = words[index + 1].start if index + 1 < len(words) else duration
    tail_end = run_end_after(masks.not_silent, word.end)
    upper = min(next_start, next_onset(masks.not_silent, tail_end, duration)) - NEIGHBOR_GUARD_SECONDS
    upper = min(upper, duration)
    lower = word.end + (MIN_END_TAIL_SECONDS if is_last else MIN_OUT_TAIL_SECONDS)
    if lower > upper:
        after = f"«{words[index + 1].text}»" if index + 1 < len(words) else "el final del crudo"
        raise PlacementError(f"después de «{word.text}» ({_decimal(word.end)} s) no queda silencio antes de {after}: "
                             "terminá el tramo una palabra antes o después")
    end = max(min(word.end + OUT_TAIL_SECONDS, upper), lower)
    if not is_silent_at(masks.not_silent, end):
        # Todavía suena la cola de la palabra (una «s» larga): el borde va en el primer silencio después
        silent = earliest_silence(masks.not_silent, end, upper)
        if silent is None:
            raise PlacementError(f"después de «{word.text}» ({_decimal(word.end)} s) sigue sonando algo hasta el final "
                                 "del lugar disponible (la cola de la palabra o una respiración pegada): no hay silencio "
                                 "para terminar el tramo. Terminá el tramo una palabra antes o después, o pedilo con "
                                 "--tiempos")
        end = silent
    return snap_to_silent_frame(end, frames_per_second, lower, upper, masks.not_silent, prefer_earlier=False)


def _place_times(request, frames_per_second, duration):
    if request.start >= duration or min(request.end, duration) <= request.start:
        raise PlacementError(f"el tramo empieza en {_decimal(request.start)} s y el crudo dura {_decimal(duration)} s: "
                             "pedí tiempos adentro del crudo")
    frame = 1 / frames_per_second
    start, start_aligned = snap_to_frame(request.start, frames_per_second, max(0.0, request.start - frame), request.start, True)
    end, end_aligned = snap_to_frame(min(request.end, duration), frames_per_second, request.end, min(duration, request.end + frame), False)
    return PlacedSegment(start, end, request, aligned=start_aligned and end_aligned)


def place_segments(words, resolved, masks, frames_per_second, duration):
    """Ubica todos los tramos. PlacementError con todos los que no se pueden ubicar."""
    placed, problems = [], []
    for number, item in enumerate(resolved, start=1):
        try:
            if isinstance(item.request, TimeRequest):
                placed.append(_place_times(item.request, frames_per_second, duration))
                continue
            start, start_aligned = place_start(words, item.first_index, masks, frames_per_second)
            end, end_aligned = place_end(words, item.last_index, masks, frames_per_second, duration,
                                         is_last=number == len(resolved))
            placed.append(PlacedSegment(start, end, item.request, item.first_index, item.last_index,
                                        words[item.first_index].start - start, end - words[item.last_index].end,
                                        start_aligned and end_aligned))
        except PlacementError as error:
            problems.append(f"tramo {number} ({item.request.describe()}): {error}")
    if problems:
        raise PlacementError("\n".join(problems))
    return placed


def join_adjacent(placed):
    """Dos tramos pedidos por texto, seguidos en el crudo y con poco silencio entre medio, pueden pisarse en el margen
    (el fin de uno después del inicio del otro): el primero termina donde empieza el segundo, que está en silencio. Un
    tramo que se repite o va antes en el crudo (un cold open) no se toca, y los pedidos por tiempo tampoco: si se pisan,
    es porque se pidió repetir ese pedazo."""
    joined = list(placed)
    for index in range(len(joined) - 1):
        current, following = joined[index], joined[index + 1]
        follows_in_raw = current.start < following.start < current.end
        by_text = current.last_index is not None and following.first_index is not None
        if follows_in_raw and by_text and following.first_index > current.last_index:
            tail = None if current.tail is None else current.tail - (current.end - following.start)
            joined[index] = PlacedSegment(current.start, following.start, current.request, current.first_index,
                                          current.last_index, current.lead, tail, current.aligned and following.aligned)
    return joined


def check_with_verifier(analysis, words, placed):
    """El mismo chequeo de cortes del verificador, antes de cortar. PlacementError si algún borde se come una palabra."""
    checked = [CheckedWord(word.text, word.start, word.end) for word in words]
    problems = find_cut_problems(analysis, checked, [[segment.start, segment.end] for segment in placed])
    if problems:
        raise PlacementError("el verificador marcaría estos cortes (no corté nada):\n" + "\n".join(problems))
