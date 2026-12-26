"""Translate spoken concepts into optional illustration beats. Approved inserts always own their time."""
from math import ceil

import kinetic_paths  # noqa: F401
from editorial.anchors import UNCERTAIN, phrases
from editorial.plan import render_preferences
from pixel_audio import gesture
from pixel_props import PROPS
from pixel_vocabulary import AI_SYMBOLS, CONCEPTS, DEFAULT_AI, LOOKUP, ai_symbol, literal_concept, time_expression
from constants import FRAMES_PER_SECOND
from pixel_stage import POP_SECONDS, PixelStageScene, StageActor
from reel_contracts import KINETIC_SOUND_GAP_SECONDS, SCENE_LINK
from scenes import TalkingScene
from thresholds import MIN_GRAPHIC_SECONDS
from transcript import normalize

STAGE_SECONDS = 1.8
MIN_STAGE_SECONDS = MIN_GRAPHIC_SECONDS + .25
BREATHING_ROOM = .8
LAST_HOLD = .6
CENTER = (500, 675)
MAX_ART_SIZE = 550
CUE_MOTIF = {"warning": "problem", "result": "verification", "action": "entrance", "focus": "discovery"}
AMBIGUOUS = {normalize(term) for term in UNCERTAIN}


FRAME_SECONDS = 1 / FRAMES_PER_SECOND
MAX_VISUAL_LEAD_SECONDS = .12
CHANGE_SHARE = .38
CHECK_DRAW_SECONDS = .28
REPLY_SECONDS = .55
TASK_REVEAL_SECONDS = .12
MIN_REVEAL_SECONDS = 3 * FRAME_SECONDS
REVEAL_HOLD_SECONDS = 2 * FRAME_SECONDS


class ConceptStage(PixelStageScene):
    """A single readable subject. Its animation is bounded independently of the speaker and captions."""

    check_artwork = True

    def __init__(self, key, start, end, *, symbol=DEFAULT_AI, reveal_at=None):
        self.concept = key
        artwork = AI_SYMBOLS[symbol] if key == "ai" else CONCEPTS[key].artwork
        self.layout_scene = SCENE_LINK.join(artwork)
        size = max(max(PROPS[name].cells) for name in artwork)
        leave = end - POP_SECONDS - FRAME_SECONDS
        changes = ()
        transition = min(.35, (end-start)*.23)
        if key == "same_hours":
            interval = (leave-start-POP_SECONDS) / len(artwork)
            transition = min(TASK_REVEAL_SECONDS, interval * .75)
            changes = tuple((start+POP_SECONDS+index*interval, name) for index, name in enumerate(artwork[1:]))
        elif len(artwork) > 1:
            change = start + (end-start)*CHANGE_SHARE
            if key == "result":
                change = start + POP_SECONDS
                transition = CHECK_DRAW_SECONDS
            if artwork[0] == "robot_head":
                transition = min(REPLY_SECONDS, leave - change - REVEAL_HOLD_SECONDS)
            if reveal_at is not None:
                change = reveal_at
                transition = min(transition, leave - change - REVEAL_HOLD_SECONDS)
            changes = ((change, artwork[1]),)
        actor = StageActor(artwork[0], ((start, CENTER),), start, pixel_size=MAX_ART_SIZE//size,
                           bob=artwork[0] != "robot_head" and key not in {"result", "same_hours"}, leave=leave, changes=changes,
                           morph_seconds=transition, motion_blur=True)
        super().__init__(start, end, [actor])


def _entry_time(words, index, hook_end, rests):
    """Borrow a fraction of the available gap. Never take time from a protected pause or the hook."""
    beat = words[index]["start"]
    if not index or any(left <= words[index-1]["start"] < right for left, right in rests):
        return beat
    gap = max(0., beat-words[index-1]["end"])
    lead = min(gap, MAX_VISUAL_LEAD_SECONDS, max(FRAME_SECONDS, gap/2))
    return max(hook_end, beat-lead)


def _ideas(words, cues, hook_end):
    tokens = [normalize(word["word"].strip("*")) for word in words]
    for group in phrases(words):
        if any(cues.get(index) == "rest" for index in group):
            continue
        question = any("?" in words[index]["word"] or "¿" in words[index]["word"] for index in group)
        doubts = {index for index in group if tokens[index] in AMBIGUOUS}
        uncertain = question or bool(doubts)
        expression = time_expression(tokens, group)
        # Allow the expression’s own “sin”. A question or another negation changes the meaning.
        same_hours = expression is not None and not question and not (doubts - {expression.start})
        if same_hours and words[expression.start]["start"] >= hook_end:
            yield group.start, expression.start, "same_hours"
        # When a document is confirmed, prioritize the word that justifies the check mark.
        has_document = any(LOOKUP.get(tokens[index]) == "documents" for index in group)

        def priority(position):
            verification = has_document and LOOKUP.get(tokens[position]) == "result"
            return (not verification, position not in cues)

        for index in sorted(group, key=priority):
            if words[index]["start"] < hook_end:
                continue
            term = tokens[index]
            key = literal_concept(tokens, group, index)
            # A later anchor in the same expression keeps its meaning when the first word is blocked.
            if same_hours and index in expression and key in {"time", "work"}:
                key = "same_hours"
            if key in {"income", "payment", "money"}:
                nearby = {LOOKUP.get(tokens[position]) for position in group if abs(position-index) <= 3}
                if uncertain or {"payment", "income"} <= nearby:
                    key = "money"
                elif "payment" in nearby:
                    key = "payment"
                elif "income" in nearby and "money" in nearby:
                    key = "income"
                elif term in {"ganar", "ganaste"}:
                    continue
            if key is None or (uncertain and key in {"problem", "result", "worry", "relief"}):
                continue
            if ((key == "result" and cues.get(index) == "warning")
                    or (key == "problem" and cues.get(index) == "result")):
                continue
            yield group.start, index, key


