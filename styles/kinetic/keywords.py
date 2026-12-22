"""The words that go in color besides the spoken accents, so the reel reads with the sound off.

An accent moves the camera and makes a sound, so there are few and most phrases rest. The color is quieter: one word of a
resting phrase can carry it without breaking the rest. Only as many as the editorial lint asks for (text.few-highlights),
at most one per phrase, and never in a phrase where the person asked for a rest.
"""
from math import ceil

import kinetic_paths  # noqa: F401
from director.beats import CONNECTORS
from editorial.anchors import NEGATIONS, phrases
from editorial_lint.constants import MIN_ACCENT_WORDS_PER_10_SECONDS
from transcript import normalize
from zoom_steps import FUNCTION_WORDS

MIN_LETTERS = 4
# «Un» and «una» are left out: they are almost always the article.
SPOKEN_NUMBERS = frozenset("""
dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciseis diecisiete dieciocho diecinueve
veinte veintiuno veintidos veintitres veinticuatro veinticinco treinta cuarenta cincuenta sesenta setenta ochenta noventa
cien ciento doscientos trescientos quinientos mil millon millones doble triple mitad
""".split())
PLAIN = FUNCTION_WORDS | {normalize(word) for word in CONNECTORS | NEGATIONS}


def _is_figure(word):
    return any(letter.isdigit() for letter in word["word"]) or normalize(word["word"].strip("*")) in SPOKEN_NUMBERS


def _keyword(words, group, colored):
    """The figure of the phrase or, without one, its last word with meaning: Spanish leaves the news for the end."""
    figures = [index for index in group if _is_figure(words[index])]
    if figures:
        return figures[0]
    for index in reversed(group):
        token = normalize(words[index]["word"].strip("*"))
        if len(token) >= MIN_LETTERS and token not in PLAIN and token not in colored:
            return index
    return None


def keywords(words, accents, cues, duration, title_words):
    """The indices to color, spread over the longest stretches without color.

    accents are the indices that already go in color, and title_words, how many words of the title do."""
    asked_rests = {cue["word_index"] for cue in cues if cue["intent"] == "rest" and not cue.get("automatic")}
    missing = ceil(MIN_ACCENT_WORDS_PER_10_SECONDS * duration / 10) - title_words - len(accents)
    resting = [group for group in phrases(words) if not asked_rests.union(accents).intersection(group)]
    chosen = set()
    while missing > len(chosen) and resting:
        times = [words[index]["start"] for index in chosen.union(accents)]
        colored = {normalize(words[index]["word"].strip("*")) for index in chosen.union(accents)}

        def priority(group):
            start = words[group.start]["start"]
            return any(_is_figure(words[index]) for index in group), min((abs(start - time) for time in times), default=0)

        group = max(resting, key=priority)
        resting.remove(group)
        index = _keyword(words, group, colored)
        if index is not None:
            chosen.add(index)
    return chosen
