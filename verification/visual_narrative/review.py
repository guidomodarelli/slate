"""Check the visual story and independent reading separately from the technical scores."""
import json
import os
import re
from pathlib import Path

from reel_contracts import versioned_reel, video_digest
from results import CheckResult, ERROR, INFO, OK, explained
from review_sheets import review_path
from thresholds import DIRECTOR_REVIEW_SUFFIX
from .media import archived_duration, check_media, diagnostic_note, proof_duration, proof_path
from .plan import (AUTONOMY, DURATION_TOLERANCE_SECONDS, check_dependency, check_layout_coverage, clean, delivered,
                   number, require, story_path, text_inventory, text_visible)
from .production import check_recording, read_record
from .rubric import MAX_ROUNDS, REMEDIES, ScoreDeficit, corrections, grade, timed

CHECK_NAME = "Narrativa visual"
INITIAL_READING = "primera-mirada.json"
OBSERVATIONS = ("observed", "aid", "decision", "utility", "load", "continuity")
EXPECTATIONS = ("hook", "story", "protagonist", "problem", "action", "result", "benefit", "context")
COMPLETE_REVIEW = ("comparison", "casual", "hook", "reading", "interest", "layers", "regression")


def _reviewed_scenes(observations, scenes):
    if not isinstance(observations, list) or len(observations) != len(scenes):
        raise ValueError("revisá la utilidad, carga, continuidad y dependencia de cada toma")
    seen = set()
    for observation, scene in zip(observations, scenes):
        slug = scene["id"]
        require(observation, ("id", *OBSERVATIONS), slug)
        if observation["id"] != slug or timed(observation, scene["until"], slug) < scene["at"]:
            raise ValueError(f"{slug} · identificá la toma y su segundo real")
        observed = clean(observation["observed"])
        if observed in seen or observed == clean(scene["action"]):
            raise ValueError(f"{slug} · describí la evidencia del MP4 en tus palabras")
        seen.add(observed)
        expected = {item["id"]: item["value"] for item in scene["text"] if delivered(item)}
        shown = observation.get("shown")
        if not isinstance(shown, dict):
            raise ValueError(f"{slug} · registrá en shown los textos leídos en el montaje completo")
        for key in sorted(expected.keys() | shown.keys()):
            if key not in expected or shown.get(key) != expected[key]:
                raise ValueError(f"{slug} · revisá el texto {key} del montaje completo contra el plan")
        level = check_dependency(observation, slug)
        if scene["essential"] and level == "media":
            require(observation, ("support",), slug + " · explicá qué queda a cargo de la voz")


def _validate_reading(first):
    require(first, ("reviewer", *EXPECTATIONS, "source_sha256"), "primera mirada")
    if not re.fullmatch(r"[0-9a-f]{64}", first["source_sha256"]):
        raise ValueError("Revisá la huella SHA-256 de la primera prueba.")
    duration = first.get("source_duration")
    if not number(duration) or duration <= 0:
        raise ValueError("Comprobá la duración de la copia de la primera mirada.")
    differences = first.get("uncertainties")
    if not isinstance(differences, list):
        raise ValueError("registrá las ambigüedades de la primera lectura, aunque la lista quede vacía")
    for finding in differences:
        require(finding, ("detail",), "primera lectura")
        timed(finding, duration, "ambigüedad inicial")


def capture_reading(video, reading, duration):
    """Seal the independent account before anyone shares the story, full movie or first-pass findings."""
    proof = proof_path(video, AUTONOMY)
    digest = video_digest(proof)
    if not isinstance(reading, dict) or reading.get("source_sha256", digest) != digest:
        raise ValueError("La lectura corresponde a otra prueba. Recuperá la versión que vio el revisor.")
    measured = proof_duration(proof)
    if not number(duration) or duration <= 0 or abs(measured - duration) > DURATION_TOLERANCE_SECONDS:
        raise ValueError("La duración indicada no corresponde a la copia de la primera mirada.")
    first = dict(reading, source_sha256=digest, source_duration=measured)
    _validate_reading(first)
    destination = proof.parent.parent / INITIAL_READING
    payload = json.dumps(first, ensure_ascii=False, indent=2, allow_nan=False)
    with destination.open("x", encoding="utf-8") as record:
        record.write(payload + "\n")
    return video_digest(destination)


