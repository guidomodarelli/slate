"""Text: colored words and titles that stand out."""
from collections import defaultdict
from statistics import median

from reel_contracts import ACCENT_LABEL, KIND_GRAPHIC

from layout_checks import eye_cover_runs   # the same eye-band measure as the verifier

from ..constants import MIN_ACCENT_WORDS_PER_10_SECONDS, MIN_LINT_SECONDS
from ..constants import BODY_MARGIN_SECONDS, CAPTION_CONCEPTS, CONCEPT_OVERLAP_SECONDS, EMPHASIS_HEIGHT_RATIO
from ..constants import CONCEPT_BREAK_SECONDS, ENUMERATED_CONCEPTS, MAX_UNDERLINE_GAP_RATIO
from ..measures import text_height, text_words
from ..model import ERROR, WARNING, ON_CAMERA, Finding, rule


@rule("text.no-highlight-word", "ninguna palabra resaltada con color", needs_layout=True)
def check_highlight_word(context):
    if context.duration < MIN_LINT_SECONDS or not text_words(context.elements):
        return []
    if any(word.accent for word in text_words(context.elements)):
        return []
    return [Finding("text.no-highlight-word", ERROR, "ninguna palabra del reel va en color: todo el texto es blanco",
                    "dale color (amarillo o rojo, el color de la palabra en styles/kinetic/text_layers.py) a la palabra "
                    "clave de cada idea y armá el título con líneas «heavy» (build_title)")]


@rule("text.few-highlights", "pocas palabras llamativas para la duración", scope=ON_CAMERA, needs_layout=True)
def check_few_highlights(context):
    words = text_words(context.elements)
    if context.duration < MIN_LINT_SECONDS or not words or not any(word.accent for word in words):
        return []
    accents = sum(1 for word in words if word.accent)
    rate = accents * 10 / context.duration
    if rate >= MIN_ACCENT_WORDS_PER_10_SECONDS:
        return []
    needed = int(MIN_ACCENT_WORDS_PER_10_SECONDS * context.duration / 10 + 0.999)
    return [Finding("text.few-highlights", WARNING,
                    f"solo {accents} palabras de color en {context.duration:.0f} s ({rate:.1f} cada 10 s; se piden "
                    f"{MIN_ACCENT_WORDS_PER_10_SECONDS:g} o más, unas {needed} en este reel)",
                    "pintá de color (amarillo o rojo) la cifra, el verbo de acción o la palabra que cambia el sentido de "
                    "cada frase, sin pintar frases enteras")]


MAX_LISTED_EYE_COVERS = 4


@rule("text.covers-eyes", "un texto de adelante pasa por encima de los ojos", needs_layout=True)
def check_covers_eyes(context):
    runs = eye_cover_runs(context.elements, context.fps)
    if not runs:
        return []
    listed = [f"«{element.label or element.id}» de {first / context.fps:.2f} a {(last + 1) / context.fps:.2f} s"
              for element, (first, last) in runs[:MAX_LISTED_EYE_COVERS]]
    more = len(runs) - len(listed)
    return [Finding("text.covers-eyes", ERROR,
                    "un texto pasa por encima de los ojos: " + "; ".join(listed) + (f"; y {more} más" if more else ""),
                    "achicá la letra o partí la frase para que no llegue a la altura de los ojos, corré el bloque a un "
                    "costado de la cara o mandalo detrás de la persona (nada tapa la cara)")]


