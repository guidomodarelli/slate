"""Translate the director's anchor indices and timings to a native ReelPlan."""

from functools import cache
from math import ceil, sqrt

from PIL import Image

import kinetic_paths  # noqa: F401
from constants import CANVAS_WIDTH, EYE_SPAN_SOURCE_PX, FRAMES_PER_SECOND, RED, TEXT_LEAD_SECONDS, WHITE, YELLOW
from frame_composer import scene_at
from thresholds import minimum_reading_seconds
from safe_layout import reading_shift
from framing import Framing, FramingTimeline
from motion import paste_rgba
from overlays import Overlay
from results import explained
from reel_contracts import ACCENT_LABEL, KINETIC_SOUND_GAP_SECONDS, SOUND_LEVEL_MEDIUM, SOUND_LEVEL_SUBTLE
from render import ReelPlan
from safe_layout import SAFE_BOTTOM, SAFE_LEFT, SAFE_RIGHT, SAFE_TOP, UPPER_CENTER_X, UPPER_RIGHT, block_box, pin

from sound import MUSIC_DEFAULT_LEVEL_DB, peak_sound
from text_layers import TitleLine, WordBlock, WordSpec, build_mixed_title, build_stack, build_title
from transcript import COMPARISON_PUNCTUATION, DISPLAY_TRIMMED_PUNCTUATION, Transcript
from typography import GROTESK, HEAVY, SERIF, fit_size

from editorial_lint.constants import CAPTION_CONCEPTS, ENUMERATED_CONCEPTS, MIN_LINT_SECONDS, OPENING_BEAT_SECONDS
from direction_guard import Direction, apply_backdrop, apply_identity, project_preferences, transition_times
from effects import Pixelate
from director.beats import CONNECTORS
from director.direction import CLOSING_REQUESTS
from director.profile_data import validate_preferences
from editorial.anchors import NEGATIONS, phrases
from editorial.plan import DEFAULT_STRENGTH, render_preferences
from auto_inserts import build_scenes, stabilize_icons
from bare_stretches import pixelates_for
from composition import compose_explanation
from face_avoidance import face_boxes
from keywords import keywords
from screen_comment import ScreenComment, comment_end, read_comment
from series_counter import SeriesCounter, read_series_counter
from split_stage import SplitStage
from zoom_steps import MIN_BEAT_SECONDS, repeated_phrases
from brand import project_fonts
from fonts import use_brand_fonts

MAX_TITLE_SECONDS = 3.2
MIN_TITLE_SECONDS = 1.5
CLOSING_WINDOW_SECONDS = 7
TITLE_INSET = 24
HEAVY_MAX = 132
SERIF_MAX = 80
KEYWORD_SCALE = 1.22
TITLE_WIDTH = UPPER_RIGHT - SAFE_LEFT - 50
TITLE_LINKING_VERBS = frozenset("es son ser sea esté está estoy sos era soy is".split())
KEEP_WITH_NEXT = (CONNECTORS - TITLE_LINKING_VERBS) | NEGATIONS | {"not", "never"}
MAX_STACK_WIDTH = SAFE_RIGHT - SAFE_LEFT - 70
CAPTION_BASE = SAFE_BOTTOM - 70
MARK_HEIGHT = 11
SECONDS_PER_ACCENT = 2.0
MEDIUM_ACCENT_STRENGTH = 0.65
MAX_STACK_WORDS = 4
# Keep five frames at full size even when the complete group needs more time.
MIN_DRAWN_SECONDS = 5 / FRAMES_PER_SECOND
MAX_STACK_SIZE = 106
MAX_PUSH = 0.55
ZOOM_PULL = 0.08
ZOOM_DRIFT = 0.04
MIN_SHOT_STEP = 1.14           # under 12 % the lint does not tell two shots apart, and the drift eats a bit


