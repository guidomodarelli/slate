"""Validate timed observations on the exact cut after its review sheets are available."""
import json
import os
from pathlib import Path

from creative_review import check_creative_review
from studio_lock import has_selection
from voice_origin import processed_path
from visual_narrative.plan import story_path
from reel_contracts import selected_transcript, unique_fields, versioned_reel, video_digest
from results import ERROR, OK, WARNING, CheckResult, explained
from review_sheets import review_path
from review_usage import consumption
from thresholds import (HOOK_SECONDS, DIRECTOR_REVIEW_SUFFIX, MAX_DIRECTOR_SCORE,
                        MIN_DIRECTOR_SCORE)

CHECK_NAME = "Revisión de dirección"
CRITERIA = {"hook": "gancho", "legibility": "legibilidad", "motion": "movimiento", "rhythm": "ritmo",
            "composition": "composición", "fidelity": "fidelidad", "sound": "sonido", "closing": "cierre"}
KEEP, FIX = "keep", "fix"
SETTLED = (KEEP, FIX)


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _valid_time(item, duration, key):
    instant = item.get("at")
    return (type(instant) in (int, float) and 0 <= instant < duration
            and (key != "hook" or instant < HOOK_SECONDS))


def _score(key, observation, duration, findings):
    if not isinstance(observation, dict):
        raise ValueError("falta la observación")
    if "pending" in observation:
        reason = observation["pending"]
        raise ValueError(f"pendiente, sin nota. {reason if _text(reason) else 'Indicá qué falta evaluar'}")
    fields = {"at", "evidence", "deductions"}
    if key == "sound":
        if observation.get("listened") is not True:
            raise ValueError("falta escuchar la mezcla completa")
        fields.add("listened")
    if set(observation) != fields or not _text(observation.get("evidence")):
        raise ValueError("indicá at, evidence y deductions sin asignar una nota manual")
    time_range = f"en los primeros {HOOK_SECONDS} s" if key == "hook" else "dentro del video"
    if not _valid_time(observation, duration, key):
        raise ValueError(f"ubicá la evidencia {time_range}")
    deductions = observation["deductions"]
    if not isinstance(deductions, list):
        raise ValueError("falta la lista de descuentos")
    for deduction in deductions:
        if (not isinstance(deduction, dict) or not _valid_time(deduction, duration, key)
                or not all(_text(deduction.get(field)) for field in ("problem", "impact", "fix"))):
            raise ValueError(f"cada descuento requiere un segundo {time_range}, problema, efecto y corrección")
        identity = deduction["at"], " ".join(deduction["problem"].casefold().split())
        if identity in findings:
            raise ValueError(f"el hallazgo de {deduction['at']} s ya se descontó")
        findings.add(identity)
    return max(1, MAX_DIRECTOR_SCORE - len(deductions))


def check_listening_notes(report, duration, words):
    """A general listening note cannot attest to the transition into the last phrase."""
    notes = report.get("listening")
    if not isinstance(notes, dict) or not _valid_time(notes, duration, "sound"):
        raise ValueError("registrá la escucha del cierre con el segundo revisado en listening.at")
    if words:
        last = words[-1]
        if not last.start - 1 <= notes["at"] <= last.end + .25:
            raise ValueError("ubicá la escucha de la última frase cerca de la última palabra dicha")
    if any(not _text(notes.get(key)) for key in ("mono", "comparison")) or notes["mono"].strip() == notes["comparison"].strip():
        raise ValueError("compará la voz aislada con la mezcla y describí la escucha en mono a bajo volumen")


def _disagreements(report, duration):
    """One founded objection outweighs any number of approvals. It is settled on this cut, never by votes."""
    entries = report.get("disagreements")
    if not isinstance(entries, list):
        raise ValueError("registrá en disagreements las opiniones que no coincidieron o dejá la lista vacía")
    notes = []
    for entry in entries:
        between = entry.get("between") if isinstance(entry, dict) else None
        if (not isinstance(between, list) or not _text(entry.get("criterion"))
                or entry["criterion"] not in CRITERIA or not _valid_time(entry, duration, None)
                or not all(isinstance(side, dict) and _text(side.get("by")) and _text(side.get("position")) for side in between)
                or len({" ".join(side["by"].casefold().split()) for side in between}) < 2):
            raise ValueError("cada desacuerdo necesita criterio, segundo y lo que sostuvo cada parte. Tienen que ser dos distintas")
        where = f"{CRITERIA[entry['criterion']]} a los {entry['at']} s"
        if (not _text(entry.get("decision")) or entry["decision"] not in SETTLED
                or not _text(entry.get("evidence")) or len(entry["evidence"].split()) < 2):
            raise ValueError(f"{where}, falta resolver el desacuerdo. Comprobá ese tramo y anotá evidence y decision (keep o fix)")
        if entry["decision"] == FIX:
            raise ValueError(f"{where}, la objeción se confirmó. {entry['evidence']} Corregilo y revisá el video nuevo")
        notes.append(f"{where}, objeción descartada. {entry['evidence']}")
    return notes


