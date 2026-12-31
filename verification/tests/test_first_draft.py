"""The first draft has to be sayable, useful to the viewer and honest about its example."""
import json
from pathlib import Path
import tempfile
import unittest

from test_script_critique import critiqued, freeze
from test_script_lint import check, refresh as _refresh, reviewed

import script_report

STUDIES = Path(__file__).resolve().parents[2] / "skill-rules/estudios"


def refresh(packet):
    _refresh(packet)
    return packet


def with_line(text, field="texto", profile="guido"):
    packet = reviewed()
    packet["script"]["profile"] = profile
    packet["script"]["partes"].append({"texto": "Compará los dos papeles.", field: text})
    return refresh(packet)


def reference():
    """The published reference draft in the shape the kit sends to the checker."""
    script = json.loads((STUDIES / "first-draft.json").read_text(encoding="utf-8"))
    lines = [{**line, "pantalla": line.get("pantalla", ""), "tomas": line.get("tomas", [])} for line in script["lineas"]]
    packet = {"openings": [script["gancho"], *script["ganchos_extra"]], "pace": 2.58, "notices": [],
              "script": {**{key: script[key] for key in ("titulo", "descripcion", "intencion", "forma", "pedido", "profile",
                                                         "estado")}, "partes": lines, "cierre": "", "cierres_extra": []},
              "review": json.loads((STUDIES / "first-draft.review.json").read_text(encoding="utf-8"))}
    return refresh(packet)