class StageCaption(WordBlock):
    """Move a continuous caption and its accent only on split-screen frames."""

    intervals = ()
    offset = (0, 0)

    def stage_offset(self, moment):
        for start, end in self.intervals:
            if self.moment_at(start) <= moment < self.moment_at(end):
                return self.offset
        return 0, 0

    def _block_transform(self, time):
        anchor_x, anchor_y, scale, blur = super()._block_transform(time)
        delta_x, delta_y = self.stage_offset(time)
        return anchor_x + delta_x, anchor_y + delta_y, scale, blur


class Accent(Overlay):
    """A short kinetic stroke below the spoken emphasis, independent of any person's artwork."""

    layout_label = ACCENT_LABEL

    def __init__(self, event, end, center, width, color, baseline, caption=None):
        super().__init__(event["start"], end)
        self.center = center
        self.width = width
        self.color = color
        self.baseline = baseline
        self.caption = caption

    def _draw(self, canvas, time):
        width = round(self.width * self._presence(time))
        if width > 0:
            mark = Image.new("RGBA", (width, MARK_HEIGHT), self.color)
            delta_x, delta_y = self.caption.stage_offset(self.caption.moment_at(time)) if self.caption else (0, 0)
            paste_rgba(canvas, mark, self.center + delta_x - width / 2, self.baseline + delta_y + MARK_HEIGHT)


def _title_lines(lines):
    """Keep directed breaks. Reflow a cramped single quote only at a meaningful boundary."""
    lines = [line.replace("*", "").strip() for line in lines]
    if len(lines) != 1:
        return lines
    words = lines[0].split()
    size = fit_size(lines, HEAVY, TITLE_WIDTH, HEAVY_MAX)
    if len(words) < 2 or size >= MAX_STACK_SIZE:
        return lines
    tokens = [word.strip(COMPARISON_PUNCTUATION).casefold() for word in words]
    if tokens[-1] in KEEP_WITH_NEXT or tokens[-1] in TITLE_LINKING_VERBS:
        return lines
    best = (0, size)
    for split in range(1, len(words)):
        if not tokens[split - 1] or tokens[split - 1] in KEEP_WITH_NEXT or not tokens[split]:
            continue
        lead, focus = " ".join(words[:split]), " ".join(words[split:])
        lead_size = fit_size([lead], SERIF, TITLE_WIDTH, SERIF_MAX)
        focus_size = fit_size([focus], HEAVY, TITLE_WIDTH, HEAVY_MAX)
        score = (min(lead_size, focus_size), focus_size)
        if focus_size > size and score > best:
            lines, best = [lead, focus], score
    return lines


def _title(lines, duration, start=0, *, mixed=False):
    """The hook title. It is whole from frame zero, or enters at start when a comment opens the reel."""
    selected = {part.strip(COMPARISON_PUNCTUATION).casefold() for line in lines
                for phrase in line.split("*")[1::2] for part in phrase.split()}
    lines = _title_lines(lines)
    specs = []
    entrance = start + TEXT_LEAD_SECONDS if start else 0
    for index, line in enumerate(lines):
        heavy = index == len(lines) - 1
        words = []
        for position, text in enumerate(line.split()):
            emphasis = heavy
            if mixed:
                emphasized = text.strip(COMPARISON_PUNCTUATION).casefold() in selected
                emphasis = emphasized if selected else heavy and position == len(line.split()) - 1
            words.append(WordSpec(text, entrance, YELLOW if emphasis else WHITE))
        specs.append(TitleLine("heavy" if heavy else "serif", words))
    serif = fit_size(lines[:-1], SERIF, TITLE_WIDTH, SERIF_MAX) if len(lines) > 1 else SERIF_MAX
    if mixed:
        placed = build_mixed_title([line.words for line in specs], TITLE_WIDTH, max_height=300)
    else:
        placed = build_title(specs, TITLE_WIDTH, heavy_max_size=HEAVY_MAX, serif_size=serif)
    block = WordBlock(placed, (0, 0), min(duration, start + MAX_TITLE_SECONDS), exit_style="fade")
    return pin(block, top=SAFE_TOP + TITLE_INSET, center_x=UPPER_CENTER_X)


