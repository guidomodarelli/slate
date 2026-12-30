"""What a script announces, explores and changes for the viewer, and which of its versions prevails."""
from contextlib import redirect_stderr, redirect_stdout
import copy
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest

from test_script_critique import critiqued, freeze
from test_script_lint import check, refresh, reviewed

import script_report

FILLER = " ".join(["También conviene tener presente que los papeles importan y que cada caso es un mundo aparte."] * 3)
SHOWN = ("Acá se ve la entrada, con el sello del taller y la firma de quien recibió el auto esa mañana. "
         "Después aparece la salida, con otro sello, otra firma y la hora escrita a mano al costado. "
         "Ahora apoyá la foto de la multa en el medio y seguí con el dedo la hora impresa arriba.")
STEPS = ({"at": "B2", "quote": "se ve la entrada", "change": "data", "question": "¿Coinciden las horas?",
          "lost": "No se sabe cuándo entró el auto."},
         {"at": "B2", "quote": "aparece la salida", "change": "data", "question": "¿Coinciden las horas?",
          "lost": "No se sabe hasta cuándo estuvo."},
         {"at": "B2", "quote": "seguí con el dedo la hora", "change": "proof", "question": "¿Qué hago con esto?",
          "lost": "No se ven las horas juntas."})


def update(packet):
    refresh(packet)
    if "critique" in packet["review"]:
        packet["review"]["critique"]["fingerprint"] = packet["review"]["fingerprint"]
        reviewed = critiqued(copy.deepcopy(packet))["review"]["critique"]["first"]
        for key in ("openings", "version", "steps"):
            packet["review"]["critique"]["first"][key] = reviewed[key]
        freeze(packet["review"]["critique"])
    return packet