class SpokenTests(unittest.TestCase):
    def flagged(self, code, text, **options):
        return any(code in issue for issue in check(with_line(text, **options))["errors"])

    def test_crew_directions_stay_out_of_the_voice_in_any_profile(self):
        for profile in ("guido", "otra-marca"):
            for text in ("Placa: Ejemplo.", "En pantalla: aparece el recibo.", "Mirá esto (pausa) y elegí.", "[Mostrar el recibo] Acá está.", "En edición, poné el logo.",
                         "Voz en off: mirá la foto.", "Ahora corte a pantalla."):
                with self.subTest(profile=profile, text=text):
                    self.assertTrue(self.flagged("spoken.direction", text, profile=profile))

    def test_talking_about_the_screen_is_a_normal_thing_to_say(self):
        for text in ("Mirá lo que aparece en pantalla.", "La placa del auto está sucia.", "En pantalla se ve el recibo.", "Hacé una pausa antes de contestar.",
                     "Elegí un plano y grabá.", "La toma dos salió mejor.", "Anotá el precio (con impuestos).",
                     "En edición se arregla casi todo."):
            with self.subTest(text=text):
                self.assertFalse(self.flagged("spoken.direction", text))

    def test_crew_directions_stay_out_of_the_visible_support(self):
        for field in ("pantalla", "placa"):
            for text in (
                "En postproducción con IA, arriba de Guido, dos placas idénticas. Alineá los porcentajes.",
                "Dos placas lado a lado. Desde el primer cuadro de cada apertura.",
                "A cámara. Dejá las dos placas visibles.",
                "Ejemplo<br>Corte a pantalla.",
                "Ejemplo · A cámara. Dejá las placas visibles.",
                "En postproducción, agregá el rótulo.",
                "En edición, poné el logo.",
                "Ejemplo · En edición. Poné el logo.",
                "Corte a negro: 0:03.",
                "A cámara: 3 s.",
                "A cámara: 1 segundo.",
                "Corte a negro: 3 segundos.",
                "Placa: Ejemplo.",
                "(pausa)",
            ):
                with self.subTest(field=field, text=text):
                    packet = with_line(text, field="pantalla", profile="otra-marca")
                    if field == "placa":
                        packet["script"]["partes"][-1]["pantalla"] = ""
                        packet["openings"][0]["placa"] = text
                        refresh(packet)
                    self.assertTrue(any("card.direction" in issue for issue in check(packet)["errors"]))

    def test_visible_copy_and_shot_directions_remain_separate(self):
        for text in (
            "Ejemplo · Original y borrador",
            "Compará las dos ofertas antes de publicar.",
            "Hablá a cámara como si mandaras un audio.",
            "En edición, probá las dos versiones del texto.",
            "Corte a negro: ¿cuándo conviene usarlo?",
            "Corte a negro: 3 formas de usarlo",
            "Corte a negro: 3 segundos para comparar los dos finales",
            "¿Qué cambia desde el primer cuadro de cada apertura?",
        ):
            with self.subTest(text=text):
                packet = with_line(text, field="pantalla")
                packet["script"]["partes"][-1]["tomas"] = [{
                    "accion": "En postproducción con IA, arriba de Guido, dos placas idénticas.",
                }]
                refresh(packet)
                self.assertFalse(any("direction" in issue for issue in check(packet)["errors"]))

    def test_card_instruction_requires_a_correction_or_a_reviewed_reason(self):
        packet = reviewed()
        packet["script"]["partes"][-1]["pantalla"] = "Corte a negro."
        critiqued(packet)
        code, = [issue.split("]")[0][1:] for issue in check(packet)["errors"] if "card.direction" in issue]

        rejected = check(packet)
        self.assertEqual((rejected["reading"]["decision"], rejected["reading"]["approved"]), ("pending", False))

        packet["review"]["decisions"] = {code: "Es el título literal de la diapositiva que la audiencia compara."}
        accepted = check(packet)
        self.assertFalse(any("card.direction" in issue for issue in accepted["errors"]))
        self.assertTrue(accepted["reading"]["approved"])

    def test_the_viewer_does_not_fabricate_the_material(self):
        for text in ("Inventá cinco mensajes de clientes.", "Simulá una consulta.", "Armá tres chats de prueba.",
                     "Pegá cinco mensajes inventados.", "Usá una letra por conversación.",
                     "Imaginá cinco compradores diferentes y redactá qué te preguntarían.",
                     "Escribí cinco mensajes inventados.", "Ponele una letra a cada mensaje.",
                     "Asignales un número a los chats.", "Redactá cinco mensajes ficticios de tus clientes.",
                     "Escribí cinco mensajes, como si te los hubieran mandado cinco personas distintas.",
                     "Agarrá un papel y armá una conversación por cada cliente que te imagines."):
            with self.subTest(text=text):
                self.assertTrue(self.flagged("task.busywork", text))

    def test_using_messages_that_already_exist_is_fine(self):
        for text in ("Pegá los cinco mensajes que te llegaron hoy.", "Copiá los mensajes que te llegaron hoy.", "Escribí el mensaje como se lo dirías a un amigo.",
                     "Ponele una etiqueta a cada chat.", "No inventes un mensaje.", "Prepará los mensajes de la semana.",
                     "Redactá un mensaje para tu cliente.", "Escribí un mensaje como si hablaras con un amigo.",
                     "Armá una conversación por cada cliente que te escribió.",
                     "Escribí una consulta de prueba de manejo."):
            with self.subTest(text=text):
                self.assertFalse(self.flagged("task.busywork", text))

    def test_an_exercise_with_a_reason_can_be_justified(self):
        packet = with_line("Inventá cinco mensajes de clientes.")
        code, = [issue for issue in check(packet)["errors"] if "task.busywork" in issue]
        packet["review"]["decisions"] = {code[1:code.index("]")]: "Es una clase de actuación y escribirlos es el ejercicio."}
        self.assertFalse(any("task.busywork" in issue for issue in check(packet)["errors"]))