def _closing_start(spoken, highlights, duration, title_end=MAX_TITLE_SECONDS):
    """Keep a named call to action on screen only when the voice and the direction both request it."""
    for index in reversed(highlights):
        word = spoken[index]
        if (
            index
            and word.text.strip(DISPLAY_TRIMMED_PUNCTUATION).isupper()
            and len(word.key) > 1
            and highlights[index]["kind"] == "arrow"
            and spoken[index - 1].display_text() in CLOSING_REQUESTS
            and spoken[index - 1].start >= title_end + TEXT_LEAD_SECONDS
            and duration - word.start <= CLOSING_WINDOW_SECONDS
        ):
            return index - 1
    return None


def _links_forward(word):
    token = word["word"]
    key = token.casefold().strip(COMPARISON_PUNCTUATION)
    return (key in KEEP_WITH_NEXT or key.isdecimal()) and not token.endswith((",", ".", ":", "?", "!"))


BRAND_NAMES = {"instagram": "Instagram", "facebook": "Facebook", "whatsapp": "WhatsApp"}


def _chunks(words, highlights, duration, closing):
    """Lay out compound concepts as a unit without advancing the spoken timing."""
    tokens = [word["word"].strip(COMPARISON_PUNCTUATION).casefold() for word in words]
    concepts = [concept.split() for concept in CAPTION_CONCEPTS]
    lead = TEXT_LEAD_SECONDS
    for group in phrases(words):
        start = group.start
        for index in group:
            if index < start:
                continue
            match = next((parts for parts in concepts
                          if tokens[index:min(group.stop, index + len(parts))] == parts), None)
            if match and (closing is None or index + len(match) <= closing):
                if index > start:
                    lead = yield from _phrase_chunks(words, highlights, duration, closing, range(start, index), lead)
                start = index + len(match)
                yield range(index, start)
                _, _, lead = _caption_timing(words, duration, start, lead)
        if start < group.stop:
            lead = yield from _phrase_chunks(words, highlights, duration, closing, range(start, group.stop), lead)


def _caption_timing(words, duration, stop, lead):
    """Share the settled reading window and handoff between planning and drawing."""
    entrance = max(lead, 1 / FRAMES_PER_SECOND)
    settled = float(words[stop - 1]["start"]) + entrance - lead
    if stop == len(words):
        return entrance, duration + lead, 0
    next_word = float(words[stop]["start"])
    next_lead = min(TEXT_LEAD_SECONDS, next_word - (settled + MIN_DRAWN_SECONDS))
    return entrance, next_word - next_lead + lead, next_lead


def _phrase_chunks(words, highlights, duration, closing, group, lead):
    """A delayed entrance can change the best continuation at the same word."""
    @cache
    def best(start, incoming):
        if start == group.stop:
            return (0, 0, 0, 0, 0), None, None
        limit = min(group.stop, start + MAX_STACK_WORDS)
        if start in highlights:
            limit = min(limit, start + 2)
        elif start + 1 in highlights:
            limit = min(limit, start + 3)
        options = []
        for stop in range(start + 1, limit + 1):
            if closing is not None and start <= closing < stop and (start != closing or stop != closing + 2):
                continue
            entrance, end, outgoing = _caption_timing(words, duration, stop, incoming)
            available = end - words[stop - 1]["start"] - entrance
            label = " ".join(word["word"] for word in words[start:stop])
            deficit = round(max(0, minimum_reading_seconds(label) - available) * FRAMES_PER_SECOND)
            short, broken_links, orphans, missing, stacks = best(stop, outgoing)[0]
            short += round(max(0, MIN_DRAWN_SECONDS - available) * FRAMES_PER_SECOND)
            broken = stop < group.stop and _links_forward(words[stop - 1])
            cost = (short, broken_links + int(broken), orphans + int(stop - start == 1), missing + deficit, stacks + 1)
            options.append((cost, stop, outgoing))
        return min(options)

    start = group.start
    while start < group.stop:
        _, stop, lead = best(start, lead)
        yield range(start, stop)
        start = stop
    return lead


