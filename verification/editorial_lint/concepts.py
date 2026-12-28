"""Match the same caption concepts in planned words, measured titles and Blender lettering."""
from collections import defaultdict
from collections.abc import Collection
from dataclasses import dataclass

from layout_checks import text_words
from reel_contracts import KIND_GRAPHIC

from .constants import CAPTION_CONCEPTS, CONCEPT_BREAK_SECONDS, ENUMERATED_CONCEPTS

WORD_PUNCTUATION = "¿?¡!.,;:…«»"


@dataclass(frozen=True)
class Caption:
    """A planned interval or actual visible frames. A 3D inscription can contain several tokens."""
    label: str
    frames: Collection[int]
    accent: bool
    weight: str


def concept_groups(captions, fps, concepts):
    """Recognize successive occurrences without tying words from separate sentences together."""
    ordered = sorted((item for item in captions if item.frames), key=lambda item: min(item.frames))
    tokens = [(token.casefold().strip(WORD_PUNCTUATION), item) for item in ordered for token in item.label.split()]
    labels = [label for label, _ in tokens]
    for concept in concepts:
        parts = concept.split()
        for index in range(len(tokens) - len(parts) + 1):
            if labels[index:index + len(parts)] != parts:
                continue
            group = [item for _, item in tokens[index:index + len(parts)]]
            if all(min(after.frames) - max(before.frames) <= fps * CONCEPT_BREAK_SECONDS
                   for before, after in zip(group, group[1:])):
                yield concept, group


def layout_concepts(elements, fps, concepts=CAPTION_CONCEPTS):
    """Separate overlays and inscriptions so a simultaneous subtitle cannot interrupt a 3D list."""
    streams = defaultdict(list)
    streams[None] = sorted(text_words(elements), key=lambda item: item.id)
    for item in elements:
        if item.kind == KIND_GRAPHIC and item.letters and item.boxes:
            streams[item.scene].append(item)
    for scene, items in streams.items():
        if scene is not None:
            # Simultaneous rows are read from top to bottom, regardless of their Blender object names.
            items.sort(key=lambda item: min((box[1], box[0]) for box in item.boxes.values()))
        cues = (Caption(item.label, item.boxes.keys(), item.accent, item.weight) for item in items)
        yield from concept_groups(cues, fps, concepts)


def list_items(concept, group):
    """A conjunction may be drawn together with the last element, as in «Y AÑO»."""
    return [item for token, item in zip(concept.split(), group) if token != "y"]


def emphasis_problem(concept, group, fps):
    """Return the same actionable reason at preflight and after the visible frames are known."""
    if concept not in ENUMERATED_CONCEPTS:
        return None
    items = list_items(concept, group)
    time = min(items[0].frames) / fps
    missing = [item.label.strip(WORD_PUNCTUATION) for item in items
               if not item.accent or not item.label.isupper() or item.weight != "heavy"]
    if missing:
        return f"En {time:.2f} s falta énfasis en «{' · '.join(missing)}»."
    if any(min(before.frames) >= min(after.frames) for before, after in zip(items, items[1:])):
        return f"En {time:.2f} s entran varios datos de «{concept}» en el mismo cuadro."
    return None