class PromiseTests(unittest.TestCase):
    def codes(self, packet):
        return " ".join(check(update(packet))["errors"])

    def test_a_saved_opening_can_overpromise_on_a_manual_body_without_changing_the_reference(self):
        original = reviewed()
        reference = copy.deepcopy(original)
        combined = copy.deepcopy(original)
        combined["openings"][1]["dice"] += " La app manda el reclamo automáticamente."
        self.assertIn("review.stale", " ".join(check(combined)["errors"]))
        self.assertIn("G2 promise.status", self.codes(combined))
        self.assertEqual(combined["script"], reference["script"])
        combined["openings"][1] = copy.deepcopy(reference["openings"][1])
        self.assertEqual(self.codes(combined), "")
        self.assertEqual(combined, reference)
        self.assertEqual(original, reference)

    def test_a_week_of_ideas_needs_seven_pieces_or_an_explicit_adjustment(self):
        packet = reviewed()
        packet["openings"][1]["dice"] = "En esta foto hay una pista. ¿La ves? Ideas para toda la semana."
        self.assertIn("G2 promise.enough", self.codes(packet))
        self.assertIn("pide 7 y el desarrollo entrega 0", self.codes(packet))
        packet["script"]["partes"].append({"texto": "Uno, el recibo. Dos, la foto. Tres, la patente. Cuatro, la calle. "
                                                    "Cinco, la orden. Seis, la firma. Siete, el aviso."})
        names = ("el recibo", "la foto", "la patente", "la calle", "la orden", "la firma", "el aviso")
        packet["review"]["delivers"] = [{"at": "B4", "quote": name} for name in names]
        self.assertEqual(self.codes(packet), "")
        packet["review"]["delivers"].pop()
        self.assertIn("entrega 6", self.codes(packet))
        packet["review"]["decisions"] = {"G2 promise.enough": "La séptima es descansar y se dice en la descripción."}
        self.assertEqual(self.codes(packet), "")

    def test_a_daily_rate_is_not_the_total_for_the_week(self):
        packet = reviewed()
        packet["openings"][1]["dice"] += " Dos ideas por día para toda la semana."
        packet["script"]["titulo"] = "Catorce ideas para la semana"
        ideas = ("la patente", "la hora", "la entrada", "la salida", "el nombre", "la firma", "el sello",
                 "la fecha", "la foto", "el aviso", "el taller", "el recibo", "la localidad", "la calle")
        for count in (7, 13, 14):
            packet["script"]["partes"][3:] = [{"texto": ". ".join(ideas[:count])}]
            packet["review"]["delivers"] = [{"at": "B4", "quote": idea} for idea in ideas[:count]]
            with self.subTest(count=count):
                errors = self.codes(packet)
                self.assertNotIn("promise.count", errors)
                if count < 14:
                    self.assertIn(f"pide 14 y el desarrollo entrega {count}", errors)
                else:
                    self.assertEqual(errors, "")

    def test_frequency_only_multiplies_a_daily_rate_for_the_announced_period(self):
        for claim, amount in (("Dos ideas por día para toda la semana.", 14), ("3 ideas diarias.", 21),
                              ("Dos ideas al día para todo el mes.", 60), ("Dos ideas cada día.", 14),
                              ("Dos ideas semanales.", 2), ("Dos ideas por semana.", 2),
                              ("Siete ideas para toda la semana.", 7), ("30 ideas para todo el mes.", 30),
                              ("Dos pasos para crear contenido a diario.", 7),
                              ("¿Querés dos reels por día?", 14), ("¿Cuáles son las tres ideas?", 3)):
            packet = reviewed()
            packet["openings"][1]["dice"] += f" {claim}"
            with self.subTest(claim=claim):
                self.assertIn(f"pide {amount} y el desarrollo entrega 0", self.codes(packet))

    def test_a_total_for_the_week_and_a_weekly_routine_are_not_daily_offers(self):
        for claim, amount in (("Un video diario.", 7), ("Un video por día.", 7),
                              ("Dos ideas para la semana.", 2), ("Dos ideas para el mes.", 2),
                              ("¿Querés dos reels por semana?", 2), ("¿Querés dos reels por día?", 14),
                              ("¿Cómo conseguir tres ideas?", 3),
                              ("Una foto del diario y un video.", 0), ("¿Publicás dos reels por semana?", 0), ("¿Publicás dos reels por día?", 0)):
            packet = reviewed()
            packet["openings"][1]["dice"] += f" {claim}"
            with self.subTest(claim=claim):
                if amount:
                    self.assertIn(f"pide {amount} y el desarrollo entrega 0", self.codes(packet))
                else:
                    self.assertNotIn("promise.enough", self.codes(packet))
                packet["review"]["delivers"] = [{"at": "B2", "quote": "La foto"}, {"at": "B1", "quote": "el taller"}]
                if amount <= 2:
                    self.assertNotIn("promise.enough", self.codes(packet))

    def test_a_total_for_the_whole_period_is_not_a_daily_rate(self):
        for period in ("toda la semana", "todo el mes"):
            packet = reviewed()
            packet["script"]["partes"][1]["texto"] += f" Te doy dos ideas para {period}."
            with self.subTest(period=period):
                self.assertIn("pide 2 y el desarrollo entrega 0", self.codes(packet))
                packet["review"]["delivers"] = [{"at": "B2", "quote": "La foto"}, {"at": "B1", "quote": "el taller"}]
                self.assertEqual(self.codes(packet), "")

    def test_a_period_total_only_applies_to_its_own_offer(self):
        for extra, count in (("un video diario", 7), ("un video por día", 7),
                             ("contenido para todo el mes", 30), ("dos videos por día", 14)):
            for separator in (" y ", ". Te doy "):
                packet = reviewed()
                packet["script"]["partes"][1]["texto"] += f" Te doy dos ideas para toda la semana{separator}{extra}."
                packet["review"]["delivers"] = [{"at": "B2", "quote": "La foto"}, {"at": "B1", "quote": "el taller"}]
                with self.subTest(extra=extra, separator=separator):
                    self.assertIn(f"pide {count} y el desarrollo entrega 2", self.codes(packet))
        packet = reviewed()
        packet["script"]["partes"][1]["texto"] += " Te doy una idea para toda la semana."
        self.assertIn("pide 1 y el desarrollo entrega 0", self.codes(packet))
        packet["review"]["delivers"] = [{"at": "B2", "quote": "La foto"}]
        self.assertEqual(self.codes(packet), "")

    def test_an_omitted_noun_can_refer_back_to_the_weekly_total(self):
        for extra, count in (("uno diario", 7), ("uno por día", 7), ("dos al día", 14),
                             ("uno por día durante todo el mes", 30), ("uno para el lunes", 0),
                             ("otros dos por día", 14), ("dos más por día", 14),
                             ("vos elegís cuál mostrar cada día", 0), ("te atiendo durante todo el mes", 0)):
            packet = reviewed()
            packet["script"]["partes"][1]["texto"] += f" Te doy dos videos para toda la semana y {extra}."
            packet["review"]["delivers"] = [{"at": "B2", "quote": "La foto"}, {"at": "B1", "quote": "el taller"}]
            with self.subTest(extra=extra):
                if count:
                    self.assertIn(f"pide {count} y el desarrollo entrega 2", self.codes(packet))
                else:
                    self.assertEqual(self.codes(packet), "")

    def test_an_offer_can_start_in_the_body_or_either_ending(self):
        offer = " Te doy dos ideas por día para toda la semana."
        for section in ("B2", "C", "C2"):
            packet = reviewed()
            script = packet["script"]
            if section == "B2":
                script["partes"][1]["texto"] += offer
            elif section == "C":
                script["cierre"] += offer
            else:
                script["cierres_extra"][0] += offer
            with self.subTest(section=section):
                self.assertIn("pide 14 y el desarrollo entrega 0", self.codes(packet))
        packet = reviewed()
        packet["script"]["partes"][1]["texto"] += " En el taller publican dos ideas por día."
        self.assertEqual(self.codes(packet), "")

    def test_alternative_endings_cannot_change_the_promise_or_supply_its_proof(self):
        packet = reviewed()
        packet["script"]["cierres_extra"] = ["Tocá el botón. La app responde sola."]
        self.assertIn("En C2 se cuenta", self.codes(packet))
        packet["script"]["titulo"] = "Dos ideas para revisar una multa"
        packet["script"]["cierres_extra"] = ["Tocá el botón para ver las tres ideas."]
        self.assertIn("promise.count", self.codes(packet))
        packet["script"]["cierres_extra"] = ["Imaginá una app que responde sola. Tocá el botón."]
        packet["review"]["delivers"] = [{"at": "B2", "quote": "La foto"}, {"at": "C2", "quote": "una app"}]
        self.assertIn("promise.delivers", self.codes(packet))
        packet["review"]["delivers"][1] = {"at": "B1", "quote": "el taller"}
        self.assertEqual(self.codes(packet), "")

    def test_the_same_passage_cannot_count_twice_nor_live_in_the_opening(self):
        packet = reviewed()
        packet["openings"][1]["dice"] = "En esta foto hay una pista. ¿La ves? Dos ideas."
        for repeated in ([{"at": "B2", "quote": "La foto"}] * 2, [{"at": "G", "quote": "Dos ideas"}]):
            packet["review"]["delivers"] = repeated
            self.assertIn("promise.delivers", self.codes(packet))
        packet["review"]["delivers"] = [{"at": "B2", "quote": "La foto"}, {"at": "B1", "quote": "el taller"}]
        self.assertEqual(self.codes(packet), "")

    def test_title_opening_and_description_announce_the_same_amount(self):
        packet = reviewed()
        packet["review"]["delivers"] = [{"at": "B1", "quote": "el taller"}, {"at": "B2", "quote": "La foto"},
                                        {"at": "B3", "quote": "la app"}, {"at": "B3", "quote": "los horarios"}]
        packet["script"]["titulo"] = "Tres ideas para revisar una multa"
        self.assertEqual(self.codes(packet), "")
        packet["script"]["descripcion"] = "Las 4 ideas del video."
        self.assertIn("promise.count", self.codes(packet))

    def test_repeating_the_amount_in_the_body_does_not_deliver_it(self):
        packet = reviewed()
        packet["script"]["titulo"] = "Tres ideas para revisar una multa"
        self.assertRegex(self.codes(packet), r"promise\.(enough|delivers)")
        packet["script"]["partes"][0]["texto"] += " Estas son las tres ideas."
        self.assertRegex(self.codes(packet), r"promise\.(enough|delivers)")

    def test_an_illustrative_message_does_not_make_automation_illustrative(self):
        for label in ("Comentario de ejemplo", "Consulta ficticia", "Mensaje simulado",
                      "Ejemplo: consulta ficticia", "Ejemplo: «¿Cuánto sale?»", "Imaginá que llega esta consulta",
                      "Ejemplo de la consulta", "Mensaje de un cliente (ejemplo)", "Ejemplo de comentario", "Ejemplo de una consulta", "Ejemplo de consulta"):
            packet = reviewed()
            packet["openings"][1].update(placa=label, dice="Cada consulta se convierte sola en un reel.")
            with self.subTest(label=label):
                self.assertIn("G2 promise.status", self.codes(packet))

    def test_a_spoken_input_label_does_not_qualify_the_process(self):
        packet = reviewed()
        packet["openings"][1]["dice"] += " Con este ejemplo de consulta la app responde sola."
        self.assertIn("G2 promise.status", self.codes(packet))

    def test_the_image_can_say_that_it_is_an_example(self):
        for image, accepted in (({"pantalla": "Ejemplo inventado"}, True),
                                ({"pantalla": "Ejemplo de un proceso"}, True),
                                ({"tomas": [{"accion": "Rotulá la escena como ejemplo inventado."}]}, True),
                                ({"pantalla": "La app"}, False)):
            packet = reviewed()
            packet["script"]["partes"].append({"texto": "La app responde sola.", **image})
            with self.subTest(image=image):
                self.assertEqual("promise.status" not in self.codes(packet), accepted)

    def test_a_month_of_content_and_a_described_amount_are_also_promises(self):
        for claim, amount in (("Contenido para todo el mes.", 30), ("¿Querés contenido para toda la semana?", 7), ("Siete grandes ideas.", 7),
                              ("Corregilo en dos pasos.", 2)):
            packet = reviewed()
            packet["openings"][1]["dice"] = f"En esta foto hay una pista. ¿La ves? {claim}"
            with self.subTest(claim=claim):
                self.assertIn(f"pide {amount} y", self.codes(packet))

    def test_what_the_viewer_already_lives_through_is_not_an_offer(self):
        for line in ("¿Contestás los mismos mensajes todos los días?", "¿Publicás dos reels por día?", "Un cliente te mandó tres mensajes.",
                     "¿Subís historias todos los días?", "Entre una foto y otra solo caminé dos pasos."):
            packet = reviewed()
            packet["openings"][1]["dice"] = f"En esta foto hay una pista. ¿La ves? {line}"
            with self.subTest(line=line):
                self.assertNotIn("promise.enough", self.codes(packet))

    def test_a_numbered_list_already_cites_its_elements(self):
        packet = reviewed()
        packet["openings"][1]["dice"] = "En esta foto hay una pista. ¿La ves? Tres ideas."
        self.assertIn("G2 promise.enough", self.codes(packet))
        packet["review"]["openings"][1]["pattern"] = {"id": 9}
        self.assertNotIn("promise.enough", self.codes(packet))

    def test_a_loose_word_is_not_a_delivered_piece(self):
        packet = reviewed()
        packet["openings"][1]["dice"] = "En esta foto hay una pista. ¿La ves? Dos ideas."
        packet["review"]["delivers"] = [{"at": "B2", "quote": "foto"}, {"at": "B1", "quote": "el taller"}]
        self.assertIn("promise.delivers", self.codes(packet))

    def test_numbers_and_days_that_promise_nothing_are_left_alone(self):
        packet = reviewed()
        packet["script"]["titulo"] = "Una multa de todos los días"
        packet["script"]["partes"][0]["texto"] += " Llegan dos mensajes y un aviso por semana."
        self.assertEqual(self.codes(packet), "")

    def test_an_idea_is_not_told_as_something_that_already_runs_alone(self):
        for claim, expected in (("La app responde sola.", True), ("Todo queda automatizado.", True),
                                ("Con este comentario de ejemplo la app responde sola.", True),
                                ("Con este ejemplo de la consulta la app responde sola.", True),
                                ("En este proceso hipotético la app responde sola.", False),
                                ("Imaginá una app que responde sola.", False),
                                ("Supongamos una app que responde sola.", False),
                                ("Imaginá que llega esta consulta, pero en la realidad la app ya manda el reclamo automáticamente.", True),
                                ("Imaginá que llega esta consulta, la app responde sola.", True),
                                ("Imaginá que llega esta consulta y hoy la app ya responde sola.", True),
                                ("Imaginá que llega esta consulta y la app hoy responde sola.", True),
                                ("Imaginá una app que recibe consultas y responde sola.", False),
                                ("Imaginá que la app ya funciona automáticamente.", False),
                                ("Imaginá que llega esta consulta y la app hoy no responde sola.", False),
                                ("La app recibe mensajes y hoy no responde sola.", False),
                                ("La app no responde sola.", False), ("Imaginá que la app responde sola.", False),
                                ("Cada consulta se convierte sola en un reel.", True), ("La cuenta publica sola.", True),
                                ("El agente aprende solo.", True), ("La app se queda sola.", False),
                                ("La app no responde sola, publica sola.", True),
                                ("Sin que toques nada la app responde sola.", True),
                                ("Sin esfuerzo la app responde sola.", True),
                                ("Vos no hacés nada y la app responde sola.", True),
                                ("Los reels salen solos.", True), ("La IA lo hace sola.", True),
                                ("La IA no lo hace sola.", False), ("No es automático.", False),
                                ("No usa nada automático.", False), ("Un proceso sin automatizaciones.", False),
                                ("No es un proceso automático.", False), ("No es del todo automático.", False),
                                ("No necesitás automatizaciones.", False),
                                ("Si no tenés nada automatizado, empezá acá.", False),
                                ("Sin tener nada automatizado.", False), ("Nada de esto es automático.", False),
                                ("La app no siempre responde sola.", False), ("Ninguna app responde sola.", False),
                                ("La cuenta no aprende ni publica sola.", False),
                                ("No hacés nada y todo es automático.", True),
                                ("Sin esfuerzo todo queda automatizado.", True),
                                ("Sin tocar nada queda automatizado.", True),
                                ("Sin saber programar tenés respuestas automáticas.", True),
                                ("La app publica solo los martes.", False), ("Se ve solo la fecha.", False),
                                ("Se usa solo para fotos.", False), ("El agente aprende solo y publica.", True),
                                ("La app no responde sola al principio. Al otro día responde sola.", True),
                                ("Imaginá una mañana tranquila. La app responde sola.", True),
                                ("No perdés tiempo, la app responde sola.", True)):
            packet = reviewed()
            packet["script"]["partes"][2]["texto"] += f" {claim}"
            with self.subTest(claim=claim):
                # Each statement stands in its own block so that the label belongs to it.
                packet["script"]["partes"][2]["texto"] = packet["script"]["partes"][2]["texto"].replace(f" {claim}", "")
                packet["script"]["partes"].append({"texto": claim})
                self.assertEqual("promise.status" in self.codes(packet), expected)
        packet = reviewed()
        packet["script"]["partes"].append({"texto": "La app responde sola."})
        packet["script"]["partes"][1]["tomas"] = [{"accion": "La app marca la hora en la foto."}]
        packet["review"]["proofs"]["time"].update(origin="demo", show={"at": "B2", "field": "shot", "quote": "marca la hora"})
        self.assertNotIn("promise.status", self.codes(packet))


