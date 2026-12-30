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
        "script": {"intencion": "vender", "forma": "demo", "pedido": {"tipo": "enlace"}, "estado": "en revisión",
                   "partes": [{"texto": "En este ejemplo el auto estuvo en el taller de nueve a cinco."},
                              {"texto": "La foto es de las once.", "como_decirlo": "Pausa antes de la hora."},
                              {"texto": "Compará los horarios. La app arma un borrador. Podés guardar los dos comprobantes."}],
                   "cierre": "Tocá el botón.", "cierres_extra": ["Mirá el ejemplo en el enlace."]},
        "pace": 2.5, "notices": [],
    }


def workshop_story(packet):
    """A small, complete editorial plan for tests that vary a script's openings and recording mode."""
    silent = packet["script"]["forma"] == "texto_corto"
    hooks = []
    for opening in packet["openings"]:
        hook = dict(frame="La foto tapa un recibo del taller.", at=.24,
                    action="Una mano aparta la foto y aparecen los dos horarios.",
                    focus="Las horas impresas.", curiosity="¿Coinciden las horas?",
                    payoff="La mano ubica la foto dentro de la estadía.")
        if silent:
            hook["silent_reason"] = "El formato se apoya en el horario impreso."
        else:
            hook["spoken"] = opening["dice"]
        hooks.append(hook)
    return dict(creator="Taller audiovisual", hooks=hooks,
                idea=dict(message="Comparar horarios puede aclarar una consulta.",
                          understanding="Comparar foto y recibo.", emotion="Curiosidad.", memory="Guardar el recibo.",
                          change="Dos papeles permiten una comparación.", situation="Llega una fotomulta.",
                          benefit="Se identifica el dato que se debe consultar."),
                self_check=dict(problem="La foto genera dudas.", connection="El mismo auto figura en ambos documentos.",
                                transformation="Se acercan dos horarios.", result="La foto cae entre las dos horas.",
                                interest="¿Encajan los horarios?", blind_spot="No se sabe quién revisa la multa.",
                                revision="Mostrar el borrador antes de enviarlo."),
                scenes=[dict(id="cotejo", at=0, until=8, essential=True, goal="Cotejar los dos documentos.",
                             action="Una mano alinea foto y recibo y marca los horarios.",
                             focus="El dedo sobre la hora.", understood="La hora de la foto está entre dos marcas.",
                             emotion="Alivio", curiosity="¿Qué se puede pedir al taller?", framing="Cenital del recibo.",
                             continuity="El auto vincula la foto con el recibo.", narration="Aclara que es un ejemplo.",
                             sound="Sonido de papel.", load="Solo se compara la hora.", dependency="baja",
                             text=[dict(id="hora", value="11 h", source="objeto", role="informativo",
                                        glance=True, competes=False, substitutes=False, purpose="Ubicar la hora.",
                                        without="No hay valor para comparar.", simplify="Solo la hora impresa.")])])


def reviewed():
    packet = workshop()
    packet["review"] = {
        "fingerprint": check(packet)["fingerprint"],
        "viewer": "Quien recibió una multa y tiene un recibo.",
        "scope": "focused",
        "subniche": "Conductores con una fotomulta durante una reparación",
        "need": "Contrastar el horario de la foto con la estadía en el taller.",
        "topic": "Comprobantes del taller",
        "purpose": {"change": "Ubicar la foto entre la entrada y la salida para pedir que revisen esa hora.",
                    "at": "B3", "quote": "Compará los horarios"},
        "deliverable": {"at": "B3", "quote": "La app arma un borrador"},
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
             "desire": {"at": "G", "field": "shot", "quote": "Mostrá el recibo",
                        "why": "Quien recibió la multa busca cómo justificar el horario."},
             "emotion": "inquietud", "recognition": {"at": "G", "field": "shot", "quote": "Mostrá el recibo"},
             "pattern": {"id": 11, "motive": "contraste", "fit": "Contrasta la hora de la foto con la del recibo."},
             "expects": "comparison", "answer": "time", "reason": "Las once está entre la entrada y la salida.",
             "clue": {"at": "G", "field": "shot", "quote": "Mostrá el recibo."}},
            {"mode": "intrigue", "trigger": "una pista", "promise": "¿Qué detalle de la foto puedo comparar?",
             "desire": {"at": "G", "quote": "esta foto", "why": "La foto puede aclarar qué pasó durante el arreglo."},
             "emotion": "curiosidad", "recognition": {"at": "G", "quote": "foto"},
             "pattern": {"id": "propio", "motive": "reto", "fit": "La foto invita a buscar una pista a simple vista."},
             "expects": "comparison", "answer": "time", "reason": "La hora permite contrastar la foto y el recibo.",
             "clue": {"at": "G", "quote": "esta foto"}},
        ],
        "use": {"at": "B3", "quote": "Compará los horarios"},
        "benefit": {"at": "B3", "quote": "Podés guardar los dos comprobantes"},
    }
    packet["review"]["visualStory"] = workshop_story(packet)
    return packet


