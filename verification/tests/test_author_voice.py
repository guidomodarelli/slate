"""Check a private, fictional experience with the document contract of Reloop."""
import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from test_script_lint import reviewed, refresh, workshop
from test_script_critique import critiqued
from script_lint import check

VERIFICATION = Path(__file__).resolve().parents[1]
LINE = "Probé las preguntas en voz alta."
RULE = "Podés contar pruebas propias con permiso para esta pieza."


def trial():
    packet = reviewed()
    packet["script"].update(profile="guido/taller", descripcion=LINE)
    packet.update(documentId="doc1", preferences={
        "owner": "guido/taller", "everywhere": [], "suggestions": [],
        "preferences": [{"scope": "project", "target": "guido/taller", "id": "p1", "text": RULE}]})
    refresh(packet)
    packet["review"]["voice"] = {"D": {
        "sourceId": "prueba-1", "preferenceId": "p1", "alternative": "Leé las dos preguntas.",
        "benefit": "Distingue escuchar el ejemplo de adivinar qué diría el cliente."}}
    record = {"owner": "guido/taller", "documentId": "doc1", "source": "material:ensayo ficticio de lectura",
              "verified": True, "authorized": True, "preferenceId": "p1", "preferenceText": RULE,
              "fingerprint": packet["review"]["fingerprint"], "fields": {"D": LINE}}
    return packet, {"prueba-1": record}