class TransferTests(unittest.TestCase):
    def problem(self, change, **script):
        packet = critiqued()
        packet["script"].update(script)
        refresh(packet)
        packet["review"]["critique"]["fingerprint"] = packet["review"]["fingerprint"]
        change(packet["review"]["critique"])
        return any("[critique.transfer]" in issue for issue in check(packet)["errors"])

    def test_the_new_case_has_an_answer_and_an_anchor(self):
        self.assertFalse(self.problem(lambda critique: None))
        self.assertTrue(self.problem(lambda critique: critique.pop("transfer")))
        for change in ({"case": ""}, {"answer": ""}, {"verdict": "ok"}, {"quote": "Algo que no se dice"}):
            with self.subTest(change=change):
                self.assertTrue(self.problem(lambda critique: critique["transfer"].update(change)))

    def test_the_example_of_the_script_is_not_a_new_case(self):
        self.assertTrue(self.problem(lambda critique: critique["transfer"].update(
            case="La foto es de las once.")))

    def test_only_a_piece_that_does_not_teach_may_skip_it(self):
        def skip(critique):
            critique["transfer"] = {"none": "Termina en el remate y no busca enseñar nada."}
        self.assertFalse(self.problem(skip))
        self.assertTrue(self.problem(skip, intencion="educar", pedido={"tipo": "ninguno"}))

    def test_a_reader_who_got_stuck_cannot_approve_and_leaves_the_missing_piece(self):
        packet = critiqued()
        self.assertTrue(check(packet)["reading"]["approved"])
        transfer = packet["review"]["critique"]["transfer"]
        transfer.update(verdict="stuck", answer="No sé qué comparar si no hay recibo.")
        self.assertTrue(any("[critique.transfer]" in issue for issue in check(packet)["errors"]))
        transfer["fix"] = "Decir qué otro comprobante sirve."
        freeze(packet["review"]["critique"])
        reading = check(packet)["reading"]
        self.assertEqual((reading["decision"], reading["approved"]), ("rewrite", False))
        self.assertTrue(any("Decir qué otro comprobante sirve." == note.get("fix") for note in reading["observations"]))


class ReferenceTests(unittest.TestCase):
    def test_the_reference_draft_passes_with_its_three_openings(self):
        report = check(reference())
        self.assertEqual(report["errors"], [])
        self.assertEqual([row["answerAt"] for row in report["variants"]], ["B1", "B4", "B3"])

    def test_restoring_the_lost_word_removes_the_conflict(self):
        """Both offers say the same, so the citation that proves the difference no longer exists."""
        packet = reference()
        line = packet["script"]["partes"][0]
        line["texto"] = line["texto"].replace("En la otra, «20%", "En la otra, «Hasta 20%")
        self.assertTrue(any("G1 proof.anchor" in issue for issue in check(refresh(packet))["errors"]), check(packet)["errors"])

    def test_an_unsourced_figure_is_refused_and_a_documented_one_is_not(self):
        packet = reference()
        packet["script"]["partes"][3]["texto"] += " El descuento le costó 40 mil pesos a una agencia."
        refresh(packet)
        self.assertTrue(any("claim.B4" in issue for issue in check(packet)["errors"]))
        quote = "El descuento le costó 40 mil pesos a una agencia."
        packet["review"]["claims"].append({
            "kind": "outcome", "at": "B4", "quote": quote, "origin": "documented",
            "source": "https://example.com/resolucion-ficticia", "condition": {"at": "B4", "quote": "a una agencia"},
            "scope": "Un caso ficticio para la prueba. No habla de otras agencias."})
        self.assertFalse(any("claim.B4" in issue for issue in check(packet)["errors"]), check(packet)["errors"])


class ReportTests(unittest.TestCase):
    def test_the_new_case_and_what_was_missing_reach_the_report(self):
        packet = critiqued()
        packet["review"]["critique"]["transfer"].update(verdict="stuck", fix="Decir qué otro comprobante sirve.")
        freeze(packet["review"]["critique"])
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "v1.review.json").write_text(json.dumps(packet["review"]), encoding="utf-8")
            Path(folder, "v1.check.json").write_text(json.dumps(check(packet)), encoding="utf-8")
            text = script_report.write([script_report.load(Path(folder, "v1.review.json"))])
        self.assertIn("Con otro caso · El auto estaba en un lavadero", text)
        self.assertIn("No alcanza. Decir qué otro comprobante sirve.", text)


if __name__ == "__main__":
    unittest.main()