def _mixed_caption(specs, width, phrase):
    """Keep the phrase on one screen and break longer lines at a natural boundary."""
    if phrase in CAPTION_CONCEPTS and any(item.color == YELLOW for item in specs):
        for item in specs:
            item.color = YELLOW
    candidates = [index for index in range(1, len(specs))
                  if specs[index - 1].text.casefold().strip(COMPARISON_PUNCTUATION) not in KEEP_WITH_NEXT]
    rows = [specs]
    if candidates and len(phrase) > 13:
        lengths = [len(item.text) for item in specs]
        split = min(candidates, key=lambda index: abs(sum(lengths[:index]) - sum(lengths[index:])))
        rows = [specs[:split], specs[split:]]
    return build_mixed_title(rows, width)


def _captions(words, duration, events, scenes=(), title_end=MAX_TITLE_SECONDS, colored=(), *, mixed=False):
    spoken = Transcript(words).words
    highlights = {event["word_index"]: event for event in events if event["layer"] == "graphic"}
    accents = {event["word_index"] for event in events if event["kind"] == "emphasis"}
    closing = _closing_start(spoken, highlights, duration, title_end)
    if closing is not None and not any(group.start <= closing and closing + 1 < group.stop for group in phrases(words)):
        closing = None
    lead = TEXT_LEAD_SECONDS
    for number, group in enumerate(_chunks(words, highlights, duration, closing)):
        specs = []
        for index in group:
            word = spoken[index]
            color = YELLOW if index in accents or index in colored else WHITE
            if index in highlights and highlights[index]["kind"] == "cross":
                color = RED
            text = (
                word.text.strip(DISPLAY_TRIMMED_PUNCTUATION)
                if len(word.key) > 1 and word.text.isupper()
                else word.display_text()
            )
            text = text.replace("*", "")
            text = BRAND_NAMES.get(text.casefold(), text)
            magnitude = KEYWORD_SCALE if index in accents and group.start != closing else 1
            specs.append(WordSpec(text, word.start, color, magnitude))
        align = "right" if number % 2 else "left"
        phrase = " ".join(spec.text.casefold().strip(COMPARISON_PUNCTUATION) for spec in specs)
        focus = next((index for index in group if index in accents and len(spoken[index].key) > 2
                      and spoken[index].key not in BRAND_NAMES), None)
        if mixed and phrase not in ENUMERATED_CONCEPTS:
            placed = _mixed_caption(specs, TITLE_WIDTH if group.start == closing else MAX_STACK_WIDTH, phrase)
        elif group.start == closing:
            lines = [TitleLine("serif", specs[:1]), TitleLine("heavy", specs[1:])]
            placed = build_title(lines, TITLE_WIDTH, heavy_max_size=HEAVY_MAX, serif_size=SERIF_MAX)
        elif phrase in ENUMERATED_CONCEPTS:
            items = [WordSpec(spec.text.upper(), spec.start, WHITE if index == 2 else YELLOW)
                     for index, spec in enumerate(specs)]
            lines = [TitleLine("heavy", row) for row in (items[:1], items[1:2], items[2:])]
            placed = build_title(lines, MAX_STACK_WIDTH, heavy_max_size=HEAVY_MAX)
            placed[0].accent_until = placed[1].start - lead
            placed[1].accent_until = placed[3].start - lead
        elif focus is not None and duration >= MIN_LINT_SECONDS:
            # Fit the focal line independently so wrapping never shrinks the whole caption.
            position = focus - group.start
            if phrase in CAPTION_CONCEPTS:
                lines = [TitleLine("heavy", [WordSpec(spec.text.upper(), spec.start, YELLOW)]) for spec in specs]
                if len(lines) > 2:
                    lines = [TitleLine("heavy", [line.words[0] for line in lines[:2]]),
                             TitleLine("heavy", [line.words[0] for line in lines[2:]])]
            else:
                key = specs[position]
                lines = [TitleLine("grotesk", specs[:position]),
                         TitleLine("heavy", [WordSpec(key.text.upper(), key.start, key.color)]),
                         TitleLine("grotesk", specs[position+1:])]
                lines = [line for line in lines if line.words]
            for line in lines:
                if line.kind == "grotesk":
                    for spec in line.words:
                        spec.scale = 1
                    line.size = fit_size([" ".join(spec.text for spec in line.words)], GROTESK, MAX_STACK_WIDTH, 78)
            placed = build_title(lines, MAX_STACK_WIDTH, heavy_max_size=156, fit_each_heavy_line=True)
        else:
            split = 1 if group.start + 1 in highlights else 2
            if len(specs) > 2 and _links_forward(words[group.start + split - 1]):
                choices = [index for index in range(1, len(specs))
                           if not _links_forward(words[group.start + index - 1])]
                if choices:
                    split = min(choices, key=lambda index: abs(index - split))
            rows = [specs[:split], specs[split:]] if len(specs) > 2 else [specs]
            width = MAX_STACK_WIDTH / max(spec.scale for spec in specs)
            size = fit_size([" ".join(word.text for word in row) for row in rows], GROTESK, width, MAX_STACK_SIZE)
            placed = build_stack(rows, size=size, align=align, line_advance_em=1.0, entrances=("from_below", "fade"))
        entrance, end, next_lead = _caption_timing(words, duration, group.stop, lead)
        block = StageCaption(placed, (0, 0), end, exit_style="cut", lead_seconds=lead, entrance_seconds=entrance)
        lead = next_lead
        if group.start == closing:
            block.end = duration + block.lead_seconds
            pin(block, top=SAFE_TOP + TITLE_INSET, center_x=UPPER_CENTER_X)
            baseline = block_box(block)[3]
        else:
            side = {align: (SAFE_LEFT + 30 if align == "left" else SAFE_RIGHT - 30)}
            pin(block, bottom=CAPTION_BASE, **side)
            baseline = CAPTION_BASE
            block.intervals = tuple((scene.start, scene.end) for scene in scenes if isinstance(scene, SplitStage))
            if block.intervals:
                left, top, right, _ = block_box(block)
                block.offset = (round(UPPER_CENTER_X - (left + right) / 2), round(SAFE_TOP + TITLE_INSET - top))
        yield block
        for index, word in zip(group, placed):
            if index in highlights and word.weight != "heavy":
                event = highlights[index]
                yield Accent(
                    event,
                    min(event["end"], block.video_time_of(end)),
                    block.anchor[0] + word.center_x,
                    word.width,
                    word.color,
                    baseline,
                    block,
                )


