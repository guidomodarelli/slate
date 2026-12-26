"""Exercise the editorial contract with complete scripts and the local JSON boundary."""
import json
from pathlib import Path
import re
from statistics import median
import subprocess
import sys
import tempfile
import unittest

VERIFICATION = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(VERIFICATION))

from script_hook import find_saves  # noqa: E402
from script_lint import check  # noqa: E402
from script_lint.intrigue import GAP_REVIEW_SECONDS  # noqa: E402
from script_lint.timeline import longest_gap  # noqa: E402


class HookTests(unittest.TestCase):
    def test_review_can_precede_the_script_on_both_shells(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "texto de prueba.json")
            path.write_text("{}", encoding="utf-8")
            for powershell in (True, False):
                for flag in ("--check", '--review "estudio privado.json"'):
                    command = f'python preproduction.py save {flag} "texto de prueba.json"'
                    with self.subTest(shell=powershell, flag=flag):
                        save, = find_saves(command, folder, powershell)
                        self.assertEqual(save.path, str(path), save.problem)


def workshop():
    """An illustrative comparison. Its times cannot prove what caused a fine."""
    return {
        "openings": [{"dice": "¿Qué horario no encaja?", "placa": "Una multa", "tomas": [{"accion": "Mostrá el recibo."}]},
                     {"dice": "En esta foto hay una pista. ¿La ves?", "placa": "La pista"}],
        "script": {"intencion": "vender", "forma": "demo", "pedido": {"tipo": "enlace"},
                   "partes": [{"texto": "En este ejemplo el auto estuvo en el taller de nueve a cinco."},
                              {"texto": "La foto es de las once.", "como_decirlo": "Pausa antes de la hora."},
                              {"texto": "Compará los horarios. Podés guardar los dos comprobantes."}],
                   "cierre": "Tocá el botón.", "cierres_extra": ["Mirá el ejemplo en el enlace."]},
        "pace": 2.5, "notices": [],
    }


def reviewed():
    packet = workshop()
    packet["review"] = {
        "fingerprint": check(packet)["fingerprint"],
        "viewer": "Quien recibió una multa y tiene un recibo.",
        "scope": "focused",
        "subniche": "Conductores con una fotomulta durante una reparación",
        "need": "Contrastar el horario de la foto con la estadía en el taller.",
        "topic": "Comprobantes del taller",
        "discardedPatterns": [
            {"ids": [1, 3, 8, 10], "reason": "El recibo no acredita un error ni una objeción real."},
            {"ids": [2, 4, 9], "reason": "Se observa una coincidencia sin enseñar un proceso o enumerar pasos."},
            {"ids": [5, 6, 7], "reason": "Es una escena ficticia sin un caso personal."},
        ],
        "proofs": {"time": {"kind": "comparison", "at": "B2", "quote": "La foto es de las once.",
                            "origin": "example", "condition": {"at": "B1", "quote": "En este ejemplo"},
                            "scope": "Ilustra una coincidencia entre horarios, sin atribuir la causa."}},
        "openings": [
            {"mode": "intrigue", "trigger": "Qué horario", "promise": "¿Qué horario cae dentro de la estadía?",
             "emotion": "inquietud", "recognition": {"at": "G", "field": "shot", "quote": "Mostrá el recibo"},
             "pattern": {"id": 11, "motive": "contraste", "fit": "Contrasta la hora de la foto con la del recibo."},
             "expects": "comparison", "answer": "time", "reason": "Las once está entre la entrada y la salida.",
             "clue": {"at": "G", "field": "shot", "quote": "Mostrá el recibo."}},
            {"mode": "intrigue", "trigger": "una pista", "promise": "¿Qué detalle de la foto puedo comparar?",
             "emotion": "curiosidad", "recognition": {"at": "G", "quote": "foto"},
             "pattern": {"id": "propio", "motive": "reto", "fit": "La foto invita a buscar una pista a simple vista."},
             "expects": "comparison", "answer": "time", "reason": "La hora permite contrastar la foto y el recibo.",
             "clue": {"at": "G", "quote": "esta foto"}},
        ],
        "use": {"at": "B3", "quote": "Compará los horarios"},
        "benefit": {"at": "B3", "quote": "Podés guardar los dos comprobantes"},
    }
    return packet