class AuthorVoiceTests(unittest.TestCase):
    def test_generic_decision_cannot_turn_a_claim_into_a_fact(self):
        for phrase in ("Probé dos opciones.", "Hicimos la prueba.", "Leí las frases.", "En mi caso «probé las dos».",
                        "Ejemplo: «Probé con cinco clientes».", "Guido escribió este mensaje: «Hicimos la prueba el viernes».",
                        "Guido le responde al cliente: «Probé con cinco clientes».",
                        "Guido le responde a una persona: «Probé con cinco clientes».",
                        "Guido lee su propio mensaje «Probé con cinco clientes»."):
            with self.subTest(phrase=phrase):
                packet = reviewed()
                packet["script"].update(profile="guido", descripcion=phrase)
                refresh(packet)
                packet["review"]["decisions"] = {"D profile.voice": "Se repitió en otros encargos."}
                self.assertTrue(any("D profile.voice" in item for item in check(packet)["errors"]))

    def test_attribution_is_local_to_the_customer_and_does_not_rewrite_a_literal_quote(self):
        packet = reviewed()
        packet["script"].update(profile="guido", descripcion="El cliente dice «¿Me reenviás el comprobante?». Hicimos la prueba.")
        refresh(packet)
        self.assertTrue(any("D profile.voice" in item for item in check(packet)["errors"]))
        packet["script"]["descripcion"] = "El cliente le responde a Guido: «Probé con cinco clientes»."
        refresh(packet)
        self.assertEqual(check(packet)["errors"], [])
        literal = "El cliente dice «¿Tienes el comprobante de mi coche?»."
        packet["script"]["descripcion"] = literal
        packet["review"]["decisions"] = {"D profile.dialect": "Cita literal autorizada del cliente."}
        refresh(packet)
        self.assertEqual(check(packet)["errors"], [])
        self.assertEqual(packet["script"]["descripcion"], literal)

    def test_customer_messages_keep_their_own_voice_only_inside_the_quote(self):
        packet = reviewed()
        packet["script"]["profile"] = "guido"
        for source in ("El mensaje del cliente dice", "La consulta de la clienta", "El comentario original dice"):
            with self.subTest(source=source):
                phrase = f"{source}: «¿Cuánto me sale asegurar un Audi A3 2020?»."
                packet["script"]["descripcion"] = phrase
                refresh(packet)
                self.assertEqual(check(packet)["errors"], [])
                self.assertEqual(packet["script"]["descripcion"], phrase)
                packet["script"]["descripcion"] += " Yo lo probé."
                refresh(packet)
                self.assertTrue(any("D profile.voice" in item for item in check(packet)["errors"]))

    def test_two_incoming_messages_keep_their_speakers_only_in_context(self):
        packet = workshop()
        trials = json.loads((VERIFICATION / "review_trials/trials.json").read_text(encoding="utf-8"))
        opening, *body = next(trial["material"] for trial in trials if trial["id"] == "t10")
        packet["openings"] = [{"dice": opening}]
        packet["script"].update(profile="guido", partes=[{"texto": line} for line in body])
        original = copy.deepcopy(packet)
        errors = check(packet)["errors"]
        self.assertEqual(len(errors), 1, errors)
        self.assertTrue(errors[0].startswith("[review.missing]"))
        self.assertEqual(packet, original)
        packet["openings"].append({"dice": "Estas son dos frases de Guido."})
        errors = check(packet)["errors"]
        for location in ("B1", "B2"):
            self.assertTrue(any(f"[{location} profile.voice]" in issue for issue in errors))

    def test_a_second_pair_in_the_opening_changes_the_speakers(self):
        packet = workshop()
        packet["script"].update(profile="guido", partes=[{"texto": "La primera dice «Yo te ayudo»."},
                                                         {"texto": "La segunda, «Yo te llamo»."}])
        for opening in ("Dos personas te escribieron. ¿Cuál de estas dos respuestas de Guido les mandarías?",
                        "Dos personas te escribieron el mismo día que preparaste dos respuestas."):
            with self.subTest(opening=opening):
                packet["openings"] = [{"dice": opening}]
                errors = check(packet)["errors"]
                self.assertEqual([e.split()[0][1:] for e in errors if "profile.voice]" in e], ["B1", "B2"])

    def test_an_ordinal_alone_cannot_attribute_a_quote_or_cover_the_narrator(self):
        packet = workshop()
        packet["openings"] = [{"dice": "Dos personas te escribieron."}]
        packet["script"]["profile"] = "guido"
        for first, second, expected in (
            ("La primera dice «Me interesa».", "La segunda, «Me sirve».", []),
            ("La primera dice «Me interesa». Yo también.", "La segunda, «Me sirve».", ["B1", "B2"]),
            ("La primera dice «Me interesa».", "La segunda, «Me sirve». «Yo lo probé».", ["B2"]),
            ("La primera dice «Me interesa».", "«Me sirve».", ["B2"]),
            ("«Me interesa».", "La segunda, «Me sirve».", ["B1", "B2"]),
            ("Guido dice «Me interesa».", "La segunda, «Me sirve».", ["B1", "B2"]),
        ):
            with self.subTest(first=first, second=second):
                packet["script"]["partes"] = [{"texto": first}, {"texto": second}]
                packet["script"]["descripcion"] = "La segunda, «Me sirve»."
                errors = check(packet)["errors"]
                self.assertEqual([issue.split()[0][1:] for issue in errors if "profile.voice]" in issue], expected + ["D"])

    def test_the_alternative_must_be_in_the_default_voice(self):
        packet, sources = trial()
        for alternative in ("Hicimos la prueba.", LINE, "pendiente"):
            with self.subTest(alternative=alternative):
                packet["review"]["voice"]["D"]["alternative"] = alternative
                self.assertTrue(check(packet, experiences=sources)["errors"])

    def test_scope_revocation_recovery_and_no_implicit_learning(self):
        packet, sources = trial()
        original = copy.deepcopy((packet, sources))
        approved = check(packet, experiences=sources)
        self.assertEqual(approved["errors"], [])
        self.assertIn("guido/taller", str(approved["warnings"]))
        self.assertNotIn("ensayo ficticio", json.dumps(approved))
        for changes in ({"source": ""}, {"source": "Un supuesto del estudio"}, {"verified": False}, {"authorized": False}, {"fields": {"B1": LINE}},
                        {"documentId": "doc2"}, {"owner": "guido/otro"}, {"preferenceText": "Un auto para este reel"}):
            with self.subTest(changes=changes):
                private = {"prueba-1": {**sources["prueba-1"], **changes}}
                self.assertTrue(check(packet, experiences=private)["errors"])
        for scope, target in (("document", "scripts/doc2"), ("profile", "ana"), ("project", "guido/otro")):
            other = copy.deepcopy(packet)
            other["preferences"]["preferences"][0].update(scope=scope, target=target)
            self.assertTrue(check(other, experiences=sources)["errors"])
        ignored = copy.deepcopy(packet)
        ignored["preferences"]["suggestions"] = ignored["preferences"].pop("preferences")
        ignored["preferences"]["preferences"] = []
        ignored["preferences"]["everywhere"] = [RULE]
        self.assertTrue(check(ignored, experiences=sources)["errors"])
        self.assertEqual(check(packet, experiences=sources), approved)
        self.assertEqual((packet, sources), original)

    def test_changes_of_title_captions_description_or_id_invalidate_the_permission(self):
        packet, sources = trial()
        for location in ("titulo", "subtitulos", "descripcion"):
            changed = copy.deepcopy(packet)
            changed["script"][location] = LINE + " Fue el viernes."
            refresh(changed)
            self.assertTrue(any("profile.voice" in e for e in check(changed, experiences=sources)["errors"]))
        packet["documentId"] = "doc2"
        self.assertTrue(check(packet, experiences=sources)["errors"])
        packet["script"]["profile"] = "ana"
        packet["review"].pop("voice")
        refresh(packet)
        self.assertEqual(check(packet, experiences=sources)["errors"], [])

    def test_revoking_one_permission_suspends_the_verdict_without_erasing_the_reader(self):
        packet, sources = trial()
        critiqued(packet)
        initial = check(packet, experiences=sources)
        self.assertEqual(initial["errors"], [])
        self.assertTrue(initial["reading"]["approved"])
        packet["preferences"]["preferences"].clear()
        pending = check(packet, experiences=sources)
        self.assertEqual(len(pending["errors"]), 1)
        self.assertFalse(pending["reading"]["approved"])
        self.assertEqual(pending["reading"]["decision"], "pending")
        self.assertEqual(pending["reading"]["firstImpressions"], initial["reading"]["firstImpressions"])

    def test_derivatives_require_their_own_authorized_wording(self):
        packet, sources = trial()
        packet["script"].update(titulo=LINE, subtitulos=[{"texto": LINE}])
        refresh(packet)
        source = sources["prueba-1"]
        source["fingerprint"] = packet["review"]["fingerprint"]
        for location in ("titulo", "subtitulos.1"):
            self.assertTrue(any(location in error for error in check(packet, experiences=sources)["errors"]))
            source["fields"][location] = LINE
            packet["review"]["voice"][location] = packet["review"]["voice"]["D"]
        self.assertEqual(check(packet, experiences=sources)["errors"], [])
        source["authorized"] = False
        errors = check(packet, experiences=sources)["errors"]
        self.assertEqual(len(errors), 3)
        for location in ("titulo", "subtitulos.1", "D"):
            self.assertTrue(any(f"[{location} profile.voice]" in error for error in errors))

    def test_connectors_keep_the_explicit_speaker_and_only_their_quote(self):
        packet = reviewed()
        quote = "«¿Me pasás el precio de la póliza?»"
        first = "El cliente escribe «Hola». "
        for text, expected in (
            (first + "Después el cliente pregunta " + quote, False),
            ("Luego, la clienta escribe " + quote, False),
            ("Mirá, si un cliente te pregunta " + quote + ", ¿qué le contestarías?", False),
            ("Si una clienta te escribe " + quote, False),
            ("Si te pregunta " + quote, True),
            ("Si le preguntás al cliente " + quote, True),
            ("Si un cliente " + quote, True),
            ("Si un cliente te pregunta " + quote + ", yo le respondo.", True),
            ("Mirá, si un cliente te pregunta " + quote + ". «Yo lo probé».", True),
            (first + "Después pregunta " + quote, True),
            ("Después le pregunto al cliente " + quote, True),
            ("Después el cliente pregunta " + quote + ". Probé con tres clientes.", True),
            ("Después el cliente pregunta " + quote + ". «Probé con tres clientes».", True),
        ):
            with self.subTest(text=text):
                packet["script"].update(profile="guido", descripcion=text)
                refresh(packet)
                errors = check(packet)["errors"]
                self.assertEqual(any("[D profile.voice]" in error for error in errors), expected)

    def test_quoted_customer_and_production_notes_are_distinct(self):
        packet = reviewed()
        packet["script"].update(profile="guido", descripcion="El cliente pregunta «¿Me reenviás el comprobante?»",
                                nota="Yo sacaría el principio, me suena raro.")
        refresh(packet)
        self.assertEqual(check(packet)["errors"], [])
        for text in ("Una persona retira un usado el viernes.", "Che, el viernes retira un vehículo usado.",
                     "Asignar letra por conversación.", "Dale una letra a cada chat.",
                     "El hola queda pendiente.", "El saludo sigue sin resolver.", "Yo sacaría el principio."):
            with self.subTest(text=text):
                packet["script"]["descripcion"] = text
                refresh(packet)
                self.assertTrue(any("D profile." in item for item in check(packet)["errors"]), text)
        packet["script"]["descripcion"] = "Ejemplo. El cliente pregunta «Che, el viernes me entregan el auto. ¿Ya lo puedo asegurar?»"
        refresh(packet)
        self.assertEqual(check(packet)["errors"], [])

    def test_the_same_line_stays_out_of_spoken_text_dialogue_cards_and_captions(self):
        for phrase in ("Asignar letra por conversación.", "El hola queda pendiente.",
                       "Che, una persona retira un usado el viernes."):
            with self.subTest(phrase=phrase):
                packet = reviewed()
                packet["script"].update(profile="guido", nota=phrase)
                refresh(packet)
                self.assertEqual(check(packet)["errors"], [])
                packet["script"]["partes"][0].update(texto=phrase, pantalla=phrase)
                packet["script"]["descripcion"] = f"El cliente pregunta «{phrase}»"
                packet["openings"][0]["placa"] = phrase
                refresh(packet)
                errors = check(packet)["errors"]
                for location in ("B1", "B1.pantalla", "G1.placa", "D"):
                    self.assertTrue(any(f"[{location} profile.notes]" in issue for issue in errors))

    def test_document_permission_never_spreads_to_the_next_script_or_to_multitas(self):
        packet, sources = trial()
        preference = packet["preferences"]["preferences"][0]
        preference.update(scope="document", target="scripts/doc1")
        self.assertEqual(check(packet, experiences=sources)["errors"], [])
        packet["documentId"] = "doc2"
        errors = check(packet, experiences=sources)["errors"]
        self.assertTrue(any(error.startswith("[D profile.voice]") for error in errors), errors)
        packet["documentId"] = "doc1"
        owner = packet["script"]["profile"] = packet["preferences"]["owner"] = "guido/multitas"
        refresh(packet)
        sources["prueba-1"].update(owner=owner, fingerprint=packet["review"]["fingerprint"])
        errors = check(packet, experiences=sources)["errors"]
        self.assertTrue(any(error.startswith("[D profile.voice]") for error in errors), errors)

    def test_the_json_boundary_rereads_the_local_grant_without_exporting_it(self):
        packet, sources = trial()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            verifier = root / "verification" / "lint_script.py"
            shutil.copytree(VERIFICATION, verifier.parent, ignore=shutil.ignore_patterns("tests", "__pycache__"))
            def run():
                reply = subprocess.run([sys.executable, "-I", "-B", str(verifier)], input=json.dumps(packet),
                                       capture_output=True, text=True, check=True)
                return json.loads(reply.stdout)
            packet["experiences"] = sources
            self.assertTrue(run()["errors"])
            path = root / "review" / "experiencias.json"
            path.parent.mkdir()
            path.write_text(json.dumps(sources), encoding="utf-8")
            self.assertEqual(run()["errors"], [])
            sources["prueba-1"]["authorized"] = False
            path.write_text(json.dumps(sources), encoding="utf-8")
            self.assertTrue(run()["errors"])