def _step_through(phrase, words, angles, kept, peak, duration):
    """One closer framing per beat, each on its word, and back to the wide shot when the phrase ends.

    An accent of the next phrase that is already on its way (kept) wins over the steps it would share the shot with."""
    following = min((moment for moment in kept if moment > words[phrase.beats[0]]["start"]), default=duration)
    for number, beat in enumerate(phrase.beats, 1):
        moment = words[beat]["start"]
        if following - moment >= MIN_BEAT_SECONDS:
            angles[moment] = peak * number / len(phrase.beats)
    end = words[phrase.last]["end"]
    if following - end >= MIN_BEAT_SECONDS:
        angles[end] = 0.0


def _halfway(tight, pull, zoom):
    """The angle between the wide shot and the tight one, or the tight one again when the take leaves no room for it."""
    wide = 1 + zoom * pull
    close = 1 + zoom * tight
    if close / wide < MIN_SHOT_STEP ** 2:
        return tight
    return (sqrt(close * wide) - 1) / zoom


def _timeline(events, centers, duration, zoom, span, words=(), *, protected=False, dynamic=True, rests=(),
              manual_words=()):
    # Aim toward a close talking shot. Avoid magnifying a face that already fills the frame.
    push = min(MAX_PUSH, max(ZOOM_PULL, EYE_SPAN_SOURCE_PX / span - 1)) / DEFAULT_STRENGTH
    phrases_with_steps = repeated_phrases(words)
    angles = {0: 0.0}
    minimum_scales = {}
    pushes = 0
    explicit = set()
    filtered = False
    next_push = True
    for event in events:
        if event["layer"] != "camera":
            continue
        if event["word_index"] in manual_words:
            explicit.add(event["start"])
        elif any(rest.covers(event["start"], event["start"]) for rest in rests):
            filtered = True
            continue
        if not any(event["word_index"] in phrase for phrase in phrases_with_steps):
            # The director alternates before the rest filter. Rebase on the shots that survived.
            approaching = next_push if filtered else event["kind"] == "push"
            next_push = not approaching
            scale = push if approaching else ZOOM_PULL
            angle = event["strength"] * scale
            if approaching:
                # Every other approach stops halfway: only wide and tight become predictable.
                angle = _halfway(angle, event["strength"] * ZOOM_PULL, zoom) if pushes % 2 else angle
                pushes += 1
            if protected:
                # Leave enough room for the previous shot's drift before the next push.
                minimum = MIN_SHOT_STEP * (1 + ZOOM_DRIFT)
                if pushes % 2 == 0 and span * minimum * MIN_SHOT_STEP < CANVAS_WIDTH / 4:
                    minimum *= MIN_SHOT_STEP
                if approaching:
                    minimum_scales[event["start"]] = minimum
                else:
                    angle = 0
            angles[event["start"]] = angle
    kept = sorted(angles)
    for phrase in phrases_with_steps:
        # A close face takes smaller steps, but each one has to be noticeable.
        peak = min(MAX_PUSH, max(push * DEFAULT_STRENGTH, ZOOM_PULL * len(phrase.beats)))
        _step_through(phrase, words, angles, kept, peak, duration)
    if (dynamic and duration > OPENING_BEAT_SECONDS
            and not any(rest.covers(0, OPENING_BEAT_SECONDS) for rest in rests)
            and not any(0 < time <= OPENING_BEAT_SECONDS for time in angles)):
        # Open tight and release on a spoken beat. Do not duplicate an existing early cut.
        beat = next((word["start"] for word in words if .45 <= word["start"] <= OPENING_BEAT_SECONDS), .56)
        minimum_scales[0] = MIN_SHOT_STEP * (1 + ZOOM_DRIFT)
        angles[beat] = 0.
    if not dynamic:
        # Repeated phrases can also introduce steps, including one at time zero.
        angles = {0: 0., **{time: scale for time, scale in angles.items() if time > OPENING_BEAT_SECONDS}}
        minimum_scales.pop(0, None)
    # Explicit camera cues keep their time. Suppress automatic steps only inside a marked interval.
    angles = {time: angle for time, angle in angles.items()
              if time == 0 or time in explicit or not any(rest.covers(time, time) for rest in rests)}
    keyframes = []
    starts = sorted(angles)
    for moment, stop in zip(starts, [*starts[1:], duration]):
        point = tuple(centers[min(len(centers) - 1, round(moment * FRAMES_PER_SECOND))])
        if protected:
            # Keep the nearest edge when the speaker already leans out of frame.
            if point[0] < 2 * span:
                point = (0, point[1])
            elif point[0] > CANVAS_WIDTH - 2 * span:
                point = (CANVAS_WIDTH, point[1])
        drift = zoom * ZOOM_DRIFT / max(stop - moment, 1)
        scale = max(1 + zoom * angles[moment], minimum_scales.get(moment, 1))
        framing = Framing(scale, *point, source_point=point, push_per_second=drift)
        keyframes.append((moment, framing))
    return FramingTimeline(keyframes, rests=rests)


