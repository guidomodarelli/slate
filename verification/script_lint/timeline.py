"""Map exact quotations to one recording. Shots are located at the start of their line."""
from dataclasses import dataclass
from html import unescape
import re

from closing_question import NO_REQUEST, SHORT_TEXT_FORMAT, TAG_PATTERN, WORD_PATTERN

from .reader_copy import alternate_closings

OPENING = "G"
DESCRIPTION = "D"
CLOSING = "C"
EMPHASIS = re.compile(r"</?em\s*>", re.I)


def clean(value):
    """Ignore emphasis and whitespace but preserve accents, numbers and negation."""
    if not isinstance(value, str):
        return ""
    text = TAG_PATTERN.sub(" ", EMPHASIS.sub("", value))
    return " ".join(unescape(text).casefold().split())


def shot_actions(shots):
    """Read shot directions in their original order."""
    return [clean(shot.get("accion")) for shot in shots or [] if isinstance(shot, dict)]


def closing_can_show_result(script):
    """Only a fixed closing without a request is shared evidence for every opening."""
    return script["pedido"].get("tipo") == NO_REQUEST and not script.get("cierres_extra")


def caption_request(script):
    """Return the evidence limit and request. Keep offsets independent of repeated hashtags."""
    value = script.get("descripcion")
    if (script["forma"] != SHORT_TEXT_FORMAT or script["pedido"].get("tipo") == NO_REQUEST
            or not isinstance(value, str)):
        return None, ""
    start = 0
    last_start, request = None, ""
    for boundary in re.finditer(r"(?<=[.!?…])\s+|\n+|\Z", value):
        sentence = clean(value[start:boundary.start()])
        words = re.sub(r"(?<!\w)#\w+", "", sentence).strip()
        if any(character.isalnum() for character in words):
            last_start, request = start, words
        start = boundary.end()
    if last_start is None:
        return 0, ""
    return len(clean(value[:last_start])), request


def word_count(text):
    """Match the kit's pacing rule. Punctuation alone does not take a word of speech."""
    return sum(1 for token in text.split() if WORD_PATTERN.search(token))


def _matches(text, quote):
    """A quote may be short, but a word or a number must not match inside another one."""
    if not quote:
        return
    before = r"(?<!\d[.,:])" if quote[0].isdigit() else ""
    after = r"(?![.,:]\d)" if quote[-1].isdigit() else ""
    yield from re.finditer(r"(?<!\w)" + before + re.escape(quote) + after + r"(?!\w)", text)


def match_quote(text, quote):
    """Use the first occurrence for claims, timing and spoilers."""
    return next(_matches(text, quote), None)


@dataclass(frozen=True)
class Point:
    section: str
    start: float
    end: float
    quote: str
    offset: int
    field: str
    index: int

    def overlaps(self, other):
        """Offsets only share a coordinate system within the same text, card or shot."""
        return ((self.section, self.field, self.index) == (other.section, other.field, other.index)
                and self.offset < other.offset + len(other.quote)
                and other.offset < self.offset + len(self.quote))

    def follows(self, other):
        """Read the caption in textual order, without inventing spoken seconds."""
        if self.section == other.section == DESCRIPTION:
            return self.offset > other.offset
        return self.start > other.start


class Timeline:
    """Only one opening and one closing contribute words. Silent captions are never timed as speech."""

    def __init__(self, script, opening, pace):
        self.opening = opening
        self.silent = script["forma"] == SHORT_TEXT_FORMAT
        self.final_result = closing_can_show_result(script)
        self.request_start = None
        self.pace = pace
        self.fields = {}
        self.starts = {}
        self.words = 0
        self.alternate_closings = dict(alternate_closings(script))
        self._add(OPENING, opening, "dice")
        for index, part in enumerate(script.get("partes", []), 1):
            self._add(f"B{index}", part, "texto")
        self._add(CLOSING, {"cierre": script.get("cierre"), "tomas": script.get("cierre_tomas")}, "cierre")
        if self.silent:
            self._add(DESCRIPTION, {"descripcion": script.get("descripcion")}, "descripcion")
            self.request_start, _ = caption_request(script)
        self.duration = self.words / self.pace

    def _add(self, section, block, key):
        self.starts[section] = self.words
        text = clean(block.get(key))
        self.fields[section] = {
            "text": [text],
            "card": [clean(block.get("placa" if section == OPENING else "pantalla"))],
            "shot": shot_actions(block.get("tomas")),
        }
        if section != DESCRIPTION:
            self.words += word_count(text)

    def locate_result(self, anchor, *, excluding=()):
        """A closing can carry the result and its evidence only if fixed and free of requests."""
        point = self.locate(anchor, excluding=excluding)
        if point and point.section == CLOSING and not self.final_result:
            return None
        if (point and point.section == DESCRIPTION and self.request_start is not None
                and point.offset + len(point.quote) > self.request_start):
            return None
        return point

    def locate(self, anchor, *, excluding=(), review_alternates=False):
        """Resolve a phrase on this timeline. Editorial review can also cite an unselected closing option."""
        if not isinstance(anchor, dict):
            return None
        section, field = anchor.get("at"), anchor.get("field", "text")
        if not isinstance(section, str) or not isinstance(field, str):
            return None
        quote = clean(anchor.get("quote"))
        if review_alternates and section in self.alternate_closings:
            values = map(clean, self.alternate_closings[section].get(field, []))
            section_start = self.starts[CLOSING]
        else:
            values = self.fields.get(section, {}).get(field, [])
            section_start = self.starts.get(section)
        for index, text in enumerate(values):
            for match in _matches(text, quote):
                start = end = section_start
                if field == "text" and section != DESCRIPTION:
                    start += word_count(text[:match.start()])
                    end += word_count(text[:match.end()])
                point = Point(section, start / self.pace, end / self.pace, quote, match.start(), field, index)
                if not any(point.overlaps(other) for other in excluding):
                    return point
        return None


def longest_gap(duration, intervals):
    """Find the longest period with no question open, including the head and tail.

    Nesting and overlapping questions count once. The interval ends at the end of
    the answer. Everything here is in seconds, measured or estimated consistently.
    """
    cursor = 0
    gaps = []
    for start, end in sorted(intervals):
        if not 0 <= start <= end <= duration:
            raise ValueError("Una duda queda fuera del guion o termina antes de empezar.")
        if start > cursor:
            gaps.append((cursor, start))
        cursor = max(cursor, end)
    gaps.append((cursor, duration))
    start, end = max(gaps, key=lambda gap: gap[1] - gap[0])
    return {"from": round(start, 2), "to": round(end, 2), "seconds": round(end - start, 2)}
