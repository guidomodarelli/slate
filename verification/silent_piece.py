"""Short pieces without a voice («texto_corto», styles/kinetic/short_text.py): what replaces the checks of the voice.

A spoken reel is checked against what is said: words, cuts, room tone and closing question. A piece that only has text on
screen has none of that, so what matters is that each phrase can be read. The engine marks these pieces in their layout
(reel_contracts.LAYOUT_SILENT_KEY); without the mark, a reel without a voice fails as always. The engine plans with the
same reading time that is measured here on the finished video.
"""
from collections import Counter, defaultdict

from kinetic_delivery import video_digest
from layout_checks import visibility_runs
from reel_contracts import COMMENT_LABEL_PREFIX, KIND_TEXT, text_block_of
from results import ERROR, INFO, OK, CheckResult, explained

# Conservative reading speed for a phone, with the sound off and the eyes also on the picture: adults read subtitles at
# about 3 words per second. The Reloop script tools reserve the same time when a script is saved.
READING_WORDS_PER_SECOND = 2.5
READING_MARGIN_SECONDS = 1.0        # to notice each phrase and get to its first word
# Part of that margin goes to the entrance and the exit of the phrase. The rest of the time it is still and whole.
TRANSITION_SECONDS = 0.5
MIN_PIECE_SECONDS = 7.0
MAX_PIECE_SECONDS = 15.0
DURATION_TOLERANCE_SECONDS = 0.1    # the audio packets round the container duration
MUTE_LOUDNESS_LUFS = -60.0

MARK_CHECK_NAME = "Pieza sin voz"
READING_CHECK_NAME = "Lectura"
DURATION_CHECK_NAME = "Duración"
RENDER_FIX = "renderizá una versión nueva con styles/kinetic/short_text.py"


def word_count(text):
    return sum(any(character.isalnum() for character in token) for token in text.split())


def reading_seconds(text):
    """How long a phrase has to be on screen to be read."""
    return word_count(text) / READING_WORDS_PER_SECOND + READING_MARGIN_SECONDS


def not_applicable(name, detail):
    return CheckResult(name, INFO, f"no aplica: pieza sin voz, {detail}")


def check_mark(reel_path, layout, words):
    """The mark belongs to this very MP4 and nobody speaks in it: it is not a way around the checks of the voice."""
    if not layout.video_digest or layout.video_digest != video_digest(reel_path):
        problem = "el .layout.json que la marca como pieza sin voz es de otro MP4"
    elif words is None:
        problem = "falta la transcripción vacía ([]) al lado del MP4"
    elif words:
        problem = f"está marcada como pieza sin voz y su transcripción tiene {len(words)} palabras"
    else:
        return CheckResult(MARK_CHECK_NAME, OK, "marcada por el motor para este MP4, con la transcripción vacía")
    return CheckResult(MARK_CHECK_NAME, ERROR, explained(
        problem, "así se saltearían los controles de la voz y de los cortes en un reel hablado",
        f"{RENDER_FIX} o, si se habla, usá el camino de los reels con voz"))


def check_piece_duration(seconds):
    if MIN_PIECE_SECONDS - DURATION_TOLERANCE_SECONDS <= seconds <= MAX_PIECE_SECONDS + DURATION_TOLERANCE_SECONDS:
        return CheckResult(DURATION_CHECK_NAME, OK, f"{seconds:.1f} s, entre {MIN_PIECE_SECONDS:g} y {MAX_PIECE_SECONDS:g} s")
    return CheckResult(DURATION_CHECK_NAME, ERROR, explained(
        f"la pieza dura {seconds:.1f} s y va de {MIN_PIECE_SECONDS:g} a {MAX_PIECE_SECONDS:g} s",
        "más corta no se llega a leer y más larga pierde a quien mira un texto quieto",
        f"elegí otra toma y {RENDER_FIX}"))


def _phrases(layout):
    """[(text, its elements)]: each text block of the layout and the answered comment, in order of appearance."""
    blocks = defaultdict(list)
    for element in layout.elements:
        if element.kind == KIND_TEXT:
            blocks[text_block_of(element.id) or element.id].append(element)
    phrases = [(" ".join(element.label for element in elements), elements)
               for elements in (sorted(block, key=lambda element: element.id) for block in blocks.values())]
    phrases += [(element.label.removeprefix(COMMENT_LABEL_PREFIX), [element]) for element in layout.elements
                if element.label.startswith(COMMENT_LABEL_PREFIX)]
    return sorted(phrases, key=lambda phrase: min(min(element.boxes) for element in phrase[1]))


def _still_frames(elements):
    """The longest run of frames with every word of the phrase in its resting place."""
    frames = set.intersection(*(set(element.boxes) for element in elements))
    if not frames:
        return 0
    poses = {frame: tuple(element.boxes[frame] for element in elements) for frame in frames}
    rest = Counter(poses.values()).most_common(1)[0][0]
    return max(last - first + 1 for first, last in visibility_runs(frame for frame, pose in poses.items() if pose == rest))


def check_reading_time(layout):
    """Each phrase was on screen, still and whole, for as long as it takes to read it."""
    phrases = _phrases(layout)
    if not phrases:
        return CheckResult(READING_CHECK_NAME, ERROR, explained(
            "la pieza no tiene voz ni ninguna frase en pantalla", "no dice nada", f"revisá lines y {RENDER_FIX}"))
    problems, measured = [], []
    for text, elements in phrases:
        needed = reading_seconds(text) - TRANSITION_SECONDS
        still = _still_frames(elements) / layout.fps
        measured.append(f"«{text}» {still:.1f} s quieta (necesita {needed:.1f})")
        if still + 0.5 / layout.fps < needed:
            problems.append(explained(
                f"«{text}» estuvo quieta y entera {still:.1f} s y para leerla hacen falta {needed:.1f} s",
                "sin voz, lo que no se llega a leer se pierde", f"acortá la frase, usá una toma más larga y {RENDER_FIX}"))
    if problems:
        return CheckResult(READING_CHECK_NAME, ERROR, "\n".join(problems))
    return CheckResult(READING_CHECK_NAME, OK, "\n".join(measured))
