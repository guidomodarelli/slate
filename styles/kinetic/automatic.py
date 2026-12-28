"""Render an autonomous editing job with the native kinetic engine."""

import json
from pathlib import Path
import subprocess
import tempfile
import sys

import kinetic_paths  # noqa: F401
from auto_eyes import MissingSubject, measure_eyes
from reel_contracts import CUTS_MANIFEST_SUFFIX, EYES_SUFFIX, LAYOUT_SUFFIX, SOUND_SUFFIX, WORDS_SUFFIX
from console_ui import Console
from editorial.audio import has_audio
from editorial.plan import build_plan
from auto_plan import build_job_plan
from blender_stage import prepare_automatic_shots
from constants import FRAMES_PER_SECOND
from render import render
from screen_comment import read_comment
from series_counter import read_series_counter
from tracking import write_eye_track
from transcript import CutList
from video_io import probe_duration

EXIT_INVALID = 2
EXIT_UNSUITABLE = 3
SIDECARS = (CUTS_MANIFEST_SUFFIX, EYES_SUFFIX, LAYOUT_SUFFIX, SOUND_SUFFIX, WORDS_SUFFIX)


def refuse_existing(output):
    """A new version never replaces the video or the records of another one."""
    for target in [output, *(output.with_suffix(suffix) for suffix in SIDECARS)]:
        if target.exists() or target.is_symlink():
            raise ValueError(f"Ya existe «{target}». Elegí una nueva versión en output.")


def read_job(path):
    job = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(job, dict) or job.get("format", "vertical") != "vertical":
        raise ValueError("El estilo kinético necesita un trabajo de formato vertical.")
    for key in ("input", "output", "words"):
        if not isinstance(job.get(key), str) or not job[key]:
            raise ValueError(f"Indicá la ruta del archivo en {key}.")
    lines = job.get("hook")
    if (
        not isinstance(lines, list)
        or not 1 <= len(lines) <= 2
        or not all(isinstance(line, str) and line.replace("*", "").strip() for line in lines)
    ):
        raise ValueError("Indicá una o dos líneas de texto en hook.")
    if not isinstance(job.get("editorial"), dict):
        raise ValueError("Indicá un objeto con la dirección en editorial.")
    read_series_counter(job)
    read_comment(job)
    refuse_existing(Path(job["output"]))
    words = json.loads(Path(job["words"]).read_text(encoding="utf-8"))
    if words == []:
        raise MissingSubject("La edición kinética necesita voz. Para una pieza sin diálogo usá el estilo ekia.")
    if not has_audio(job["input"]):
        raise MissingSubject("El corte kinético necesita una pista de voz. Usá el estilo ekia para un video mudo.")
    duration = probe_duration(job["input"])
    cuts = CutList.load_for(job["input"]).boundaries
    events = build_plan(words, duration, job)
    return job, words, duration, cuts, events


def run_reporting(console, work):
    """Run the work of a command and turn what can go wrong into one clear line and its exit code."""
    try:
        work()
    except MissingSubject as error:
        console.summary("warn", str(error))
        return EXIT_UNSUITABLE
    except (OSError, ValueError) as error:
        console.summary("error", f"Revisá el trabajo kinético. {error}")
        return EXIT_INVALID
    except (RuntimeError, subprocess.CalledProcessError) as error:
        console.summary("error", f"No se completó la edición kinética. {error}")
        return 1
    return 0


def edit(console, arguments):
    if len(arguments) != 1:
        raise ValueError("Usá automatic.py con un archivo trabajo.json.")
    job, words, duration, cuts, events = read_job(Path(arguments[0]))
    output = Path(job["output"])
    output.parent.mkdir(parents=True, exist_ok=True)
    console.step(1, 3, "Seguimiento del rostro")
    with console.spinner("Midiendo la posición de los ojos") as spinner:
        centers, span = measure_eyes(job["input"], duration, cuts, progress=spinner.update)
    console.status("ok", f"{len(centers)} cuadros")
    console.step(2, 3, "Dirección de la escena")
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        with console.spinner("Acomodando textos, planos y acentos"):
            plan = build_job_plan(job, words, events, duration, cuts, centers, span, Path(folder))
            prepare_automatic_shots(plan)
            # Keep the destination free so the same job can resume after a blocked preflight.
            eyes = Path(folder) / output.with_suffix(EYES_SUFFIX).name
            plan.eye_track_path = str(eyes)
            write_eye_track(plan.eye_track_path, centers, FRAMES_PER_SECOND, "Punto entre los ojos medido con YuNet.")
        console.status("ok", f"{len(words)} palabras")
        console.step(3, 3, "Render kinético")
        render(plan, proofs=job.get("visual_reviews", ()))
        with output.with_suffix(EYES_SUFFIX).open("xb") as target:
            target.write(eyes.read_bytes())
    output.with_suffix(WORDS_SUFFIX).write_text(json.dumps(words, ensure_ascii=False, indent=1), encoding="utf-8")
    console.summary("ok", "Edición kinética renderizada", [str(output)])


def main(arguments):
    console = Console()
    console.header("Edición kinética", "", "Dirección automática")
    return run_reporting(console, lambda: edit(console, arguments))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