class ExplorationTests(unittest.TestCase):
    def packet(self):
        packet = reviewed()
        packet["openings"].append({"dice": "Guardá este papel antes de salir del taller."})
        packet["review"]["openings"].append({
            **packet["review"]["openings"][1], "trigger": "Guardá este papel", "promise": "¿Para qué me va a servir?",
            "desire": {"at": "G", "quote": "este papel", "why": "Quiere poder defenderse si llega una multa."},
            "recognition": {"at": "G", "quote": "salir del taller"}, "clue": {"at": "G", "quote": "este papel"},
            "pattern": {"id": "propio", "motive": "accion", "fit": "Pide algo que se puede hacer hoy mismo."}})
        packet["review"]["profile"] = "guido"
        packet["review"]["exploration"] = [
            {"motive": motive, "says": says, "question": question, "owes": owes, **end} for motive, says, question, owes, end in (
                ("contraste", packet["openings"][0]["dice"], "¿Cuál de las horas?", "Mostrar las dos horas.", {"kept": "G1"}),
                ("reto", packet["openings"][1]["dice"], "¿Qué detalle es?", "Señalar la pista.", {"kept": "G2"}),
                ("accion", packet["openings"][2]["dice"], "¿Para qué sirve?", "Usar el papel.", {"kept": "G3"}),
                ("riesgo", "Sin este dato pagás igual.", "¿Qué dato falta?", "Probar que se paga.",
                 {"discarded": "No hay prueba de que alguien haya pagado."}),
                ("relato", "Llegó un sobre un lunes.", "¿Qué decía el sobre?", "Contar el caso completo.",
                 {"discarded": "Pide un caso real que no está."}))]
        return update(packet)

    def test_five_reasons_lead_to_three_openings(self):
        report = check(self.packet())
        self.assertEqual(report["errors"], [])
        self.assertFalse([issue for issue in report["warnings"] if "exploration" in issue])

    def test_a_partial_exploration_is_not_accepted(self):
        def swap(packet, **changes):
            packet["review"]["exploration"][4].update(changes)
        cases = {
            "few": lambda packet: packet["review"]["exploration"].pop(),
            "synonyms": lambda packet: swap(packet, says="Sin ese dato pagás igual."),
            "motive": lambda packet: swap(packet, motive="riesgo"),
            "entry": lambda packet: swap(packet, owes=""),
            "discarded": lambda packet: swap(packet, discarded="ok"),
            "motive ": lambda packet: swap(packet, motive=["riesgo"]),
            "kept": lambda packet: packet["review"]["exploration"][0].update(says="Otra frase que nadie grabó."),
        }
        for code, change in cases.items():
            packet = self.packet()
            change(packet)
            with self.subTest(code=code):
                self.assertTrue(any(f"[exploration.{code.strip()}]" in issue for issue in check(packet)["errors"]))

    def test_a_single_correction_does_not_reopen_the_exploration(self):
        packet = self.packet()
        packet["review"].pop("exploration")
        report = check(packet)
        self.assertEqual(report["errors"], [])
        self.assertTrue(any("[exploration.missing]" in issue for issue in report["warnings"]))
        self.assertNotIn("exploration", str(check(update(reviewed()))["warnings"]))