def refresh(packet):
    """Simulate a fresh review to isolate content failures from a stale fingerprint."""
    packet["review"]["fingerprint"] = check({**packet, "review": None})["fingerprint"]


class ScriptTests(unittest.TestCase):
    def problem(self, packet, code):
        reasons = check(packet)["errors"]
        self.assertTrue(any(code in issue for issue in reasons), f"Falta {code} en {reasons}")

    def test_one_shared_problem_can_reach_multiple_specialties_without_mixing_goals(self):
        packet = reviewed()
        review = packet["review"]
        review.update(scope="reach", viewer="Quienes reciben comprobantes con horarios distintos")
        self.problem(packet, "audience.subniche")
        del review["subniche"]
        self.assertEqual(check(packet)["errors"], [])
        for field in ("scope", "need", "topic"):
            with self.subTest(field=field):
                self.problem({**packet, "review": {**review, field: "Por definir"}}, f"audience.{field}")
        review["scope"] = "focused"
        self.problem(packet, "audience.subniche")
        review["subniche"] = "Abogados"
        self.problem(packet, "audience.subniche")

    def test_each_opening_needs_its_own_recognition_cue_and_expected_emotion(self):
        packet = reviewed()
        first, second = packet["review"]["openings"]
        first["recognition"] = {"at": "G", "field": "card", "quote": "Una multa"}
        self.assertEqual(check(packet)["errors"], [])
        for cue in (None, first["recognition"], {"at": "B1", "quote": "el auto"},
                    {"at": "G", "quote": "!"}):
            with self.subTest(cue=cue):
                second["recognition"] = cue
                self.problem(packet, "G2 audience.recognition")
        first["emotion"] = "Pendiente"
        self.problem(packet, "G1 audience.emotion")

    def test_a_variant_cannot_change_the_audience_or_the_shared_need(self):
        for field, value in (("scope", "reach"), ("subniche", "Abogados de familia"),
                             ("viewer", "Quien prepara un divorcio"), ("need", "Reunir partidas")):
            with self.subTest(field=field):
                packet = reviewed()
                packet["review"]["openings"][1][field] = value
                self.problem(packet, "G2 audience.conflict")

    def test_review_brief_cannot_override_the_brand_of_the_script(self):
        packet = reviewed()
        packet["script"]["profile"] = "estudio"
        packet["review"]["profile"] = "otra"
        refresh(packet)
        self.problem(packet, "audience.profile")

    def test_pending_text_does_not_complete_any_required_explanation(self):
        packet = reviewed()
        review = packet["review"]
        review["viewer"] = "Por definir"
        review["proofs"]["time"].update(scope="A confirmar.", origin="documented", source="material: a completar")
        first, second = review["openings"]
        first.update(promise="A confirmar", reason="Sin definir")
        second["next"] = [{"trigger": {"at": "B1", "quote": "el taller"}, "promise": "Por completar",
                           "answer": "time", "expects": "comparison"}]
        for code in ("audience.missing", "proof.scope", "proof.source", "G1 promise.missing",
                     "G1 promise.reason", "G2 intrigue.chain"):
            with self.subTest(code=code):
                self.problem(packet, code)

    def test_existing_closing_checks_do_not_replace_review_of_every_opening(self):
        self.problem(workshop(), "review.missing")
        packet = reviewed()
        packet["review"]["openings"].pop()
        self.problem(packet, "G2 review.missing")

    def test_approved_comparison_and_current_timing_cross_the_process_boundary(self):
        packet = reviewed()
        result = subprocess.run([sys.executable, "-I", str(VERIFICATION / "lint_script.py")],
                                input=json.dumps(packet), text=True, capture_output=True, timeout=5)
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["errors"], [])
        self.assertEqual(len(report.get("variants", [])), 2)
        self.assertLess(report["variants"][0]["answerSeconds"], report["variants"][1]["answerSeconds"])
        self.assertEqual([row["answerSeconds"] for row in report["variants"]], [6.8, 8.4])
        self.assertNotIn("recibió una multa", result.stdout)

    def test_emphasis_keeps_punctuation_next_to_the_quote_and_never_adds_a_word(self):
        packet = reviewed()
        expected = check(packet)["variants"]
        packet["script"]["partes"][0]["texto"] += " …"
        packet["script"]["partes"][1]["texto"] = "La foto es de las <em>once</em>."
        refresh(packet)
        result = check(packet)
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["variants"], expected)
        packet["openings"][1]["placa"] = "Las <em>once</em>,<br>justo"
        packet["script"]["partes"][1]["texto"] = "La foto es de las once, justo."
        packet["review"]["proofs"]["time"].update(quote="las once, justo")
        refresh(packet)
        self.problem(packet, "G2 intrigue.spoiler")

    def test_a_partial_amount_or_clock_time_does_not_substantiate_a_claim(self):
        for measurement, prefix, suffix in (("1.500", "1", "500"), ("3,5", "3", "5"), ("11:30", "11", "30")):
            with self.subTest(measurement=measurement):
                packet = reviewed()
                packet["script"]["partes"][1]["texto"] = f"En la foto se lee {measurement}."
                refresh(packet)
                proof = packet["review"]["proofs"]["time"]
                for fragment in (prefix, suffix):
                    proof["quote"] = fragment
                    self.problem(packet, "G1 proof.anchor")
                proof["quote"] = measurement
                self.assertEqual(check(packet)["errors"], [])

    def test_adding_reordering_or_changing_the_reviewed_content_invalidates_it(self):
        changes = [lambda data: data["openings"][1].update(placa="Otro título"),
                   lambda data: data["openings"].reverse(),
                   lambda data: data["openings"][0]["tomas"][0].update(accion="Mostrá la hora."),
                   lambda data: data["script"]["partes"][2].update(texto="Otra línea."),
                   lambda data: data["script"].update(cierre="Mirá el enlace."),
                   lambda data: data["script"]["cierres_extra"].append("Entrá al enlace."),
                   lambda data: data.update(pace=2.8),
                   lambda data: data["notices"].append("[story.jargon] gancho 1")]
        for change in changes:
            with self.subTest(change=change):
                packet = reviewed()
                change(packet)
                self.problem(packet, "review.stale")

    def test_a_cause_cannot_be_answered_by_a_comparison_even_after_review(self):
        packet = reviewed()
        packet["openings"][0]["dice"] = "¿Cómo te va a llegar una multa si el auto estaba en el taller?"
        packet["review"]["openings"][0].update(expects="cause", trigger="Cómo te va a llegar",
                                                promise="¿Cómo fue posible que llegara la multa?")
        refresh(packet)
        self.problem(packet, "G1 promise.mismatch")

    def test_proof_must_exist_in_this_version_before_the_call_to_action(self):
        for at, quote in (("G", "una pista"), ("B1", "No estaba en el taller"), ("C", "Tocá el botón."),
                          ("B2", "once y media"), ("B0", "algo"), ("B2", "   ")):
            with self.subTest(at=at, quote=quote):
                packet = reviewed()
                packet["review"]["proofs"]["time"].update(at=at, quote=quote)
                self.problem(packet, "G1 proof.anchor")

    def test_missing_review_cannot_be_replaced_by_a_checkbox(self):
        for key, value in (("review", True), ("review", {"approved": True}), ("review", [])):
            self.problem({**workshop(), key: value}, "review.missing")
        packet = reviewed()
        packet["review"]["openings"][0]["reason"] = "OK"
        self.problem(packet, "G1 promise.reason")

    def test_facts_examples_demonstrations_and_opinions_need_different_support(self):
        cases = [
            ({"origin": None}, "proof.origin"),
            ({"origin": "documented"}, "proof.source"),
            ({"origin": "documented", "source": "Sí"}, "proof.source"),
            ({"origin": "documented", "source": "javascript:sin-datos"}, "proof.source"),
            ({"origin": "example", "condition": None}, "proof.condition"),
            ({"origin": "example", "condition": {"at": "B1", "quote": "el auto"}}, "proof.example"),
            ({"origin": "example", "condition": {"at": "B3", "quote": "Compará los horarios"}}, "proof.condition"),
            ({"origin": "example", "scope": "OK"}, "proof.scope"),
            ({"origin": "opinion"}, "proof.opinion"),
            ({"origin": "demo", "show": {"at": "B2", "field": "shot", "quote": "Mostrá la foto."}}, "proof.show"),
        ]
        for fields, code in cases:
            with self.subTest(fields=fields):
                packet = reviewed()
                packet["review"]["proofs"]["time"].update(**fields)
                self.problem(packet, code)

    def test_documented_claim_and_visible_demo_can_pass_with_a_specific_source_and_scope(self):
        for fields in ({"origin": "documented", "source": "https://example.org/informe#p2"},
                       {"origin": "documented", "source": "material:comprobante autorizado, página dos"},
                       {"origin": "demo", "show": {"at": "B2", "field": "shot", "quote": "Mostrá la foto."}}):
            with self.subTest(fields=fields):
                packet = reviewed()
                packet["script"]["partes"][1]["tomas"] = [{"accion": "Mostrá la foto."}]
                packet["review"]["proofs"]["time"].update(**fields)
                refresh(packet)
                self.assertEqual(check(packet)["errors"], [])

    def test_a_real_case_cannot_be_invented_and_a_measured_claim_needs_its_condition(self):
        packet = reviewed()
        packet["script"]["forma"] = "caso"
        refresh(packet)
        self.problem(packet, "proof.case")
        packet = reviewed()
        packet["script"]["partes"][1]["texto"] = "Tardó 10 minutos."
        packet["review"]["proofs"]["time"].update(quote="Tardó 10 minutos.", origin="documented",
                                                  source="https://example.org/estudio", condition=None)
        refresh(packet)
        self.problem(packet, "proof.condition")

    def test_closing_audience_use_and_benefit_are_checked_for_the_same_script(self):
        for field, code in (("viewer", "audience.missing"), ("benefit", "sale.benefit"), ("use", "lesson.use")):
            packet = reviewed()
            packet["review"].pop(field)
            self.problem(packet, code)
        packet = reviewed()
        packet["script"].update(pedido={"tipo": "pregunta"}, cierre="¿Qué horario mirarías?")
        refresh(packet)
        self.problem(packet, "C2 closing.request")

    def test_a_direct_tip_can_demonstrate_the_result_immediately_without_a_cta(self):
        packet = reviewed()
        packet["script"].update(intencion="educar", forma="tip", pedido={"tipo": "ninguno"},
                                cierre="", cierres_extra=[], partes=[{"texto": "Una foto, un dato."}])
        packet["openings"] = [{"dice": "Compará los horarios de este ejemplo."}]
        packet["review"].update(openings=[{"mode": "direct", "trigger": "Compará los horarios",
                                           "emotion": "alivio", "recognition": {"at": "G", "quote": "los horarios"},
                                           "pattern": {"id": 11, "motive": "accion",
                                                       "fit": "Muestra cómo comparar dos horarios al instante."},
                                           "promise": "Qué comparar", "expects": "method", "answer": "time",
                                           "reason": "El primer paso se muestra en la apertura."}],
                                use={"at": "G", "quote": "Compará los horarios"})
        packet["review"]["proofs"]["time"].update(at="G", quote="Compará los horarios", kind="method",
                                                  condition={"at": "G", "quote": "este ejemplo"})
        packet["review"].pop("benefit")
        refresh(packet)
        self.assertEqual(check(packet)["errors"], [])

    def test_silent_text_uses_its_description_without_inventing_a_voice_time(self):
        packet = reviewed()
        packet["script"].update(forma="texto_corto", intencion="educar", partes=[], cierre="", cierres_extra=[],
                                descripcion="Ejemplo. La foto es de las once. Compará los horarios. Mirá el enlace.")
        packet["review"]["proofs"]["time"].update(at="D", condition={"at": "D", "quote": "Ejemplo"})
        packet["review"]["use"]["at"] = "D"
        packet["review"].pop("benefit")
        refresh(packet)
        result = check(packet)
        self.assertEqual(result["errors"], [])
        self.assertIsNone(result["variants"][0]["answerSeconds"])
        link = {"trigger": {"at": "D", "quote": "las once"}, "promise": "¿Qué hago con la hora?",
                "answer": "apply", "expects": "method"}
        packet["review"]["openings"][0]["next"] = [link]
        packet["review"]["proofs"]["apply"] = {**packet["review"]["proofs"]["time"],
                                               "kind": "method", "quote": "Compará los horarios"}
        result = check(packet)
        self.assertEqual(result["errors"], [])
        self.assertIsNone(result["variants"][0]["durationSeconds"])
        link["trigger"]["quote"] = "Mirá el enlace"
        self.problem(packet, "G1 intrigue.order")
        packet["script"]["forma"] = "demo"
        refresh(packet)
        self.problem(packet, "closing.request")

    def test_curiosity_needs_a_clue_and_any_belief_must_be_in_this_version(self):
        packet = reviewed()
        packet["review"]["openings"][1].pop("clue")
        self.problem(packet, "G2 intrigue.clue")
        packet = reviewed()
        packet["review"]["openings"][0]["belief"] = {"at": "G", "quote": "Siempre pasa"}
        self.problem(packet, "G1 intrigue.belief")

    def test_the_next_question_must_have_a_real_trigger_and_a_later_answer(self):
        packet = reviewed()
        opening = packet["review"]["openings"][0]
        link = {"trigger": {"at": "B2", "quote": "las once"}, "promise": "¿Qué puedo revisar ahora?",
                "answer": "apply", "expects": "method"}
        opening["next"] = [link]
        self.problem(packet, "G1 proof.missing")
        packet["review"]["proofs"]["apply"] = {**packet["review"]["proofs"]["time"],
                                               "kind": "method", "at": "B3", "quote": "Compará los horarios"}
        self.assertEqual(check(packet)["errors"], [])
        link["trigger"] = {"at": "B3", "quote": "guardar los dos comprobantes"}
        self.problem(packet, "G1 intrigue.order")
        link["trigger"]["quote"] = "Nunca lo dice"
        self.problem(packet, "G1 intrigue.trigger")

    def test_a_revealing_card_or_earlier_caption_needs_a_reason_in_its_own_version(self):
        packet = reviewed()
        packet["openings"][1]["placa"] = "A las <em>once</em>"
        packet["review"]["proofs"]["time"]["reveal"] = "las once"
        refresh(packet)
        self.problem(packet, "G2 intrigue.spoiler")
        packet["review"]["decisions"] = {"G1 intrigue.spoiler": "Se busca explicar el cómo."}
        self.problem(packet, "G2 intrigue.spoiler")
        packet["review"]["decisions"].pop("G1 intrigue.spoiler")
        packet["review"]["decisions"]["G2 intrigue.spoiler"] = "Esta versión muestra el resultado para explicar el método."
        result = check(packet)
        self.assertEqual(result["errors"], [])
        self.assertTrue(any("G2 intrigue.spoiler" in item for item in result["warnings"]))
        packet["script"]["partes"][0]["pantalla"] = "Las once"
        refresh(packet)
        self.problem(packet, "G1 intrigue.spoiler")

    def test_a_causal_opener_triggers_a_review_even_if_both_labels_say_comparison(self):
        packet = reviewed()
        packet["openings"][0]["dice"] = "¿Cómo te va a llegar una multa si el auto estaba en el taller?"
        packet["review"]["openings"][0]["trigger"] = "Cómo te va a llegar"
        refresh(packet)
        self.problem(packet, "G1 intrigue.cause")

    def test_a_long_gap_is_advisory_and_a_direct_tip_does_not_need_suspense(self):
        packet = reviewed()
        packet["script"]["partes"].append({"texto": "Esta explicación sigue. " * 12})
        refresh(packet)
        result = check(packet)
        self.assertEqual(result["errors"], [])
        self.assertTrue(any("G1 intrigue.gap" in issue for issue in result["warnings"]))
        packet["review"]["openings"][0]["mode"] = "direct"
        result = check(packet)
        self.assertFalse(any("G1 intrigue.gap" in issue for issue in result["warnings"]))
        self.assertTrue(any("G2 intrigue.gap" in issue for issue in result["warnings"]))
        self.assertGreater(result["variants"][1]["longestGap"]["seconds"], 10)

    def test_a_late_trigger_is_advisory_for_its_own_opening(self):
        packet = reviewed()
        packet["openings"][0]["dice"] = "El auto está en el taller. " * 4 + packet["openings"][0]["dice"]
        refresh(packet)
        result = check(packet)
        self.assertEqual(result["errors"], [])
        self.assertTrue(any("G1 intrigue.late" in issue for issue in result["warnings"]))
        self.assertFalse(any("G2 intrigue.late" in issue for issue in result["warnings"]))

    def test_an_outcome_can_be_visible_while_the_method_is_still_open(self):
        packet = reviewed()
        packet["openings"][0].update(placa="El horario coincide", dice="¿Cómo lo comprobás?")
        packet["review"]["openings"][0].update(trigger="Cómo lo comprobás", expects="method",
                                              promise="Cómo comprobar la coincidencia", answer="method",
                                              reason="Muestra qué datos contrastar para verificar la coincidencia.")
        packet["review"]["proofs"]["method"] = {
            "kind": "method", "at": "B3", "quote": "Compará los horarios", "origin": "example",
            "condition": {"at": "B1", "quote": "En este ejemplo"},
            "scope": "Permite comprobar si coincide el horario del recibo con la foto."}
        refresh(packet)
        self.assertEqual(check(packet)["errors"], [])
        packet["openings"][0]["placa"] = "Compará los horarios"
        refresh(packet)
        self.problem(packet, "G1 intrigue.spoiler")

    def test_each_notice_requires_a_real_decision_and_video_checks_remain_pending(self):
        packet = reviewed()
        packet["notices"] = ["[story.proof] gancho 1 ≈ 0 s · Mostrá la prueba."]
        refresh(packet)
        self.problem(packet, "kit.1")
        packet["review"]["decisions"] = {"kit.1": "ok"}
        self.problem(packet, "kit.1")
        packet["review"]["decisions"]["kit.1"] = "La orden de trabajo se ve junto a la foto en la segunda toma."
        result = check(packet)
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["pendingVideoChecks"], [8, 9, 10, 11, 12])

    def test_durations_are_specific_to_the_ad_and_do_not_apply_to_other_sellers(self):
        packet = reviewed()
        packet["script"]["profile"] = "multitas"
        refresh(packet)
        self.problem(packet, "G1 profile.duration")
        packet["script"]["profile"] = "tienda"
        refresh(packet)
        self.assertEqual(check(packet)["errors"], [])

    def test_objective_checks_cannot_be_waived_with_editorial_decisions(self):
        packet = reviewed()
        packet["review"]["openings"][0]["expects"] = "cause"
        packet["review"]["decisions"] = {"G1 promise.mismatch": "Es una decisión de esta pieza."}
        self.problem(packet, "G1 promise.mismatch")

    def test_causal_language_and_payment_claims_are_visible_even_before_a_review(self):
        packet = workshop()
        packet["openings"][0]["dice"] = "¿Cómo te va a llegar una multa si el auto estaba en el taller?"
        packet["openings"][1]["dice"] = "¿Te cobran dos veces la misma multa?"
        report = check(packet)
        self.assertTrue(any("G1 intrigue.cause" in warning for warning in report["warnings"]))
        self.assertTrue(any("G2 intrigue.outcome" in warning for warning in report["warnings"]))
        self.assertEqual(report["variants"], [])

    def test_relabeling_an_unexplained_coincidence_as_a_cause_still_needs_a_reason(self):
        packet = reviewed()
        packet["openings"][0]["dice"] = "¿Cómo te va a llegar una multa si el auto estaba en el taller?"
        packet["review"]["openings"][0].update(trigger="Cómo te va a llegar", expects="cause")
        packet["review"]["proofs"]["time"]["kind"] = "cause"
        refresh(packet)
        self.problem(packet, "G1 intrigue.cause")

    def test_a_question_about_a_duplicate_charge_is_not_just_a_photo_comparison(self):
        packet = reviewed()
        packet["openings"][0]["dice"] = "¿Te cobran dos veces la misma multa?"
        packet["review"]["openings"][0].update(trigger="Te cobran", mode="direct")
        refresh(packet)
        self.problem(packet, "G1 intrigue.outcome")

    def test_follow_up_checks_apply_to_direct_advice_and_its_own_disclosures(self):
        packet = reviewed()
        opening = packet["review"]["openings"][0]
        opening.update(mode="direct", next=[{"trigger": {"at": "B1", "quote": "el auto"},
                                            "answer": "missing", "promise": "¿A qué hora?", "expects": "comparison"}])
        self.problem(packet, "G1 proof.missing")
        opening["next"][0]["answer"] = "time"
        packet["script"]["partes"][0]["pantalla"] = "La foto es de las once."
        refresh(packet)
        self.problem(packet, "G1 intrigue.spoiler")

    def test_unrelated_numbers_need_their_own_proof_and_only_on_the_affected_opening(self):
        packet = reviewed()
        packet["openings"][1]["placa"] = "En 10 minutos"
        refresh(packet)
        result = check(packet)
        self.assertEqual(len(result["errors"]), 1, result)
        self.problem(packet, "G2 claim.G.card")
        packet["review"]["openings"][1]["claims"] = [
            {"at": "G", "field": "card", "quote": "10 minutos", "origin": "documented",
             "source": "material:registro de la prueba, minuto dos", "scope": "Tiempo del ejemplo medido.",
             "condition": {"at": "G", "field": "card", "quote": "En esta prueba"}}]
        self.problem(packet, "proof.condition")
        packet["openings"][1]["placa"] = "En esta prueba tardamos 10 minutos"
        refresh(packet)
        self.assertEqual(check(packet)["errors"], [])
        packet["script"]["partes"][2]["texto"] += " Ya somos 100 clientes."
        refresh(packet)
        self.problem(packet, "G1 claim.B3.text")
        self.problem(packet, "G2 claim.B3.text")

    def test_a_conditional_number_already_supported_by_the_answer_is_not_reported_twice(self):
        packet = reviewed()
        packet["script"]["partes"][1]["texto"] = "Pasaron veinte minutos y veinte kilómetros."
        packet["review"]["proofs"]["time"]["quote"] = "veinte minutos y veinte kilómetros"
        refresh(packet)
        self.assertEqual(check(packet)["errors"], [])

    def test_an_opening_with_two_questions_and_a_myth_without_a_belief_need_a_decision(self):
        packet = reviewed()
        packet["openings"][0]["dice"] += " ¿Qué prueba tenés?"
        packet["script"]["forma"] = "mito"
        refresh(packet)
        self.problem(packet, "G1 intrigue.focus")
        self.problem(packet, "G2 intrigue.belief")

    def test_only_the_real_closing_shots_can_support_a_final_result(self):
        packet = reviewed()
        packet["script"].update(pedido={"tipo": "ninguno"}, cierre="Acá se ve la hora.", cierres_extra=[],
                                cierre_tomas=[{"accion": "Mostrá las once."}], tomas=[{"accion": "Un texto ajeno."}])
        packet["review"]["proofs"]["time"].update(at="C", field="shot", quote="Mostrá las once.")
        refresh(packet)
        self.assertEqual(check(packet)["errors"], [])
        packet["review"]["proofs"]["time"]["quote"] = "Un texto ajeno."
        self.problem(packet, "G1 proof.anchor")

    def test_the_single_final_demonstration_can_show_the_answer_when_there_is_no_request(self):
        packet = reviewed()
        packet["script"].update(pedido={"tipo": "ninguno"}, cierres_extra=[],
                                cierre="En este ejemplo podés comparar las horas.",
                                cierre_tomas=[{"accion": "Mostrá las once en la foto y el recibo al lado."}])
        proof = packet["review"]["proofs"]["time"]
        proof.update(at="C", quote="podés comparar las horas", origin="demo",
                     show={"at": "C", "field": "shot", "quote": "Mostrá las once en la foto"})
        refresh(packet)
        result = check(packet)
        self.assertEqual(result["errors"], [])
        self.assertEqual([row["answerAt"] for row in result["variants"]], ["C", "C"])
        proof["condition"] = {"at": "C", "quote": "En este ejemplo"}
        packet["review"]["use"] = {"at": "C", "quote": "comparar las horas"}
        packet["review"]["benefit"] = {"at": "C", "quote": "podés comparar las horas"}
        self.assertEqual(check(packet)["errors"], [])
        proof["show"]["quote"] = "Una toma que no existe"
        self.problem(packet, "G1 proof.show")

    def test_a_request_or_an_alternative_closing_cannot_supply_the_only_demonstration(self):
        for request, alternatives in (("enlace", []), ("ninguno", ["Otra forma de terminar."])):
            with self.subTest(request=request, alternatives=alternatives):
                packet = reviewed()
                packet["script"].update(pedido={"tipo": request}, cierres_extra=alternatives,
                                        cierre_tomas=[{"accion": "Mostrá la foto y el recibo."}])
                packet["review"]["proofs"]["time"].update(
                    origin="demo", show={"at": "C", "field": "shot", "quote": "Mostrá la foto y el recibo."})
                refresh(packet)
                self.problem(packet, "G1 proof.show")
                closing = {"at": "C", "quote": "Tocá el botón"}
                packet["review"].update(use=closing, benefit=closing)
                packet["review"]["proofs"]["time"]["condition"] = closing
                for code in ("proof.condition", "lesson.use", "sale.benefit"):
                    self.problem(packet, f"G1 {code}")