def _position_captions(blocks, scenes, centers, span):
    """Reserve the entire path of the face, artwork and concurrent captions."""
    faces = face_boxes(scenes, range(len(centers)), centers, span, scene_at)
    occupied, offsets = {}, {}
    for block in blocks:
        if isinstance(block, Accent):
            block.baseline += offsets.get(id(block.caption), 0)
            continue
        # SplitStage already reserves its own lane and moves the underline with it.
        if isinstance(block, StageCaption) and any(
                start < block.video_time_of(block.visible_until) and block.video_time_of(block.start) < end
                for start, end in block.intervals):
            continue
        box = block_box(block)
        if not box:
            continue
        frames = range(max(0, int(block.video_time_of(block.start) * FRAMES_PER_SECOND)),
                       min(len(centers), ceil(block.video_time_of(block.visible_until) * FRAMES_PER_SECOND)))
        obstacles = []
        for frame in frames:
            time = frame / FRAMES_PER_SECOND
            if frame in faces:
                obstacles.append(faces[frame])
            obstacles.extend(occupied.get(frame, ()))
            scene = scene_at(scenes, time)
            obstacles.extend(part.box for part in scene.layout_parts(time))
        shift = reading_shift(box, obstacles, TITLE_INSET)
        if shift is None:
            print(f"  · aviso: «{block.layout_label()}» a {frames.start / FRAMES_PER_SECOND:.2f} s "
                  "necesita reencuadre o un nuevo corte de línea para entrar en la franja de lectura.")
            shift = 0
        else:
            block.translate(0, shift)
        for frame in frames:
            occupied.setdefault(frame, []).append((box[0], box[1] + shift, box[2], box[3] + shift))
        offsets[id(block)] = shift