class ProgressTests(unittest.TestCase):
    def problem(self, code, change):
        packet = critiqued()
        change(packet["review"]["critique"])
        errors = check(packet)["errors"]
        self.assertTrue(any(f"[critique.{code}]" in issue for issue in errors), errors)

    def waits(self, text=None, *marks):
        packet = critiqued()
        if text:
            packet["script"]["partes"].insert(1, {"texto": text})
            review = packet["review"]
            for value in (review["proofs"]["time"], *review["critique"]["map"], *review["critique"]["contrast"],
                          *review["critique"]["perspectives"].values(),
                          *review["critique"]["scores"].values(), review["purpose"], review["use"], review["benefit"],
                          review["deliverable"], review["critique"]["action"], review["critique"]["transfer"]):
                if value.get("at") in ("B2", "B3"):
                    value["at"] = f"B{int(value['at'][1]) + 1}"
            review["critique"]["map"][1:1] = marks
            if marks[0]["change"] == "none":
                review["critique"]["risk"].update(at="B2", quote=marks[0]["quote"])
        report = check(update(packet))
        self.assertEqual(report["errors"], [])
        return [issue for issue in report["warnings"] if "progress.wait" in issue]

    def test_an_open_question_does_not_hide_a_stretch_where_nothing_changes(self):
        self.assertEqual(self.waits(), [])
        filler = {"at": "B2", "quote": "También conviene", "change": "none", "question": "¿Qué hora dice?",
                  "why": "Enumera recomendaciones sin mostrar otro horario.",
                  "effect": "El público sigue esperando un dato para comparar.",
                  "fix": "Sacarlo y mostrar la foto."}
        found = self.waits(FILLER, filler)
        self.assertEqual([issue[:4] for issue in found], ["[G1 ", "[G2 "])
        self.assertAlmostEqual(len(SHOWN.split()), len(FILLER.split()), delta=10)
        self.assertEqual(self.waits(SHOWN, *STEPS), [])

    def test_a_change_in_another_opening_does_not_fill_this_one(self):
        packet = critiqued()
        packet["openings"][1]["dice"] = f"En esta foto hay una pista. ¿La ves? {SHOWN}"
        packet["review"]["critique"]["map"].insert(0, {
            "at": "G1", "quote": "Qué horario", "change": "clue", "question": "¿Cuál es?", "lost": "No se sabe qué mirar."})
        own = [{**step, "at": "G2"} for step in STEPS]
        waits = [issue for issue in check(update(packet))["warnings"] if "G2 progress.wait" in issue]
        self.assertTrue(waits)
        self.assertIn("De 0.0", waits[0])
        packet["review"]["critique"]["map"][:1] = own
        self.assertFalse(any("G2 progress.wait" in issue for issue in check(update(packet))["warnings"]))

    def test_the_filler_was_invisible_to_the_question_interval(self):
        packet = reviewed()
        before = [variant["longestGap"]["seconds"] for variant in check(packet)["variants"]]
        packet["script"]["partes"].insert(1, {"texto": FILLER})
        for value in (packet["review"]["proofs"]["time"], packet["review"]["purpose"], packet["review"]["use"],
                      packet["review"]["benefit"], packet["review"]["deliverable"]):
            value["at"] = f"B{int(value['at'][1]) + 1}"
        after = [variant["longestGap"]["seconds"] for variant in check(update(packet))["variants"]]
        self.assertEqual(before, after)

    def test_every_block_says_what_would_be_lost_without_it(self):
        self.problem("map", lambda critique: critique["map"].pop())
        self.problem("map", lambda critique: critique["map"][0].update(quote="Algo que no se dice"))
        self.problem("map", lambda critique: critique["map"][0].update(change="golpe sonoro"))
        self.problem("map", lambda critique: critique["map"][0].update(lost=critique["map"][1]["lost"]))
        self.problem("map", lambda critique: critique["map"][0].update(change="none"))

    def test_the_first_risk_is_the_first_stretch_without_change_and_stays_a_hypothesis(self):
        def late(critique):
            critique["map"][0].update(change="none", fix="Adelantar la foto.", why="La frase repite que estuvo en el taller.",
                                        effect="Todavía no se entiende qué horarios comparar.")
            critique["risk"].update(at="B3", quote="Compará los horarios")
        self.problem("risk", late)
        self.problem("risk", lambda critique: critique["risk"].update(basis="measured"))
        self.problem("risk", lambda critique: critique["risk"].update(fix=""))
        packet = critiqued()
        packet["review"]["critique"]["risk"] = {"none": "Cada bloque muestra un dato nuevo en menos de cinco segundos."}
        self.assertEqual(check(packet)["errors"], [])
        packet["review"]["critique"]["risk"] = critiqued()["review"]["critique"]["risk"]
        packet["review"]["critique"]["risk"].update(basis="measured", source="Retención de la versión publicada.")
        self.assertEqual(check(packet)["errors"], [])

    def test_a_call_to_action_is_not_a_reason_and_there_may_be_none(self):
        self.problem("action", lambda critique: critique["action"].update(at="C", quote="Tocá el botón"))
        self.problem("action", lambda critique: critique["action"].update(kind="todas"))
        packet = critiqued()
        packet["review"]["critique"]["action"] = {"none": "Resuelve una duda puntual y no hace falta más."}
        self.assertEqual(check(packet)["errors"], [])

    def test_a_bare_request_in_the_body_is_not_evidence_of_interest(self):
        for request in ("Compartí este video", "¡Guardá este reel!", "Seguime", "Tocá el botón", "Dejá un comentario",
                        "Visitá mi perfil", "Consultame", "Compártelo", "Compartí esto", "Dale me gusta",
                        "Compartí este video ahora", "Compartí este video con tus amigos",
                        "Compartí este video y seguime", "Dale like, comentá y compartí",
                        "¡Compartí este video, por favor!", "Compartí este video por favor",
                        "Compartí este video, ahora", "Seguime, y compartí"):
            packet = critiqued()
            packet["script"]["partes"][2]["texto"] += f" {request}."
            critique = packet["review"]["critique"]
            anchor = {"at": "B3", "quote": request}
            critique["action"].update(**anchor, why="Lo pide al final del video.")
            critique["scores"]["interaction"].update(**anchor, score=10)
            with self.subTest(request=request):
                report = check(update(packet))
                self.assertFalse(report["reading"]["approved"])
                for code in ("action", "score.interaction"):
                    self.assertTrue(any(f"[critique.{code}]" in e for e in report["errors"]), report["errors"])

    def test_an_invitation_can_be_criticized_or_backed_by_the_actual_content(self):
        packet = critiqued()
        packet["script"]["partes"][2]["texto"] += " Compartí este video."
        critique = packet["review"]["critique"]
        critique["scores"]["interaction"].update(at="B3", quote="Compartí este video", score=0,
                                                  why="El pedido no da un motivo para compartir.")
        critique["action"] = {"none": "La invitación sola no genera interés."}
        self.assertEqual(check(update(packet))["errors"], [])
        packet = critiqued()
        packet["script"]["partes"][2]["texto"] += " Guardá el comprobante del taller."
        packet["review"]["critique"]["action"].update(at="B3", quote="Guardá el comprobante del taller")
        self.assertEqual(check(update(packet))["errors"], [])

    def test_the_order_and_the_best_opening_are_compared(self):
        self.problem("order", lambda critique: critique["order"].update(alternative=""))
        self.problem("best", lambda critique: critique["best"].update(at="G3"))
        self.problem("proposal", lambda critique: critique.update(proposal="ok"))

    def test_an_opening_that_depends_on_the_image_is_not_discarded_from_its_words(self):
        packet = critiqued()
        critique = packet["review"]["critique"]
        for entry in critique["scores"].values():
            entry["score"] = 5
        self.assertEqual(check(packet)["reading"]["decision"], "replan")
        critique["first"]["reactions"]["G1"]["needsImage"] = "Sin ver el recibo no se entiende."
        freeze(critique)
        report = check(packet)
        self.assertEqual(report["reading"]["decision"], "pending")
        self.assertTrue(any("[critique.storyboard]" in issue for issue in report["warnings"]))
        seen = {"at": "G1", "field": "shot", "quote": "Mostrá el recibo",
                "finding": "Con el recibo a la vista tampoco se entiende qué falta."}
        # Words, or a picture from somewhere else, say nothing about what that opening shows.
        for other in ({"at": "B1", "quote": "en el taller", "field": "text"}, {"at": "G1", "field": "text", "quote": "Qué horario"},
                      {"finding": ""}):
            critique["storyboard"] = [{**seen, **other}]
            self.assertEqual(check(packet)["reading"]["decision"], "pending", other)
        critique["storyboard"] = [seen]
        self.assertEqual(check(packet)["reading"]["decision"], "replan")
        critique["first"]["reactions"]["G2"]["needsImage"] = "La pista solo se ve en la foto."
        freeze(critique)
        self.assertEqual(check(packet)["reading"]["decision"], "pending")

    def test_an_opening_left_behind_without_its_image_is_named(self):
        packet = critiqued()
        critique = packet["review"]["critique"]
        critique["first"]["reactions"]["G1"]["needsImage"] = "Sin ver el recibo no se entiende."
        freeze(critique)
        report = check(packet)
        self.assertTrue(report["reading"]["approved"])
        self.assertTrue(any("[critique.storyboard] G1" in issue for issue in report["warnings"]))
        critique["first"]["reactions"]["G2"]["needsImage"] = critique["first"]["reactions"]["G1"].pop("needsImage")
        freeze(critique)
        self.assertFalse(any("critique.storyboard" in issue for issue in check(packet)["warnings"]))

    def test_a_blocking_problem_prevails_over_a_missing_image(self):
        packet = critiqued()
        critique = packet["review"]["critique"]
        critique["first"]["reactions"]["G1"]["needsImage"] = "Sin ver el recibo no se entiende."
        freeze(critique)
        critique["blockers"] = [{"at": "B2", "quote": "las once", "why": "Esa hora es inventada.",
                                  "effect": "La persona reclamaría con un dato que nadie comprobó.",
                                  "fix": "Sacar la hora inventada."}]
        self.assertEqual(check(packet)["reading"]["decision"], "blocked")

    def test_malformed_values_are_explained_instead_of_crashing(self):
        self.problem("map", lambda critique: critique["map"][0].update(change=["data"]))
        self.problem("map", lambda critique: critique["map"][0].update(question=""))
        self.problem("action", lambda critique: critique["action"].update(kind=["save"]))
        self.problem("first", lambda critique: critique["first"].update(shown=["G1", 2]))


