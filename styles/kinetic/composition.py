"""Choose the speaker layout before positioning captions, then check the rendered ink."""

from constants import CANVAS_WIDTH, FRAMES_PER_SECOND
from face_avoidance import face_boxes, ink_boxes
from layout_checks import cropped_face_spans
from scenes import scene_frames
from split_stage import SplitStage

CAPTION_STAGE_TOP = 510
MIN_EXPLANATION_SECONDS = 1.5
COMPARISON_WORDS = frozenset("antes después versus frente primero segundo tercero paso pasos comparar comparación".split())
LAYOUTS = ("auto", "full", "split")


def compose_explanation(scenes, words, hook_end, mode):
    """Give one explanation the split layout, keeping hooks and the final result separate."""
    from auto_inserts import InsertScene
    if mode not in LAYOUTS:
        raise ValueError("Usá auto, full o split en composition.")
    for index, scene in enumerate(scenes):
        if not isinstance(scene, InsertScene) or scene.start < hook_end:
            continue
        if mode == "full":
            return
        if mode == "auto":
            if scene.end - scene.start < MIN_EXPLANATION_SECONDS:
                continue
            tokens = {word["word"].casefold().strip(".,:;¿?¡!") for word in words
                      if scene.start <= word["start"] < scene.end}
            if len(scene.states) < 2 and not tokens.intersection(COMPARISON_WORDS):
                continue
        scenes[index] = SplitStage(scene, graphic_top=CAPTION_STAGE_TOP)
        return


def _overlap(first, second):
    return (first[0] < second[2] and second[0] < first[2]
            and first[1] < second[3] and second[1] < first[3])


def check_split_layout(plan, frame_count, eye_track, scene_at):
    """Check framing throughout and reject real collisions in the explanation before mixing."""
    faces = face_boxes(plan.scenes, range(frame_count), eye_track, plan.eye_span_in_use, scene_at)
    for start, end in cropped_face_spans(faces, FRAMES_PER_SECOND, CANVAS_WIDTH):
        print(f"  · aviso: el rostro sale del borde lateral entre {start:.2f} y {end:.2f} s. "
              "Compará con la toma y ajustá el zoom o el anclaje antes de exportar.", flush=True)
    for scene in plan.scenes:
        if not isinstance(scene, SplitStage) and not getattr(scene, "check_artwork", False):
            continue
        frames = scene_frames(scene, frame_count)
        if not frames:
            continue
        artwork = {frame: [part.box for part in scene.layout_parts(frame / FRAMES_PER_SECOND)] for frame in frames}
        for frame in frames:
            if frame in faces and any(_overlap(faces[frame], box) for box in artwork[frame]):
                raise ValueError(f"El gráfico tapa la cara a {frame / FRAMES_PER_SECOND:.2f} s. Revisá el encuadre.")
        for block in plan.text_blocks:
            for frame, box in ink_boxes(block, frames).items():
                if frame in faces and _overlap(box, faces[frame]):
                    target = "el rostro"
                elif any(_overlap(box, part) for part in artwork[frame]):
                    target = "el gráfico"
                else:
                    continue
                label = block.layout_label
                raise ValueError(f"«{label() if callable(label) else label}» invade {target} a {frame / FRAMES_PER_SECOND:.2f} s. "
                                 "Ajustá el texto o el espacio reservado arriba antes de exportar.")
