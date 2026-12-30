"""The same figure needs the same support in any spelling, and an exact quote is not a proof by itself."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest

from test_script_critique import critiqued, finish
from test_script_lint import check, refresh, reviewed

import read_script
from script_lint.contrast import evidence_points
from script_lint.quantities import amounts, hours_between, hours_outside, stated, supported


def keys(text):
    return [amount.key for amount in amounts(text)]


class QuantityTests(unittest.TestCase):
    def test_digits_and_words_state_the_same_amount_and_keep_their_text(self):
        for same in (("30 minutos", "treinta minutos", "media hora"), ("1 hora y media", "una hora y media", "90 minutos"),
                     ("35 días", "treinta y cinco días"), ("20%", "veinte por ciento", "20 por ciento"),
                     ("$ 120.000", "120 mil pesos", "ciento veinte mil pesos"), ("10 a 15 minutos", "entre diez y quince minutos"),
                     ("2 millones de pesos", "dos millones de pesos"), ("30 mil", "treinta mil", "30.000", "30000"),
                     ("2 millones", "dos millones", "2.000.000"), ("1 millón", "un millón"), ("2.500", "2500", "dos mil quinientos"),
                     ("2 mil", "dos mil", "2.000", "2000"), ("500 mil pesos", "medio millón de pesos", "$ 500.000"),
                     ("1,5 millones", "un millón y medio", "1.500.000"), ("un millón doscientos mil", "1.200.000"),
                     ("una hora y cuarto", "1 hora y cuarto", "75 minutos"), ("medio minuto", "30 segundos"), ("1/2 hora", "media hora"),
                     ("USD 100", "USD100", "US$ 100", "cien dólares"), ("1,5 km", "1.5 kilómetros")):
            with self.subTest(same):
                self.assertEqual(len({tuple(keys(f"Ahorra {text}.")) for text in same}), 1)
                self.assertTrue(all(amounts(f"Ahorra {text}.")[0].literal == text for text in same))

    def test_unit_range_and_value_change_the_amount(self):
        texts = ("30 minutos", "30 horas", "30 días", "30 ventas", "31 minutos", "30 a 40 minutos", "30%", "$ 30", "US$ 30")
        self.assertEqual(len({tuple(keys(text)) for text in texts}), len(texts))

    def test_a_model_a_thing_an_hour_or_a_turn_of_phrase_is_not_an_amount(self):
        for text in ("Vi un auto.", "Un Audi A3 2020.", "Un cliente te pregunta.", "Un día te llega la multa.", "Mil gracias.", "Un millón de gracias.",
                     "Lo dije mil veces.", "En 2026 cambió.", "En dos mil veintiséis cambió.", "Es el expediente 45210.",
                     "Es un Peugeot 3008.", "Es un Peugeot 2008.", "Tenés mil mensajes sin leer.", "De mil amores.", "Vas a mil.",
                     "Sos un millón.", "Mil y una veces.", "Lo dije mil quinientas veces.", "Queda en Corrientes 1234.", "Queda en Salta 4400.", "DNI 30.123.456.",
                     "Llamá al 1145678900.", "Factura 45210.", "Decreto 1234.", "Pasó en 1810.", "Una luz de 5600 K.",
                     "Pasó a las 9 horas.", "Seguí tres pasos.", "Una venta se cae."):
            with self.subTest(text):
                self.assertEqual(keys(text), [])
        self.assertEqual(keys("Lo hacés en un día."), [("día", 1.0)])
        for text in ("Recupera una venta por día.", "Recuperás una venta.", "Perdés una venta.", "Entra una venta por día."):
            self.assertIn(("venta", 1.0), keys(text), text)
        self.assertEqual(keys("Conseguí un turno en el taller. Sumá un pedido."), [])

    def test_a_large_number_without_a_unit_is_a_figure_when_it_measures_something(self):
        for text, value in (("Te ahorra 2 mil por mes.", 2_000), ("Te ahorra dos mil por mes.", 2_000), ("Son 2.000 por mes.", 2_000),
                            ("Entran 30000 por mes.", 30_000), ("Gastás mil por día.", 1_000), ("Son 2 mil millones.", 2_000_000_000),
                            ("La multa es 30 mil.", 30_000), ("La factura es treinta mil.", 30_000), ("El taller factura 30.000 por mes.", 30_000), ("Lo vieron 2.000 personas.", 2_000),
                            ("Lo vieron dos mil personas.", 2_000), ("Cobré 30000.", 30_000), ("Ahorrate 30000.", 30_000)):
            with self.subTest(text):
                self.assertEqual(keys(text), [("", float(value))])

    def test_a_headline_can_change_the_spelling_and_not_the_figure(self):
        self.assertFalse(stated("3 pasos en 30 minutos") - supported("Son tres pasos y tardan media hora."))
        self.assertTrue(stated("treinta minutos") - supported("Tarda diez minutos."))
        self.assertTrue(stated("30 clientes") - supported("Tarda 30 minutos."))

    def test_the_hour_is_compared_with_the_span_that_the_script_tells(self):
        for text in ("de nueve a cinco", "entre las 9 y las 17", "de 9 a 17 hs", "de 9–17", "desde las 9 hasta las 5 de la tarde"):
            with self.subTest(text):
                self.assertEqual(hours_between(f"Estuvo {text}."), [(540, 1020)])
        for text in ("de dos a tres minutos", "de dos a tres pasos", "de 10 a 15 clientes"):
            self.assertEqual(hours_between(text), [], text)
        day = [(540, 1020)]
        for text, expected in (("La foto es de las 23.", ["23"]), ("Es de las once de la noche.", ["once de la noche"]),
                               ("Es de las 11.", []), ("La foto es de las tres.", []), ("Es una de las tres aperturas.", [])):
            with self.subTest(text):
                self.assertEqual(hours_outside(text, day), expected)
        self.assertEqual(hours_outside("La foto es de las 23.", []), [])

    def test_a_span_that_crosses_midnight_ends_the_next_day(self):
        for text in ("de 22 a 6", "de las diez de la noche a las seis de la mañana"):
            spans = hours_between(f"Estuvo {text}.")
            self.assertEqual(spans, [(1320, 1800)], text)
            self.assertEqual(hours_outside("La foto es de las 23.", spans), [])
            self.assertEqual(hours_outside("La foto es de las 3 de la madrugada.", spans), [])
            self.assertEqual(hours_outside("La foto es de las 14.", spans), ["14"])
        self.assertEqual(hours_between("Estuvo de 18 a 8."), [(1080, 1920)])
        self.assertEqual(hours_between("Estuvo de seis de la tarde a ocho."), [(1080, 1200)])

    def test_twelve_at_night_is_midnight(self):
        spans = hours_between("Estuvo de las nueve de la noche a las doce de la noche.")
        self.assertEqual(spans, [(1260, 1440)])
        self.assertEqual(hours_outside("La foto es de las 10 de la mañana.", spans), ["10 de la mañana"])
        self.assertEqual(hours_between("Estuvo de las doce de la noche a las seis de la mañana."), [(0, 360)])


class SupportTests(unittest.TestCase):
    """V05. Each correction clears its own notice and nothing else."""

    def issues(self, packet, *, renew=True):
        if renew:
            refresh(packet)
        return check(packet)["errors"]

    def test_the_same_figure_without_support_gets_the_same_answer_in_any_spelling(self):
        def found(text, **changes):
            packet = reviewed()
            packet["script"]["partes"][0]["texto"] += f" {text}"
            packet["review"].update(changes)
            return packet, self.issues(packet)

        for text in ("Esta aplicación te ahorra 30 minutos.", "Esta aplicación te ahorra treinta minutos.",
                     "Esta aplicación podría ahorrarte media hora."):
            with self.subTest(text):
                packet, issues = found(text)
                self.assertEqual(len(issues), len(packet["openings"]))
                literal = amounts(text)[0].literal
                self.assertTrue(all("claim.B1.text" in issue and f"«{literal}»" in issue for issue in issues), issues)
                claim = {"at": "B1", "quote": text, "origin": "documented", "source": "material:registro sintético, fila 3",
                         "scope": "Vale para el pedido medido en esa fila.", "condition": {"at": "B1", "quote": "En este ejemplo"}}
                self.assertEqual(found(text, claims=[claim])[1], [])
                self.assertTrue(any("proof.source" in issue for issue in found(text, claims=[{**claim, "source": "ok"}])[1]))
        for text in ("Vi un auto en la puerta.", "Es un Audi A3 2020."):
            self.assertEqual(found(text)[1], [], text)

    def test_three_promised_steps_need_three_deliveries(self):
        packet = reviewed()
        packet["openings"][0]["placa"] = "Una multa en tres pasos"
        steps = [{"at": "B1", "quote": "el auto estuvo en el taller"}, {"at": "B2", "quote": "La foto es de las once"},
                 {"at": "B3", "quote": "guardar los dos comprobantes"}]
        packet["review"]["delivers"] = steps[:2]
        issue, = self.issues(packet)
        self.assertIn("G1 promise.enough", issue)
        self.assertIn("pide 3 y el desarrollo entrega 2", issue)
        packet["review"]["delivers"] = steps
        self.assertEqual(self.issues(packet), [])

    def test_a_photo_from_another_hour_is_noticed_even_if_the_quote_is_exact(self):
        packet = reviewed()
        packet["script"]["partes"][1]["texto"] = "La foto es de las 23."
        packet["review"]["proofs"]["time"]["quote"] = "La foto es de las 23."
        issues = self.issues(packet)
        self.assertEqual(len(issues), len(packet["openings"]))
        self.assertTrue(all("proof.hours" in issue and "«23»" in issue for issue in issues), issues)
        packet["script"]["partes"][1]["texto"] = "La foto es de las 11."
        packet["review"]["proofs"]["time"]["quote"] = "La foto es de las 11."
        self.assertEqual(self.issues(packet), [])

    def test_an_example_stays_labelled_when_the_opening_changes(self):
        packet = reviewed()
        packet["openings"][0]["placa"] = "Una multa de ejemplo"
        packet["review"]["proofs"]["time"]["condition"] = {"at": "G", "field": "card", "quote": "de ejemplo"}
        issue, = self.issues(packet)
        self.assertIn("G2 proof.condition", issue)


class ContrastTests(unittest.TestCase):
    def contrast(self, **changes):
        packet = critiqued()
        packet["review"]["critique"]["contrast"][0].update(changes)
        return packet, check(packet)

    def test_an_incomplete_contrast_explains_the_consequence_before_it_can_be_shared(self):
        _, report = self.contrast(verdict="insufficient", missing="La foto ubica el auto a las once.")
        self.assertTrue(any("critique.contrast" in item and "effect" in item for item in report["errors"]))
        self.assertNotIn("observations", report["reading"])

    def test_an_exact_quote_that_is_not_enough_never_approves(self):
        packet, report = self.contrast(verdict="insufficient", missing="La foto ubica el auto a las once, no toda la tarde.",
                                       effect="Podrían dar por probada la ubicación durante una tarde entera.")
        self.assertEqual(report["reading"]["decision"], "blocked")
        self.assertFalse(report["reading"]["approved"])
        notice = next(issue for issue in report["warnings"] if "[critique.contrast]" in issue)
        for part in ("La foto es de las once", "no toda la tarde", "G1, G2"):
            self.assertIn(part, notice)
        packet["script"]["estado"] = "por grabar"
        self.assertTrue(any("[critique.contrast]" in issue for issue in check(packet)["errors"]))
        packet["review"]["critique"]["contrast"][0].update(verdict="supports", missing="")
        self.assertEqual(check(packet)["errors"], [])

    def test_two_contrasts_of_one_passage_never_hide_the_strict_one(self):
        for verdicts in (("insufficient", "supports"), ("supports", "insufficient"), ("supports", "supports")):
            packet = critiqued()
            contrast = packet["review"]["critique"]["contrast"]
            entry = {**contrast[0], "missing": "La foto ubica el auto a las once, no toda la tarde.",
                     "effect": "Queda sin probar dónde estaba el auto el resto de la tarde."}
            contrast[:1] = [{**entry, "verdict": verdict, **({"missing": ""} if verdict == "supports" else {})}
                             for verdict in verdicts]
            with self.subTest(verdicts):
                issue, = [error for error in check(packet)["errors"] if "[critique.contrast]" in error]
                self.assertIn("dos contrastes", issue)

    def test_an_approval_that_names_what_is_missing_or_an_unreadable_contrast_is_returned(self):
        for missing in ("La foto ubica el auto a las once, no toda la tarde.", "Insuficiente", ["la hora"]):
            _, report = self.contrast(missing=missing)
            self.assertTrue(any("elegiste supports" in issue for issue in report["errors"]), missing)
        packet, _ = self.contrast()
        packet["review"]["critique"]["contrast"].append([{"verdict": "insufficient"}])
        self.assertTrue(any("otra forma" in issue for issue in check(packet)["errors"]))

    def test_added_claims_and_the_next_question_are_contrasted_too(self):
        packet = reviewed()
        claim = {"at": "B1", "quote": "el auto estuvo en el taller", "origin": "documented", "source": "material:registro, fila 3"}
        packet["review"]["claims"] = [claim]
        packet["review"]["openings"][0]["claims"] = [{**claim, "at": "G", "quote": "Qué horario"}]
        packet["review"]["proofs"]["next"] = {**claim, "at": "B3", "quote": "guardar los dos comprobantes"}
        packet["review"]["openings"][0]["next"] = [{"answer": "next", "promise": "¿Qué guardo?"}]
        self.assertEqual({(at, len(point["promises"])) for (at, _, _), point in evidence_points(packet["review"]).items()},
                         {("B1", 0), ("G1", 0), ("B2", 2), ("B3", 1)})

    def test_a_doubt_waits_instead_of_approving_or_blocking(self):
        self.assertEqual(self.contrast(verdict="unclear", missing="¿La hora del recibo es la de salida?",
                                       effect="Todavía no se sabe qué dos horas hay que comparar.")[1]["reading"]["decision"],
                         "pending")

    def test_the_reader_states_their_own_conclusion_for_every_proof(self):
        scope = reviewed()["review"]["proofs"]["time"]["scope"]
        for changes in ({"concludes": "ok"}, {"concludes": scope}, {"by": "Sesión de guion"}, {"verdict": "sí"},
                        {"verdict": "insufficient"}, {"quote": "guardar los dos comprobantes", "at": "B3"}):
            with self.subTest(changes):
                self.assertTrue(any("[critique.contrast]" in issue for issue in self.contrast(**changes)[1]["errors"]))
        packet = critiqued()
        for broken in (None, [], ["texto"], {"at": "B2"}):
            packet["review"]["critique"]["contrast"] = broken
            self.assertTrue(any("[critique.contrast]" in issue for issue in check(packet)["errors"]), broken)

    def test_a_contrast_left_from_a_replaced_proof_is_returned(self):
        packet = critiqued()
        contrast = packet["review"]["critique"]["contrast"]
        contrast.append({**contrast[0], "at": "B3", "quote": "guardar los dos comprobantes"})
        issue, = check(packet)["errors"]
        self.assertIn("ya no se usa", issue)

    def test_the_reader_sees_the_passages_without_the_author_s_reasons(self):
        review = reviewed()["review"]
        with tempfile.TemporaryDirectory() as folder:
            script, path = Path(folder, "guion.json"), Path(folder, "guion.review.json")
            packet = critiqued()
            source = dict(packet["script"], gancho=packet["openings"][0], ganchos_extra=packet["openings"][1:])
            script.write_text(json.dumps(source), encoding="utf-8")
            root = Path(folder, "lectura")
            read_script.start(source, root)
            note = packet["review"]["critique"]["first"]["reactions"]["G1"]
            for label in "AB":
                read_script.react(source, root, dict(note, at=label, context="clean", by="Lectura externa"))
            finish(source, root, packet["review"]["critique"])
            path.write_text(json.dumps(review), encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(read_script.main(["evidence", str(script), "--folder", str(root), "--review", str(path)]), 0)
        point, = json.loads(output.getvalue())["contrast"]
        self.assertEqual((point["at"], point["quote"], point["condition"]), ("B2", "La foto es de las once.", "En este ejemplo"))
        self.assertEqual(len(point["promises"]), 2)
        for hidden in (review["proofs"]["time"]["scope"], *(item["reason"] for item in review["openings"])):
            self.assertNotIn(hidden, output.getvalue())


if __name__ == "__main__":
    unittest.main()
