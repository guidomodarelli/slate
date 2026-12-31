"""A script needs a second reading that its author cannot write, skip or carry over to another version."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from test_script_lint import VERIFICATION, check, refresh, reviewed

import read_script
from read_script import ReadingError
from script_lint.contrast import evidence_points
from script_lint.critique import PERSPECTIVES, critique_key, openings_key
from script_lint import rubric
from script_lint.rubric import WEIGHTS, decide, grade, rubric_id, total

READER = VERIFICATION / "read_script.py"
FINDINGS = {
    "viewer": "Se entiende que hay una multa y falta saber qué hora discutir.",
    "hooks": "La segunda apertura pide mirar la foto antes de explicar el trámite.",
    "desire": "El comprobante sirve para pedir que revisen la hora.",
    "retention": "El dato de la hora llega antes de repetir la premisa.",
    "interaction": "Se la mandaría a quien tiene el auto en el taller.",
    "skeptic": "Una coincidencia de horarios no demuestra quién manejaba.",
}
QUOTES = {
    "viewer": {"at": "G1", "quote": "Qué horario"}, "hooks": {"at": "G2", "quote": "una pista"},
    "desire": {"at": "B3", "quote": "guardar los dos comprobantes"}, "retention": {"at": "B2", "quote": "las once"},
    "interaction": {"at": "B1", "quote": "en el taller"}, "skeptic": {"at": "B2", "quote": "La foto es de las once"},
}


def scored(value=8, **changes):
    evidence = {"at": "B2", "quote": "las once"}
    return {key: {**evidence, "score": changes.get(key, value), "why": "La hora se ve en los dos papeles."}
            for key in WEIGHTS}


def contrasted(review):
    """What the reader concludes from each passage, in their own words."""
    return [{"by": "Lectura externa", "at": point["at"], "field": point["field"], "quote": point["quote"],
             "concludes": f"Por sí sola, esta frase {number} deja comparar dos horas del mismo día.", "verdict": "supports"}
            for number, point in enumerate(evidence_points(review).values(), 1)]


def step_for(at, sample):
    field, quote = next((field, values[0]) for field, values in sample.items() if values)
    return {"at": at, "field": field, "quote": quote, "understood": "Identifiqué el momento del trámite.",
            "expects": "Que se vea el recibo.", "question": "¿Coinciden las horas?", "choice": "stay",
            "why": "Necesito comparar los datos."}


def freeze(critique):
    """Represent a separate synthetic pass after changing the sample in a test."""
    first = critique["first"]
    first["response"] = read_script.response_key(first, critique["transfer"], critique["utility"])


def finish(script, folder, critique=None, reader="Lectura externa"):
    reply = read_script.reveal(script, folder)
    if "first" in reply:
        return reply
    while reply["at"] != "final":
        step = step_for(reply["at"], reply["muestra"])
        reply = read_script.reveal(script, folder, dict(step, by=reader))
    task = {"at": "G1", "quote": read_script.openings_of(script)[0]["dice"],
            "situation": "Recibí una multa.", "without": "Miraría el recibo.", "why": "Puedo verificar la hora.",
            "verdict": "useful"}
    final = {"by": reader, "at": "final", "summary": "Comparo las horas de ambos papeles.",
             "transfer": {"none": "Solo busca mostrar una foto."}, "utility": task}
    if critique:
        final.update(transfer=critique["transfer"], utility=critique["utility"],
                     summary=critique.get("summary", final["summary"]))
    return read_script.reveal(script, folder, final)


def critiqued(packet=None):
    packet = packet or reviewed()
    refresh(packet)
    packet["review"]["critique"] = {
        "fingerprint": packet["review"]["fingerprint"], "author": "Sesión de guion",
        "readers": [{"by": "Lectura externa", "context": "clean"}],
        "utility": {"at": "B1", "quote": "en el taller", "situation": "Me llegó una multa.",
                    "without": "Tendría que buscar a mano los dos horarios.",
                    "why": "La comparación descubre una contradicción.", "verdict": "useful"},
        "first": {"context": "clean", "steps": [step_for(at, sample) for at, sample in read_script.passages(packet["script"])],
                  "summary": "Los dos horarios no coinciden. Puedo pedir una revisión.",
                  "by": "Lectura externa", "openings": openings_key(packet["openings"]),
                  "version": read_script.reading_version(packet["script"], packet["openings"]), "medium": "script",
                  "shown": [f"G{number}" for number in range(len(packet["openings"]), 0, -1)],
                  "reactions": {f"G{number}": {"seconds": {"1": "Alguien mira un papel.", "3": "Es una multa.",
                                                           "6": "Hay dos horarios distintos."},
                                               "secondLine": "Pierde el papel, que es lo que ubica.",
                                               "understood": "Hay una multa con un horario raro.",
                                               "expects": "Saber cuál de las horas no coincide.",
                                               "leave": "Si tarda en mostrar los dos papeles."}
                                for number in range(1, len(packet["openings"]) + 1)}},
        "perspectives": {key: {"by": "Lectura externa", **QUOTES[key], "finding": FINDINGS[key], "verdict": "clear"}
                         for key in PERSPECTIVES},
        "disagreements": [], "scores": scored(), "blockers": [],
        "best": {"at": "G2", "why": "Pide mirar la foto antes de explicar nada."},
        "proposal": "Mostrar los dos papeles juntos desde el primer segundo.",
        "map": [{"at": "B1", "quote": "en el taller", "change": "clue", "question": "¿Qué hora dice la multa?",
                 "lost": "No se sabe dónde estaba el auto."},
                {"at": "B2", "quote": "las once", "change": "proof", "question": "¿Qué hago con los dos papeles?",
                 "lost": "Desaparece la hora que contradice al taller."},
                {"at": "B3", "quote": "guardar los dos comprobantes", "change": "payoff", "question": "none",
                 "lost": "La persona no sabe qué hacer con lo que descubrió."}],
        "risk": {"at": "B1", "quote": "en el taller", "why": "Todavía no se ve ningún papel.",
                 "fix": "Mostrar el comprobante mientras se nombra.", "effect": "Que se entienda antes la contradicción.",
                 "basis": "hypothesis"},
        "contrast": contrasted(packet["review"]),
        "action": {"kind": "share", "at": "B3", "quote": "guardar los dos comprobantes",
                   "why": "Le sirve a quien tiene el auto en el taller."},
        "order": {"alternative": "Empezar por la hora de la foto y después el taller.", "keep": "original",
                  "why": "Sin el taller la hora no llama la atención."},
        "transfer": {"case": "El auto estaba en un lavadero hasta las tres y la foto es de las dos.",
                     "answer": "Pediría que revisen la hora con el ticket del lavadero.", "verdict": "solved",
                     "at": "B3", "quote": "Compará los horarios"},
    }
    packet["review"]["critique"]["perspectives"]["skeptic"]["test"] = (
        "Sin la foto todavía hay una hora en el recibo, pero nada permite contrastarla.")
    freeze(packet["review"]["critique"])
    return packet


class CritiqueTests(unittest.TestCase):
    def problem(self, packet, code):
        report = check(packet)
        self.assertTrue(any(f"[critique.{code}]" in issue for issue in report["errors"]), report["errors"])
        self.assertFalse(report["reading"]["approved"])

    def test_six_perspectives_with_evidence_and_a_responsible_reader_approve_the_script(self):
        report = check(critiqued())
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["warnings"], [])
        reading = report["reading"]
        self.assertEqual((reading["decision"], reading["score"], reading["approved"], reading["pendingScores"]),
                         ("candidate", "8", True, []))
        self.assertEqual(reading["critique"], critique_key(critiqued()["review"]["critique"]))
        self.assertEqual(reading["rubric"], rubric_id())

    def test_an_alternate_closing_can_keep_its_literally_anchored_observation(self):
        packet = critiqued()
        critique = packet["review"]["critique"]
        entry = {"at": "C2", "quote": "Mirá el ejemplo en el enlace.", "change": "none", "question": "none",
                 "why": "El caso de los horarios ya se mostró.", "effect": "Falta explicar qué aporta el enlace.",
                 "fix": "Decí qué recurso se encuentra en el enlace."}
        critique["map"].append(entry)

        report = check(packet)

        self.assertEqual(report["errors"], [], "El cierre alternativo leído debe admitir un hallazgo en su frase.")
        self.assertEqual(report["reading"]["decision"], "rewrite", "El hallazgo debe pesar sobre el dictamen.")
        observation, = [item for item in report["reading"]["observations"] if item["at"] == "C2"]
        self.assertEqual((observation["quote"], observation["intervals"]), (entry["quote"], {}),
                         "Una opción de cierre conserva su cita sin adjudicarse segundos de una grabación.")

        entry["quote"] = packet["script"]["cierre"]
        self.problem(packet, "map")
        entry["quote"] = "Mirá el ejemplo en el enlace."
        entry["at"] = "C3"
        self.problem(packet, "map")

    def test_an_alternate_closing_cannot_supply_the_motive_shared_by_all_versions(self):
        packet = critiqued()
        critique = packet["review"]["critique"]
        critique["action"].update(at="C2", quote="el ejemplo en el enlace")
        self.problem(packet, "action")

    def test_an_alternate_closing_does_not_prove_transfer_or_utility(self):
        for section in ("transfer", "utility"):
            with self.subTest(section=section):
                packet = critiqued()
                critique = packet["review"]["critique"]
                critique[section].update(at="C2", quote=packet["script"]["cierres_extra"][0])
                freeze(critique)
                self.problem(packet, section)

    def test_an_alternate_closing_cannot_support_the_shared_promise_score(self):
        packet = critiqued()
        critique = packet["review"]["critique"]
        critique["scores"]["promise"].update(at="C2", quote=packet["script"]["cierres_extra"][0])
        self.problem(packet, "score.promise")

    def test_the_third_closing_can_have_its_own_finding(self):
        packet = reviewed()
        ending = "Abrí el enlace para comparar los dos horarios."
        packet["script"]["cierres_extra"].append(ending)
        critique = critiqued(packet)["review"]["critique"]
        critique["map"].append({"at": "C3", "quote": ending, "change": "none", "question": "none",
                                "why": "Repite una comparación ya hecha.", "effect": "Falta un motivo para abrirlo.",
                                "fix": "Decí qué dato se encuentra en el enlace."})

        report = check(packet)

        self.assertEqual(report["errors"], [], "El tercer cierre existe. Citá esa opción con su número.")
        observation, = [item for item in report["reading"]["observations"] if item["at"] == "C3"]
        self.assertEqual((observation["quote"], observation["intervals"]), (ending, {}))
        self.assertFalse(report["reading"]["approved"])

    def test_a_clear_perspective_cannot_be_based_only_on_an_unselected_closing(self):
        packet = critiqued()
        view = packet["review"]["critique"]["perspectives"]["desire"]
        view.update(at="C2", quote=packet["script"]["cierres_extra"][0])
        self.problem(packet, "desire")

        view.update(verdict="objection", effect="El destino no explica qué verá la persona.",
                    fix="Nombrá lo que va a encontrar en el enlace.")
        report = check(packet)
        self.assertEqual(report["errors"], [], "La objeción queda en la opción que sí la contiene.")
        self.assertTrue(any(item["at"] == "C2" for item in report["reading"]["observations"]))

    def test_the_transfer_case_cannot_repeat_an_alternate_closing(self):
        packet = critiqued()
        critique = packet["review"]["critique"]
        critique["transfer"]["case"] = packet["script"]["cierres_extra"][0]
        freeze(critique)
        self.problem(packet, "transfer")

    def test_bad_editorial_weights_leave_the_reading_pending(self):
        invalid = (
            {"hook": 40},
            {"hook": -5, "idea": 40},
            {"hook": 120, "idea": -85},
        )
        for weights in invalid:
            with self.subTest(weights=weights), mock.patch.dict(WEIGHTS, weights):
                result = check(critiqued())
                self.assertTrue(
                    any("[critique.weights]" in issue for issue in result["errors"]),
                    "ERROR: se admitieron pesos editoriales inválidos. POR QUÉ: la nota puede liberar una grabación. "
                    "CÓMO: verificá los pesos de verification/script_lint/rubric.py antes de evaluar.",
                )
                self.assertEqual(result["reading"], {"decision": "pending", "score": None, "approved": False})

    def test_other_weights_or_limits_are_another_rubric(self):
        known = {rubric_id()}
        for name, value in (("WEIGHTS", {**WEIGHTS, "hook": 25, "idea": 10}), ("MINIMUMS", {}), ("CANDIDATE_FROM", 9)):
            with self.subTest(name=name), mock.patch.object(rubric, name, value):
                self.assertNotIn(rubric_id(), known, "ERROR: dos rúbricas parecen la misma. POR QUÉ: sus notas se compararían. "
                                                     "CÓMO: revisá rubric_id en script_lint/rubric.py.")
                known.add(rubric_id())

    def test_the_countercheck_is_required_even_when_the_reader_agrees(self):
        packet = critiqued()
        skeptic = packet["review"]["critique"]["perspectives"]["skeptic"]
        del skeptic["test"]
        self.problem(packet, "skeptic")
        for value in ("OK", None, skeptic["finding"].upper(), skeptic["finding"].rstrip("."), skeptic["quote"]):
            with self.subTest(value=value):
                skeptic["test"] = value
                self.problem(packet, "skeptic")

    def test_a_prior_verdict_cannot_supply_the_blind_reading_or_erase_a_rejection(self):
        packet = critiqued()
        critique = packet["review"]["critique"]
        critique["readers"][0].update(context="exposed", saw="Ya conocía el dictamen del autor.")
        result = check(packet)
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["reading"]["decision"], "pending")
        self.assertFalse(result["reading"]["approved"])
        packet["script"]["estado"] = "por grabar"
        self.problem(packet, "decision")
        critique["scores"] = scored(6)
        self.assertEqual(check(packet)["reading"]["decision"], "replan")

    def test_the_author_cannot_approve_alone_even_with_a_different_spelling(self):
        packet = critiqued()
        for author in ("Lectura externa", "  LECTURA   externa "):
            packet["review"]["critique"]["author"] = author
            with self.subTest(author=author):
                self.problem(packet, "alone")
        packet = critiqued()
        packet["review"]["critique"]["perspectives"]["skeptic"]["by"] = "Sesión de guion"
        self.problem(packet, "skeptic")

    def test_every_perspective_is_required_with_its_own_literal_evidence(self):
        for key in PERSPECTIVES:
            packet = critiqued()
            del packet["review"]["critique"]["perspectives"][key]
            with self.subTest(missing=key):
                self.problem(packet, key)
            packet = critiqued()
            packet["review"]["critique"]["perspectives"][key]["quote"] = "Una frase que nadie dice"
            with self.subTest(invented=key):
                self.problem(packet, key)

    def test_no_objection_is_a_valid_answer_and_padding_is_not(self):
        packet = critiqued()
        views = packet["review"]["critique"]["perspectives"]
        self.assertEqual(check(packet)["errors"], [])
        views["skeptic"]["verdict"] = "objection"
        self.problem(packet, "skeptic")
        views["skeptic"]["fix"] = "Aclarar en B2 que la hora orienta la consulta."
        self.problem(packet, "skeptic")
        views["skeptic"]["effect"] = "Alguien podría atribuirle el viaje a otra persona."
        self.assertEqual(check(packet)["errors"], [])
        views["skeptic"]["finding"] = views["viewer"]["finding"]
        self.problem(packet, "skeptic")

    def test_disagreements_keep_both_positions_and_stay_pending_until_they_are_settled(self):
        packet = critiqued()
        entry = {"about": "Cuándo mostrar la hora",
                 "between": [{"by": "Sesión de guion", "position": "Reservarla hasta B2."},
                             {"by": "Lectura externa", "position": "Mostrarla en la placa."}]}
        packet["review"]["critique"]["disagreements"] = [entry]
        report = check(packet)
        self.assertEqual((report["errors"], report["reading"]["decision"]), ([], "pending"))
        entry["resolution"] = "Se reserva porque es la respuesta que promete la apertura."
        self.problem(packet, "disagreements")
        entry.update(at="B2", quote="Todos los lectores coincidieron")
        self.problem(packet, "disagreements")
        entry.update(at="C2", quote=packet["script"]["cierres_extra"][0])
        self.problem(packet, "disagreements")
        entry.update(at="B2", quote="La foto es de las once")
        self.assertTrue(check(packet)["reading"]["approved"])
        for between in (entry["between"][:1], entry["between"][:1] * 2):
            entry["between"] = between
            self.problem(packet, "disagreements")

    def test_without_a_second_reading_a_script_is_only_a_proposal(self):
        packet = reviewed()
        packet["script"]["estado"] = "en revisión"
        refresh(packet)
        report = check(packet)
        self.assertEqual(report["errors"], [])
        self.assertTrue(any("[critique.missing]" in issue for issue in report["warnings"]))
        self.assertEqual(report["reading"]["decision"], "pending")
        for status in ("por grabar", "grabado", None, ""):
            packet["script"]["estado"] = status
            if status is None:
                packet["script"].pop("estado")
            refresh(packet)
            with self.subTest(status=status):
                self.problem(packet, "missing")
        self.assertEqual(check(critiqued(packet))["errors"], [])

    def test_approving_a_script_does_not_expire_its_reading(self):
        packet = critiqued()
        packet["script"]["estado"] = "por grabar"
        report = check(packet)
        self.assertEqual(report["errors"], [])
        self.assertTrue(report["reading"]["approved"])

    def test_a_known_bias_cannot_be_replaced_by_a_second_entry(self):
        packet = critiqued()
        packet["review"]["critique"]["readers"] = [
            {"by": "Lectura externa", "context": "exposed", "saw": "Conocía el cierre anterior."},
            {"by": "lectura  externa", "context": "clean"}]
        self.problem(packet, "readers")

    def test_the_reading_order_stays_next_to_the_reaction(self):
        for shown in (None, [], ["G1"], ["G1", "G1"], "G1G2"):
            packet = critiqued()
            packet["review"]["critique"]["first"]["shown"] = shown
            with self.subTest(shown=shown):
                self.problem(packet, "first")

    def test_the_first_reaction_belongs_to_a_reader(self):
        packet = critiqued()
        packet["review"]["critique"]["first"]["by"] = "Sesión de guion"
        self.problem(packet, "first")

    def test_a_reading_never_approves_another_version_and_recovers_with_a_new_one(self):
        packet = critiqued()
        packet["script"]["partes"][-1]["texto"] += " Mirá la hora otra vez."
        refresh(packet)
        report = check(packet)
        self.assertTrue(any("[critique.stale]" in issue for issue in report["warnings"]))
        self.assertFalse(report["reading"]["approved"])
        self.assertTrue(check(critiqued(packet))["reading"]["approved"])

    def test_the_first_reaction_survives_a_different_final_decision(self):
        packet = critiqued()
        critique = packet["review"]["critique"]
        critique["scores"] = scored(6)
        report = check(packet)
        self.assertEqual((report["errors"], report["reading"]["decision"]), ([], "replan"))
        self.assertIn("horario raro", critique["first"]["reactions"]["G1"]["understood"])
        critique["first"]["openings"] = "otra versión"
        self.problem(packet, "first")

    def test_a_reader_who_knew_the_ending_declares_it(self):
        packet = critiqued()
        reader = packet["review"]["critique"]["readers"][0]
        reader["context"] = "exposed"
        self.problem(packet, "context")
        reader["saw"] = "Leyó el cierre en una versión anterior."
        report = check(packet)
        self.assertEqual(report["errors"], [])
        self.assertTrue(any("[critique.context]" in issue and "versión anterior" in issue for issue in report["warnings"]))


class RubricTests(unittest.TestCase):
    def test_the_weights_add_up_and_the_thresholds_apply_before_rounding(self):
        self.assertEqual(sum(WEIGHTS.values()), 100)
        for value, decision in ((6.99, "replan"), (7, "rewrite"), (7.99, "rewrite"), (8, "candidate"),
                                (8.99, "candidate"), (9, "priority"), (10, "priority")):
            with self.subTest(value=value):
                self.assertEqual(decide({key: grade(value) for key in WEIGHTS}), decision)
        nearly = {key: grade(8) for key in WEIGHTS} | {"interaction": grade(7.9)}
        self.assertEqual((str(total(nearly)), decide(nearly)), ("7.995", "rewrite"))

    def test_each_weight_changes_the_result_by_its_own_share(self):
        base = {key: grade(8) for key in WEIGHTS}
        for key, weight in WEIGHTS.items():
            with self.subTest(criterion=key):
                self.assertEqual(total(base | {key: grade(9)}) * 100, 800 + weight)

    def test_a_misleading_promise_or_a_weak_hook_blocks_a_high_average(self):
        for key in ("hook", "credibility"):
            packet = critiqued()
            packet["review"]["critique"]["scores"] = scored(10, **{key: 4.9})
            with self.subTest(criterion=key):
                self.assertEqual(check(packet)["reading"]["decision"], "blocked")
        packet = critiqued()
        packet["review"]["critique"].update(scores=scored(10), blockers=[
            {"at": "B3", "quote": "La app arma un borrador", "why": "La demostración nunca muestra ese borrador.",
             "effect": "No se puede juzgar si el borrador sirve antes de aplicar el método.",
             "fix": "Mostrar el borrador o sacar la frase."}])
        report = check(packet)
        self.assertEqual((report["errors"], report["reading"]["decision"], report["reading"]["approved"]),
                         ([], "blocked", False))

    def test_missing_evidence_stays_pending_without_a_made_up_score(self):
        packet = critiqued()
        scores = packet["review"]["critique"]["scores"]
        scores["interaction"] = {"pending": "Falta ver la demostración grabada."}
        report = check(packet)
        self.assertEqual((report["errors"], report["reading"]["decision"], report["reading"]["score"]),
                         ([], "pending", None))
        scores.update({key: {**scored()["hook"], "score": 5} for key in WEIGHTS if key != "interaction"})
        self.assertEqual(check(packet)["reading"]["decision"], "replan")
        for invalid in ({"pending": "Falta ver la demostración.", "score": 9}, {"score": 9}, {**scored()["hook"], "score": True},
                        {**scored()["hook"], "score": 11}, {**scored()["hook"], "score": float("nan")}, None):
            scores["interaction"] = invalid
            with self.subTest(invalid=invalid):
                self.assertTrue(any("critique.score.interaction" in issue for issue in check(packet)["errors"]))


class ObservationTests(unittest.TestCase):
    """What a page can place next to each phrase."""

    def test_an_error_an_opinion_and_a_prediction_are_told_apart(self):
        packet = critiqued()
        critique = packet["review"]["critique"]
        critique["scores"] = scored(10)
        critique["blockers"] = [
            {"at": "B2", "quote": "las once", "why": "La foto dice las diez.", "fix": "Decir las diez.",
             "effect": "Quien mira compararía una hora equivocada.",
             "fact": "Foto autorizada, abajo a la derecha."},
            {"at": "G2", "quote": "una pista", "why": "Anuncia algo que no se muestra.",
             "effect": "Queda abierta la pregunta de cuál de las dos horas corresponde.", "fix": "Mostrar la pista."}]
        critique["perspectives"]["skeptic"].update(verdict="objection", fix="Aclarar que no prueba quién manejaba.",
                                                  effect="El espectador podría responsabilizar a alguien que no manejaba.")
        critique["map"][0].update(change="none", fix="Sacar el taller.", why="Se repite lo que ya se dijo del taller.",
                                    effect="Se demora la comparación sin aportar ningún horario.")
        report = check(packet)
        self.assertEqual(report["errors"], [])
        # the best average does not lift a rejection
        self.assertEqual((report["reading"]["decision"], report["reading"]["score"], report["reading"]["approved"]),
                         ("blocked", "10", False))
        found = report["reading"]["observations"]
        self.assertEqual([(entry["kind"], entry["at"], entry["quote"]) for entry in found], [
            ("error", "B2", "las once"), ("editorial", "G2", "una pista"),
            ("editorial", "B2", "La foto es de las once"), ("editorial", "B1", "en el taller"),
            ("estimate", "B1", "en el taller")])
        self.assertEqual({key for entry in found for key in entry}, {"at", "field", "quote", "kind", "severity", "reason", "fix", "intervals"})
        self.assertTrue(all(entry["reason"] and entry["fix"] for entry in found))
        # how it was checked can name private material
        self.assertNotIn("Foto autorizada", json.dumps(report["reading"], ensure_ascii=False))

    def test_a_blocker_needs_a_consequence_besides_the_observed_difference(self):
        packet = critiqued()
        critique = packet["review"]["critique"]
        observed = "La foto muestra las diez y la voz dice las once."
        effect = "Quien mira reclamaría por la hora equivocada."
        critique["blockers"] = [
            {"at": "B2", "quote": "las once", "why": observed, "fix": "Decir las diez.",
             "fact": "Registro de prueba reservado."}]
        diagnosis = ("ERROR: se admite un hallazgo sin explicar su consecuencia. POR QUÉ: una diferencia no indica "
                     "qué cambia para quien mira. CÓMO: exigí effect en el bloqueo y conservalo en reading.observations.")
        missing = check(packet)
        self.assertTrue(any("critique.blockers" in issue and "effect" in issue for issue in missing["errors"]), diagnosis)
        critique["blockers"][0]["effect"] = effect
        report = check(packet)
        self.assertEqual(report["errors"], [], diagnosis)
        blocker = report["reading"]["observations"][0]
        self.assertIn(observed, blocker["reason"], diagnosis)
        self.assertIn(effect, blocker["reason"], diagnosis)
        self.assertNotIn("Registro de prueba reservado", json.dumps(blocker, ensure_ascii=False), diagnosis)

    def test_the_same_finding_as_a_blocker_and_an_objection_appears_once(self):
        packet = critiqued()
        critique = packet["review"]["critique"]
        view = critique["perspectives"]["skeptic"]
        fix = "Aclarar qué demuestra la hora de la foto."
        effect = "Se podría atribuir la multa a quien no estaba manejando."
        view.update(verdict="objection", fix=fix, effect=effect)
        blocker = {"at": view["at"], "quote": view["quote"], "why": view["finding"], "fix": fix, "effect": effect}
        for extra, kind in (({}, "editorial"), ({"fact": "Foto autorizada, abajo a la derecha."}, "error")):
            with self.subTest(kind=kind):
                critique["blockers"] = [{**blocker, **extra}]
                report = check(packet)
                self.assertEqual(report["errors"], [])
                found = [entry for entry in report["reading"]["observations"] if entry["reason"] == f"{view['finding']} {effect}"]
                self.assertEqual([(entry["kind"], entry["severity"]) for entry in found], [(kind, "blocking")],
                                 "Mostrá una sola vez el hallazgo y conservá la gravedad que impide aprobar.")

    def test_an_observation_names_its_severity_and_the_clock_of_each_opening(self):
        packet = critiqued()
        critique = packet["review"]["critique"]
        critique["blockers"] = [
            {"at": "B2", "quote": "las once", "why": "La foto dice las diez.", "fix": "Decir las diez.",
             "effect": "Quien mira compararía una hora equivocada.",
             "fact": "Foto autorizada, abajo a la derecha."}]
        report = check(packet)
        diagnosis = ("ERROR: falta la gravedad o el intervalo de la versión. POR QUÉ: un mismo tramo del cuerpo "
                     "puede empezar en instantes diferentes después de cada apertura. CÓMO: revisá observations "
                     "en verification/script_lint/observations.py con el Timeline de cada apertura.")
        self.assertEqual(report["errors"], [], diagnosis)
        blocker, *other = report["reading"]["observations"]
        self.assertEqual(blocker.get("severity"), "blocking", diagnosis)
        self.assertEqual([point.get("severity") for point in other], ["advice"], diagnosis)
        self.assertEqual(set(blocker.get("intervals", {})), {"G1", "G2"}, diagnosis)
        first = blocker["intervals"]["G1"]
        second = blocker["intervals"]["G2"]
        self.assertEqual({first["source"], second["source"]}, {"estimated"}, diagnosis)
        words = [len(opening["dice"].split()) for opening in packet["openings"]]
        self.assertAlmostEqual(second["start"] - first["start"], (words[1] - words[0]) / packet["pace"],
                               places=1, msg=diagnosis)
        self.assertGreater(first["end"], first["start"], diagnosis)

    def test_a_prediction_stays_distinct_from_a_finding_with_the_same_words(self):
        packet = critiqued()
        critique = packet["review"]["critique"]
        risk = critique["risk"]
        critique["blockers"] = [{"at": risk["at"], "quote": risk["quote"], "why": risk["why"], "fix": risk["fix"],
                                "effect": risk["effect"]}]
        report = check(packet)
        self.assertEqual(report["errors"], [])
        found = [entry for entry in report["reading"]["observations"] if entry["reason"] == f"{risk['why']} {risk['effect']}"]
        self.assertEqual([(entry["kind"], entry["severity"]) for entry in found],
                         [("editorial", "blocking"), ("estimate", "advice")],
                         "Conservá la predicción como tal aunque el dictamen observe el mismo tramo.")

    def test_a_shot_observation_does_not_claim_a_speech_interval(self):
        packet = critiqued()
        action = packet["openings"][0]["tomas"][0]["accion"]
        packet["review"]["critique"]["blockers"] = [
            {"at": "G1", "field": "shot", "quote": action,
             "why": "El plano no muestra el dato que necesita la comparación.",
             "effect": "No se puede decidir qué horario corresponde al comprobante.",
             "fix": "Mostrá las dos horas juntas para poder compararlas."}]
        report = check(packet)
        diagnosis = ("ERROR: un hallazgo de cámara tiene tiempo de locución. POR QUÉ: el guion indica la acción "
                     "pero no cuándo ocurre. CÓMO: conservá el plano como ancla y dejá el intervalo pendiente.")
        self.assertEqual(report["errors"], [], diagnosis)
        blocker = report["reading"]["observations"][0]
        self.assertEqual((blocker["at"], blocker["field"], blocker["intervals"]), ("G1", "shot", {}), diagnosis)

    def test_a_guarantee_on_a_card_stays_blocked_until_the_claim_is_removed(self):
        packet = reviewed()
        card = "Consultas garantizadas."
        packet["script"]["partes"][0]["pantalla"] = card
        critiqued(packet)
        blocker = {"at": "B1", "field": "card", "quote": card,
                   "why": "La vista solo muestra el acceso al mensaje preparado.",
                   "effect": "El cartel permite entender que se recibirá al menos una consulta.",
                   "fix": "Mostrá dónde se puede abrir la consulta."}
        packet["review"]["critique"]["blockers"] = [blocker]

        reading = check(packet)
        self.assertEqual(reading["reading"]["decision"], "blocked")
        self.assertTrue(any("[B1 sale.guarantee]" in warning for warning in reading["warnings"]))
        finding = reading["reading"]["observations"][0]
        self.assertEqual((finding["at"], finding["field"], finding["severity"]), ("B1", "card", "blocking"))

        packet["script"]["partes"][0]["pantalla"] = "Dónde abrir una consulta."
        self.assertTrue(any("[review.stale]" in error for error in check(packet)["errors"]))
        critiqued(packet)
        corrected = check(packet)
        self.assertEqual(corrected["errors"], [])
        self.assertFalse(any("sale.guarantee" in warning for warning in corrected["warnings"]))
        self.assertNotEqual(corrected["reading"]["decision"], "blocked")

    def test_a_measured_risk_is_no_longer_a_prediction_and_a_weak_proof_is_an_objection(self):
        packet = critiqued()
        critique = packet["review"]["critique"]
        critique["risk"].update(basis="measured", source="Retención del segundo 4 en la prueba.")
        weak = critique["contrast"][0]
        weak.update(verdict="insufficient", missing="Falta la hora del comprobante.",
                    effect="Sin la segunda hora nadie puede comprobar la diferencia.")
        reading = check(packet)["reading"]
        self.assertEqual([entry["kind"] for entry in reading["observations"]], ["editorial", "editorial"])
        self.assertEqual((reading["decision"], reading["observations"][0]["severity"]), ("blocked", "blocking"),
                         "ERROR: el aviso minimiza una prueba insuficiente. POR QUÉ: el lector no puede aprobar la "
                         "promesa con esa cita. CÓMO: conservá la gravedad del contraste en observations.py.")
        self.assertEqual(reading["observations"][0]["fix"], "Falta la hora del comprobante.")
        self.assertEqual(reading["observations"][0]["field"], weak["field"])

    def test_a_clean_reading_leaves_only_what_was_found(self):
        packet = critiqued()
        packet["review"]["critique"]["risk"] = {"none": "Cada tramo agrega una hora distinta para comparar."}
        self.assertEqual(check(packet)["reading"]["observations"], [])

    def test_observations_that_require_rewriting_or_replanning_block_approval(self):
        fix = "Mostrá en qué caso conviene comparar los dos horarios."
        cases = (
            ("utility", {"verdict": "remove", "fix": fix, "effect": "Se gasta tiempo en un paso que no cambia la comparación."},
             "rewrite"),
            ("utility", {"verdict": "replan", "fix": fix, "effect": "Quien mira no encuentra una tarea aplicable."},
             "replan"),
            ("transfer", {"verdict": "stuck", "fix": fix}, "rewrite"),
            ("map", {"change": "none", "fix": fix, "why": "Vuelve a decir dónde estaba el auto.",
                     "effect": "La hora de la multa sigue sin aparecer."}, "rewrite"),
        )
        for field, change, decision in cases:
            with self.subTest(field=field, decision=decision):
                packet = critiqued()
                critique = packet["review"]["critique"]
                critique["scores"] = scored(8)
                point = critique["map"][0] if field == "map" else critique[field]
                point.update(change)
                freeze(critique)
                report = check(packet)
                self.assertEqual(report["errors"], [])
                reading = report["reading"]
                self.assertEqual(reading["decision"], decision)
                self.assertEqual([entry["severity"] for entry in reading["observations"] if entry["fix"] == fix],
                                 ["blocking"], "Indicá qué observación impide aprobar este guion.")

    def test_the_first_impression_stays_as_it_was_and_says_if_it_was_blind(self):
        packet = critiqued()
        reading = check(packet)["reading"]
        written = packet["review"]["critique"]["first"]["reactions"]
        self.assertTrue(reading["blind"])
        self.assertEqual(reading["firstImpressions"], {
            at: {key: written[at][key] for key in ("understood", "expects", "leave")} for at in written})
        packet["review"]["critique"]["readers"][0].update(context="exposed", saw="Ya había leído el desarrollo entero.")
        self.assertFalse(check(packet)["reading"]["blind"])

    def test_a_criterion_without_a_score_is_named_and_never_averaged(self):
        packet = critiqued()
        packet["review"]["critique"]["scores"] = scored(10) | {"interaction": {"pending": "Falta ver la demostración."}}
        reading = check(packet)["reading"]
        self.assertEqual((reading["score"], reading["pendingScores"], reading["approved"]), (None, ["interaction"], False))

    def test_an_error_needs_to_say_how_it_was_checked(self):
        packet = critiqued()
        packet["review"]["critique"]["blockers"] = [
            {"at": "B2", "quote": "las once", "why": "La foto dice las diez.", "fix": "Decir las diez.",
             "effect": "Quien mira compararía una hora equivocada.", "fact": "sí"}]
        report = check(packet)
        self.assertTrue(any("[critique.blockers]" in issue for issue in report["errors"]))
        self.assertNotIn("observations", report["reading"])


class IdeaTests(unittest.TestCase):
    def test_a_generic_benefit_goes_back_to_ideation(self):
        packet = reviewed()
        for change in ("Usar IA para conseguir más clientes.", "Quien mira puede vender más.",
                       "Hacer crecer tu negocio con inteligencia artificial.", "Conseguir clientes con IA.",
                       "Conseguir nuevos clientes usando IA.", "Ahorrar tiempo y ser más productivo."):
            packet["review"]["purpose"]["change"] = change
            with self.subTest(change=change):
                self.assertTrue(any("[idea.generic]" in issue for issue in check(packet)["errors"]))

    def test_the_same_goal_with_a_concrete_decision_can_be_developed(self):
        packet = reviewed()
        for change in ("Saber si la consulta vino de un reel antes de repetir el tema para conseguir más clientes.",
                       "Ahorrar tiempo al copiar los importes de dos pólizas."):
            packet["review"]["purpose"]["change"] = change
            with self.subTest(change=change):
                self.assertEqual(check(packet)["errors"], [])


class BlindReadingTests(unittest.TestCase):
    SCRIPT = {
        "titulo": "Título interno", "gancho": {"dice": "¿Qué hora no encaja?", "placa": "Una multa", "nota": "favorita",
                                               "tomas": [{"plano": "medio", "accion": "Mostrá el recibo."}]},
        "ganchos_extra": [{"dice": "En la foto hay una pista.", "angulo": "Curiosidad"}, "Mirá este recibo."],
        "lineas": ["La respuesta son las once."], "cierre": "Guardalo.",
    }
    NOTE = {"at": "A", "context": "clean", "by": "Lectura externa", "understood": "Hay una multa con dos horas.", "expects": "Saber cuál está mal.",
            "leave": "Si no aparece el papel.",
            "seconds": {"1": "Nada todavía.", "3": "Es una multa.", "6": "Hay dos horas."},
            "secondLine": "Queda igual de clara."}

    def test_each_moment_shows_only_what_was_heard_by_then(self):
        long = {"gancho": {"dice": " ".join(f"p{number}" for number in range(1, 31))}}
        with tempfile.TemporaryDirectory() as folder:
            shown = json.dumps(read_script.start(long, Path(folder, "lectura")), ensure_ascii=False)
        for second, words in (("1", 2), ("3", 8), ("6", 15)):
            heard = " ".join(f"p{number}" for number in range(1, words + 1))
            self.assertIn(f'"voz a los {second} s": "{heard}"', shown)

    def test_a_reaction_without_one_of_the_moments_is_incomplete(self):
        for moment in ("1", "3", "6"):
            packet = critiqued()
            packet["review"]["critique"]["first"]["reactions"]["G1"]["seconds"].pop(moment)
            with self.subTest(moment=moment):
                self.assertTrue(any("[critique.first]" in issue for issue in check(packet)["errors"]))

    def read_all(self, folder):
        shown = [read_script.start(self.SCRIPT, folder)]
        while shown[-1].get("sigue") != "reveal":
            shown.append(read_script.react(self.SCRIPT, folder, dict(self.NOTE, at=shown[-1]["apertura"])))
        return shown

    def test_each_opening_appears_only_after_reacting_to_the_previous_one(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root, "lectura")
            texts = [opening["dice"] for opening in read_script.openings_of(self.SCRIPT)]
            first = json.dumps(read_script.start(self.SCRIPT, folder), ensure_ascii=False)
            self.assertEqual(sum(text in first for text in texts), 1)
            for hidden in ("las once", "Guardalo", "favorita", "Curiosidad", "Título interno", "G1", "G2", "G3"):
                self.assertNotIn(hidden, first)
            with self.assertRaisesRegex(ReadingError, "Ya existe"):
                read_script.start(self.SCRIPT, folder)
            for missing in ("A, B, C", "B, C", "C"):
                with self.assertRaisesRegex(ReadingError, f"reacción a {missing} con"):
                    read_script.reveal(self.SCRIPT, folder)
                following = json.dumps(read_script.react(self.SCRIPT, folder, dict(self.NOTE, at=missing[0])), ensure_ascii=False)
                self.assertEqual(sum(text in following for text in texts), 0 if missing == "C" else 1)
                self.assertNotIn("las once", following)
            with self.assertRaisesRegex(ReadingError, "no se reemplazan"):
                read_script.react(self.SCRIPT, folder, self.NOTE)
            opened = finish(self.SCRIPT, folder)
            visible = opened["script"]
            self.assertEqual(visible["lineas"], self.SCRIPT["lineas"])
            self.assertEqual(visible["cierre"], self.SCRIPT["cierre"])
            self.assertEqual(visible["gancho"]["tomas"], self.SCRIPT["gancho"]["tomas"])
            for hidden in ("favorita", "Curiosidad", "Título interno"):
                self.assertNotIn(hidden, json.dumps(visible, ensure_ascii=False))
            self.assertEqual(sorted(opened["first"]["reactions"]), ["G1", "G2", "G3"])

    def test_a_changed_development_or_ending_needs_its_own_reading(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            self.read_all(folder)
            for changes in ({"lineas": []}, {"cierre": "Un final nuevo."}, {"lineas": ["Otra frase."]}):
                with self.subTest(changes=changes), self.assertRaises(ReadingError):
                    read_script.reveal({**self.SCRIPT, **changes}, folder)
            result = finish({**self.SCRIPT, "metrics": {"views": 3}}, folder)
            self.assertEqual(result["first"]["medium"], "script")
            self.assertEqual(len(result["first"]["version"]), 64)

    def test_changing_the_formal_review_cannot_rebind_a_first_reading(self):
        for field, value in (("medium", "video"), ("version", "a" * 64), ("version", None)):
            packet = critiqued()
            packet["review"]["critique"]["first"][field] = value
            with self.subTest(field=field, value=value):
                self.assertTrue(any("[critique.first]" in issue for issue in check(packet)["errors"]))

    def test_a_reader_who_saw_the_answer_is_not_blind(self):
        packet = critiqued()
        packet["review"]["critique"]["readers"][0].update(context="clean", saw="El archivo decía multa a las once.")
        self.assertTrue(any("[critique.context]" in issue for issue in check(packet)["errors"]))

    def test_a_blind_reading_does_not_receive_results_even_after_the_openings(self):
        private = "La curva del segundo tres confirma la crítica posterior."
        closing = {"accion": "Se ven los dos horarios.", "movimiento": "acercamiento", "gesto": "senala",
                   "postura": "sentado", "transicion": "corte"}
        script = {**self.SCRIPT, "cierre_tomas": [{**closing, "evaluation": private}], "metrics": {"retention": private}, "verdicts": [private],
                  "lineas": [{"texto": "La respuesta son las once.", "outcomes": private,
                              "tomas": [{"accion": "Entra la multa.", "evaluation": private}]}]}
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            messages = [read_script.start(script, folder)]
            for _ in read_script.openings_of(script):
                messages.append(read_script.react(script, folder, dict(self.NOTE, at=messages[-1]["apertura"])))
            finish(script, folder)
            before = {path: path.read_bytes() for path in folder.iterdir()}
            opened = read_script.reveal(script, folder)
            self.assertNotIn(private, json.dumps([messages, opened], ensure_ascii=False))
            self.assertEqual(opened["script"]["cierre_tomas"], [closing])
            self.assertEqual(opened["script"]["lineas"], [{"texto": "La respuesta son las once.",
                                                           "tomas": [{"accion": "Entra la multa."}]}])
            self.assertEqual(before, {path: path.read_bytes() for path in folder.iterdir()})

    def test_blind_short_text_keeps_the_description_without_the_results(self):
        script = {"gancho": "Compará las horas", "forma": "texto_corto",
                  "descripcion": "La multa marca las once. Fijate qué dice la foto.",
                  "metrics": {"views": 9703}, "evaluation": "Se fueron antes de la foto."}
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            read_script.start(script, folder)
            read_script.react(script, folder, self.NOTE)
            self.assertEqual(finish(script, folder)["script"],
                             {key: script[key] for key in ("gancho", "forma", "descripcion")})

    def test_the_stored_reading_is_accepted_by_the_review_of_the_same_openings(self):
        packet = critiqued()
        opening, other = packet["openings"]
        script = {**packet["script"], "gancho": opening, "ganchos_extra": [other],
                  "lineas": packet["script"]["partes"]}
        del script["partes"]
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root, "lectura")
            read_script.start(script, folder)
            for label in "AB":
                read_script.react(script, folder, dict(self.NOTE, at=label))
            packet["review"]["critique"]["first"] = finish(script, folder, packet["review"]["critique"])["first"]
        self.assertEqual(check(packet)["errors"], [])
        opening["tomas"][0]["accion"] = "Mostrá otra foto."
        refresh(packet)
        packet["review"]["critique"]["fingerprint"] = packet["review"]["fingerprint"]
        self.assertTrue(any("[critique.first]" in issue for issue in check(packet)["errors"]))

    def test_labels_map_back_to_the_right_opening_in_any_order(self):
        seen = set()
        openings = read_script.openings_of(self.SCRIPT)
        for _ in range(40):
            with tempfile.TemporaryDirectory() as root:
                folder = Path(root, "lectura")
                shown = self.read_all(folder)[:-1]
                order = finish(self.SCRIPT, folder)["first"]["shown"]
                seen.add(tuple(order))
                self.assertEqual([step["muestra"]["dice"] for step in shown],
                                 [openings[int(version[1:]) - 1]["dice"] for version in order])
        self.assertGreater(len(seen), 1)

    def test_an_edited_opening_or_an_incomplete_reaction_stops_the_reading(self):
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root, "lectura")
            read_script.start(self.SCRIPT, folder)
            with self.assertRaisesRegex(ReadingError, "En A"):
                read_script.react(self.SCRIPT, folder, {**self.NOTE, "leave": ""})
            for changed in ("Otra apertura.", {**self.SCRIPT["gancho"], "tomas": [{"accion": "Otra imagen."}]}):
                with self.assertRaisesRegex(ReadingError, "cambiaron"):
                    read_script.react({**self.SCRIPT, "gancho": changed}, folder, self.NOTE)
            self.assertFalse(Path(folder, "A.json").exists())
            read_script.react(self.SCRIPT, folder, self.NOTE)

    def test_a_damaged_reading_or_a_mix_of_readers_starts_over(self):
        for content in ("[]", "{", '{"openings": "x"}'):
            with tempfile.TemporaryDirectory() as root, self.subTest(content=content):
                Path(root, "order.json").write_text(content, encoding="utf-8")
                with self.assertRaises(ReadingError):
                    read_script.reveal(self.SCRIPT, Path(root))
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root, "lectura")
            read_script.start(self.SCRIPT, folder)
            for label, reader in zip("ABC", ("Lectura externa", "Otra lectura", "Lectura externa")):
                read_script.react(self.SCRIPT, folder, {**self.NOTE, "by": reader, "at": label})
            with self.assertRaisesRegex(ReadingError, "personas distintas"):
                read_script.reveal(self.SCRIPT, folder)

    def test_the_command_line_reports_a_clear_error(self):
        with tempfile.TemporaryDirectory() as root:
            script = Path(root, "guion.json")
            script.write_text(json.dumps(self.SCRIPT), encoding="utf-8")
            result = subprocess.run([sys.executable, str(READER), "reveal", str(script), "--folder", str(Path(root, "x"))],
                                    capture_output=True, text=True, encoding="utf-8", timeout=20)
            self.assertEqual((result.returncode, result.stdout), (1, ""))
            self.assertIn("Primero mostrá las aperturas", result.stderr)


if __name__ == "__main__":
    unittest.main()
