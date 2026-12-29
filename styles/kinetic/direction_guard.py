"""Check the effective plan at the shared entry to stills and video, before drawing or mixing."""
from collections import Counter
from dataclasses import dataclass
from math import ceil
from pathlib import Path

import hyperframes
from editorial.plan import render_preferences
from editorial_lint.concepts import Caption, concept_groups, emphasis_problem
from editorial_lint.constants import ENUMERATED_CONCEPTS, MIN_LINT_SECONDS, PULSE_SAMPLE_SECONDS
from editorial_lint.context import project_fields
from editorial_lint.direction import (direction_issues, opening_frames, opening_issue, reel_preferences,
                                      pulse_issue, zoom_directions)
from reel_contracts import SOUND_LEVEL_SUBTLE
from scenes import FRAME_TIME_EPSILON, GraphicCutaway, TalkingScene, scene_frames
from thresholds import MIN_GRAPHIC_SECONDS
from constants import FRAMES_PER_SECOND, PIXELATE_HALF_SECONDS


def project_preferences(output):
    return reel_preferences(project_fields(output))


def project_identity(output):
    return project_preferences(output).identity


def apply_identity(job, identity):
    if not identity:
        return job
    requested = render_preferences(job).get("identity", identity)
    if requested != identity:
        raise ValueError(f"El perfil pide identity={identity}. Revisá la dirección de la pieza.")
    return {**job, "editorial": {**job["editorial"], "identity": identity}}


def idea_transition(plan):
    """Resolve the automatic glitch before the first snapshot and after every change."""
    if plan.idea_glitch:
        for scene in plan.scenes:
            if not isinstance(scene, GraphicCutaway) or scene.start <= 0:
                continue
            if not any(abs(event.time - scene.start) <= 1 / FRAMES_PER_SECOND for event in plan.sound_events):
                continue
            if all(
                abs(effect.peak_time - scene.start) > PIXELATE_HALF_SECONDS + 2 / FRAMES_PER_SECOND
                for effect in plan.pixelates
            ):
                return scene.start
    return None


def transition_times(plan):
    times = [effect.peak_time for effect in plan.pixelates]
    glitch = idea_transition(plan)
    if glitch is not None:
        times.append(glitch)
    times.extend(moment for scene in plan.scenes if isinstance(scene, TalkingScene)
                 for moment in scene.timeline.cut_times() if scene.start <= moment < scene.end)
    # Two adjacent Blender takes already form a cut. Do not require an artificial
    # flash, zoom or pixelation to count a real change of shot.
    times.extend(current.start for previous, current in zip(plan.scenes, plan.scenes[1:])
                 if hasattr(previous, "blender_shot") and hasattr(current, "blender_shot")
                 and previous.blender_shot != current.blender_shot
                 and abs(previous.end - current.start) < FRAME_TIME_EPSILON)
    return sorted(set(times))


@dataclass(frozen=True)
class Direction:
    """Snapshot values, never mutable references to the plan being customized."""
    sounds: int
    pixel_sounds: int
    accents: int
    angles: int
    stages: int
    music: Path | None
    cues: tuple

    @classmethod
    def measure(cls, plan):
        from pixel_stage import PixelStageScene
        from pixel_audio import PixelSound
        duration = max((scene.end for scene in plan.scenes), default=0)
        audible = [sound for sound in plan.sound_events if 0 <= sound.time < duration]
        return cls(len(audible), sum(isinstance(sound, PixelSound) for sound in audible),
                   sum(sound.level != SOUND_LEVEL_SUBTLE for sound in audible),
                   sum(0 < time < duration for time in transition_times(plan)),
                   sum(isinstance(shot, PixelStageScene) or hasattr(shot, "blender_shot")
                       for shot in (getattr(scene, "scene", scene) for scene in plan.scenes)),
                   Path(plan.music_path).resolve() if plan.music_path else None,
                   tuple((sound.time, sound.kind, sound.level, sound.manual) for sound in audible))

    def losses(self, current, rests=()):
        removed = Counter(self.cues) - Counter(current.cues)
        approved = 0
        for (time, kind, level, manual), count in removed.items():
            if manual:
                yield f"Falta la señal manual «{kind}» en {time:.3f} s. Confirmá el cambio con quien la marcó."
            elif kind == "click" and level == SOUND_LEVEL_SUBTLE and any(
                    rest.redundant_click == time for rest in rests):
                approved += 1
            elif rests:
                yield f"Falta «{kind}» en {time:.3f} s fuera de una sustracción autorizada."
        if self.music and self.music != current.music:
            yield "Conservá la música elegida en la dirección de Kinetic."
        for key, label in (("sounds", "efectos de sonido"), ("pixel_sounds", "sonidos pixel"),
                           ("accents", "acentos sonoros"),
                           ("angles", "transiciones"), ("stages", "escenas animadas")):
            before, after = getattr(self, key), getattr(current, key)
            if key == "sounds":
                before -= approved
            if after < before:
                yield f"Se redujeron los recursos de Kinetic ({label}, de {int(before)} a {int(after)})."


def apply_backdrop(plan, preferences):
    """Apply the destination preference even to pixel scenes added after direction."""
    from pixel_stage import PixelStageScene
    for entry in plan.scenes:
        scene = getattr(entry, "scene", entry)
        if isinstance(scene, PixelStageScene):
            scene.use_footage = preferences.footage


