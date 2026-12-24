"""Compare every pair of openings. The body, ending and even the same answer can be shared."""
from difflib import SequenceMatcher
from itertools import combinations
import re

from .patterns import ORIGINAL
from .timeline import clean

# A prompt for editorial review, independent of the evidence about timing and engagement.
REWORDING_RATIO = 0.8
QUESTION = re.compile(r"¿([^?]+)\?")
DIFFERENCES = re.compile(r"\b(?:qué cambia|en qué (?:se )?(?:distinguen|diferencian)|diferencias?|qué es distinto)\b")


def _words(text):
    return re.findall(r"\w+", clean(text))


def _similar(first, second):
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
        elif _similar(left, right):
            flag(f"{label} variety.similar", "Las aperturas se parecen. Revisá si proponen descubrir lo mismo.")
        if second < len(items) and isinstance(items[first], dict) and isinstance(items[second], dict):
            _compare_reviews(label, items[first], items[second], report["errors"])
