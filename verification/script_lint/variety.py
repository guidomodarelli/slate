"""Compare openings and locate phrases from previous pieces when the reviewer has their text."""
from difflib import SequenceMatcher
from html import unescape
from itertools import combinations
import re

from closing_question import SHORT_TEXT_FORMAT
from .patterns import ORIGINAL
from .timeline import CLOSING, DESCRIPTION, EMPHASIS, clean, match_quote

# A prompt for editorial review, independent of the evidence about timing and engagement.
REWORDING_RATIO = 0.8
PREVIOUS_PASSAGE = re.compile(r"(?:[GB][1-9]\d*|C|D)")
QUESTION = re.compile(r"¿([^?]+)\?")
DIFFERENCES = re.compile(r"\b(?:qué cambia|en qué (?:se )?(?:distinguen|diferencian)|diferencias?|qué es distinto)\b")


def _words(text):
    return re.findall(r"\w+", clean(text))


def similar(first, second):
    """Flag a shared question or close wording even when the submitted labels differ."""
    questions = [QUESTION.findall(text) for text in (first, second)]
    if all(questions):
        left, right = questions[0][-1], questions[1][-1]
        if _words(left) == _words(right) or (DIFFERENCES.search(left) and DIFFERENCES.search(right)):
            return True
    # SequenceMatcher may resolve ties differently when the recording order is reversed.
    left, right = _words(first), _words(second)
    return any(SequenceMatcher(None, source, target, autojunk=False).ratio() >= REWORDING_RATIO
               for source, target in ((left, right), (right, left)))


def _compare_reviews(label, first, second, errors):
    left, right = first.get("pattern"), second.get("pattern")
    if not isinstance(left, dict) or not isinstance(right, dict):
        return
    if left.get("id") not in (None, ORIGINAL) and left.get("id") == right.get("id"):
        errors.append(f"[{label} variety.family] Son dos versiones del mismo patrón. Probá otra estructura.")
    if left.get("motive") and left["motive"] == right.get("motive"):
        errors.append(f"[{label} variety.motive] Los dos ganchos dan el mismo motivo para quedarse. Cambiá el enfoque.")
    if _words(left.get("fit")) and _words(left["fit"]) == _words(right.get("fit")):
        errors.append(f"[{label} variety.fit] La misma justificación no explica qué aporta cada enfoque.")
    if _words(first.get("promise")) and _words(first["promise"]) == _words(second.get("promise")):
        errors.append(f"[{label} variety.promise] La pregunta del espectador es idéntica. Buscá otra razón para mirar.")


def compare_openings(openings, items, report, flag):
    """Preview wording before the review exists. Never trust a stale review's decisions."""
    for first, second in combinations(range(len(openings)), 2):
        label = f"G{first + 1}/G{second + 1}"
        report["comparedPairs"].append(label)
        left, right = clean(openings[first]["dice"]), clean(openings[second]["dice"])
        if _words(left) == _words(right):
            report["errors"].append(f"[{label} variety.copy] Se repite la apertura hablada. Cambiá la propuesta.")
        elif similar(left, right):
            flag(f"{label} variety.similar", "Las aperturas se parecen. Revisá si proponen descubrir lo mismo.")
        if second < len(items) and isinstance(items[first], dict) and isinstance(items[second], dict):
            _compare_reviews(label, items[first], items[second], report["errors"])


def _literal(text):
    """Ignore presentation emphasis but preserve mathematical operators and other content."""
    return " ".join(unescape(EMPHASIS.sub("", text)).casefold().split()) if isinstance(text, str) else ""


def _previous_passages(piece, profile):
    if not isinstance(piece, dict) or piece.get("profile") != profile:
        return {}
    passages = piece.get("passages")
    if not isinstance(passages, dict):
        return {}
    return {at: quote for at, quote in passages.items() if isinstance(at, str) and PREVIOUS_PASSAGE.fullmatch(at)
            and any(character.isalnum() for character in _literal(quote))}


def compare_previous(script, openings, pieces, profile):
    """Locate supplied quotations in the current piece without treating recurrence as an editorial fault."""
    current = {f"G{number}": _literal(opening.get("dice")) for number, opening in enumerate(openings, 1)}
    current.update({f"B{number}": _literal(part.get("texto")) for number, part in enumerate(script.get("partes", []), 1)})
    current[CLOSING] = _literal(script.get("cierre"))
    if script["forma"] == SHORT_TEXT_FORMAT:
        current[DESCRIPTION] = _literal(script.get("descripcion"))
    checked, matches = [], []
    for version, piece in pieces.items():
        passages = _previous_passages(piece, profile)
        if not _literal(version) or not passages:
            continue
        checked.append(version)
        for previous_at, quote in passages.items():
            target = _literal(quote)
            matches.extend({"version": version, "previousAt": previous_at, "at": at, "quote": quote}
                           for at, text in current.items() if match_quote(text, target))
    return {"checked": checked, "matches": matches}
