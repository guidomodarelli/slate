"""Map exact quotations to one recording. Shots are located at the start of their line."""
from dataclasses import dataclass
from html import unescape
import re

from closing_question import NO_REQUEST, SHORT_TEXT_FORMAT, TAG_PATTERN, WORD_PATTERN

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


def word_count(text):
    """Match the kit's pacing rule. Punctuation alone does not take a word of speech."""
    return sum(1 for token in text.split() if WORD_PATTERN.search(token))


def match_quote(text, quote):
    """A quote may be short, but a word or a number must not match inside another one."""
    if not quote:
        return None
    before = r"(?<!\d[.,:])" if quote[0].isdigit() else ""
    after = r"(?![.,:]\d)" if quote[-1].isdigit() else ""
    return re.search(r"(?<!\w)" + before + re.escape(quote) + after + r"(?!\w)", text)


@dataclass(frozen=True)
class Point:
    section: str
    start: float
    end: float
    quote: str
    offset: int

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
        self.final_result = script["pedido"].get("tipo") == NO_REQUEST and not script.get("cierres_extra")
        self.pace = pace
        self.fields = {}
        self.starts = {}
        self.words = 0
        self._add(OPENING, opening, "dice")
        for index, part in enumerate(script.get("partes", []), 1):
            self._add(f"B{index}", part, "texto")
        self._add(CLOSING, {"cierre": script.get("cierre"), "tomas": script.get("cierre_tomas")}, "cierre")
        if self.silent:
            self._add(DESCRIPTION, {"descripcion": script.get("descripcion")}, "descripcion")
        self.duration = self.words / self.pace

    def _add(self, section, block, key):
        self.starts[section] = self.words
        text = clean(block.get(key))
        self.fields[section] = {
            "text": [text],
            "card": [clean(block.get("placa" if section == OPENING else "pantalla"))],
            "shot": [clean(shot.get("accion")) for shot in block.get("tomas") or [] if isinstance(shot, dict)],
        }
        if section != DESCRIPTION:
            self.words += word_count(text)

    def locate_result(self, anchor):
        """A closing can carry the result and its evidence only if fixed and free of requests."""
        point = self.locate(anchor)
        if point and point.section == CLOSING and not self.final_result:
            return None
        return point

    def locate(self, anchor):
        """Resolve an exact phrase within the indicated block, never in other openings or direction notes."""
        if not isinstance(anchor, dict):
            return None
        section, field = anchor.get("at"), anchor.get("field", "text")
        if not isinstance(section, str) or not isinstance(field, str):
            return None
        quote = clean(anchor.get("quote"))
        for text in self.fields.get(section, {}).get(field, []):
            match = match_quote(text, quote)
            if match:
                start = end = self.starts[section]
                if field == "text" and section != DESCRIPTION:
                    start += word_count(text[:match.start()])
                    end += word_count(text[:match.end()])
                return Point(section, start / self.pace, end / self.pace, quote, match.start())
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
