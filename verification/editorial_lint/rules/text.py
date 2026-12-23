"""Text: colored words and titles that stand out."""
from layout_checks import eye_cover_runs   # the same eye-band measure as the verifier

from ..constants import MIN_ACCENT_WORDS_PER_10_SECONDS, MIN_LINT_SECONDS
from ..measures import text_words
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