def _first_reading(first, review, creator, reviewers, duration):
    _validate_reading(first)
    if (first["source_sha256"] == review["autonomy_sha256"]
            and abs(first["source_duration"] - duration) > DURATION_TOLERANCE_SECONDS):
        raise ValueError("La duración de la primera mirada difiere de la misma prueba de autonomía.")
    require(reviewers, ("editorial", "realization"), "responsables")
    if clean(creator) in {clean(name) for name in reviewers.values()} or first["reviewer"] != reviewers["editorial"]:
        raise ValueError("la primera lectura debe pertenecer al revisor editorial independiente del creador")
    if type(review.get("prior_knowledge")) is not bool:
        raise ValueError("Indicá si el equipo revisor ya conocía la pieza.")
    if review["prior_knowledge"]:
        require(review, ("limitation",), "declaración de conocimiento previo")
    if first["source_sha256"] != review["autonomy_sha256"]:
        if review["round"] == 1 or not review["findings"]:
            raise ValueError("la primera mirada corresponde a otra prueba. Conservá las correcciones y repetí la comparación")
        require(review, ("recheck",), "segunda mirada sobre la nueva prueba")


def assess(report, first, story, scenes, duration):
    """Score only a reviewed export with all required corrections resolved."""
    review = report.get("narrative")
    require(review, ("autonomy_sha256", *COMPLETE_REVIEW), "revisión del video completo")
    pending = corrections(review, {scene["id"]: scene for scene in scenes})
    state = "límite alcanzado, informá el bloqueo" if review["round"] == MAX_ROUNDS else "corregí y repetí el control"
    if pending:
        detail = " · ".join(f"{item['scene']} {item['at']:g} s → {item['owner']} · {item['problem']}. "
                            f"{item['impact']}. {item['cause']}. {item['fix']}" for item in pending)
        raise ValueError(f"{state}. {detail}")
    _first_reading(first, review, story["creator"], report.get("reviewer"), duration)
    expected = sorted(key for key, item in text_inventory(scenes).items() if text_visible(item, AUTONOMY))
    if review.get("retained") != expected:
        raise ValueError("revisá la selección de capas de autonomía según la función de cada texto")
    _reviewed_scenes(review.get("scenes"), scenes)
    try:
        return grade(review.get("ratings"), duration)
    except ScoreDeficit as error:
        time = review["ratings"][error.key]["at"]
        scene = next((entry for entry in scenes if entry["at"] <= time < entry["until"]), scenes[-1])
        owner, suggestion = REMEDIES[error.key]
        raise ValueError(f"{error}. {state}. {scene['id']} {time:g} s → {owner} · {suggestion}") from error


def check_visual_release(reel_path, duration, layout, words, silent=False):
    """Keep optional text independence feedback outside the release gate."""
    video = Path(os.path.abspath(reel_path))
    plan_path = story_path(video)
    if not (plan_path.is_file() or versioned_reel(video) or versioned_reel(video.resolve())):
        return []
    try:
        story = read_record(plan_path)
        transcript = [dict(word=word.text, start=word.start, end=word.end) for word in words]
        scenes = check_recording(story, transcript, duration, silent=silent)
        check_layout_coverage(scenes, layout)
        record = Path(review_path(video, DIRECTOR_REVIEW_SUFFIX, 1))
        report = read_record(record)
        if not isinstance(report, dict) or report.get("video_sha256") != video_digest(video):
            raise ValueError("la revisión debe corresponder al MP4 actual")
        review = report.get("narrative")
        reading = record.parent / INITIAL_READING
        if not isinstance(review, dict) or review.get("plan_sha256") != video_digest(plan_path):
            raise ValueError("revisá el plan narrativo vigente antes de cerrar la pieza")
        first = read_record(reading)
        if review.get("reading_sha256") != video_digest(reading):
            raise ValueError("fijá la primera mirada antes de comparar con la intención")
        if "source_duration" not in first:
            first = dict(first, source_duration=archived_duration(video, first["source_sha256"]))
        score = assess(report, first, story, scenes, duration)
        check_media(video, scenes, layout, duration, words, silent, review)
        note = diagnostic_note(video, review.get("diagnostic"))
    except (ValueError, OSError, KeyError, TypeError, ZeroDivisionError, StopIteration) as error:
        return [CheckResult(CHECK_NAME, ERROR, explained("validación visual pendiente", str(error),
                            "revisá las escenas, las capas y el registro según verification/visual_narrative/README.md"))]
    result = [CheckResult(CHECK_NAME, OK, f"{len(scenes)} escenas · autonomía y experiencia completa · {score}/10")]
    if note:
        result.append(CheckResult("Independencia textual", INFO, note))
    return result
