"""Behavior of the editorial release gate on the records that accompany each export."""
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from director_review import check_director_review  # noqa: E402
from kinetic_delivery import video_digest  # noqa: E402
from results import ERROR, OK  # noqa: E402
from review_fixture import audience_review  # noqa: E402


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
    return {**audience_review(), "video_sha256": video_digest(video), "reviewer": {"editorial": "Equipo A", "realization": "Equipo B"}, "criteria": criteria}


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


def test_a_perfect_technical_review_cannot_replace_blind_view_arc_or_learning(tmp_path):
    video = tmp_path / "3 Edited" / "Demo" / "v1" / "reel_v1.mp4"
    review = video.parent / "review" / "reel_v1.review.json"
    review.parent.mkdir(parents=True)
    video.write_bytes(b"reel")
    for change in (
            lambda data: data["reviewer"].pop("realization"),
            lambda data: data["reviewer"].update(editorial=" "),
            lambda data: data.pop("first_view"),
            lambda data: data["first_view"].pop("one"),
            lambda data: data["first_view"]["exit"].update(at=8),
            lambda data: data["creative"].pop("surprise"),
            lambda data: data["creative"].update(claim={"at": .4, "evidence": "Viral"}),
            lambda data: data["creative"]["recall"].update(at=True),
            lambda data: data["creative"]["action"].update(score=10),
            lambda data: data["creative"]["desire"].update(evidence=data["criteria"]["motion"]["evidence"]),
            lambda data: data["creative"]["originality"].update(evidence="Pendiente"),
            lambda data: data["arc"].reverse(),
            lambda data: data["arc"][1].update(energy=3),
            lambda data: data["arc"][0].pop("sound"),
            lambda data: data["learning"].pop("reviewer"),
            lambda data: data["learning"].update(verifier="OK")):
        report = _report(video)
        change(report)
        review.write_text(json.dumps(report), encoding="utf-8")
        result, = check_director_review(video, 8.)
        assert result.status == ERROR, report


def test_every_blender_shot_requires_its_own_material_and_shadow_evidence(tmp_path):
    from layout_checks import Layout

    video = tmp_path / "3 Edited" / "Demo" / "v1" / "reel_v1.mp4"
    review = video.parent / "review" / "reel_v1.review.json"
    review.parent.mkdir(parents=True)
    video.write_bytes(b"reel")
    (video.parent / "project.txt").write_text("blender: llave\nblender: ranura\n")
    layout = Layout((1080, 1920), 25, 200, (), True,
                    blender={"llave": list(range(15, 43)), "ranura": list(range(100, 130))})
    report = _report(video)
    report["depth"] = [{"shot": "llave", "at": .76, "until": 1.56, "shape": "Se ve el borde interno.",
                        "reflection": "El brillo cruza el bronce.", "shadow": "La ranura queda oscura."},
                       {"shot": "ranura", "at": 4.2, "until": 5., "shape": "La hoja se pone de canto.",
                        "reflection": "La punta refleja el farol.", "shadow": "Proyecta una sombra sobre la mesa."}]

    def check():
        review.write_text(json.dumps(report), encoding="utf-8")
        return check_director_review(video, 8., layout=layout)[0]

    assert check().status == OK
    entry = report["depth"][1]
    for field, invalid in (("at", .8), ("until", 4.), ("until", 7.9), ("shape", "Listo"),
                           ("shadow", None), ("reflection", "La ranura queda oscura.")):
        previous = entry[field]
        entry[field] = invalid
        assert check().status == ERROR, entry
        entry[field] = previous
    report["depth"].pop()
    assert check().status == ERROR


def test_reviewers_can_share_passes_but_cannot_leave_any_seconds_unchecked(tmp_path):
    video = tmp_path / "3 Edited" / "Demo" / "v1" / "reel_v1.mp4"
    review = video.parent / "review" / "reel_v1.review.json"
    review.parent.mkdir(parents=True)
    video.write_bytes(b"reel")
    report = _report(video)
    intervals = [{"by": "Editorial", "pass": "silent", "at": 4, "until": 8},
                 {"by": "Realización", "pass": "sound", "at": 0, "until": 8},
                 {"by": "Editor", "pass": "silent", "at": 0, "until": 4.4}]

    def result(coverage):
        report["coverage"] = coverage
        review.write_text(json.dumps(report), encoding="utf-8")
        return check_director_review(video, 8)[0]

    assert result(intervals).status == OK
    gap = result([*intervals[:2], dict(intervals[2], until=3.96)])
    assert gap.status == ERROR and "3.96" in gap.detail and "4.00" in gap.detail
    assert result(intervals[::2]).status == ERROR
    for change in ({"at": .04}, {"until": 7.96}, {"pass": "audio"}, {"by": "   "}, {"until": 9},
                   {"at": False}, {"at": None}, {"until": float("nan")}, {"at": 8}):
        assert result([intervals[0], {**intervals[1], **change}, intervals[2]]).status == ERROR
    for invalid in (None, {}, [], ["editorial"]):
        assert result(invalid).status == ERROR