class ReportTests(unittest.TestCase):
    def save(self, folder, name, review, report):
        path = Path(folder, f"{name}.review.json")
        path.write_text(json.dumps(review), encoding="utf-8")
        Path(folder, f"{name}.check.json").write_text(json.dumps(report), encoding="utf-8")
        return path

    def refused(self, path):
        errors = StringIO()
        with redirect_stderr(errors), redirect_stdout(StringIO()):
            self.assertEqual(script_report.main([str(path)]), 1)
        return errors.getvalue()

    def test_an_old_positive_check_needs_a_blind_reader_and_a_countercheck(self):
        for missing in ("blind", "test"):
            packet = critiqued()
            review = packet["review"]
            report = check(packet)
            if missing == "blind":
                report["reading"]["blind"] = False
            else:
                del review["critique"]["perspectives"]["skeptic"]["test"]
                report["reading"]["critique"] = script_report.critique_key(review["critique"])
            with self.subTest(missing=missing), tempfile.TemporaryDirectory() as folder:
                path = self.save(folder, "v1", review, report)
                self.assertIn("Repetí el control", self.refused(path))

    def test_the_summary_keeps_the_reason_for_disagreement_and_the_spoken_alternative(self):
        def disputed(_, critique):
            critique["map"][0]["fix"] = "Me lo dieron en el taller."
            critique["disagreements"] = [{"about": "Cuándo mostrar la hora",
                                           "between": [{"by": "Sesión de guion", "position": "En el primer cuadro."},
                                                       {"by": "Lectura externa", "position": "Al ver la foto."}]}]
        entries = self.rounds(8, change=disputed)
        text = script_report.write(entries)
        for part in ("Cuándo mostrar la hora", "En el primer cuadro.", "Al ver la foto.", "Sin resolver",
                     "Me lo dieron en el taller.", entries[0]["critique"]["perspectives"]["skeptic"]["test"]):
            self.assertIn(part, text)
        self.assertNotIn("Listo para grabar", text)

    def test_the_report_never_approves_what_the_check_rejected(self):
        cases = {
            "autor": lambda critique: critique.update(author="Lectura externa"),
            "huella": lambda critique: critique.update(fingerprint="0" * 64),
            "cita": lambda critique: critique["scores"]["hook"].update(quote="Algo que no se dice"),
        }
        for name, change in cases.items():
            packet = critiqued()
            change(packet["review"]["critique"])
            with self.subTest(name=name), tempfile.TemporaryDirectory() as folder:
                path = self.save(folder, name, packet["review"], check(packet))
                self.assertIn("El control no aceptó", self.refused(path))

    def test_a_reading_edited_after_the_check_or_never_checked_is_refused(self):
        packet = critiqued()
        report = check(packet)
        packet["review"]["critique"]["scores"]["hook"]["score"] = 10
        with tempfile.TemporaryDirectory() as folder:
            path = self.save(folder, "v1", packet["review"], report)
            self.assertIn("cambió después del control", self.refused(path))
            Path(folder, "v1.check.json").unlink()
            self.assertIn("v1.check.json", self.refused(path))

    def test_an_approved_reading_cannot_cover_an_unsupported_offer_or_automation(self):
        for section, claim, code in (
            ("C2", "En este video te dejo dos ideas por día para toda la semana.", "promise.enough"),
            ("G2", "Imaginá que llega una consulta y la app ya funciona automáticamente desde hace meses.", "promise.status"),
        ):
            packet = critiqued()
            if section == "C2":
                packet["script"]["cierres_extra"] = [claim]
            else:
                packet["openings"][1]["dice"] += f" {claim}"
            update(packet)
            with self.subTest(section=section), tempfile.TemporaryDirectory() as folder:
                path = self.save(folder, "v1", packet["review"], check(packet))
                entry = script_report.load(path)
                self.assertEqual(entry["decision"], script_report.FIX)
                self.assertIn(code, " ".join(entry["errors"]))

    def test_an_approved_reading_does_not_hide_what_the_check_still_marks(self):
        packet = critiqued()
        packet["script"]["partes"].append({"texto": "La app responde sola."})
        packet["review"]["critique"]["map"].append({"at": "B4", "quote": "responde sola", "change": "data", "question": "none",
                                                    "lost": "No se sabe que contesta."})
        update(packet)
        with tempfile.TemporaryDirectory() as folder:
            entry = script_report.load(self.save(folder, "v1", packet["review"], check(packet)))
        text = script_report.write([entry])
        self.assertIn("Corregir lo que marca el control", text)
        self.assertIn("promise.status", text)
        self.assertNotIn("Listo para grabar", text)
        self.assertEqual(script_report.prevailing([entry, *self.rounds(8)])["errors"], [])

    def test_a_version_that_only_needs_a_correction_beats_a_weak_one(self):
        weak, good, ready = self.rounds(5, 9, 8)
        fix = {**good, "decision": script_report.FIX, "errors": ["[promise.status] Falta mostrarlo."]}
        self.assertIs(script_report.prevailing([weak, fix]), fix)
        self.assertIs(script_report.prevailing([fix, ready]), ready)
        self.assertIs(script_report.prevailing([weak, {**good, "decision": script_report.BLOCKED}]), weak)
        self.assertFalse(script_report.stalled([dict(fix) for _ in range(4)]))

    def test_an_image_nobody_contrasted_keeps_the_report_pending(self):
        def depends(_, critique):
            critique["first"]["reactions"]["G1"]["needsImage"] = "Sin ver el recibo no se entiende."
            freeze(critique)
        text = script_report.write(self.rounds(5, change=depends))
        self.assertIn("Falta evidencia", text)
        self.assertNotIn("Volver a la idea", text)

    def test_reasons_and_a_known_bias_reach_the_report(self):
        def exposed(_, critique):
            critique["readers"][0].update(context="exposed", saw="Leyó el título antes de empezar.")
        text = script_report.write(self.rounds(8, change=exposed))
        for part in ("La hora se ve en los dos papeles.", "Leyó el título antes", "la respuesta | nada", "¿Qué hora dice"):
            self.assertIn(part, text)

    def rounds(self, *values, change=None):
        entries = []
        with tempfile.TemporaryDirectory() as folder:
            for number, value in enumerate(values, 1):
                packet = critiqued()
                review = packet["review"]
                for entry in review["critique"]["scores"].values():
                    entry["score"] = value
                if change:
                    change(number, review["critique"])
                path = self.save(folder, f"v{number}", review, check(packet))
                entries.append(script_report.load(path))
        return entries

    def test_the_report_carries_every_part_of_the_reading(self):
        text = script_report.write(self.rounds(8))
        for part in ("Listo para grabar", "Primera impresión de G2", "Por qué", "Tramo", "Criterio", "Mejor gancho",
                     "Propuesta", "Hipótesis sin medir", "Efecto esperado"):
            self.assertIn(part, text)
        self.assertNotIn("Versiones", text)

    def test_the_better_version_stays_even_if_it_is_older(self):
        entries = self.rounds(7.5, 8.5, 8)
        self.assertEqual(script_report.prevailing(entries)["name"], "v2")
        self.assertIn("v2: 8,5, listo para grabar ← queda esta", script_report.write(entries))
        self.assertIn("Conservá la que ya estaba", script_report.write(entries))
        self.assertEqual(script_report.prevailing(self.rounds(8, 8))["name"], "v1")

        def blocked(number, critique):
            if number == 2:
                critique["blockers"] = [{"at": "B2", "quote": "las once", "why": "Esa hora es inventada.",
                                  "effect": "La persona reclamaría con un dato que nadie comprobó.",
                                  "fix": "Sacar la hora inventada."}]
        versions = self.rounds(8, 9, change=blocked)
        self.assertEqual(script_report.prevailing(versions)["name"], "v1")
        self.assertIn("Versión actual · v2", script_report.write(versions).splitlines()[0])
        self.assertIn("impide aprobar", script_report.write(versions).splitlines()[0])

    def test_three_rounds_without_a_clear_gain_change_the_approach(self):
        for values, expected in (((7, 7.1, 7.2, 7.3), True), ((7, 7.1, 7.2, 7.5), False), ((7, 7.1, 7.2), False),
                                 ((7, 7.4, 7.5, 7.6, 7.7), True), ((7, 6, 6, 6), True),
                                 ((7, 8, 8.1, 8.2, 8.3), False)):
            with self.subTest(values=values):
                entries = self.rounds(*values)
                self.assertEqual(script_report.stalled(entries), expected)
                self.assertEqual("El esfuerzo no sube la nota" in script_report.write(entries), expected)

    def test_an_incomplete_reading_is_named_instead_of_summarized(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "vacia.review.json")
            Path(folder, "vacia.check.json").write_text("{}", encoding="utf-8")
            for content in ("{}", "[]", "{", '{"critique": {"scores": {}}}'):
                path.write_text(content, encoding="utf-8")
                errors = StringIO()
                with self.subTest(content=content), redirect_stderr(errors), redirect_stdout(StringIO()):
                    self.assertEqual(script_report.main([str(path)]), 1)
                self.assertIn("vacia", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