def _sounds(events, cuts, inserts, duration):
    """Keep the strongest spoken cues on their original beats, then consider insert entrances."""
    limit = max(1, ceil(duration / SECONDS_PER_ACCENT))
    effects = []

    def reserve(time, kind, level):
        if len(effects) < limit and 0 <= time < duration and all(
            round(abs(sound.time - time), 8) >= KINETIC_SOUND_GAP_SECONDS for sound in effects
        ):
            effects.append(peak_sound(time, kind, level))

    accents = [event for event in events if event["layer"] == "sfx"]
    for event in sorted(accents, key=lambda cue: (-cue["strength"], cue["start"])):
        level = SOUND_LEVEL_MEDIUM if event["strength"] >= MEDIUM_ACCENT_STRENGTH else SOUND_LEVEL_SUBTLE
        reserve(event["start"], event["kind"], level)
    for insert in inserts:
        reserve(insert["start"], "pop", SOUND_LEVEL_SUBTLE)
    # A routine cut need not sound. Use a single cut only if no other gesture was available.
    if not effects:
        for time in cuts:
            reserve(time, "click", SOUND_LEVEL_SUBTLE)
            if effects:
                break
    return sorted(effects, key=lambda sound: sound.time)


def _comment(job, words, scenes, centers, span, duration):
    """The answered comment over the first sentences, and when the hook title can enter."""
    text = read_comment(job)
    if text is None:
        return [], 0
    end = comment_end(words, duration)
    if duration - end < MIN_TITLE_SECONDS:
        raise ValueError(explained(
            f"el comentario termina a los {end:.1f} s y el corte dura {duration:.1f} s",
            "el título del gancho entra después del comentario y no se llegaría a leer",
            f"usá un corte de {end + MIN_TITLE_SECONDS:.1f} s o más, o sacá comment"))
    comment = ScreenComment(text, end)
    frames = range(min(len(centers), ceil(end * FRAMES_PER_SECOND)))
    comment.check_faces(face_boxes(scenes, frames, centers, span, scene_at))
    return [comment], end


def _series_counter(job, scenes, centers, span, duration):
    """The day of the series, on the side the face leaves free for the whole piece."""
    counter = read_series_counter(job)
    if counter is None:
        return []
    block = SeriesCounter(counter, duration)
    block.keep_off(face_boxes(scenes, range(len(centers)), centers, span, scene_at))
    return [block]


def build_job_plan(job, words, events, duration, cuts, centers, span, folder):
    """Use one set of times for the image, the stack and the mix."""
    faces = project_fonts(job["output"], job["input"])
    with use_brand_fonts(faces):
        preferences = project_preferences(job["output"])
        identity = preferences.identity
        if preferences.music == "off":
            job = {**job, "music": None}
        plan = _build(apply_identity(job, identity), words, events, duration, cuts, centers, span, folder,
                      protected=bool(identity), dynamic=preferences.dynamic, rests=preferences.rests,
                      mixed=preferences.mixed_captions and "serif" in faces)
        apply_backdrop(plan, preferences)
        if identity:
            plan.baseline = Direction.measure(plan)
        return plan


