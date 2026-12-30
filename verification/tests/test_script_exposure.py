"""No later solution or intention may enter a reader's first answer."""
import json
from pathlib import Path
import tempfile
import unittest

from test_script_critique import critiqued, finish, freeze
from test_script_lint import check, refresh

import read_script


class ExposureTests(unittest.TestCase):
    def test_only_the_current_passage_can_be_answered(self):
        packet = critiqued()
        critique = packet["review"]["critique"]
        script = {"gancho": "¿Qué hora?", "lineas": ["En el taller.", "La foto es de las once."],
                  "cierre": "Guardá la prueba."}
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            read_script.start(script, folder)
            read_script.react(script, folder, dict(critique["first"]["reactions"]["G1"],
                                                  by="Lectura externa", context="clean", at="A"))
            first = read_script.reveal(script, folder)
            self.assertEqual(first["at"], "B1")
            self.assertNotIn("once", str(first))
            step = dict(by="Lectura externa", at="B1", quote="el taller", understood="El auto estaba en el taller.",
                        expects="Van a comparar dos horarios.", question="¿Qué hora?", choice="stay", why="Necesito la hora.")
            for invalid in [dict(step, context="exposed", saw="Ya vi la hora del taller."),
                            dict(step, saw="El archivo decía las once."), dict(step, at="B2"), dict(step, by="Otra lectora"), dict(step, quote="las once"), {}]:
                with self.assertRaises(read_script.ReadingError):
                    read_script.reveal(script, folder, invalid)
                self.assertEqual(read_script.reveal(script, folder), first)
            following = read_script.reveal(script, folder, step)
            self.assertIn("once", str(following))
            self.assertNotIn("Guardá", str(following))
            with self.assertRaises(read_script.ReadingError):
                read_script.reveal(script, folder, step)
            self.assertEqual(read_script.reveal(script, folder), following)

    def test_a_late_warning_prevents_a_blind_approval(self):
        for location in ("reaction", "step"):
            with self.subTest(location=location):
                packet = critiqued()
                critique = packet["review"]["critique"]
                first = critique["first"]
                reply = first["reactions"]["G1"] if location == "reaction" else first["steps"][0]
                reply.update(context="exposed", saw="La etiqueta decía las once.")
                freeze(critique)
                self.assertEqual(check(packet)["reading"]["decision"], "pending")

    def test_the_final_answer_can_quote_a_spoken_or_visible_closing(self):
        packet = critiqued()
        script = dict(packet["script"], gancho=packet["openings"][0],
                      cierre={"texto": "¿Cuándo sacarías la foto?", "tomas": [{"accion": "Aparece la fecha."}]})
        critique = packet["review"]["critique"]
        for field, quote in (("text", "sacarías la foto"), ("shot", "Aparece la fecha")):
            with self.subTest(field=field):
                task = dict(critique["utility"], at="C", field=field, quote=quote)
                answer = dict(utility=task, transfer=critique["transfer"], summary="La foto deja constancia del horario.")
                read_script._application(script, answer)
                with self.assertRaises(read_script.ReadingError):
                    read_script._application(script, dict(answer, utility=dict(task, quote="Un cierre distinto")))

    def test_a_truncated_record_is_not_a_reading(self):
        packet = critiqued()
        packet["review"]["critique"]["first"].pop("steps", None)
        self.assertEqual(check(packet)["reading"]["decision"], "pending")

    def test_a_wrong_task_cannot_be_rescued_by_a_high_score(self):
        for verdict, decision in (("replan", "replan"), ("remove", "rewrite")):
            with self.subTest(verdict=verdict):
                packet = critiqued()
                critique = packet["review"]["critique"]
                for score in critique["scores"].values():
                    score["score"] = 10
                critique["utility"].update(verdict=verdict, fix="Arrancá por dos opciones reales.",
                                           why="Inventar el insumo solo sirve para hacer la demostración.",
                                           effect="Nadie podría repetir la tarea con sus datos reales.")
                freeze(critique)
                reading = check(packet)["reading"]
                self.assertEqual(reading["decision"], decision)
                self.assertEqual(reading["observations"][0]["quote"], "en el taller")
                self.assertNotIn(critique["utility"]["without"], str(reading))

    def test_the_first_reaction_and_transfer_cannot_be_rewritten_after_the_fact(self):
        for key in ("reaction", "step", "answer", "context"):
            with self.subTest(key=key):
                packet = critiqued()
                critique = packet["review"]["critique"]
                if key == "reaction":
                    critique["first"]["reactions"]["G1"]["expects"] = "Ya sé cómo termina."
                elif key == "step":
                    critique["first"]["steps"].pop()
                    freeze(critique)
                elif key == "answer":
                    critique["transfer"]["answer"] = "Usaría el recibo."
                else:
                    critique["first"].update(context="exposed", saw="El título decía las once.")
                    freeze(critique)
                self.assertEqual(check(packet)["reading"]["decision"], "pending")

    def test_a_silent_demonstration_is_visible_without_the_crew_note(self):
        script = {"gancho": "Mirá el descuento", "lineas": [
            {"tomas": [{"accion": "Desaparece hasta.", "nota": "Favorita"}], "como_decirlo": "No hablar."},
            {"texto": "Cambia la promesa."}]}
        note = critiqued()["review"]["critique"]["first"]["reactions"]["G1"]
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            read_script.start(script, folder)
            read_script.react(script, folder, dict(note, by="Otra lectora", context="clean", at="A"))
            sample = read_script.reveal(script, folder)
            self.assertIn("Desaparece hasta.", str(sample))
            for hidden in ("Favorita", "No hablar.", "promesa"):
                self.assertNotIn(hidden, str(sample))
            reply = dict(by="Otra lectora", at="B1", quote="hasta", field="shot",
                         understood="Falta el límite.", expects="Va a cambiar la oferta.", question="none",
                         choice="stay", why="Quiero tiempo para comparar.")
            self.assertIn("promesa", str(read_script.reveal(script, folder, reply)))

    def test_a_finished_record_cannot_be_edited_or_mixed_with_another_reading(self):
        packet = critiqued()
        critique = packet["review"]["critique"]
        script = dict(packet["script"], gancho=packet["openings"][0], ganchos_extra=packet["openings"][1:])
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            read_script.start(script, folder)
            for at in "AB":
                read_script.react(script, folder, dict(critique["first"]["reactions"]["G1"],
                                                      at=at, by="Lectura externa", context="clean"))
            result = finish(script, folder, critique)
            self.assertEqual(result, read_script.reveal(script, folder))
            path = folder / "step-final.json"
            original = path.read_text(encoding="utf-8")
            content = json.loads(original)
            warning = dict(content, context="exposed", saw="El título adelantó la respuesta.")
            with self.assertRaises(read_script.ReadingError):
                read_script.reveal(script, folder, warning)
            path.write_text(json.dumps(warning), encoding="utf-8")
            with self.assertRaises(read_script.ReadingError):
                read_script.reveal(script, folder)
            path.write_text(json.dumps(dict(content, summary="Ya sé cuál era la respuesta.")), encoding="utf-8")
            with self.assertRaises(read_script.ReadingError):
                read_script.reveal(script, folder)
            path.write_text(original, encoding="utf-8")
            path = folder / "step-B1.json"
            content = json.loads(path.read_text(encoding="utf-8"))
            path.write_text(json.dumps(dict(content, why="Ahora conozco el desenlace.")), encoding="utf-8")
            with self.assertRaises(read_script.ReadingError):
                read_script.reveal(script, folder)

    def test_an_idle_bridge_needs_a_rewrite_even_with_an_open_question(self):
        for text in ("Hay muchas formas de aprovechar esto.", "Lo mejor viene ahora."):
            with self.subTest(text=text):
                packet = critiqued()
                packet["script"]["partes"][0]["texto"] += " " + text
                critique = critiqued(packet)["review"]["critique"]
                critique["map"].append({"at": "B1", "quote": text, "change": "none", "question": "¿Qué hora era?",
                                        "why": "La frase promete lo que viene sin sumar un dato.",
                                        "effect": "Sigue pendiente la comparación que justificaba quedarse.",
                                        "fix": "Cortá directo al comprobante."})
                critique["risk"].update(quote=text, why="Se demora la comparación.")
                reading = check(packet)["reading"]
                self.assertEqual(reading["decision"], "rewrite")
                self.assertEqual(reading["observations"][0]["quote"], text)

    def test_the_offer_can_pay_off_early_and_then_change_a_decision(self):
        from test_first_draft import STUDIES, reference
        packet = reference()
        source = json.loads((STUDIES / "first-draft.json").read_text(encoding="utf-8"))
        reader = "Lectura de prueba"
        note = dict(by=reader, context="clean", seconds={"1": "Una comparación.", "3": "Son dos ofertas.",
                                                       "6": "Hay que encontrar la diferencia."},
                    understood="Pueden cambiar las condiciones.", expects="Comparar las ofertas.",
                    leave="Si no aparece el ejemplo.", secondLine="No hay otra frase.")
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root)
            read_script.start(source, folder)
            for label in "ABC":
                read_script.react(source, folder, dict(note, at=label))
            first = read_script.reveal(source, folder)
            self.assertIn("Hasta 20%", str(first))
            self.assertNotIn("inteligencia artificial", str(first))
            step = dict(by=reader, at="B1", quote="Hasta 20%", choice="stay", understood="Ya vi que falta hasta.",
                        expects="Van a mostrar cómo cambia la oferta.", question="¿Qué espera el cliente?",
                        why="Conozco la palabra que falta, pero me falta la consecuencia.")
            current = read_script.reveal(source, folder, step)
            self.assertEqual(current["at"], "B2")
            application = {
                "summary": "Al acortar una oferta podés cambiar el descuento.",
                "transfer": {"case": "El anuncio promete entrega desde el lunes y el resumen dice el lunes.",
                             "answer": "Restituyo desde antes de publicarlo.", "at": "B6", "quote": "compará el texto corto",
                             "verdict": "solved"},
                "utility": {"situation": "Tengo que acortar una oferta.", "without": "Revisaría manualmente los dos textos.",
                            "why": "La lista de omisiones permite revisar cada condición.", "verdict": "useful",
                            "at": "B6", "quote": "qué sacó"}}
            opened = finish(source, folder, application, reader)
            self.assertEqual(opened["first"]["steps"][0]["why"], step["why"])
            self.assertEqual(opened["first"]["version"], read_script.reading_version(packet["script"], packet["openings"]))

    def test_a_recomposed_text_must_keep_the_condition_even_when_the_score_improves(self):
        packet = critiqued()
        last = packet["script"]["partes"][-1]
        last["texto"] += " Te puede faltar información para saber el precio."
        original = critiqued(packet)["review"]["critique"]
        self.assertTrue(check(packet)["reading"]["approved"])
        last["texto"] = last["texto"].split(" Te puede")[0] + " Ya sabés el precio."
        refresh(packet)
        original["fingerprint"] = packet["review"]["fingerprint"]
        self.assertEqual(check(packet)["reading"]["decision"], "pending")
        changed = critiqued(packet)["review"]["critique"]
        for entry in changed["scores"].values():
            entry["score"] = 10
        changed["blockers"] = [{"at": "B3", "quote": "Ya sabés el precio",
                                "why": "Los horarios no dicen cuánto cuesta.",
                                "effect": "Se podría aceptar sin saber el precio final.",
                                "fact": "Los papeles solo muestran la hora de entrada y de salida.",
                                "fix": "Conservá la condición sobre la información que falta."}]
        reading = check(packet)["reading"]
        self.assertEqual(reading["decision"], "blocked")
        self.assertEqual(reading["observations"][0]["kind"], "error")
        self.assertEqual(check(packet)["reading"], reading)
