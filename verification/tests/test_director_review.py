"""Behavior of the editorial release gate on the records that accompany each export."""
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from director_review import check_director_review  # noqa: E402
from reel_contracts import video_digest  # noqa: E402
from results import ERROR, OK, WARNING  # noqa: E402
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
                        "material": "El brillo cruza el bronce.",
                        "movement": "El giro revela la muesca de la llave.",
                        "pause": "El cuerpo se frena al encajar.", "shadow": "La ranura queda oscura."},
                       {"shot": "ranura", "at": 4.2, "until": 5., "shape": "La hoja se pone de canto.",
                        "material": "El metal mate se distingue del cuero.",
                        "movement": "La punta entra en la ranura.",
                        "pause": "La cerradura sigue fija durante el giro.", "shadow": "Proyecta una sombra sobre la mesa."}]

    def check():
        review.write_text(json.dumps(report), encoding="utf-8")
        return check_director_review(video, 8., layout=layout)[0]

    assert check().status == OK
    (video.parent / "project.txt").write_text(
        "blender: llave\nblender: ranura\ndemostracion: ranura | El comprador abre el auto con la llave\n")
    # The shot and the time must both match. An unrelated action cannot cover this promise.
    assert check().status == ERROR
    action = {"at": 4.4, "action": "El comprador hace girar la llave.", "result": "Se abre la puerta trasera."}
    report["visual_story"] = {"moments": [action]}
    assert check().status == ERROR
    action["shot"] = "llave"
    assert check().status == ERROR
    action["shot"] = "ranura"
    assert check().status == OK
    action["at"] = 5.2  # first frame after the shot
    result = check()
    assert result.status == ERROR and "ranura" in result.detail and "4.00" in result.detail
    action["at"] = 4.4
    report["visual_story"]["moments"] = [{"at": 4.5, "support": "La palabra viernes aclara la fecha."}]
    assert check().status == ERROR
    report["visual_story"]["moments"] = [action]
    assert check().status == OK
    entry = report["depth"][1]
    for field, invalid in (("at", .8), ("until", 4.), ("until", 7.9), ("shape", "Listo"),
                           ("shadow", None), ("material", "La ranura queda oscura."),
                           ("movement", None), ("pause", "La punta entra en la ranura.")):
        previous = entry[field]
        entry[field] = invalid
        assert check().status == ERROR, entry
        entry[field] = previous
    report["depth"].pop()
    assert check().status == ERROR


def test_visual_story_allows_narration_and_onscreen_words_without_a_penalty(tmp_path):
    video = tmp_path / "3 Edited" / "Demo" / "v1" / "reel_v1.mp4"
    review = video.parent / "review" / "reel_v1.review.json"
    review.parent.mkdir(parents=True)
    video.write_bytes(b"reel")
    report = _report(video)

    def evaluate():
        review.write_text(json.dumps(report), encoding="utf-8")
        return check_director_review(video, 8.)[0]

    baseline = evaluate()
    assert baseline.status == OK
    report["visual_story"] = {"moments": [
        {"at": .1, "support": "El narrador lleva el relato de principio a fin."},
        {"at": 1.2, "support": "El viernes queda escrito porque la fecha importa."}]}
    supported = evaluate()
    assert supported.status == OK and supported.detail.count("10/10") == 8
    report["visual_story"]["opportunities"] = [
        {"at": 4.5, "problem": "El teclado ocupa todo el plano.", "fix": "Mostrar la mano uniendo las tomas."}]
    opportunity = evaluate()
    assert opportunity.status == ERROR and "4.5" in opportunity.detail and "mano" in opportunity.detail
    assert "/10" not in opportunity.detail
    for invalid in (None, True, {}, [], {"moments": "sí"}, {"moments": [None]},
                    {"moments": [{"at": False, "support": "Guía la voz."}]},
                    {"moments": [{"at": 8., "action": "Tira del hilo.", "result": "Sale la carta."}]},
                    {"moments": [{"at": 4., "action": "El personaje actúa."}]},
                    {"moments": [{"at": 4., "support": "OK"}]},
                    {"opportunities": [{}]}):
        report["visual_story"] = invalid
        assert evaluate().status == ERROR, invalid