def _build(job, words, events, duration, cuts, centers, span, folder, *, protected, dynamic, mixed, rests):
    zoom = render_preferences(job).get("zoom", 1.0)
    level = job.get("music_level_db", MUSIC_DEFAULT_LEVEL_DB)
    validate_preferences({"music_level_db": level, "zoom": zoom})
    manual_words = {cue["word_index"] for cue in job["editorial"].get("cues", []) if not cue.get("automatic")}
    opening = dynamic and not any(rest.covers(0, OPENING_BEAT_SECONDS) for rest in rests)
    timeline = _timeline(events, centers, duration, zoom, span, words, protected=protected, dynamic=dynamic,
                         rests=rests, manual_words=manual_words)
    scenes, icons = build_scenes(job, timeline, duration, folder, centers)
    if dynamic:
        from auto_inserts import InsertScene
        for scene in scenes:
            if isinstance(scene, InsertScene):
                scene.punch = True
    comment, title_start = _comment(job, words, scenes, centers, span, duration)
    title = _title(job["hook"], duration, title_start, mixed=mixed)
    title_end = title_start + MAX_TITLE_SECONDS
    compose_explanation(scenes, words, title_end + TEXT_LEAD_SECONDS, job.get("composition", "full"))
    if render_preferences(job).get("identity") == "pixel":
        from pixel_direction import direct
        sounds = direct(job, words, events, scenes, icons, duration, title_end + TEXT_LEAD_SECONDS,
                        SECONDS_PER_ACCENT)
    else:
        sounds = _sounds(events, cuts, job.get("b_roll", []), duration)
    # Preserve authored audio cues when an editor simplifies the automatic plan.
    manual_times = {event["start"] for event in events
                    if event["layer"] == "sfx" and event["word_index"] in manual_words}
    for sound in sounds:
        if sound.time in manual_times:
            sound.manual = True
    # Only routine clicks can be removed. A manual gesture or a pixel motif always stays.
    sounds = [sound for sound in sounds if sound.manual or sound.kind != "click"
              or sound.level != SOUND_LEVEL_SUBTLE or hasattr(sound, "motif")
              or not any(rest.redundant_click == sound.time for rest in rests)]
    accents = {event["word_index"] for event in events if event["kind"] == "emphasis"}
    in_color = sum(word.color != WHITE for word in title.words)
    colored = keywords(words, accents, job["editorial"].get("cues", []), duration, in_color)
    blocks = [title, *_captions(words, duration, events, scenes, title_end, colored, mixed=mixed)]
    _position_captions(blocks, scenes, centers, span)
    plan = ReelPlan(
        video_path=job["input"],
        output_path=job["output"],
        transcript_path=job.get("words"),
        opening_text=title.layout_label(),
        scenes=scenes,
        text_blocks=[*blocks, *icons, *comment, *_series_counter(job, scenes, centers, span, duration)],
        framing_timeline=timeline,
        pixelates=pixelates_for(scenes, icons, [*cuts, *timeline.cut_times()], words, duration, rests),
        eye_tracking_start=(0, tuple(centers[0])),
        eye_span_px=span,
        defocus_intro=False,
        sound_events=sounds,
        duck_effects=True,
        music_path=job.get("music"),
        music_level_db=level,
        premium=job.get("premium") is True,
    )
    stabilize_icons(plan, centers, cuts)
    if (opening and duration > OPENING_BEAT_SECONDS
            and not any(0 < time <= OPENING_BEAT_SECONDS for time in transition_times(plan))):
        # An insert can hide the camera cut. Carry its beat over the composed frame.
        beat = next((time for time in timeline.cut_times() if 0 < time <= OPENING_BEAT_SECONDS), None)
        if beat is not None and not any(rest.covers(beat, beat) for rest in rests):
            plan.pixelates.insert(0, Pixelate(beat))
    return plan