def test_unused_sources_do_not_count_as_shots_and_requested_renders_cannot_disappear(tmp_path):
    folder = tmp_path / "3 Edited" / "Demo" / "v1"
    review = folder / "review" / "reel_v1.review.json"
    review.parent.mkdir(parents=True)
    work = folder / "reel_v1.work"
    work.mkdir()
    (work / "ensayo.blend").touch()
    video = folder / "reel_v1.mp4"
    video.write_bytes(b"reel")
    review.write_text(json.dumps(_report(video)), encoding="utf-8")
    assert check_director_review(video, 8.)[0].status == OK
    (folder / "project.txt").write_text("blender: faro\nblender: auto\n", encoding="utf-8")
    result, = check_director_review(video, 8.)
    assert result.status == ERROR and "faro" in result.detail and "auto" in result.detail


def test_robot_performance_and_brand_coverage_follow_the_chosen_catalog_model(tmp_path):
    from hashlib import sha256
    from kinetic_delivery import check_delivery
    from layout_checks import Element, Layout

    video = tmp_path / "3 Edited" / "Demo" / "v1" / "reel_v1.mp4"
    review = video.parent / "review" / "reel_v1.review.json"
    review.parent.mkdir(parents=True)
    video.write_bytes(b"export")
    library = tmp_path / "assets" / "guido" / "blender"
    library.mkdir(parents=True)
    catalog = {}
    for code, category in (("B3", "Robot"), ("I2", "Instagram"), ("H1", "Hora")):
        model = library / f"{code}.blend"
        preview = model.with_suffix(".webp")
        model.write_bytes(code.encode())
        preview.write_bytes(category.encode())
        catalog[code] = {"model": model.name, "sha256": sha256(model.read_bytes()).hexdigest(),
                         "preview": preview.name, "preview_sha256": sha256(preview.read_bytes()).hexdigest(),
                         "category": category, "status": "aprobado", "approval": f"Elijo {code}"}
    path = library / "catalogo.json"
    path.write_text(json.dumps({"profile": "guido", "assets": catalog}))
    shot = "publicación | B3, I2, H1"
    (video.parent / "project.txt").write_text(f"para: guido\nestilo: kinetic\nblender: {shot}\n")
    frames = list(range(15, 43))
    report = _report(video)
    report["depth"] = [{"shot": shot, "at": .76, "until": 1.56, "shape": "Se ve el dorso del casco.",
                        "reflection": "El brillo recorre el visor.", "shadow": "La mano oscurece el botón."}]

    def record(label="Instagram", stop=43):
        element = Element("modelo", "graphic", label, {index: (200, 500, 600, 900) for index in range(15, stop)},
                          scene="publicación")
        return Layout((1080, 1920), 25, 200, (element,), True, video_digest(video), blender={shot: frames})

    def check():
        review.write_text(json.dumps(report), encoding="utf-8")
        return check_director_review(video, 8., layout=record())[0]

    def errors(layout):
        return [item.detail for item in check_delivery(video, layout, None, [], layers_optional=True)
                if item.status == ERROR]

    assert not errors(record())
    for label in ("cronómetro", "robotito que saluda"):
        assert not errors(record(label))
        assert any("1.72" in issue for issue in errors(record(label, stop=44)))
    assert "robot" in check().detail
    report["robot"] = [{"at": 1., "intent": "Busca la consulta del cliente.",
                        "gesture": "Los ojos anticipan la mano.", "result": "Sonríe cuando sale el envío."}]
    assert check().status == OK
    report["robot"][0]["at"] = 3.
    assert check().status == ERROR
    assert any("1.72" in issue for issue in errors(record(stop=44)))
    assert any("Facebook" in issue for issue in errors(record("Facebook")))
    frames.pop(3)
    assert any("Se repite" in issue for issue in errors(record()))
    catalog["I2"]["status"] = "propuesta"
    path.write_text(json.dumps({"profile": "guido", "assets": catalog}))
    assert any("I2" in issue for issue in errors(record()))