def test_missing_action_cannot_hide_behind_motion_and_narration(tmp_path):
    video = tmp_path / "3 Edited" / "Demo" / "v1" / "reel_v1.mp4"
    review = video.parent / "review" / "reel_v1.review.json"
    review.parent.mkdir(parents=True)
    video.write_bytes(b"reel")
    transcript = "Alguien te pregunta en persona. Después te pide el precio por WhatsApp."
    video.with_suffix(".words.json").write_text(json.dumps([
        {"word": word, "start": index / 2, "end": index / 2 + .4}
        for index, word in enumerate(transcript.split())]))
    report = _report(video)
    story = report["visual_story"] = {"moments": [
        {"at": 1.2, "action": "Se pulsa un botón.", "result": "Se encienden los faros.",
         "support": "La voz explica que la pregunta es en persona."}]}

    def evaluate():
        review.write_text(json.dumps(report), encoding="utf-8")
        return check_director_review(video, 8.)[0]

    missing = evaluate()
    assert missing.status == ERROR and "/10" not in missing.detail
    assert "1.00" in missing.detail and "en persona" in missing.detail and "3.50" in missing.detail
    shown = {"at": 1., "mode": "shown", "initiative": "La clienta le señala la pieza a la vendedora.",
             "responds_at": 2.8, "response": "La vendedora se inclina para verla y toma nota.",
             "distinction": "Ambas manos coinciden sobre el mismo mostrador."}
    story["exchanges"] = [shown]
    assert evaluate().status == ERROR
    narrated = {"at": 3.5, "mode": "narrated", "evidence": "La cámara espera sobre la cara de la vendedora.",
                "alternative": "El pedido llega a la pantalla y ella lo abre.",
                "keep": "La voz identifica el canal mientras el gesto de duda anticipa el desenlace."}
    story["exchanges"].append(narrated)
    approved = evaluate()
    assert approved.status == OK and approved.detail.count("10/10") == 8
    story["exchanges"][0] = {**shown, "initiates_at": .1, "responds_at": .7}
    assert evaluate().status == OK  # A deliberate visual lead, before the voice.
    for invalid in ({"at": False}, {"at": 1.9}, {"responds_at": .8}, {"responds_at": 8.},
                    {"response": shown["initiative"]}, {"distinction": "OK"}, {"response": None}):
        story["exchanges"][0] = {**shown, **invalid}
        assert evaluate().status == ERROR, invalid
    for invalid in ({"at": 3.5}, {"at": 1., "mode": "gap", "criterion": "motion"},
                    {**shown, "mode": "narrated"}):
        story["exchanges"][0] = invalid
        assert evaluate().status == ERROR, invalid
    story["exchanges"] = [shown, narrated, narrated]
    assert evaluate().status == ERROR
    story["exchanges"] = [shown, {**narrated, "keep": "OK"}]
    assert evaluate().status == ERROR
    story["exchanges"] = [{"at": 1., "mode": "gap", "criterion": "fidelity"}, narrated]
    report["challenge"] = {"at": 1., "criterion": "fidelity"}
    report["criteria"]["fidelity"]["deductions"] = [
        {"at": 1., "problem": "Los faros sustituyen la consulta en el mostrador.",
         "impact": "La llave solo explica cómo se abre el auto.",
         "fix": "Seguir el dedo de la clienta hasta la vendedora y enlazar la respuesta con la lista."}]
    resolved = evaluate()
    assert resolved.status == WARNING and "fidelidad 9/10" in resolved.detail
    assert resolved.detail.count("10/10") == 7
    report["criteria"]["fidelity"]["deductions"][0]["at"] = 2.
    assert evaluate().status == ERROR


def test_every_review_compares_an_alternative_even_without_exchange_keywords(tmp_path):
    video = tmp_path / "3 Edited" / "Demo" / "v1" / "reel_v1.mp4"
    review = video.parent / "review" / "reel_v1.review.json"
    review.parent.mkdir(parents=True)
    video.write_bytes(b"reel")
    report = _report(video)
    comparison = report.pop("challenge")
    for invalid in (None, {}, {**comparison, "at": 8.}, {**comparison, "keep": "Todo bien"},
                    {"at": .5, "criterion": "fidelity"}, {**comparison, "criterion": "hook"}):
        if invalid is not None:
            report["challenge"] = invalid
        review.write_text(json.dumps(report), encoding="utf-8")
        result, = check_director_review(video, 8.)
        assert result.status == ERROR and "/10" not in result.detail, invalid