def _evaluate(report, video, duration, layout, words):
    if not isinstance(report, dict) or report.get("video_sha256") != video_digest(video):
        raise ValueError("el registro no identifica este MP4")
    processed = processed_path(video).exists()
    if has_selection(video) or processed or (words and story_path(video).exists()) or "listening" in report:
        check_listening_notes(report, duration, words)
    reviewers = report.get("reviewer")
    if (not isinstance(reviewers, dict) or set(reviewers) != {"editorial", "realization"}
            or not all(_text(name) for name in reviewers.values())):
        raise ValueError("falta identificar a quien hizo cada revisión, editorial y realización")
    if report.get("pending"):
        raise ValueError("completá los controles pendientes antes de aprobar esta versión")
    complex_piece = processed or (layout is not None and layout.blender) or report.get("complexity")
    if complex_piece and reviewers["editorial"].strip().casefold() == reviewers["realization"].strip().casefold():
        raise ValueError("asigná revisores independientes para editorial y realización en una pieza compleja")
    usage = consumption(report.get("attempts", []))
    if usage.pending:
        raise ValueError("completá la revisión interrumpida para la misma versión, etapa y rol")
    criteria = report.get("criteria")
    if not isinstance(criteria, dict) or set(criteria) != set(CRITERIA):
        raise ValueError(f"se requieren los ocho criterios ({', '.join(CRITERIA)})")
    settled = _disagreements(report, duration)
    findings, evidence, scores = set(), set(), []
    for key, label in CRITERIA.items():
        try:
            score = _score(key, criteria[key], duration, findings)
        except ValueError as error:
            raise ValueError(f"{label}, {error}") from error
        observation = " ".join(criteria[key]["evidence"].casefold().split())
        if observation in evidence:
            raise ValueError(f"{label}, la evidencia se repite en otro criterio")
        evidence.add(observation)
        detail = f"{label} {score}/{MAX_DIRECTOR_SCORE}"
        for finding in criteria[key]["deductions"]:
            detail += (f" (−1 a los {finding['at']} s. {finding['problem']}. "
                       f"{finding['impact']}. {finding['fix']})")
        if score < MIN_DIRECTOR_SCORE:
            raise ValueError(f"{detail}. El mínimo es {MIN_DIRECTOR_SCORE}")
        scores.append(detail)
    question, advice = check_creative_review(report, video, duration, layout, evidence, words)
    details = " ".join(filter(None, [", ".join(scores), *settled, question, *advice, usage.describe()]))
    return CheckResult(CHECK_NAME, WARNING if advice else OK, details)


def check_director_review(reel_path, duration, *, layout=None, words=None):
    """Require a review on versioned spoken reels, excluding individual pieces and private render attempts."""
    # Match the sheets' logical path, even when the library or the MP4 lives on another drive.
    video = Path(os.path.abspath(reel_path))
    path = Path(review_path(video, DIRECTOR_REVIEW_SUFFIX, 1))
    if not path.exists() and not (versioned_reel(video) or versioned_reel(video.resolve())):
        return []
    try:
        report = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_fields)
        if words is None:
            from checks import load_words
            transcript = Path(selected_transcript(str(video)))
            words = load_words(transcript) if transcript.is_file() else []
        return [_evaluate(report, video, duration, layout, words)]
    except (OSError, ValueError) as error:
        reason = "falta el registro" if isinstance(error, FileNotFoundError) else str(error)
        return [CheckResult(CHECK_NAME, ERROR, explained(
            f"revisión pendiente en «{path.name}»", reason,
            "revisá el MP4 y las hojas, completá el registro en review/ según verification/director_review.md "
            "y volvé a verificar"))]
