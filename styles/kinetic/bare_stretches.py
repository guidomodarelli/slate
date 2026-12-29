"""Break a long stretch with only the face and the captions with a pixelate on a cut.

The editorial lint stops a reel with 8 s or more like that (rhythm.bare-stretch). The director leaves one when no artwork
of the catalog fits what is said. The pixelate goes on a cut that opens an idea, where it marks a change (Guido approved
it for the cuts on 03/12/2026), and only where the lint would stop the delivery.
"""
import kinetic_paths  # noqa: F401
from editorial_lint.constants import BARE_STRETCH_ERROR_SECONDS
from effects import Pixelate
from scenes import TalkingScene
from screen_comment import CLOSING_MARKS, SENTENCE_ENDINGS

# An illustration takes a few frames to be seen when it enters and leaves, and the lint measures what is seen.
LONGEST_STRETCH_SECONDS = BARE_STRETCH_ERROR_SECONDS - 0.5
CUT_TOLERANCE_SECONDS = 0.08


def _opens_an_idea(cut, words):
    """Whether the first word after the cut starts a sentence."""
    before = [word for word in words if word["start"] < cut - CUT_TOLERANCE_SECONDS]
    return not before or before[-1]["word"].rstrip(CLOSING_MARKS).endswith(SENTENCE_ENDINGS)


def _stretches(covered, duration):
    """The (from, to) stretches left between the covered spans."""
    cursor = 0.0
    for start, end in sorted(covered):
        if start > cursor:
            yield cursor, start
        cursor = max(cursor, end)
    if duration > cursor:
        yield cursor, duration


def pixelates_for(scenes, icons, cuts, words, duration, rests=()):
    """One pixelate for each time a stretch is too long, on the cut that splits it best."""
    covered = [(scene.start, scene.end) for scene in scenes if not isinstance(scene, TalkingScene)]
    covered += [(icon.start, icon.end) for icon in icons]
    covered.extend((rest.start, min(rest.end, duration)) for rest in rests if rest.start < duration)
    chosen = []
    pending = list(_stretches(covered, duration))
    while pending:
        start, end = pending.pop()
        if end - start < LONGEST_STRETCH_SECONDS:
            continue
        inside = [cut for cut in cuts if start < cut < end]
        if not inside:
            continue
        cut = min(inside, key=lambda time: (not _opens_an_idea(time, words), max(time - start, end - time)))
        chosen.append(cut)
        pending += [(start, cut), (cut, end)]
    return [Pixelate(cut) for cut in sorted(chosen)]
