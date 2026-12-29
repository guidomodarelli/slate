"""Acceptance cases for exploring the catalog and comparing the openings of one recording."""
import unittest

from test_script_lint import check, refresh, reviewed


def editorial(report):
    """Leave aside the notices about the second reading and the exploration. They have their own tests."""
    return [issue for issue in report["warnings"]
            if not issue.startswith(("[critique.missing]", "[exploration.missing]"))]


class PatternTests(unittest.TestCase):
    def problem(self, packet, code):
        messages = check(packet)["errors"]
        self.assertTrue(any(f"[{code}]" in issue for issue in messages), f"Falta {code} en {messages}")

    def test_one_body_and_one_answer_allow_two_genuinely_different_reasons(self):
        result = check(reviewed())
        self.assertEqual(result["errors"], [])
        self.assertEqual(editorial(result), [])
        self.assertEqual(result["patterns"], [
            {"label": "G1", "id": 11, "motive": "contraste"},
            {"label": "G2", "id": "propio", "motive": "reto"},
        ])
        self.assertEqual(result["comparedPairs"], ["G1/G2"])
        self.assertNotIn("La foto invita", str(result))

    def test_only_guidos_full_set_of_intrigue_openings_gets_a_nonblocking_prompt(self):
        packet = reviewed()
        packet["review"]["profile"] = "guido"
        self.assertEqual(editorial(check(packet)), [])
        packet["openings"].append({"dice": "El auto entró al taller a las nueve. ¿La foto es de antes o de después?"})
        packet["review"]["openings"].append({
            **packet["review"]["openings"][1], "trigger": "El auto entró al taller a las nueve",
            "clue": {"at": "G", "quote": "a las nueve"}, "emotion": "duda",
            "promise": "¿La entrada al taller fue anterior a la foto?",
            "desire": {"at": "G", "quote": "La foto es de antes o de después",
                       "why": "Quien recibió la multa quiere comprobar si el auto estaba en el taller."},
            "pattern": {"id": 2, "motive": "decision", "fit": "Usa la hora de entrada para contrastarla con la foto."},
        })
        packet["review"]["discardedPatterns"][1]["ids"].remove(2)
        refresh(packet)
        result = check(packet)
        self.assertEqual(result["errors"], [])
        self.assertEqual(len(editorial(result)), 1)
        self.assertIn("[profile.intrigue]", editorial(result)[0])

        packet["review"].pop("profile")
        self.assertEqual(editorial(check(packet)), [])
        for profile in ("otra", "guido"):
            with self.subTest(profile=profile):
                packet["script"]["profile"] = profile
                refresh(packet)
                report = check(packet)
                self.assertEqual(report["errors"], [])
                self.assertEqual(editorial(report), editorial(result) if profile == "guido" else [])

        packet["script"]["profile"] = "guido"
        packet["openings"][-1]["dice"] = "Compará la hora de la foto con la entrada al taller."
        stale = check(packet)
        self.assertIn("[review.stale]", str(stale["errors"]))
        self.assertEqual(editorial(stale), [])
        packet["review"]["openings"][-1].update(
            mode="direct", trigger="Compará la hora",
            desire={"at": "G", "quote": "Compará la hora de la foto",
                    "why": "La comparación permite respaldar el horario con el comprobante del taller."})
        packet["review"]["openings"][-1].pop("clue")
        refresh(packet)
        mixed = check(packet)
        self.assertEqual(mixed["errors"], [])
        self.assertEqual(editorial(mixed), [])

    def test_an_old_critique_has_not_examined_the_catalog(self):
        packet = reviewed()
        packet["review"].pop("discardedPatterns")
        for item in packet["review"]["openings"]:
            item.pop("pattern")
        self.problem(packet, "catalog.missing")
        self.problem(packet, "G1 pattern.missing")
        self.problem(packet, "G2 pattern.missing")

    def test_each_family_is_considered_once_and_rejections_need_a_reason(self):
        for ids, reason, code in [
            ([1, 3, 8], "No hay una postura real.", "catalog.missing"),
            ([1, 3, 8, 10, 11], "No se ve la prueba.", "catalog.conflict"),
            ([1, 3, 8, 10, 10], "No se ve la prueba.", "catalog.conflict"),
            ([1, 3, 8, 10, 12], "No se ve la prueba.", "catalog.invalid"),
            ([True, 3, 8, 10], "No se ve la prueba.", "catalog.invalid"),
            ([1, 3, 8, 10], "No aplica", "catalog.invalid"),
            ([1, 3, 8, 10], "Por definir.", "catalog.invalid"),
        ]:
            with self.subTest(ids=ids, reason=reason):
                packet = reviewed()
                packet["review"]["discardedPatterns"][0] = {"ids": ids, "reason": reason}
                self.problem(packet, code)

    def test_bad_ids_motives_and_placeholders_are_not_valid_reviews(self):
        for value, code in [
            ({"id": False}, "pattern.id"), ({"id": 11.0}, "pattern.id"), ({"id": "11"}, "pattern.id"),
            ({"id": []}, "pattern.id"), ({"variant": "dia"}, "pattern.variant"),
            ({"motive": "otro"}, "pattern.motive"), ({"motive": {}}, "pattern.motive"),
            ({"fit": "OK"}, "pattern.fit"), ({"fit": "más viral"}, "pattern.fit"),
            ({"fit": "Por definir"}, "pattern.fit"),
        ]:
            with self.subTest(value=value):
                packet = reviewed()
                packet["review"]["openings"][0]["pattern"].update(value)
                self.problem(packet, f"G1 {code}")

    def test_changing_the_variant_of_a_family_is_not_another_pattern(self):
        packet = reviewed()
        first, second = packet["review"]["openings"]
        packet["review"]["discardedPatterns"][1]["ids"] = [4, 9, 11]
        first["pattern"]["id"] = 2
        second["pattern"].update(id=2, variant="costo")
        self.problem(packet, "G1/G2 variety.family")
        self.assertNotIn("pattern.variant", str(check(packet)["errors"]))

    def test_each_trained_variant_uses_its_own_parent_and_evidence(self):
        for variant, family in (("sin-culpa", 8), ("costo", 2), ("no-salio", 5), ("preguntas", 9), ("dia", 7)):
            with self.subTest(variant=variant):
                packet = reviewed()
                review = packet["review"]
                pattern = review["openings"][1]["pattern"]
                pattern.update(id=family, variant=variant)
                for group in review["discardedPatterns"]:
                    if family in group["ids"]:
                        group["ids"].remove(family)
                if family == 7:
                    review["proofs"]["time"].update(origin="documented", source="material:diario, primera entrada")
                if family == 9:
                    pattern["items"] = [{"at": "B2", "quote": "las once"}]
                report = check(packet)
                self.assertEqual(report["errors"], [])
                self.assertEqual(report["patterns"][1]["variant"], variant)
                pattern["id"] = "propio"
                self.problem(packet, "G2 pattern.variant")

    def test_an_original_opening_can_stand_alone_after_considering_the_full_catalog(self):
        packet = reviewed()
        packet["openings"].pop(0)
        packet["review"]["openings"].pop(0)
        refresh(packet)
        self.problem(packet, "catalog.missing")
        packet["review"]["discardedPatterns"].append({"ids": [11], "reason": "La pregunta deja buscar una pista libremente."})
        result = check(packet)
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["comparedPairs"], [])

    def test_the_last_two_openings_are_compared_to_each_other(self):
        packet = reviewed()
        packet["openings"].append({"dice": "Mirá la foto y buscá la hora."})
        second = packet["review"]["openings"][1]
        packet["review"]["openings"].append({
            **second, "mode": "direct", "trigger": "buscá la hora", "promise": "¿Puedo leer la hora?",
            "desire": {"at": "G", "quote": "buscá la hora",
                       "why": "Quiere encontrar un dato de la foto que pueda cotejar con su recibo."},
            "pattern": {"id": 4, "motive": "reto", "fit": "Pasa de la foto a su horario."},
        })
        packet["review"]["discardedPatterns"][1]["ids"].remove(4)
        refresh(packet)
        self.problem(packet, "G2/G3 variety.motive")
        packet["review"]["openings"][-1]["pattern"]["motive"] = "accion"
        self.assertEqual(check(packet)["errors"], [])

    def test_different_patterns_cannot_repeat_the_same_motive_or_promise(self):
        for field, code in (("motive", "variety.motive"), ("fit", "variety.fit"), ("promise", "variety.promise")):
            with self.subTest(field=field):
                packet = reviewed()
                first, second = packet["review"]["openings"]
                if field == "promise":
                    second[field] = first[field].upper().strip("¿?")
                else:
                    second["pattern"][field] = first["pattern"][field]
                packet["review"]["decisions"] = {f"G1/G2 {code}": "Se ven dos objetos diferentes."}
                self.problem(packet, f"G1/G2 {code}")

    def test_identical_spoken_text_cannot_be_disguised_with_emphasis_different_cards_or_labels(self):
        packet = reviewed()
        packet["openings"][1]["dice"] = "¡QUÉ <em>horario</em> no encaja!"
        packet["review"]["openings"][1].update(trigger="horario", clue={"at": "G", "quote": "no encaja"})
        refresh(packet)
        self.problem(packet, "G1/G2 variety.copy")

    def test_the_two_fines_trigger_a_pair_review_even_when_the_metadata_looks_different(self):
        packet = reviewed()
        packet["openings"][0]["dice"] = "Te llegaron dos multas del mismo viaje. ¿Qué cambia de una a la otra?"
        packet["openings"][1]["dice"] = "Tenés dos multas con la misma patente y la misma fecha. ¿Encontrás las dos diferencias?"
        first, second = packet["review"]["openings"]
        first.update(trigger="dos multas", promise="¿En qué se distinguen estas fotos?")
        second.update(trigger="misma fecha", promise="¿Cuáles son las dos diferencias?",
                      clue={"at": "G", "quote": "misma patente"})
        refresh(packet)
        self.problem(packet, "G1/G2 variety.similar")
        preview = check({**packet, "review": None})
        self.assertIn("G1/G2 variety.similar", str(preview["warnings"]))

    def test_a_pair_warning_has_its_own_decision_and_remains_visible(self):
        packet = reviewed()
        packet["openings"][1]["dice"] = "En esta foto hay una pista. ¿Qué horario no encaja?"
        refresh(packet)
        packet["review"]["decisions"] = {"G2 variety.similar": "Se ven cosas diferentes."}
        self.problem(packet, "G1/G2 variety.similar")
        packet["review"]["decisions"]["G1/G2 variety.similar"] = "Por definir."
        self.problem(packet, "G1/G2 variety.similar")
        packet["review"]["decisions"]["G1/G2 variety.similar"] = "La primera muestra el recibo y la segunda deja buscar la pista."
        result = check(packet)
        self.assertEqual(result["errors"], [])
        self.assertIn("G1/G2 variety.similar", str(result["warnings"]))

    def test_a_list_needs_as_many_different_anchors_as_promised_in_the_opening(self):
        packet = reviewed()
        packet["openings"][1]["dice"] = "En esta foto hay dos datos para mirar."
        packet["review"]["discardedPatterns"][1]["ids"].remove(9)
        second = packet["review"]["openings"][1]
        second.update(trigger="dos datos")
        pattern = second["pattern"]
        pattern.update(id=9, motive="accion", fit="Indica dos datos del ejemplo para mirar en orden.")
        refresh(packet)
        self.problem(packet, "G2 pattern.items")
        first = {"at": "B1", "quote": "nueve"}
        for items in [[first], [first, first], [first, {"at": "B2", "quote": "las doce"}],
                      [first, {"at": "B1", "quote": "de nueve a cinco"}]]:
            with self.subTest(items=items):
                pattern["items"] = items
                self.problem(packet, "G2 pattern.items")
        pattern["items"] = [first, {"at": "B2", "quote": "las once"}]
        self.assertEqual(check(packet)["errors"], [])
        for phrase in ("2,5 datos", "dos fotos con tres datos"):
            with self.subTest(phrase=phrase):
                packet["openings"][1]["dice"] = f"En esta foto hay {phrase}."
                second["trigger"] = phrase
                refresh(packet)
                self.problem(packet, "G2 pattern.items")

    def test_list_items_with_a_shared_phrase_can_use_different_spans_in_either_order(self):
        packet = reviewed()
        packet["script"]["partes"][0]["texto"] = "En este ejemplo mirá la hora de entrada y después la hora de la foto."
        packet["openings"][1]["dice"] = "En esta foto hay dos datos para mirar."
        packet["review"]["discardedPatterns"][1]["ids"].remove(9)
        second = packet["review"]["openings"][1]
        second.update(trigger="dos datos")
        items = [{"at": "B1", "quote": "la hora"}, {"at": "B1", "quote": "la hora de entrada"}]
        second["pattern"].update(id=9, items=items)
        refresh(packet)
        for order in (items, list(reversed(items))):
            with self.subTest(order=order):
                second["pattern"]["items"] = order
                self.assertEqual(check(packet)["errors"], [])

    def test_a_simulation_cannot_be_sold_as_a_personal_transformation(self):
        packet = reviewed()
        packet["review"]["discardedPatterns"][2]["ids"].remove(7)
        packet["review"]["openings"][1]["pattern"].update(id=7)
        self.problem(packet, "G2 pattern.experience")
