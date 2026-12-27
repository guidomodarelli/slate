"""Validate timed observations on the exact cut after its review sheets are available."""
import json
import os
from pathlib import Path

from creative_review import check_creative_review
from reel_contracts import selected_transcript, video_digest
from reel_contracts import EDITED_FOLDER, PIECES_FOLDER, is_version_folder_name
from results import ERROR, OK, WARNING, CheckResult, explained
from review_sheets import review_path
from thresholds import (DIRECTOR_HOOK_SECONDS, DIRECTOR_REVIEW_SUFFIX, MAX_DIRECTOR_SCORE,
                        MIN_DIRECTOR_SCORE)

CHECK_NAME = "Revisión de dirección"
CRITERIA = {"hook": "gancho", "legibility": "legibilidad", "motion": "movimiento", "rhythm": "ritmo",
            "composition": "composición", "fidelity": "fidelidad", "sound": "sonido", "closing": "cierre"}


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _valid_time(item, duration, key):
    instant = item.get("at")
    return (type(instant) in (int, float) and 0 <= instant < duration
            and (key != "hook" or instant <= DIRECTOR_HOOK_SECONDS))


def _unique_fields(pairs):
    """Never silently replace a pending observation with another entry for the same criterion."""
    fields = {}
    for name, value in pairs:
        if name in fields:
            raise ValueError(f"campo duplicado «{name}»")
        fields[name] = value
    return fields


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
    time_range = f"en los primeros {DIRECTOR_HOOK_SECONDS} s" if key == "hook" else "dentro del video"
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


def _evaluate(report, video, duration, layout, words):
    if not isinstance(report, dict) or report.get("video_sha256") != video_digest(video):
        raise ValueError("el registro no identifica este MP4")
    reviewers = report.get("reviewer")
    if (not isinstance(reviewers, dict) or set(reviewers) != {"editorial", "realization"}
            or not all(_text(name) for name in reviewers.values())):
        raise ValueError("falta identificar a quien hizo cada revisión, editorial y realización")
    criteria = report.get("criteria")
    if not isinstance(criteria, dict) or set(criteria) != set(CRITERIA):
        raise ValueError(f"se requieren los ocho criterios ({', '.join(CRITERIA)})")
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
    details = " ".join(filter(None, [", ".join(scores), question, *advice]))
    return CheckResult(CHECK_NAME, WARNING if advice else OK, details)


def _versioned_reel(video):
    if not is_version_folder_name(video.parent.name) or EDITED_FOLDER not in video.parts:
        return False
    # Only a folder inside a project holds intermediate pieces. Projects can have any source stem.
    group = video.parent.parent
    return group.name != PIECES_FOLDER or group.parent.name == EDITED_FOLDER


def check_director_review(reel_path, duration, *, layout=None, words=None):
    """Require a review on versioned spoken reels, excluding individual pieces and private render attempts."""
    # Match the sheets' logical path, even when the library or the MP4 lives on another drive.
    video = Path(os.path.abspath(reel_path))
    path = Path(review_path(video, DIRECTOR_REVIEW_SUFFIX, 1))
    if not path.exists() and not (_versioned_reel(video) or _versioned_reel(video.resolve())):
        return []
    try:
        report = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique_fields)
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