@rule("text.kinetic-emphasis", "jerarquía y conceptos completos", needs_layout=True)
def check_kinetic_emphasis(context):
    """An opening headline or underline alone cannot supply emphasis for the body."""
    if not context.protected or context.duration < MIN_LINT_SECONDS:
        return
    words = sorted((word for word in text_words(context.elements) if word.boxes),
                   key=lambda word: (min(word.boxes), word.id))
    body = [word for word in words
            if BODY_MARGIN_SECONDS <= min(word.boxes) / context.fps < context.duration - BODY_MARGIN_SECONDS]
    ordinary = [text_height(word) for word in body if word.weight != "heavy"]
    minimum = EMPHASIS_HEIGHT_RATIO * median(ordinary) if ordinary else 0
    if ordinary and not any(word.weight == "heavy" and word.label.isupper()
                            and text_height(word) >= minimum for word in body):
        yield Finding("text.kinetic-emphasis", ERROR, "El cuerpo no tiene una palabra clave grande en mayúsculas.",
                      "Dale un renglón propio a la palabra que cambia la idea y verificá el tamaño en el celular.")
    by_frame = defaultdict(list)
    for word in words:
        for frame, box in word.boxes.items():
            by_frame[frame].append(box)
    for stroke in context.of_kind(KIND_GRAPHIC):
        if stroke.label != ACCENT_LABEL:
            continue
        detached = 0
        previous = None
        for frame, (left, top, right, _) in sorted(stroke.boxes.items()):
            attached = any(start < right and stop > left and 0 <= top - bottom <= context.size[1] * MAX_UNDERLINE_GAP_RATIO
                           for start, _, stop, bottom in by_frame[frame])
            detached = 0 if attached else detached + 1 if previous == frame - 1 else 1
            previous = frame
            if detached >= context.fps * CONCEPT_OVERLAP_SECONDS:
                yield Finding("text.kinetic-emphasis", ERROR,
                              f"Subrayado sin texto encima a los {(frame - detached + 1) / context.fps:.2f} s.",
                              "Esperá la entrada del renglón o quitá el trazo si ya se destaca por tamaño.")
                break
    tokens = [word.label.casefold().strip("¿?¡!.,;:…«»") for word in words]
    for concept in CAPTION_CONCEPTS:
        parts = concept.split()
        for index, word in enumerate(words):
            if tokens[index:index + len(parts)] != parts:
                continue
            group = words[index:index + len(parts)]
            if any(min(after.boxes) - max(before.boxes) > context.fps * CONCEPT_BREAK_SECONDS
                   for before, after in zip(group, group[1:])):
                continue
            if concept in ENUMERATED_CONCEPTS and any(
                    not item.accent or not item.label.isupper() or item.weight != "heavy" for item in group if item.label.casefold() != "y"):
                yield Finding("text.kinetic-emphasis", ERROR, f"Falta destacar un elemento de «{concept}».",
                              "Dale una entrada propia a cada elemento al nombrarlo y dejalos juntos al final.")
            shared = set.intersection(*(set(item.boxes) for item in group))
            if len(shared) < context.fps * CONCEPT_OVERLAP_SECONDS:
                yield Finding("text.kinetic-emphasis", ERROR,
                              f"«{concept}» se separa a los {min(word.boxes) / context.fps:.2f} s.",
                              "Mantené la primera palabra mientras entra la última al ritmo de la voz.")


@rule("text.reading", "tiempo de lectura y focos simultáneos", scope=ON_CAMERA, needs_layout=True)
def check_reading(context):
    from ..constants import MIN_WORD_HOLD_SECONDS, READING_CHARACTERS_PER_SECOND, TWO_TEXTS_MIN_SECONDS
    from ..measures import competing_texts
    from ..model import span_text
    if not context.reel_preferences:
        return
    brief = set()
    for word in text_words(context.elements):
        if not word.boxes:
            continue
        minimum = max(MIN_WORD_HOLD_SECONDS, len(word.label.strip()) / READING_CHARACTERS_PER_SECOND)
        if len(word.boxes) < minimum * context.fps:
            brief.add((min(word.boxes) / context.fps, (max(word.boxes) + 1) / context.fps))
    if brief:
        spans = tuple(sorted(brief))
        yield Finding("text.reading", WARNING, f"Texto fugaz en {span_text(spans)}",
                      "Mostrá la frase junta y sostenela. Acortá el texto antes de acelerar la lectura.", spans)
    busy = competing_texts(context.elements, context.fps, TWO_TEXTS_MIN_SECONDS)
    if busy:
        yield Finding("text.reading", WARNING, f"Focos de lectura simultáneos en {span_text(busy)}",
                      "Priorizá la demostración o el subtítulo. Quitá repeticiones.", tuple(busy))
