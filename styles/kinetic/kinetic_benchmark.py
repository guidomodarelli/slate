"""Mide cuánto tarda el motor kinético con la toma de prueba del kit (tools/render_benchmark.py): la primera vez, al
repetir y al corregir una palabra. No lee ni escribe ningún proyecto.

  python styles/kinetic/kinetic_benchmark.py [--seconds 30]
"""
import argparse
import sys

import numpy as np
from PIL import Image, ImageDraw

import kinetic_paths  # noqa: F401  (adds the kit's tools/)
import render_benchmark
from constants import FRAMES_PER_SECOND

EYES = (540, 780)
CARD_SECONDS = (6.0, 8.4)


def _render_kinetic(take, words, output):
    from auto_plan import build_job_plan
    from editorial.plan import build_plan
    from render import render
    from tracking import write_eye_track
    from video_io import probe_duration
    duration = probe_duration(str(take))
    card = output.with_name("card.png")
    picture = Image.new("RGB", (900, 700), (240, 240, 235))
    ImageDraw.Draw(picture).rectangle([80, 80, 820, 620], fill=(40, 120, 200))
    picture.save(card)
    start, end = CARD_SECONDS
    job = {"input": str(take), "output": str(output), "words": str(take.with_suffix(".words.json")), "format": "vertical",
           "hook": ["No sos", "desorganizado."], "b_roll": [{"start": start, "end": end, "path": str(card)}],
           "inserts": [{"id": "card", "start": start, "end": end, "family": "card"}],
           "editorial": {"zoom": 1.0, "gap": 1.5, "cues": [
               {"word_index": index, "intent": "warning" if index % 2 else "action"}
               for index in range(3, len(words), 7)]}}
    centers = np.tile(np.float32(EYES), (int(duration * FRAMES_PER_SECOND), 1))
    plan = build_job_plan(job, words, build_plan(words, duration, job), duration, [], centers, 180, output.parent)
    plan.eye_track_path = str(output.with_suffix(".eyes.json"))
    write_eye_track(plan.eye_track_path, centers, FRAMES_PER_SECOND, "prueba")
    render(plan)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seconds", type=int, default=12, help="desde 10: el plan de prueba muestra una tarjeta a los 6 s")
    seconds = parser.parse_args().seconds
    if seconds < 10:
        parser.error("la toma de prueba dura 10 s o más.")
    render_benchmark.report("Kinético", render_benchmark.measure(_render_kinetic, seconds), seconds)


if __name__ == "__main__":
    main()