def _planned_captions(blocks):
    """Use video time for both the entrance and exit, including a word block's lead."""
    from text_layers import WordBlock, is_accent
    for block in blocks:
        if not isinstance(block, WordBlock):
            continue
        stop = ceil(block.video_time_of(block.visible_until) * FRAMES_PER_SECOND - FRAME_TIME_EPSILON)
        for word in block.words:
            start = max(0, ceil(block.video_time_of(word.start) * FRAMES_PER_SECOND - FRAME_TIME_EPSILON))
            yield Caption(word.text, range(start, stop), is_accent(word.color), word.weight)


def _planned_graphics(plan):
    for entry in (*plan.scenes, *plan.text_blocks):
        scene = getattr(entry, "scene", entry)
        if hasattr(scene, "blender_shot"):
            yield scene, scene_frames(scene)


def short_shot_issues(plan):
    """Warn on an impossible reading time even before the first Blender frame exists."""
    for scene, frames in _planned_graphics(plan):
        duration = len(frames) / FRAMES_PER_SECOND
        if duration < MIN_GRAPHIC_SECONDS:
            yield {"code": "graphics.short-shot", "time": frames.start / FRAMES_PER_SECOND,
                   "advice": f"El plano «{scene.layout_scene}» dura {duration:.2f} s. "
                             f"Reservá al menos {MIN_GRAPHIC_SECONDS:g} s para entender el gesto. "
                             "Si la frase siguiente cambia el sentido, adelantá la entrada."}


def planned_labels(plan):
    """Use named artwork and timed words without reading any image files."""
    for caption in _planned_captions(plan.text_blocks):
        yield caption.label, caption.frames
    for scene, frames in _planned_graphics(plan):
        yield scene.label, frames


def _list_problems(blocks):
    """Check the effective plan, including any caption the editor added after planning."""
    captions = _planned_captions(blocks)
    for concept, group in concept_groups(captions, FRAMES_PER_SECOND, ENUMERATED_CONCEPTS):
        problem = emphasis_problem(concept, group, FRAMES_PER_SECOND)
        if problem:
            yield problem + " Dale color, mayúsculas, peso y una entrada propia a cada dato."


def _opening_tracks(scenes):
    """Check the acting object before requesting a transition that could hide it."""
    for scene in scenes:
        if scene.start > 0 or not hasattr(scene, "blender_shot"):
            continue
        tracks = {}
        for frame in opening_frames(FRAMES_PER_SECOND):
            time = frame / FRAMES_PER_SECOND
            if time >= scene.end:
                break
            for part in scene.layout_parts(time):
                if part.look is None:
                    tracks.setdefault(part.id, []).append(tuple(part.box))
        yield from tracks.values()


def check_direction(plan):
    if plan.silent_text:
        return
    from auto_inserts import InsertScene
    issues = []
    preferences = project_preferences(plan.output_path)
    apply_backdrop(plan, preferences)
    duration = max((scene.end for scene in plan.scenes), default=0)
    if preferences.recurring_presenter and not any(
            isinstance(scene, TalkingScene) and scene.start <= 0 < scene.end for scene in plan.scenes):
        issues.append("Abrí con el hablante a cámara. Para voz en off usá presentador: auto en la pieza.")
    if preferences.dynamic:
        issue = opening_issue(duration, transition_times(plan), _opening_tracks(plan.scenes), preferences.rests)
        if issue:
            issues.append(issue)
    if plan.music_path and preferences.music == "off":
        issues.append("La pieza pide omitir la música añadida.")
    if plan.music_path and duration >= MIN_LINT_SECONDS and preferences.music == "energetic":
        from sound import decode_audio, opening_pulse
        samples = decode_audio(plan.music_path, "Kinetic", seconds=min(duration, PULSE_SAMPLE_SECONDS))
        issue = pulse_issue(opening_pulse(samples))
        if issue:
            issues.append(issue)
    if not preferences.identity:
        if issues:
            raise ValueError("Revisá el ritmo de la pieza. " + " ".join(issues))
        return
    if duration >= MIN_LINT_SECONDS:
        issues.extend(_list_problems(plan.text_blocks))
    if not hyperframes.available():
        issues.append("HyperFrames está desactivado o falta una dependencia. Revisá EKIA_HYPERFRAMES y el kit local.")
    cutaways = any(isinstance(scene, GraphicCutaway) for scene in plan.scenes)
    if cutaways and not plan.speaker_window:
        issues.append("Dejá que Kinetic ubique el retrato cuando haya espacio.")
    if cutaways and not plan.idea_glitch:
        issues.append("Conservá la transición automática de la primera idea.")
    if plan.baseline is None:
        issues.append("Partí de build_job_plan para comparar los ajustes con la dirección de Kinetic.")
    else:
        issues.extend(plan.baseline.losses(Direction.measure(plan), preferences.rests))
    graphics = (getattr(scene, "scene", scene) for scene in plan.scenes)
    stills = sum(scene.end - scene.start for scene in graphics if isinstance(scene, InsertScene) and scene.still)
    talking = [scene for scene in plan.scenes if isinstance(scene, TalkingScene)]
    widths = [scene.timeline.at(frame / FRAMES_PER_SECOND)[1] for scene in talking
              for frame in scene_frames(scene)]
    issues.extend(direction_issues(duration, stills, sum(scene.end - scene.start for scene in talking),
                                   zoom_directions(widths), transition_times(plan),
                                   [sound.time for sound in plan.sound_events], preferences.rests))
    if issues:
        raise ValueError("Revisá la dirección kinética antes de renderizar. " + " ".join(issues))
