"""Recognize a phrase that repeats its beat («paso a paso a paso», «ni esto, ni esto, ni esto») to frame it in steps.

A beat is a word that comes back at least MIN_BEATS times, close together. What links two of them is either only filler
or the same words in between («paso A paso», «ni ESTO ni ESTO»), or a pause or punctuation right before the word («sin
jefe, sin horarios»). Anything else is a casual repetition. Articles, pronouns, prepositions and other function words
never start a beat: they come back in any sentence.
"""
from dataclasses import dataclass

import kinetic_paths  # noqa: F401
from director.beats import CONNECTORS
from transcript import normalize

MIN_BEATS = 3
MAX_BEAT_WORDS = 5              # from one beat to the next, counting the beat
MIN_BEAT_SECONDS = 0.24         # closer cuts are all zoom blur: they read as a flicker
MAX_BEAT_SECONDS = 1.8
PAUSE_SECONDS = 0.2
BREAKS = (",", ";", ":", ".", "?", "!", "…")
FILLERS = "ya si muy hay ha he han bueno entonces tambien eh este ese esa ahi aca asi tan todo toda"
FUNCTION_WORDS = frozenset(normalize(word) for word in CONNECTORS) | frozenset(FILLERS.split())


@dataclass(frozen=True)
class RepeatedPhrase:
    """The word index of every beat, and the last word of the phrase."""
    beats: tuple
    last: int

    def __contains__(self, index):
        return self.beats[0] <= index <= self.last


def _starts_after_a_break(words, index):
    return (words[index - 1]["word"].rstrip("*»”\"'").endswith(BREAKS)
            or words[index]["start"] - words[index - 1]["end"] >= PAUSE_SECONDS)


def _next_beat(words, tokens, beat, link):
    """(index of the next beat, the words in between), or None. link is what was between the two previous beats."""
    for index in range(beat + 1, min(len(words), beat + MAX_BEAT_WORDS + 1)):
        if tokens[index] != tokens[beat]:
            continue
        between = tokens[beat + 1:index]
        same_group = all(token in FUNCTION_WORDS for token in between) or between == (
            tokens[index + 1:index + 1 + len(between)] if link is None else link)
        spacing = words[index]["start"] - words[beat]["start"]
        if MIN_BEAT_SECONDS <= spacing <= MAX_BEAT_SECONDS and (same_group or _starts_after_a_break(words, index)):
            return index, between
        return None
    return None


def _last_word(words, tokens, beat, link):
    """Where the last beat ends: the next break if breaks separate the beats, or the words it shares with the others."""
    if _starts_after_a_break(words, beat):
        for index in range(beat, min(len(words), beat + MAX_BEAT_WORDS)):
            if index + 1 == len(words) or _starts_after_a_break(words, index + 1):
                return index
    return beat + len(link) if link and tokens[beat + 1:beat + 1 + len(link)] == link else beat


def repeated_phrases(words):
    """Every repeated phrase of a transcript, in order and without overlaps."""
    tokens = [normalize(word["word"].strip("*")) for word in words]
    found = []
    start = 0
    while start < len(words):
        beats, link = [start], None
        if tokens[start] and tokens[start] not in FUNCTION_WORDS:
            while (following := _next_beat(words, tokens, beats[-1], link)) is not None:
                beats.append(following[0])
                link = following[1]
        if len(beats) < MIN_BEATS:
            start += 1
            continue
        found.append(RepeatedPhrase(tuple(beats), _last_word(words, tokens, beats[-1], link)))
        start = found[-1].last + 1
    return found