def refresh(packet):
    """Simulate a fresh review to isolate content failures from a stale fingerprint."""
    packet["review"]["fingerprint"] = check({**packet, "review": None})["fingerprint"]
    if packet["review"].get("visualStory", {}).get("creator") == "Taller audiovisual":
        packet["review"]["visualStory"] = workshop_story(packet)


class ScriptTests(unittest.TestCase):
    def test_local_review_locates_repeated_passages_in_supplied_versions_of_the_same_brand(self):
        packet = reviewed()
        packet["review"]["profile"] = "taller"
        reference = check(packet)
        packet["review"]["previousPieces"] = {
            "foto/V1": {"profile": "taller", "passages": {"B4": "LA FOTO es de las once."}},
            "recibo/V2": {"profile": "taller", "passages": {"C": "Compará los horarios."}},
            "contraste/V1": {"profile": "taller", "passages": {"B2": "La foto es de las once y media."}},
            "otra/V3": {"profile": "otra-marca", "passages": {"B1": "La foto es de las once."}},
        }

        report = check(packet)

        self.assertEqual(report["errors"], reference["errors"])
        self.assertEqual(report["reading"], reference["reading"])
        self.assertEqual(report["previousComparison"], {
            "checked": ["foto/V1", "recibo/V2", "contraste/V1"],
            "matches": [
                {"version": "foto/V1", "previousAt": "B4", "at": "B2", "quote": "LA FOTO es de las once."},
                {"version": "recibo/V2", "previousAt": "C", "at": "B3", "quote": "Compará los horarios."},
            ],
        })

    def test_comparing_previous_versions_preserves_operators_and_numbers_in_both_sources(self):
        packet = reviewed()
        packet["script"]["partes"][0]["texto"] = "Si a < 3 y b > 2, funciona."
        packet["script"]["partes"][1]["texto"] = "Si a &lt; 3, funciona."
        packet["review"].update(profile="taller", fingerprint=check(packet)["fingerprint"])
        packet["review"]["previousPieces"] = {
            "anterior/V2": {
                "profile": "taller",
                "passages": {
                    "B1": "Si a < 9 y b > 2, funciona.",
                    "B2": "Si a &gt; 3, funciona.",
                    "B3": "<em>Si a</em> < 3, funciona.",
                },
            },
        }

        self.assertEqual(check(packet)["previousComparison"]["matches"], [
            {"version": "anterior/V2", "previousAt": "B3", "at": "B2", "quote": "<em>Si a</em> < 3, funciona."},
        ])

    def test_local_review_does_not_report_a_comparison_without_a_known_brand_or_valid_passages(self):
        packet = reviewed()
        packet["review"]["previousPieces"] = {
            "sin-marca": {"passages": {"B1": "La foto es de las once."}},
            "incorrecta": {"profile": "taller", "passages": {"cámara": "La foto es de las once."}},
        }
        self.assertNotIn("previousComparison", check(packet))
        packet["review"]["profile"] = "taller"
        self.assertEqual(check(packet)["previousComparison"], {"checked": [], "matches": []})

    def test_sales_pitch_is_not_hidden_by_a_new_format_or_label(self):
        error = ("ERROR: el aviso comercial no distingue el pedido efectivo. POR QUÉ: cambiar el formato no cambia "
                 "la intención. CÓMO: revisá commercial_close en verification/script_lint/purpose.py.")
        for intent, form, field, value, place in (
                ("educar", "demo", "cierre", "Ya sabés cómo. Contratame para hacerlo.", "C1"),
                ("educar", "comparacion", "cierre", "Si querés fotos así, contratame.", "C1"),
                ("inspirar", "historia", "cierres_extra", ["Reservá tu asesoría hoy."], "C2"),
                ("entretener", "sketch", "descripcion", "Escribime para contratar el servicio.", "D"),
                ("educar", "texto_corto", "descripcion", "¡Comprá ahora!", "D"),
                ("vender", "demo", "cierre", "Contratame para hacerlo.", ""),
                ("educar", "demo", "cierre", "No hace falta que me contrates.", ""),
                ("inspirar", "historia", "cierre", "Reservá un rato para escucharte.", ""),
                ("entretener", "sketch", "cierre", "Dijo «comprá ahora» y se olvidó del precio.", ""),
                ("educar", "tip", "cierre", "Escribime para contarme qué aprendiste.", "")):
            with self.subTest(intent=intent, form=form, field=field):
                packet = reviewed()
                packet["script"].update(intencion=intent, forma=form, cierre="", cierres_extra=[], descripcion="")
                packet["script"][field] = value
                refresh(packet)
                notices = [line for line in check(packet)["warnings"] if "purpose.sale" in line]
                self.assertEqual([line.split("]")[0] for line in notices],
                                 [f"[{place} purpose.sale"] if place else [], error)

    def test_sales_guarantees_are_located_before_editorial_review(self):
        cases = (
            ("titulo", "Más consultas garantizadas.", "titulo"),
            ("descripcion", "Hago que te lleguen más consultas.", "D"),
            ("cierres_extra", ["Te consigo 20 clientes."], "C2"),
            ("placa", "Ventas garantizadas.", "G1"),
            ("pantalla", "Con esto dejás de preguntarte si el mes que viene entra trabajo.", "B1"),
            ("texto", "Vas a tener trabajo todos los meses.", "B1"),
            ("descripcion", "Abrí otra vía para recibir consultas.", None),
            ("descripcion", "No puedo garantizar ventas.", None),
            ("descripcion", "No hay ventas garantizadas.", None),
            ("descripcion", "Sin ventas garantizadas.", None),
            ("descripcion", "“Ventas garantizadas” es una promesa falsa.", None),
            ("descripcion", "Te consigo 20 clientes, ¿te interesa?", "D"),
            ("descripcion", "Te consigo 20 clientes, te interesa?", "D"),
            ("descripcion", "Si te consigo 20 clientes, te interesa?", None),
            ("descripcion", "Si te consigo 20 clientes, ¿te interesa?", None),
            ("descripcion", "Si contratás hoy, te consigo 20 clientes, te interesa?", "D"),
            ("descripcion", "Si contratás hoy, te consigo 20 clientes, ¿te interesa?", "D"),
            ("descripcion", "Mirá el ejemplo, ¿te interesa? Te consigo 20 clientes.", "D"),
            ("descripcion", "Mirá el ejemplo, te interesa? Te consigo 20 clientes.", "D"),
            ("descripcion", "Mirá el ejemplo. ¿Te consigo 20 clientes?", None),
            ("descripcion", "Te consigo 20 clientes?", None),
            ("descripcion", "No te prometo ventas garantizadas.", None),
            ("descripcion", "No son ventas garantizadas.", None),
            ("descripcion", "No son ventas garantizadas. Te consigo 20 clientes.", "D"),
            ("descripcion", "Te garantizo 20 nuevos clientes.", "D"),
            ("descripcion", "Te consigo un cliente.", "D"),
            ("descripcion", "No prometo ventas garantizadas.", None),
            ("descripcion", "“Te consigo 20 clientes” es mentira.", None),
            ("descripcion", "¿Te llegan más consultas por Instagram?", None),
            ("descripcion", "«Ventas garantizadas» es una promesa falsa.", None),
            ("descripcion", "Programo las piezas para las fechas acordadas.", None),
            ("descripcion", "Ejemplo: de 5 a 15 consultas.", None),
        )
        for field, value, location in cases:
            with self.subTest(field=field, value=value):
                packet = workshop()
                script = packet["script"]
                script["intencion"] = "vender"
                if field == "placa":
                    packet["openings"][0][field] = value
                elif field in ("pantalla", "texto"):
                    script["partes"][0][field] = value
                else:
                    script[field] = value

                warnings = [text for text in check(packet)["warnings"] if "sale.guarantee" in text]

                self.assertEqual([text.split("]")[0] for text in warnings],
                                 [f"[{location} sale.guarantee"] if location else [])

    def test_a_guarantee_only_in_the_camera_directions_has_its_location(self):
        packet = workshop()
        packet["openings"][1]["tomas"] = [{"accion": "Mostrá un cartel que dice «Ventas garantizadas»."}]
        packet["script"]["partes"][0]["tomas"] = [
            {"accion": "Mostrá un cartel que dice «Ingresos garantizados»."},
            {"accion": "Mostrá un cartel que dice «No son ventas garantizadas»."},
        ]
        packet["script"]["cierre_tomas"] = [{"accion": "Mostrá un cartel que dice «Consultas garantizadas»."}]

        notices = [text for text in check(packet)["warnings"] if "sale.guarantee" in text]

        self.assertEqual([text.split("]")[0] for text in notices],
                         ["[C1 sale.guarantee", "[G2 sale.guarantee", "[B1 sale.guarantee"])
        self.assertTrue(all("(toma)" in text for text in notices))

    def test_the_same_guarantee_in_voice_and_card_is_visible_in_both_places(self):
        packet = workshop()
        packet["script"]["partes"][0].update(texto="Ventas garantizadas.", pantalla="Ventas garantizadas.")

        notices = [text for text in check(packet)["warnings"] if "[B1 sale.guarantee]" in text]

        self.assertEqual(len(notices), 2)
        self.assertIn("(voz)", notices[0])
        self.assertIn("(placa)", notices[1])

    def test_automatic_publication_does_not_assign_review_to_the_customer(self):
        error = ("ERROR: no distingue quién revisa. POR QUÉ: el servicio delega la publicación. "
                 "CÓMO: revisá delegated_publication en verification/script_lint/purpose.py.")
        for profile, line, flag in (
                ("guido", "Podés revisar solo lo que la inteligencia artificial marca como dudoso.", True),
                ("guido", "Vos revisás cada reel antes de publicarlo.", True),
                ("guido", "Revisá el borrador.", True),
                ("guido", "Revisá cada publicación.", True),
                ("guido", "No tenés que revisar cada video.", False),
                ("guido", "Yo reviso las excepciones. Vos atendés las consultas.", False),
                ("guido", "Revisá la cobertura de tu auto.", False),
                ("otro", "Vos revisás cada reel antes de publicarlo.", False)):
            with self.subTest(line=line, profile=profile):
                packet = workshop()
                packet["script"].update(profile=profile, descripcion="Servicio de publicación automática.")
                packet["script"]["partes"][0]["texto"] = line
                warnings = check(packet)["warnings"]
                self.assertEqual(any("[B1 purpose.delegation]" in warning for warning in warnings), flag, error)

    def test_sales_hooks_locate_a_hint_of_the_desired_outcome_in_each_opening(self):
        packet = reviewed()
        hook = packet["review"]["openings"][1]
        for invalid in (None, {}, {"at": "B3", "quote": "Compará los horarios", "why": "Prueba la hora"},
                        {"at": "G", "field": "shot", "quote": "Mostrá el recibo", "why": "Prueba la hora"},
                        {"at": "G", "quote": "esta foto", "why": "OK"},
                        {"at": "G", "quote": "esta foto", "why": "esta foto"}):
            hook["desire"] = invalid
            self.problem(packet, "G2 sale.desire")
        hook["desire"] = {"at": "G", "field": "card", "quote": "La pista",
                          "why": "Permite encontrar el dato para verificar la multa."}
        self.assertEqual(check(packet)["errors"], [])

    def problem(self, packet, code):
        reasons = check(packet)["errors"]
        self.assertTrue(any(code in issue for issue in reasons), f"Falta {code} en {reasons}")

    def test_an_unconditional_closing_can_deliver_the_result(self):
        packet = reviewed()
        outcome = "Podés detectar si la foto fue tomada durante la reparación."
        packet["script"].update(pedido={"tipo": "ninguno"}, cierres_extra=[], cierre=outcome)
        packet["review"]["purpose"].update(change=outcome, at="C", quote=outcome)
        refresh(packet)
        self.assertEqual(check(packet)["errors"], [])

    def test_alternative_closings_trigger_the_same_professional_checks(self):
        packet = reviewed()
        packet["script"].update(profile="guido", cierres_extra=["Probá la IA en el enlace."])
        refresh(packet)
        for code in ("purpose.work", "purpose.decision", "purpose.start"):
            self.problem(packet, code)

    def test_a_silent_caption_must_deliver_its_result_before_the_request(self):
        packet = reviewed()
        packet["script"].update(forma="texto_corto", partes=[], cierre="", cierres_extra=[],
                                descripcion="Ejemplo. La foto es de las once. Compará los horarios. "
                                            "La app arma un borrador. Podés guardar los dos comprobantes. "
                                            "Mirá el enlace. #ejemplo")
        packet["review"]["proofs"]["time"].update(at="D", condition={"at": "D", "quote": "Ejemplo"})
        for field in ("benefit", "use", "purpose", "deliverable"):
            packet["review"][field]["at"] = "D"
        refresh(packet)
        self.assertEqual(check(packet)["errors"], [])
        packet["script"].update(pedido={"tipo": "ninguno"},
                                descripcion="Ejemplo. La foto es de las once. Compará los horarios. "
                                            "La app arma un borrador. Podés guardar los dos comprobantes.")
        refresh(packet)
        self.assertEqual(check(packet)["errors"], [])
        packet["script"]["pedido"] = {"tipo": "enlace"}
        body = packet["script"]["descripcion"]
        packet["review"]["purpose"].update(change="Mirá el enlace", quote="Mirá el enlace")
        packet["review"]["deliverable"]["quote"] = "Mirá el enlace"
        for ending in (" #ejemplo #otros", " 👇 #ejemplo", "\n👇\n#ejemplo ✨", " 👇",
                       "\n#ejemplo ✨ #otros", "\n#ejemplo, #otros", " #ejemplo, #otros 🎬"):
            with self.subTest(ending=ending):
                packet["script"]["descripcion"] = body + "\nMirá el enlace." + ending
                refresh(packet)
                for code in ("purpose.change", "purpose.result", "sale.deliverable"):
                    self.problem(packet, code)

        packet["script"].update(pedido={"tipo": "guardar"}, descripcion=body + " Guardalo. #Guardalo")
        packet["review"]["purpose"].update(change="Distinguir la hora de la foto.", quote="Guardalo")
        refresh(packet)
        self.problem(packet, "purpose.result")
        packet["review"]["purpose"]["quote"] = "Compará los horarios"
        packet["review"]["deliverable"]["quote"] = "La app arma un borrador"
        self.assertEqual(check(packet)["errors"], [])

    def test_the_visible_format_and_request_are_not_an_outcome(self):
        packet = reviewed()
        packet["script"]["forma"] = "pasos"
        refresh(packet)
        for label in ("Paso a paso", "Que entre al link", "Vender · Paso a paso"):
            with self.subTest(label=label):
                packet["review"]["purpose"]["change"] = label
                self.problem(packet, "purpose.change")
        packet["script"]["intencion"] = "educar"
        packet["review"]["purpose"]["change"] = "Enseñar · Paso a paso"
        refresh(packet)
        self.problem(packet, "purpose.change")

    def test_purpose_is_more_than_a_category_topic_intended_audience_or_request(self):
        packet = reviewed()
        review = packet["review"]
        purpose = review.pop("purpose")
        self.problem(packet, "purpose.change")
        for label in (None, "Vender", "Vender · demo", "Por definir", review["topic"], review["viewer"],
                      review["need"], packet["script"]["cierre"], packet["script"]["cierres_extra"][0]):
            with self.subTest(label=label):
                review["purpose"] = {**purpose, "change": label}
                self.problem(packet, "purpose.change")

    def test_the_payoff_must_be_visible_in_each_version_independently_of_the_request(self):
        packet = reviewed()
        purpose = packet["review"]["purpose"]
        for section, quote in (("G", "Qué horario"), ("B2", "Pausa antes de la hora"),
                               ("B3", "Compará los precios"), ("C", "Tocá el botón"), ("B3", ".")):
            with self.subTest(section=section, quote=quote):
                purpose.update(at=section, quote=quote)
                self.problem(packet, "G2 purpose.result")
        purpose.update(at="B2", field="shot", quote="Once entre nueve y cinco")
        packet["script"]["partes"][1]["tomas"] = [{"accion": "Se lee «Once entre nueve y cinco»."}]
        refresh(packet)
        self.assertEqual(check(packet)["errors"], [])
        packet["review"]["openings"][0]["purpose"] = purpose
        self.problem(packet, "G1 purpose.conflict")

    def test_a_sale_needs_a_deliverable_in_the_piece_even_if_the_use_and_benefit_are_present(self):
        packet = reviewed()
        review = packet["review"]
        review.pop("deliverable")
        self.problem(packet, "sale.deliverable")
        review["deliverable"] = {"at": "C", "quote": "Tocá el botón"}
        self.problem(packet, "sale.deliverable")
        review["openings"][1]["deliverable"] = {"at": "B3", "quote": "La app arma un borrador"}
        self.problem(packet, "G2 purpose.conflict")

    def test_an_inspiring_or_fun_ending_can_be_the_payoff_without_a_deliverable_or_lesson(self):
        for intent in ("inspirar", "entretener"):
            with self.subTest(intent=intent):
                packet = reviewed()
                packet["script"].update(intencion=intent, pedido={"tipo": "ninguno"}, cierres_extra=[],
                                        cierre="Era el autito de juguete del mecánico.")
                for field in ("deliverable", "use", "benefit"):
                    del packet["review"][field]
                packet["review"]["purpose"] = {"change": "Descubrir de quién era el auto de la foto.",
                                                "at": "C", "quote": "autito de juguete"}
                refresh(packet)
                self.assertEqual(check(packet)["errors"], [])
                del packet["review"]["purpose"]
                self.problem(packet, "purpose.change")

    def test_a_professional_ai_example_needs_manual_work_and_a_separate_human_decision(self):
        packet = reviewed()
        script = packet["script"]
        script.update(profile="guido", intencion="educar")
        script["partes"].append({"texto": "Adjuntá los documentos a una IA. La IA extrae los horarios. Vos revisás la coincidencia."})
        refresh(packet)
        purpose = packet["review"]["purpose"]
        purpose.update(at="B4", quote="La IA extrae los horarios")
        self.problem(packet, "purpose.work")
        self.problem(packet, "purpose.decision")
        purpose["manualWork"] = purpose["change"]
        purpose["humanDecision"] = {"at": "B4", "quote": "extrae los horarios"}
        self.problem(packet, "purpose.work")
        self.problem(packet, "purpose.decision")
        purpose["manualWork"] = "Transcribir horarios de documentos con formatos diferentes."
        for section, quote in (("B4", "Firmás el reclamo"), ("C", "Tocá el botón")):
            with self.subTest(section=section):
                purpose["humanDecision"] = {"at": section, "quote": quote}
                self.problem(packet, "purpose.decision")
        purpose["humanDecision"] = {"at": "B4", "quote": "Vos revisás la coincidencia"}
        self.problem(packet, "purpose.start")
        for at, quote in (("B4", "Sin configurar nada"), ("B4", "La IA extrae los horarios"), ("C", "Tocá el botón")):
            with self.subTest(at=at, quote=quote):
                purpose["start"] = {"at": at, "quote": quote}
                self.problem(packet, "purpose.start")
        purpose["start"] = {"at": "B4", "quote": "Adjuntá los documentos a una IA"}
        self.assertEqual(check(packet)["errors"], [])

    def test_guidos_voice_is_checked_in_every_published_field_before_the_manual_review(self):
        for profile in ("guido", "guido/multitas"):
            packet = workshop()
            packet["script"].update(profile=profile, titulo="¿Es el mío?", descripcion="Te muestro la foto.",
                                    cierres_extra=["Tocá el botón y mirá mi ejemplo."])
            packet["openings"][1].update(dice="Subo el documento.", placa="Es <em>mi</em> cédula")
            packet["script"]["partes"][0].update(texto="Somos productores.", pantalla="Yo reviso la ficha")
            with self.subTest(profile=profile):
                issues = check(packet)["errors"]
                for location in ("titulo", "D", "C2", "G2", "G2.placa", "B1", "B1.pantalla"):
                    self.assertTrue(any(f"[{location} profile.voice]" in issue for issue in issues), issues)
                packet["script"]["profile"] = "otro"
                self.assertFalse(any("profile.voice" in issue for issue in check(packet)["errors"]))

    def test_guidos_scripts_flag_peninsular_words_and_the_tu_form_in_every_published_field(self):
        for profile in ("guido", "guido/multitas"):
            packet = workshop()
            packet["script"].update(profile=profile, titulo="¿Tienes un coche?", descripcion="Escríbeme por WhatsApp.",
                                    cierres_extra=["¿Qué quieres saber?"])
            packet["openings"][1].update(dice="Imagínate esta consulta.", placa="Lo que <em>puedes</em> mostrar")
            packet["script"]["partes"][0].update(texto="Esto es para ti.", pantalla="Edita el vídeo")
            with self.subTest(profile=profile):
                issues = check(packet)["errors"]
                for location, word in (("titulo", "coche"), ("D", "escríbeme"), ("C2", "quieres"), ("G2", "imagínate"),
                                       ("G2.placa", "puedes"), ("B1", "ti"), ("B1.pantalla", "vídeo")):
                    self.assertTrue(any(f"[{location} profile.dialect]" in issue and f"«{word}»" in issue
                                        for issue in issues), (location, issues))

    def test_the_guide_example_reads_as_guido_and_keeps_the_clients_own_question(self):
        packet = workshop()
        packet["script"].update(profile="guido", titulo="Cuando alguien te consulta algo", descripcion="Mirá el ejemplo.")
        packet["openings"][0].update(dice="Cuando un cliente te pregunta algo, ahí tenés tu próximo reel.",
                                     placa="Comentario simulado: «Hola! Cuánto me saldría asegurar un Audi A3 2020?»")
        packet["script"]["partes"][0].update(
            texto="Alguien escribe «mi auto es un Audi A3 2020». El productor le responde con los datos que ya tiene.")
        issues = check(packet)["errors"]
        self.assertFalse([issue for issue in issues if "profile.voice" in issue or "profile.dialect" in issue], issues)

    def test_a_quote_never_hides_the_narrators_own_first_person(self):
        packet = workshop()
        packet["script"]["profile"] = "guido"
        for phrase in ("Te muestro el mensaje: «Hola! Cuánto sale?»", "«Subo mi cédula»", "«Hola, cuánto sale? Te muestro."):
            with self.subTest(phrase=phrase):
                packet["script"]["descripcion"] = phrase
                self.problem(packet, "D profile.voice")

    def test_an_exact_quote_and_another_profile_keep_their_own_dialect(self):
        packet = reviewed()
        packet["script"]["profile"] = "guido"
        packet["script"]["descripcion"] = "El mensaje original dice «¿Tienes seguro para mi coche?»."
        refresh(packet)
        self.problem(packet, "D profile.dialect")
        packet["review"]["decisions"] = {"D profile.dialect": "Es la cita exacta de un mensaje autorizado y conserva su forma."}
        report = check(packet)
        self.assertEqual(report["errors"], [])
        self.assertIn("¿Tienes seguro para mi coche?", packet["script"]["descripcion"])
        packet["script"]["titulo"] = "¿Quieres verlo?"
        refresh(packet)
        self.problem(packet, "titulo profile.dialect")
        packet["script"]["profile"] = "otra-marca"
        refresh(packet)
        self.assertFalse(any("profile.dialect" in issue for issue in check(packet)["errors"]))

    def test_an_unneeded_in_person_limit_is_reviewed_for_any_profile(self):
        for profile in ("guido", "otra-marca"):
            packet = reviewed()
            packet["script"]["profile"] = profile
            for phrase in ("Cuando un cliente te hace una pregunta en persona, anotala.", "Si te consultan cara a cara, guardalo.",
                           "Presencialmente también te preguntan esto."):
                with self.subTest(profile=profile, phrase=phrase):
                    packet["script"]["descripcion"] = phrase
                    refresh(packet)
                    self.problem(packet, "D channel.narrow")
            packet["review"]["decisions"] = {"D channel.narrow": "El consejo trata de los gestos y solo sirve si la persona está adelante."}
            self.assertFalse(any("channel.narrow" in issue for issue in check(packet)["errors"]))
            for phrase in ("Cuando un cliente te pregunta algo, anotalo.", "Pensá en la última pregunta que te hizo un cliente.",
                           "Atendés en persona. Te preguntan por el precio."):
                with self.subTest(profile=profile, phrase=phrase):
                    packet["script"]["descripcion"] = phrase
                    refresh(packet)
                    self.assertFalse(any("channel.narrow" in issue for issue in check(packet)["errors"]))

    def test_natural_rioplatense_is_not_mistaken_for_the_tu_form(self):
        packet = workshop()
        packet["script"]["profile"] = "guido"
        for phrase in ("Mirá el auto y escribime.", "Quien mira el video entiende qué hacer.", "Las cuentas y las muestras de la semana.",
                       "Tu próximo reel ya está en tu WhatsApp.", "La IA escribe la respuesta y el productor la revisa.",
                       "Imaginate que necesitás cotizar.", "El dueño dice que sí y pide el turno."):
            with self.subTest(phrase=phrase):
                packet["script"]["descripcion"] = phrase
                self.assertFalse(any("profile.dialect" in issue for issue in check(packet)["errors"]))

    def test_common_implied_first_person_offers_are_reviewed_without_matching_the_recipient(self):
        packet = workshop()
        packet["script"]["profile"] = "guido"
        for phrase in ("Te ayudo a ordenar los datos.", "Te armo la ficha.", "Te enseño a usarla.",
                       "Conecto los canales.", "Probé con esta foto.", "Aprendí a identificar el dato."):
            with self.subTest(phrase=phrase):
                packet["script"]["descripcion"] = phrase
                self.problem(packet, "D profile.voice")
        packet["script"]["descripcion"] = "El ejemplo te ayuda a entender qué hace el sistema."
        self.assertFalse(any("D profile.voice" in issue for issue in check(packet)["errors"]))

    def test_naming_the_ai_service_still_requires_proof_and_a_role_for_the_professional(self):
        packet = reviewed()
        packet["script"]["profile"] = "guido"
        packet["script"]["partes"].append({"texto": "ChatGPT extrae la hora del comprobante."})
        refresh(packet)
        for issue in ("purpose.start", "purpose.work", "purpose.decision"):
            self.problem(packet, issue)

    def test_guidos_insurance_niche_also_applies_to_extra_openings_and_private_brief(self):
        packet = reviewed()
        packet["script"]["profile"] = "guido"
        packet["openings"][1]["dice"] = "¿Cómo cotizás una flota?"
        self.problem(packet, "G2 profile.niche")
        packet["openings"][1]["dice"] = "En esta foto hay una pista. ¿La ves?"
        packet["review"]["subniche"] = "Productores de seguros para vehículos de empresas"
        refresh(packet)
        self.problem(packet, "subniche profile.niche")
        packet["script"]["profile"] = "otra-marca"
        refresh(packet)
        self.assertEqual(check(packet)["errors"], [])
        packet["script"]["profile"] = "guido"
        packet["review"]["subniche"] = "Conductores de autos particulares"
        packet["script"]["titulo"] = "¿Por qué flota un objeto?"
        refresh(packet)
        self.assertEqual(check(packet)["errors"], [])

    def test_voice_ignores_private_notes_and_never_infers_first_person_from_a_word_ending(self):
        packet = reviewed()
        packet["review"]["profile"] = "guido"
        packet["script"].update(titulo="Tu auto en la foto", descripcion="Mirá el modelo y compará el precio.")
        packet["script"]["partes"][0].update(como_decirlo="Como si yo estuviera ahí.", tomas=[{"accion": "Mi pantalla"}])
        refresh(packet)
        self.assertEqual(check(packet)["errors"], [])

    def test_sales_coaching_is_flagged_for_guido_instead_of_teaching_him_the_trade(self):
        for line in ("¿Qué responder cuando te piden precio por WhatsApp?",
                     "Dejá lista la primera pregunta para cuando toque llamar.",
                     "Pedile a la IA que te diga qué decirle al cliente."):
            packet = workshop()
            packet["script"]["profile"] = "guido"
            packet["openings"][0]["dice"] = line
            self.problem(packet, "G1 profile.role")
            packet["script"]["profile"] = "ventas"
            self.assertFalse(any("profile.role" in issue for issue in check(packet)["errors"]))

    def test_manual_entry_for_an_offered_installation_must_be_in_the_video_not_the_private_notes(self):
        packet = reviewed()
        packet["review"]["profile"] = "guido"
        packet["script"]["partes"].extend([
            {"texto": "El servicio incluye conectar los dos canales con permiso."},
            {"texto": "La inteligencia artificial reúne las fotos. Vos revisás el resultado."},
        ])
        purpose = packet["review"]["purpose"]
        purpose.update(at="B5", quote="reúne las fotos", manualWork="Asociar los archivos de distintos canales.",
                       humanDecision={"at": "B5", "quote": "Vos revisás el resultado"},
                       start={"at": "B4", "quote": "conectar los dos canales con permiso"})
        refresh(packet)
        self.assertEqual(check(packet)["errors"], [])
        purpose["start"]["at"] = "G"
        self.problem(packet, "purpose.start")
        purpose["start"] = {"at": "B5", "quote": "Vos revisás el resultado"}
        self.problem(packet, "purpose.start")

    def test_a_sale_mentioning_ai_only_on_a_card_still_needs_the_work_evidence_for_that_version(self):
        packet = reviewed()
        packet["review"]["profile"] = "guido"
        packet["openings"][1]["placa"] = "Cómo comparar con inteligencia artificial"
        refresh(packet)
        errors = check(packet)["errors"]
        self.assertTrue(any("G2 purpose.decision" in error for error in errors))
        self.assertFalse(any("G1 purpose.decision" in error for error in errors))
        packet["review"]["profile"] = "otra-marca"
        self.assertEqual(check(packet)["errors"], [])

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
        packet["review"]["purpose"]["at"] = "G"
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
        packet["review"]["purpose"]["at"] = "D"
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
        packet["notices"] = ["[story.figure] gancho 1 ≈ 0 s · Comprobá la cifra."]
        refresh(packet)
        self.problem(packet, "kit.1")
        packet["review"]["decisions"] = {"kit.1": "ok"}
        self.problem(packet, "kit.1")
        packet["review"]["decisions"]["kit.1"] = "La orden de trabajo se ve junto a la foto en la segunda toma."
        result = check(packet)
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["pendingVideoChecks"], [8, 9, 10, 11, 12])

    def test_spanish_word_patterns_do_not_replace_the_local_check_of_a_demonstration(self):
        packet = reviewed()
        packet["notices"] = [
            "[story.audience] gancho 1 ≈ 0 s · No detecté a quién le pasa.",
            "[story.benefit] gancho 1 ≈ 0 s · Traducí una función al cambio concreto.",
            "[story.proof] gancho 1 ≈ 0 s · No detecté una demostración.",
            "[story.action] gancho 1 ≈ 5 s · Verificá que quede claro el próximo paso.",
            "[story.late-audience] gancho 1 ≈ 4 s · Probá abrir con la situación.",
            "[story.product-first] gancho 1 ≈ 0 s · Probá empezar por el problema.",
            "[story.cta-first] gancho 1 ≈ 0 s · Probá mostrar qué cambia antes de pedirle algo al público.",
            "[story.cta-repeat] gancho 1 ≈ 5 s · Revisá si alcanza con una invitación al final.",
            "los ganchos 1 y 2 arrancan igual («the»): que cada uno empiece de otra forma",
        ]
        refresh(packet)
        valid = check(packet)
        self.assertEqual(valid["errors"], [])
        self.assertEqual([w for w in valid["warnings"] if w.startswith("[kit.")], [
            f"[kit.{index}] {notice}" for index, notice in enumerate(packet["notices"], 1)
        ])

        for field, expected in (("proof", "G1 proof.anchor"), ("viewer", "audience.missing"),
                                ("change", "purpose.change"), ("request", "C1 closing.request")):
            with self.subTest(field=field):
                broken = reviewed()
                broken["notices"] = packet["notices"]
                review = broken["review"]
                if field == "proof":
                    answer = review["openings"][0]["answer"]
                    review["proofs"][answer]["quote"] = "Este pasaje no existe en el guion"
                elif field == "viewer":
                    review["viewer"] = ""
                elif field == "change":
                    review["purpose"]["change"] = review["topic"]
                else:
                    broken["script"]["cierre"] = ""
                refresh(broken)
                self.problem(broken, expected)
                self.assertFalse(any(error.startswith("[kit.") for error in check(broken)["errors"]))

    def test_template_slots_are_still_flagged_for_a_decision(self):
        packet = reviewed()
        packet["notices"] = ["G1 conserva «[caso]» de la plantilla. Completalo con el dato de tu caso antes de grabar."]
        refresh(packet)
        self.problem(packet, "kit.1")

    def test_durations_are_specific_to_the_ad_and_do_not_apply_to_other_sellers(self):
        packet = reviewed()
        packet["script"]["profile"] = "guido/multitas"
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
