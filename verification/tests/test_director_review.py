"""Behavior of the editorial release gate on the records that accompany each export."""
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from director_review import check_director_review  # noqa: E402
from kinetic_delivery import video_digest  # noqa: E402
from results import ERROR, OK  # noqa: E402


def _report(video):
    observations = {
        "hook": "El pedido entra durante la pregunta inicial.",
        "legibility": "Las dos palabras se leen juntas.",
        "motion": "El icono se convierte en una llave.",
        "rhythm": "La pausa deja ver el auto completo.",
        "composition": "La cara queda dentro del cuadro.",
        "fidelity": "La simulación figura como ejemplo.",
        "sound": "Se entiende la voz sobre la música.",
        "closing": "Aparece el canal para pedir la demo.",
    }
    criteria = {key: {"at": 0, "evidence": evidence, "deductions": []} for key, evidence in observations.items()}
    criteria["sound"]["listened"] = True
    return {"video_sha256": video_digest(video), "reviewer": "Revisor", "criteria": criteria}


def _finding(at):
    return {"at": at, "problem": "Se pierde la letra final", "impact": "Cambia la lectura",
            "fix": "Desplazar el texto hacia el centro"}


def _evaluate(folder, edit):
    video = Path(folder) / "3 Edited" / "Ejemplo" / "v5" / "reel_v5.mp4"
    review = video.parent / "review" / "reel_v5.review.json"
    review.parent.mkdir(parents=True, exist_ok=True)
    video.write_bytes(b"export")
    report = _report(video)
    edit(report["criteria"])
    review.write_text(json.dumps(report), encoding="utf-8")
    result, = check_director_review(video, 8.0)
    return result


def test_each_deduction_has_its_own_problem_and_second_and_scores_are_derived():
    with tempfile.TemporaryDirectory() as folder:
        perfect = _evaluate(folder, lambda criteria: None)
        assert perfect.status == OK and perfect.detail.count("10/10") == 8
        for count in (1, 2, 3):
            findings = [_finding(2.4 + index) for index in range(count)]
            result = _evaluate(folder, lambda criteria: criteria["legibility"].update(deductions=findings))
            assert result.status == (OK if count <= 2 else ERROR)
            assert f"{10 - count}/10" in result.detail
            assert "2.4" in result.detail and "letra final" in result.detail, result
        for field in ("at", "impact", "problem", "fix"):
            finding = _finding(4.0)
            del finding[field]
            result = _evaluate(folder, lambda criteria: criteria["closing"].update(deductions=[finding]))
            assert result.status == ERROR and "cierre" in result.detail


def test_unverified_or_incomplete_notes_cannot_get_a_grade():
    with tempfile.TemporaryDirectory() as folder:
        pending = _evaluate(folder, lambda criteria: criteria.update(sound={"pending": "Falta escuchar la pista"}))
        assert pending.status == ERROR and "Falta escuchar" in pending.detail and "/10" not in pending.detail
        invalid = (
            lambda criteria: criteria.pop("motion"),
            lambda criteria: criteria["legibility"].update(score=9),
            lambda criteria: criteria["sound"].update(listened=1),
            lambda criteria: criteria["closing"].update(evidence="   "),
            lambda criteria: criteria["hook"].update(at=4.7),
            lambda criteria: criteria["hook"].update(deductions=[_finding(7.8)]),
            lambda criteria: criteria["motion"].update(deductions=[_finding(1), _finding(1)]),
            lambda criteria: criteria.update(composition=criteria["rhythm"]),
        )
        for change in invalid:
            assert _evaluate(folder, change).status == ERROR
        for invalid_time in (True, -0.01, 8.0, "3", float("nan"), float("inf"), None):
            assert _evaluate(folder, lambda criteria: criteria["rhythm"].update(at=invalid_time)).status == ERROR
            finding = _finding(invalid_time)
            assert _evaluate(folder, lambda criteria: criteria["sound"].update(deductions=[finding])).status == ERROR


def test_private_attempts_and_individual_pieces_need_no_final_review():
    with tempfile.TemporaryDirectory() as folder:
        project = Path(folder) / "3 Edited" / "Ejemplo"
        for subfolder in ("pieces/v1", "cuts", "v1/reel_v1.work/render-142/attempt-1"):
            assert check_director_review(project / subfolder / "reel_v1.mp4", 3.2) == []
        # A recording named pieces.mp4 legitimately reserves this project name.
        named_pieces = project.parent / "pieces" / "v1" / "reel_v1.mp4"
        assert check_director_review(named_pieces, 3.2)[0].status == ERROR
        video = project / "v1" / "reel_v1.mp4"
        review = video.parent / "review" / "reel_v1.review.json"
        review.parent.mkdir(parents=True)
        video.write_bytes(b"other export")
        for data in ("{", "null", '{"criteria": {}, "criteria": {}}'):
            review.write_text(data, encoding="utf-8")
            result, = check_director_review(video, 3.2)
            assert result.status == ERROR and review.name in result.detail


def test_linked_media_keeps_the_review_in_the_version_alongside_the_sheets():
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        media = root / "media"
        (media / "Ejemplo" / "v1").mkdir(parents=True)
        try:
            (root / "3 Edited").symlink_to(media, target_is_directory=True)
        except OSError as error:
            if getattr(error, "winerror", None) != 1314:
                raise
            from unittest import SkipTest
            raise SkipTest("Windows requiere permiso para crear enlaces simbólicos") from error
        video = root / "3 Edited" / "Ejemplo" / "v1" / "reel_v1.mp4"
        video.write_bytes(b"export")
        result, = check_director_review(video, 8.0)
        assert result.status == ERROR and "reel_v1.review.json" in result.detail
        review = video.parent / "review" / "reel_v1.review.json"
        review.parent.mkdir()
        review.write_text(json.dumps(_report(video)), encoding="utf-8")
        assert check_director_review(video, 8.0)[0].status == OK
