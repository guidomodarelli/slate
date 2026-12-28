"""Produce anonymous review copies from Kinetic's source layers, preserving the original job."""
from copy import copy
from functools import partial
import os
from tempfile import TemporaryDirectory

import kinetic_paths
import segments
from frame_composer import paint, segment_job, source_of
from layout_record import KIND_TEXT, element_identity
from visual_narrative.media import proof_path
from visual_narrative.plan import AUTONOMY, COMPLETE, DIAGNOSTIC, clean, text_inventory, text_visible

PROOF_ARGUMENTS = ["-vf", "scale=432:768:flags=area", "-c:v", "libx264", "-preset", "veryfast",
                   "-crf", "16", "-pix_fmt", "yuv420p"]


def review_layers(plan, story, mode, replacements=None):
    """Select complete blocks by function. Baked lettering needs a matching clean source for the shot."""
    if mode not in (AUTONOMY, DIAGNOSTIC) or not story:
        raise ValueError("Cada prueba muda necesita una historia y una modalidad de revisión.")
    inventory = text_inventory(story)
    filtered = copy(plan)
    filtered.text_blocks = []
    matched = set()
    for index, block in enumerate(plan.text_blocks, 1):
        key, kind, label, _ = element_identity(block, index)
        if key not in inventory:
            if kind == KIND_TEXT:
                raise ValueError(f"Clasificá el bloque {key} del montaje antes de generar la prueba.")
            filtered.text_blocks.append(block)
            continue
        entry = inventory[key]
        if kind == KIND_TEXT and clean(label) != clean(entry["value"]):
            raise ValueError(f"El texto de {key} cambió. Actualizá el plan de esta versión.")
        matched.add(key)
        if text_visible(entry, mode):
            filtered.text_blocks.append(block)

    replacements = replacements or {}
    filtered.scenes = list(plan.scenes)
    for shot in story:
        baked = [item for item in shot["text"] if item["id"] not in matched and text_visible(item, COMPLETE)
                 and not text_visible(item, mode) and item["source"] != "subtitulo"]
        if not baked:
            continue
        slug = shot["id"]
        # Never erase a word by blurring, cropping or painting over an object.
        replacement = replacements.get(slug)
        indexes = [index for index, scene in enumerate(plan.scenes)
                   if (scene.start, scene.end) == (shot["at"], shot["until"])]
        if (replacement is None or len(indexes) != 1 or
                (replacement.start, replacement.end) != (shot["at"], shot["until"])):
            raise ValueError(f"{slug} · prepará la misma toma desde sus capas originales para {mode}.")
        filtered.scenes[indexes[0]] = replacement
    return filtered


def render_proof(plan, frame_count, eyes, workers, mode):
    """Reuse the segment cache and publish only a complete silent stream with no identifying metadata."""
    output = proof_path(plan.output_path, mode)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as folder:
        temporary = os.path.join(folder, "corte.mp4")
        segments.render(partial(segment_job, plan, eyes), paint, source_of(plan.video_path), frame_count,
                        audio_inputs=[], audio_args=["-map_metadata", "-1", "-an", "-sn"], output=temporary,
                        device_args=[], video_args=PROOF_ARGUMENTS, workers=workers,
                        code=[kinetic_paths.ENGINE_FOLDER, kinetic_paths.VERIFICATION_FOLDER])
        os.replace(temporary, output)
    return output