def test_animated_story_and_presenter_insert_get_different_editorial_questions(tmp_path):
    from layout_checks import Element, Layout
    video = tmp_path / "3 Edited" / "Demo" / "v1" / "reel_v1.mp4"
    review = video.parent / "review" / "reel_v1.review.json"
    review.parent.mkdir(parents=True)
    video.write_bytes(b"reel")
    (video.parent / "project.txt").write_text("blender: taller\n")
    report = _report(video)
    report["depth"] = [{"shot": "taller", "at": 2., "until": 4., "shape": "Canto de la cinta.",
                        "material": "Se ve el papel poroso.", "movement": "Las hojas se cierran.",
                        "pause": "La pinza sujeta el papel.", "shadow": "Se oscurece el interior."}]
    review.write_text(json.dumps(report), encoding="utf-8")
    face = Element("persona", "face", "locutor", {0: (30, 40, 90, 240)})
    def evaluate(elements, frames):
        layout = Layout((1080, 1920), 25, 200, elements, True, blender={"taller": frames})
        return check_director_review(video, 8., layout=layout)[0]
    animated = evaluate((), range(200))
    assert animated.status == OK and "desenlace" in animated.detail
    for frames in (range(200), range(50, 105)):
        mixed = evaluate((face,), frames)
        assert mixed.status == OK and "presentador" in mixed.detail and "desenlace" not in mixed.detail
    partial = evaluate((), range(50, 105))
    assert partial.status == OK and "desenlace" not in partial.detail and "presentador" not in partial.detail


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
    library = tmp_path / "assets" / "guido" / "recursos"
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
                        "material": "El brillo recorre el visor.",
                        "movement": "La mano pulsa el botón de inicio.",
                        "pause": "El brazo queda apoyado al terminar.", "shadow": "La mano oscurece el botón."}]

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


def test_one_founded_objection_outweighs_the_approvals_and_a_false_one_is_dropped():
    with tempfile.TemporaryDirectory() as folder:
        video = Path(folder) / "3 Edited" / "Ejemplo" / "v5" / "reel_v5.mp4"
        review = video.parent / "review" / "reel_v5.review.json"
        review.parent.mkdir(parents=True)

        def result(content, disagreements, declared=None):
            video.write_bytes(content)
            report = _report(video)
            if declared:
                report["video_sha256"] = declared
            report["disagreements"] = disagreements
            if disagreements is None:
                del report["disagreements"]
            review.write_text(json.dumps(report), encoding="utf-8")
            return check_director_review(video, 8.0)[0]

        objection = {"criterion": "sound", "at": 4.1,
                     "between": [{"by": name, "position": "Está listo."} for name in ("Editorial", "Dirección", "Calidad")]
                     + [{"by": "Realización", "position": "No se oye el «no»."}]}
        pending = result(b"covered", [objection])
        assert pending.status == ERROR and "falta resolver" in pending.detail
        confirmed = result(b"covered", [{**objection, "decision": "fix", "evidence": "En mono el golpe tapa el «no»."}])
        assert confirmed.status == ERROR and "se confirmó" in confirmed.detail and "tapa el «no»" in confirmed.detail
        # The corrected export starts over. The earlier record does not vouch for it, and a false objection can be dropped.
        assert result(b"fixed", [], video_digest(video)).status == ERROR
        dropped = result(b"fixed", [{**objection, "decision": "keep", "evidence": "En mono se oye «no cubre» completo."}])
        assert dropped.status == OK and "objeción descartada" in dropped.detail
        assert result(b"fixed", None).status == ERROR
        for broken in ({"criterion": ["sound"]}, {"decision": ["keep"]}, {"evidence": "OK"},
                       {"at": 9}, {"criterion": "otro"}, {"between": objection["between"][:1]},
                       {"between": [objection["between"][0]] * 2}, {"decision": "mayoría"}, {"evidence": " "}):
            entry = {**objection, "decision": "keep", "evidence": "Se oye completo.", **broken}
            assert result(b"fixed", [entry]).status == ERROR, broken