def _overlaps(start, end, intervals):
    return any(start < right and left < end for left, right in intervals)


def _subject_before_reveal(words, first, index, key):
    """Show the subject on its own cue and save the check mark or reply for the final word."""
    if key == "result":
        for position in range(index - 1, first - 1, -1):
            if LOOKUP.get(normalize(words[position]["word"].strip("*"))) == "documents":
                return position
    if key == "ai" and index >= first + 2:
        example, link = (normalize(item["word"].strip("*")) for item in words[index-2:index])
        if example in {"ejemplo", "ejemplos"} and link == "de":
            return index - 2
    return None


def _stage_window(words, first, index, key, hook_end, rests, duration):
    start = _entry_time(words, index, hook_end, rests)
    next_rest = min((left for left, _ in rests if left >= start), default=duration)
    limit = min(duration - LAST_HOLD, next_rest)
    end = min(start + STAGE_SECONDS, limit)
    if end - start >= MIN_STAGE_SECONDS:
        return start, end, None
    subject = _subject_before_reveal(words, first, index, key)
    if subject is None or words[subject]["start"] < hook_end:
        return None
    reveal = start
    start = _entry_time(words, subject, hook_end, rests)
    end = min(start + STAGE_SECONDS, limit)
    leave = end - POP_SECONDS - FRAME_SECONDS
    if (end - start < MIN_STAGE_SECONDS or reveal < start + POP_SECONDS
            or leave - reveal < MIN_REVEAL_SECONDS + REVEAL_HOLD_SECONDS):
        return None
    return start, end, reveal


def _reserve_stage(scenes, key, start, end, symbol, reveal_at):
    for index, scene in enumerate(scenes):
        if isinstance(scene, TalkingScene) and scene.start <= start < end <= scene.end:
            stage = ConceptStage(key, start, end, symbol=symbol, reveal_at=reveal_at)
            replacement = [stage]
            if scene.start < start:
                replacement.insert(0, TalkingScene(scene.start, start, scene.timeline))
            if scene.end > end:
                replacement.append(TalkingScene(end, scene.end, scene.timeline))
            scenes[index:index+1] = replacement
            return stage
    return None


def direct(job, words, events, scenes, icons, duration, hook_end, seconds_per_accent):
    """Mutate the new plan only. No illustration is required when there is no supported spoken concept."""
    editorial = job["editorial"]
    cues = {cue["word_index"]: cue["intent"] for cue in editorial.get("cues", ())}
    protected = [(item["start"], item["end"]) for item in job.get("b_roll", ())]
    protected.extend((icon.start, icon.end) for icon in icons)
    rests = [(words[group.start]["start"], words[group.stop-1]["end"]) for group in phrases(words)
             if group and any(cues.get(index) == "rest" for index in group)]
    symbol = ai_symbol(job["output"])
    candidates = []
    drawn_checks = []
    # What the director already chose counts: the second time has to be something else.
    shown = {name for item in (*icons, *scenes) for name in (getattr(item, "layout_scene", None) or "").split(SCENE_LINK)}
    assigned = set()
    for phrase_start, index, key in _ideas(words, cues, hook_end):
        if phrase_start in assigned:
            continue
        beat = words[index]["start"]
        artwork = CONCEPTS[key].artwork
        if shown.issuperset(artwork):
            continue
        window = _stage_window(words, phrase_start, index, key, hook_end, rests, duration)
        if window is None:
            continue
        start, end, reveal = window
        if _overlaps(start-BREATHING_ROOM, end+BREATHING_ROOM, protected):
            continue
        stage = _reserve_stage(scenes, key, start, end, symbol, reveal)
        if stage:
            protected.append((start, end))
            assigned.add(phrase_start)
            shown.update(artwork)
            if key == "result":
                actor = stage.actors[0]
                drawn_checks.append((start, end))
                candidates.append((0, actor.changes[0][0] + actor.morph_seconds / 3, "verification"))
            else:
                candidates.append((1, beat, CUE_MOTIF.get(cues.get(index), CONCEPTS[key].motif)))
    for item in job.get("b_roll", ()):
        candidates.append((1, item["start"], "air"))
    for event in events:
        if event["layer"] != "sfx" or any(left <= event["start"] < right for left, right in drawn_checks):
            continue
        index = event["word_index"]
        intent = cues.get(index)
        motif = CUE_MOTIF.get(intent, {"impact": "problem", "whoosh": "air"}.get(event["kind"], "entrance"))
        if (intent == "action" or event["kind"] == "whoosh") and event["start"] > duration - 3:
            motif = "closing"
        candidates.append((0 if intent else 2, event["start"], motif))
    gap = max(KINETIC_SOUND_GAP_SECONDS, render_preferences(job).get("gap", 0))
    limit = ceil(duration / seconds_per_accent)
    selected = []
    has_accent = False
    for _, time, motif in sorted(candidates):
        if len(selected) >= limit:
            break
        if _overlaps(time, time + .2, rests) or not 0 <= time < duration:
            continue
        if all(round(abs(sound.time-time), 8) >= gap for sound in selected):
            accent = not has_accent and motif in {"problem", "verification", "discovery"}
            selected.append(gesture(time, motif, accent=accent))
            has_accent |= accent
    return sorted(selected, key=lambda event: event.time)