class ResearchExamplesTests(unittest.TestCase):
    studies = VERIFICATION.parent / "skill-rules/estudios"

    def test_the_two_photos_show_three_different_ways_to_deliver_on_one_body(self):
        example = json.loads((self.studies / "hook-example.json").read_text(encoding="utf-8"))
        review = json.loads((self.studies / "hook-example.review.json").read_text(encoding="utf-8"))
        packet = {"openings": [example["gancho"], *example["ganchos_extra"]],
                  "script": {**example, "partes": example["lineas"], "cierre": example["cierre"]["texto"]},
                  "notices": [], "review": review, "pace": 2.58}
        # The actual kit also adds formatting fields. Its saved fingerprint is checked in test_script_kit.
        refresh(packet)
        result = check(packet)
        self.assertEqual(result["errors"], [])
        self.assertEqual([row["answerAt"] for row in result["variants"]], ["B3", "B2", "B2"])
        self.assertEqual([row.get("questions") for row in result["variants"]], [1, 2, None])

    def test_the_39_observations_support_a_prompt_for_review_with_exceptions_in_both_groups(self):
        study = json.loads((self.studies / "teaching-with-intrigue/study.json").read_text(encoding="utf-8"))
        gaps = {"high": [], "low": []}
        for channel in study["channels"]:
            for video in channel["videos"]:
                observed = video["longest_gap"]
                seconds = 0 if observed == "Ninguno" else int(re.search(r"(\d+) s\b", observed)[1])
                gaps[video["performance"]].append(seconds)
        observed_groups = {group: (len(values), median(values), sum(gap > GAP_REVIEW_SECONDS for gap in values))
                           for group, values in gaps.items()}
        self.assertEqual(observed_groups, {"high": (19, 8, 6), "low": (20, 23.5, 18)})

    def test_measured_question_intervals_include_overlaps_and_the_tail(self):
        study_path = self.studies / "teaching-with-intrigue/study.json"
        study = json.loads(study_path.read_text(encoding="utf-8"))
        recordings = [study["reel_seconds"], 46, 46]
        self.assertEqual(len(study["timelines"]), len(recordings))
        for timeline, duration, expected in zip(study["timelines"], recordings, [15.0, 8.4, 10.4]):
            intervals = [(question["opens"], question["closes"]) for question in timeline["questions"]]
            self.assertEqual(longest_gap(duration, intervals)["seconds"], expected, timeline["name"])

    def test_gap_in_the_middle_and_the_first_second_count_too(self):
        self.assertEqual(longest_gap(16, [(12, 15), (1, 4)]), {"from": 4, "to": 12, "seconds": 8})
        self.assertEqual(longest_gap(9, [(5, 9)])["seconds"], 5)
        self.assertEqual(longest_gap(30, [])["seconds"], 30)
        self.assertEqual(longest_gap(10, [(0, 10), (3, 4)])["seconds"], 0)
        with self.assertRaises(ValueError):
            longest_gap(9, [(3, 2)])
