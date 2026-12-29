"""Behavioral coverage of the common editorial contract from a visual idea to a real MP4."""
import copy
from decimal import Decimal
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

VERIFICATION = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(VERIFICATION))

from checks import Word  # noqa: E402
from layout_checks import Element, Layout  # noqa: E402
from reel_contracts import KIND_TEXT, video_digest  # noqa: E402
from results import ERROR, INFO, OK  # noqa: E402
from thresholds import FFMPEG, FFPROBE  # noqa: E402
from visual_narrative.accessibility import captions_path, include_subtitles, subtitles, verify_subtitles  # noqa: E402
from visual_narrative.media import _captions, proof_path  # noqa: E402
from visual_narrative.plan import (AUTONOMY, COMPLETE, DIAGNOSTIC, check_layout_coverage, check_story,
                                   story_path, text_inventory, text_visible)  # noqa: E402
from visual_narrative.production import before_render, check_recording  # noqa: E402
from visual_narrative.review import assess, capture_reading, check_visual_release  # noqa: E402
from visual_narrative.rubric import WEIGHTS, corrections, grade  # noqa: E402

from review_fixture import case, example, ratings  # noqa: E402


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


def timed_words(sentence="¿Otra vez a ordenar facturas?"):
    return [dict(word=word, start=.04 + index * .35, end=.34 + index * .35)
            for index, word in enumerate(sentence.split())]


class StoryTests(unittest.TestCase):
    def test_spoken_invitation_is_not_tacked_to_the_previous_condition(self):
        speech = timed_words("Para ver cómo quedaría con una pregunta de tus clientes, pedí una demo por privado.")
        for index, item in enumerate(speech):
            item["start"] = .26 * index + (.11 if index >= 10 else 0)
            item["end"] = item["start"] + .22
        captions = subtitles(speech, 4.2)
        verify_subtitles(captions, speech, 4.2)
        self.assertEqual(captions.strip().splitlines()[-1], "pedí una demo por privado.")

    def test_captions_allow_manual_line_breaks_but_respect_speech_timing_and_concepts(self):
        speech = timed_words("Con inteligencia artificial.")
        cue = "1\n00:00:00,040 --> 00:00:01,170\nCon\ninteligencia artificial."
        verify_subtitles(cue, speech, 2)
        for altered in (cue.replace("Con\ninteligencia ", "Con inteligencia\n"),
                        cue.replace("00,040", "00,900"), cue.replace("01,170", "00,550"),
                        cue.replace(" artificial.", ""), cue.replace("Con", "En")):
            with self.subTest(altered=altered), self.assertRaises(ValueError):
                verify_subtitles(altered, speech, 2)
        for invalid in (float("nan"), .01, -.01, True, None, 5):
            speech[1]["start"] = invalid
            with self.subTest(start=invalid), self.assertRaises(ValueError):
                subtitles(speech, 2)

    def test_scene_template_and_early_story_without_voice(self):
        story = example()
        self.assertEqual(len(check_story(story, duration=24)), 8)
        for scene in story["scenes"]:
            for field in ("narration", "sound", "dependency", "text"):
                scene.pop(field)
        story["hooks"][0].pop("spoken")
        self.assertEqual(len(check_story(story, visual_only=True)), 8)
        with self.assertRaisesRegex(ValueError, "spoken"):
            check_story(story)

    def test_hook_identity_coverage_and_reaction(self):
        for field in ("goal", "action", "focus", "understood", "emotion", "curiosity", "framing", "continuity",
                      "narration", "sound", "load", "text", "dependency", "essential", "until"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                story = example()
                del story["scenes"][0][field]
                check_story(story)
        story = example()
        with self.assertRaisesRegex(ValueError, "palabras reales"):
            check_story(story, openings=["Una frase distinta"])
        with self.assertRaisesRegex(ValueError, "apertura"):
            check_story(story, openings=["Una", "Dos"])
        with self.assertRaisesRegex(ValueError, "empalme"):
            story["scenes"][2]["at"] += .01
            check_story(story)
        for point in (-1, True, 2, float("nan")):
            with self.subTest(point=point), self.assertRaisesRegex(ValueError, "gancho"):
                story = example()
                story["hooks"][0]["at"] = point
                check_story(story)
        with self.assertRaisesRegex(ValueError, "silent_reason"):
            check_story(example(), silent=True)

    def test_word_behind_a_person_keeps_its_position_when_the_mask_changes(self):
        plan, _, _ = case()
        scene = plan["scenes"][0]
        scene["text"] = [dict(id="text-0001", role="informativo", value="Muy muy rápido")]
        box = (20, 90, 160, 120)
        behind = Element("text-0001-behind-02", KIND_TEXT, "muy", {0: box}, behind_person=True)
        front = Element("text-0001-02", KIND_TEXT, "muy", {3: box}, unmasked_of=behind.id)
        first = Element("text-0001-01", KIND_TEXT, "Muy", {0: box})
        last = Element("text-0001-03", KIND_TEXT, "rápido", {2: box})
        for elements in [(last, behind, first), (first, front, last), (behind, first, last, front)]:
            check_layout_coverage([scene], Layout((180, 320), 25, 50, elements, False))
        edited = Element(front.id, KIND_TEXT, "poco", {3: box}, unmasked_of=behind.id)
        with self.assertRaisesRegex(ValueError, "cambió"):
            check_layout_coverage([scene], Layout((180, 320), 25, 50, (behind, first, edited, last), False))

    def test_shorter_second_cut_keeps_original_observations_on_the_first_clock(self):
        story, first, report = case()
        first.update(source_duration=24, uncertainties=[dict(at=23, detail="La llegada del correo es confusa.")])
        review = report["narrative"]
        review.update(round=2, autonomy_sha256="b" * 64, recheck="Se revisó la nueva llegada.",
                      findings=[dict(scene="caida", at=.8, owner="arte", problem="Final confuso",
                                     impact="Se pierde el gesto", cause="La carta tapaba la mano",
                                     fix="Cortar antes", severity="correccion", status="corregido",
                                     result="El gesto se ve", regression="La entrada sigue intacta")])
        self.assertEqual(assess(report, first, story, story["scenes"], 22), 9)
        first["uncertainties"][0]["at"] = 24
        with self.assertRaisesRegex(ValueError, "ambigüedad inicial"):
            assess(report, first, story, story["scenes"], 26)

    def test_text_is_classified_by_function_not_position_or_number_of_words(self):
        story = example()
        entries = text_inventory(check_story(story))
        for source, role, label, expected in (
                ("objeto", "explicativo", "Todo se ordena automáticamente al activar el proceso", False),
                ("rotulo", "identificativo", "Google Drive", True),
                ("interfaz", "informativo", "Dos horas → cinco minutos", True),
                ("mensaje", "informativo", "Pedido recibido", True),
                ("mensaje", "explicativo", "Este proceso te deja ahorrar horas de trabajo", False),
                ("subtitulo", "informativo", "Dos horas", False),
                ("transcripcion", "identificativo", "Gmail", False)):
            with self.subTest(source=source, label=label):
                entry = entries["entrada"]
                entry.update(source=source, role=role, value=label)
                check_story(story)
                self.assertEqual(text_visible(entry, AUTONOMY), expected)
                self.assertFalse(text_visible(entry, DIAGNOSTIC))
                self.assertTrue(text_visible(entry, COMPLETE))
        entry.update(source="rotulo", role="redundante")
        with self.assertRaisesRegex(ValueError, "decidí"):
            check_story(story)
        entry["keep"] = False
        self.assertFalse(text_visible(entry, COMPLETE))
        entry["source"] = "subtitulo"
        with self.assertRaisesRegex(ValueError, "accesibles"):
            check_story(story)

    def test_sustained_reading_competition_and_substitution_are_reviewed(self):
        for field, value, expected in (("glance", False, "sostenida"), ("competes", True, "resolution"),
                                       ("substitutes", True, "resolution"), ("without", "ok", "without")):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, expected):
                story = example()
                text_inventory(story["scenes"])["lector"][field] = value
                check_story(story)

    def test_a_high_dependency_requires_a_reason_and_a_visual_alternative(self):
        for level in ("alta", "critica"):
            with self.subTest(level=level):
                story = example()
                scene = story["scenes"][2]
                scene["dependency"] = level
                with self.assertRaisesRegex(ValueError, "justification"):
                    check_story(story)
                scene["justification"] = "Es una cita textual que se está analizando."
                with self.assertRaisesRegex(ValueError, "alternative"):
                    check_story(story)
                scene["alternative"] = "Subrayar solo la parte de la cita que cambia de sentido."
                check_story(story)

    def test_a_timing_anchor_guards_the_end_of_the_spoken_concept(self):
        plan = example()
        plan["scenes"][0]["hold_until"] = {"phrase": "ordenar facturas"}
        words = timed_words()
        check_recording(plan, words, 24, silent=False)
        words[-1]["end"] = 2.1
        with self.assertRaisesRegex(ValueError, "sostené"):
            check_recording(plan, words, 24, silent=False)
        with self.assertRaisesRegex(ValueError, "inequívoca"):
            check_recording(plan, words + words, 24, silent=False)

    def test_versioned_output_requires_a_valid_plan_before_render(self):
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder, "3 Edited", "demo", "v1", "reel_v1.mp4")
            video.parent.mkdir(parents=True)
            transcript = video.with_suffix(".words.json")
            save(transcript, timed_words())
            self.assertIsNone(before_render(video.parent.parent / "cuts" / "source.mp4", transcript, 24))
            with self.assertRaisesRegex(ValueError, "antes de renderizar"):
                before_render(video, transcript, 24)
            save(story_path(video), example())
            self.assertEqual(len(before_render(video, transcript, 24)), 8)
            with self.assertRaisesRegex(ValueError, "dura"):
                before_render(video, transcript, 28)
            self.assertFalse(video.exists())


CONCRETE = VERIFICATION.parent / "skill-rules/estudios/concrete-example.story.json"
CONCRETE_OPENING = ["Cuando un cliente te pregunta algo, ahí tenés tu próximo reel."]


class ConcreteExampleTests(unittest.TestCase):
    """The inquiry about one car and its place on the calendar, and what must send it back."""

    def setUp(self):
        self.story = json.loads(CONCRETE.read_text(encoding="utf-8"))
        self.first, self.second, self.last = self.story["scenes"]

    def check(self):
        return check_story(self.story, openings=CONCRETE_OPENING)

    def returned(self, reason):
        with self.assertRaisesRegex(ValueError, reason):
            self.check()

    def test_a_case_shows_the_car_and_the_slot_without_listing_categories(self):
        self.assertEqual(len(self.check()), 3)
        for scene, listed in ((self.first, "Marca / Modelo / Año"), (self.last, "Día y hora")):
            original = scene["text"][0]["value"]
            with self.subTest(listed=listed):
                scene["text"][0]["value"] = listed
                self.returned("repite categorías")
            scene["text"][0]["value"] = original

    def test_categories_split_over_several_labels_are_still_a_list(self):
        label = self.last["text"][0]
        self.last["text"] = [{**label, "id": name, "value": name} for name in ("Marca", "Modelo", "Año")]
        self.returned("año, marca, modelo")

    def test_captions_and_a_single_identifier_are_not_a_list_of_categories(self):
        label = self.last["text"][0]
        self.last["text"] += [{**label, "id": "campo", "value": "Horario", "role": "identificativo"},
                              {**label, "id": "voz", "value": "marca, modelo y año", "source": "subtitulo", "role": "explicativo"}]
        self.assertEqual(len(self.check()), 3)

    def test_a_label_or_a_message_left_out_of_the_video_no_longer_counts(self):
        label = self.last["text"][0]
        self.last["text"].append({**label, "id": "lista", "value": "Marca / Modelo / Año", "role": "redundante", "keep": False})
        self.assertEqual(len(self.check()), 3)
        self.last["text"][-1]["keep"] = True
        self.returned("repite categorías")
        self.last["text"][-1].update(value="¿Tenés el A3?", source="mensaje", keep=False)
        self.assertEqual(len(self.check()), 3)
        self.last["text"][-1]["keep"] = True
        self.returned("hay un mensaje en pantalla")

    def test_teaching_the_field_names_is_justified_and_keeps_the_labels(self):
        label = self.last["text"][0]
        label["value"] = "Marca / Modelo / Año"
        self.last["teaches"] = "El productor arma por primera vez el formulario y necesita reconocer esos tres campos."
        self.assertEqual(len(self.check()), 3)
        label.update(role="redundante", keep=False)
        self.returned("conservá sus rótulos")
        label.update(role="identificativo", value="Audi A3 2020")
        self.returned("conservá sus rótulos")
        label["value"], self.last["teaches"] = "Marca / Modelo / Año", "ok"
        self.returned("teaches")

    def test_a_change_of_channel_needs_a_visible_handoff(self):
        self.second["exchange"]["channel"] = "whatsapp"
        self.returned("salta de comentario a whatsapp")
        self.second["exchange"]["handoff"] = "El productor responde «te escribo por WhatsApp» y se abre ese chat."
        self.assertEqual(len(self.check()), 3)
        self.second["exchange"]["channel"] = "paloma"
        self.returned("elegí un canal")

    def test_asking_for_visible_data_or_swapping_the_car_goes_back(self):
        for visible in ("Año", "marca", "modelo", "auto"):
            with self.subTest(visible=visible):
                self.second["exchange"]["asks"] = [visible]
                self.returned("ya está a la vista")
        self.second["exchange"]["asks"] = ["localidad"]
        self.assertEqual(len(self.check()), 3)
        self.second["exchange"]["gives"] = {"auto": "Fiat Cronos"}
        self.returned("cambia de «Audi A3» a «Fiat Cronos»")
        self.second["exchange"]["case"] = "Otra consulta"
        self.assertEqual(len(self.check()), 3)

    def test_the_answer_never_comes_before_the_question(self):
        self.second["exchange"]["when"] = "2026-03-05 09:50"
        self.returned("antes que la consulta")
        self.second["exchange"]["when"] = "a la tarde"
        self.returned("escribí when")

    def publish(self, **changes):
        self.last["publishes"] = {"publication": "Reel del primer auto", "case": "Consulta por el Audi",
                                  "title": "¿Es tu primer auto? Mirá qué datos te van a pedir", **changes}

    def test_a_reel_never_receives_the_comment_that_inspired_it(self):
        self.publish()
        self.assertEqual(len(self.check()), 3)
        self.publish(publication="reel de un auto usado")
        self.returned("no pudo recibir la consulta que la inspiró")
        self.publish()
        self.assertEqual(len(self.check()), 3)

    def test_the_inquiry_comes_first_and_both_publications_are_named(self):
        self.publish()
        self.first["publishes"] = {**self.last.pop("publishes"), "case": "Otra consulta"}
        self.returned("antes que la consulta")
        del self.first["publishes"]
        self.publish()
        del self.first["exchange"]["under"]
        self.returned("en qué publicación está el comentario")

    def test_a_comment_waits_until_its_publication_exists(self):
        other = {**self.first["exchange"], "case": "Consulta por un Fiat", "under": "Reel del primer auto", "gives": {}}
        self.second["exchange"] = other
        self.publish()
        self.returned("antes de que se publique")
        self.second["publishes"] = {**self.last.pop("publishes")}
        self.second["exchange"], self.last["exchange"] = {**self.first["exchange"], "gives": {}}, other
        self.assertEqual(len(self.check()), 3)

    def test_a_title_that_only_repeats_the_inquiry_goes_back(self):
        self.publish(title="¿Cuánto me saldría asegurar un Audi A3 2020?")
        self.returned("el título repite la consulta")
        self.publish(title="")
        self.returned("title")

    def test_an_example_is_recognisable_and_never_passes_as_a_real_client(self):
        del self.first["exchange"]["identified"]
        self.returned("se reconoce que es un ejemplo")
        self.first["exchange"]["origin"] = "documentado"
        self.returned("fuente autorizada")
        self.first["exchange"]["source"] = "material: conversación autorizada, renglón 3"
        self.returned("ejemplo y documentado")

    def test_a_message_without_its_case_is_caught_before_the_voice_is_closed(self):
        del self.first["exchange"]
        self.returned("Indicá en exchange")
        self.assertEqual(len(check_story(self.story)), 3)

    def test_a_voiced_recording_also_needs_the_case_of_each_message(self):
        words = timed_words(self.story["hooks"][0]["spoken"])
        self.assertEqual(len(check_recording(self.story, words, None, silent=False)), 3)
        del self.first["exchange"]
        with self.assertRaisesRegex(ValueError, "Indicá en exchange"):
            check_recording(self.story, words, None, silent=False)
        self.story["hooks"][0]["silent_reason"] = "La historia se entiende sin voz."
        self.assertEqual(len(check_recording(self.story, [], None, silent=True)), 3)


class VisualReadingTests(unittest.TestCase):
    def test_each_shot_needs_an_aid_and_an_editing_decision(self):
        for field in ("aid", "decision"):
            for stub in ("pendiente", "Pendiente.", "¿OK?", "«N/A»", "¡A definir…!"):
                with self.subTest(field=field, stub=stub):
                    story, first, report = case()
                    report["narrative"]["scenes"][0][field] = stub
                    with self.assertRaisesRegex(ValueError, f"caida .*{field}"):
                        assess(report, first, story, story["scenes"], 2)

    def test_complete_reading_separates_an_explanation_from_a_discarded_label(self):
        story, first, report = case()
        base = text_inventory(example()["scenes"])["entrada"]
        story["scenes"][0]["text"] = [
            dict(base, id="title", role="explicativo", value="Elegí la fecha"),
            dict(base, id="extra", role="redundante", value="Calendario", keep=False),
        ]
        note = report["narrative"]["scenes"][0]
        note.pop("shown")
        with self.assertRaisesRegex(ValueError, "caida .*shown"):
            assess(report, first, story, story["scenes"], 2)
        note["shown"] = {"title": "Elegí la fecha", "extra": "Calendario"}
        with self.assertRaisesRegex(ValueError, "caida .*extra"):
            assess(report, first, story, story["scenes"], 2)
        note["shown"] = {"title": "Elegí la fecha"}
        self.assertEqual(assess(report, first, story, story["scenes"], 2), 9)

    def test_restoring_the_label_keeps_the_first_reading_in_both_formats(self):
        for source, label, action, aid, decision in (
            ("rotulo", "Martes", "Señala el día y vuelve a cámara.",
             "El rótulo ubica el día.", "Conservarlo mientras señala el martes."),
            ("interfaz", "15:30", "El horario seleccionado pasa al comprobante.",
             "La hora confirma qué turno eligió.", "Repetir la hora al confirmar.")):
            with self.subTest(source=source):
                story, first, report = case()
                original = copy.deepcopy(first)
                tag = dict(text_inventory(example()["scenes"])["entrada"], id="turno", source=source,
                           role="informativo", value=label)
                story["scenes"][0]["text"] = [tag]
                review = report["narrative"]
                review["retained"] = ["turno"]
                note = review["scenes"][0]
                note.update(observed=action, aid=aid, decision=decision, shown={"turno": label})
                self.assertEqual(assess(report, first, story, story["scenes"], 2), 9)
                saved = copy.deepcopy(report)
                for missing in ({}, {"turno": "Otro dato"}):
                    note["shown"] = missing
                    with self.assertRaisesRegex(ValueError, "caida .*turno"):
                        assess(report, first, story, story["scenes"], 2)
                note["shown"] = {"turno": label}
                self.assertEqual(assess(report, first, story, story["scenes"], 2), 9)
                self.assertEqual(first, original)
                self.assertEqual(report, saved)

    def test_review_copy_of_captions_cannot_replace_the_mp4_track(self):
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder, "reel_v1.mp4")
            reference = captions_path(video)
            reference.parent.mkdir()
            transcript = timed_words()
            reference.write_text(subtitles(transcript, 2), encoding="utf-8")
            words = [Word(item["word"], item["start"], item["end"]) for item in transcript]
            with self.assertRaisesRegex(ValueError, "subtítulos.*MP4"):
                _captions(video, words, 2, [{"codec_type": "video"}, {"codec_type": "audio"}])

    def test_measured_letters_cannot_disappear_with_the_layout(self):
        for key in ("text-0001", "animated-shot-00000-clock"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                check_layout_coverage([dict(text=[dict(id=key, role="informativo")])], None)


class RubricTests(unittest.TestCase):
    def test_uncertain_first_exposure_requires_explicit_disclosure(self):
        plan, first, report = case()
        review = report["narrative"]
        review["prior_knowledge"] = "no"
        with self.assertRaisesRegex(ValueError, "conocía"):
            assess(report, first, plan, plan["scenes"], 2)
        review["prior_knowledge"] = True
        with self.assertRaisesRegex(ValueError, "conocimiento previo"):
            assess(report, first, plan, plan["scenes"], 2)
        review["limitation"] = "La segunda pasada la hizo el mismo equipo."
        first["source_sha256"] = review["autonomy_sha256"] = "desconocido"
        with self.assertRaisesRegex(ValueError, "huella"):
            assess(report, first, plan, plan["scenes"], 2)

    def test_low_scores_route_back_to_the_scene_and_stop_after_three_passes(self):
        plan, first, report = case()
        review = report["narrative"]
        review["ratings"]["hook"]["score"] = 7
        with self.assertRaisesRegex(ValueError, "caida 0.35 s → dirección"):
            assess(report, first, plan, plan["scenes"], 2)
        review["round"] = 3
        for criterion in review["ratings"].values():
            criterion["score"] = 8
        with self.assertRaisesRegex(ValueError, "límite.*caida.*dirección"):
            assess(report, first, plan, plan["scenes"], 2)

    def test_weights_minima_exact_limits_and_unique_evidence(self):
        self.assertEqual(WEIGHTS, dict(autonomy=25, low_load=15, hook=15, story=15, curiosity=10, transformation=10,
                                       continuity=5, complementarity=5))
        data = ratings()
        for item in data.values():
            item["score"] = 8.5
        self.assertEqual(grade(data, 4), Decimal("8.5"))
        data["continuity"]["score"] = 8.49
        with self.assertRaisesRegex(ValueError, "por debajo"):
            grade(data, 4)
        for key in ("autonomy", "low_load", "hook"):
            data = ratings()
            data[key]["score"] = 7.99
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                grade(data, 4)
        for invalid in (0, True, "10", 10.1, float("nan")):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                data = ratings()
                data["story"]["score"] = invalid
                grade(data, 4)
        with self.assertRaisesRegex(ValueError, "evidencia"):
            data = ratings()
            data["hook"]["at"] = 2
            grade(data, 4)
        with self.assertRaisesRegex(ValueError, "propia"):
            data = ratings()
            data["hook"] = data["story"]
            grade(data, 4)

    def test_creator_cannot_certify_their_own_work_or_recycle_their_description(self):
        plan, first, report = case()
        self.assertEqual(assess(report, first, plan, plan["scenes"], 2), 9)
        plan["creator"] = first["reviewer"]
        with self.assertRaisesRegex(ValueError, "independiente"):
            assess(report, first, plan, plan["scenes"], 2)
        plan["creator"] = "Otro equipo"
        report["narrative"]["scenes"][0]["observed"] = plan["scenes"][0]["action"]
        with self.assertRaisesRegex(ValueError, "evidencia"):
            assess(report, first, plan, plan["scenes"], 2)

    def test_missing_intervals_and_unjustified_critical_dependencies_stop_delivery(self):
        for key, value in (("at", 2), ("id", "otro"), ("dependency", "critica"), ("dependency", "media")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                plan, first, report = case()
                report["narrative"]["scenes"][0][key] = value
                assess(report, first, plan, plan["scenes"], 2)

    def test_route_critical_findings_check_regressions_and_stop_at_the_limit(self):
        plan, first, report = case()
        review = report["narrative"]
        finding = dict(scene="caida", at=.8, owner="arte", problem="No se ve la taza.",
                       impact="Se pierde el motivo.", cause="Encuadre alto.", fix="Abrí el plano.",
                       severity="critica", status="abierto")
        review["findings"].append(finding)
        self.assertEqual(corrections(review, {"caida": plan["scenes"][0]}), [finding])
        with self.assertRaisesRegex(ValueError, "arte"):
            assess(report, first, plan, plan["scenes"], 2)
        review["round"] = 3
        with self.assertRaisesRegex(ValueError, "límite"):
            assess(report, first, plan, plan["scenes"], 2)
        finding["status"] = "conservar"
        with self.assertRaisesRegex(ValueError, "límite"):
            assess(report, first, plan, plan["scenes"], 2)
        finding["status"] = "corregido"
        with self.assertRaisesRegex(ValueError, "result"):
            assess(report, first, plan, plan["scenes"], 2)
        finding["result"] = "Se ve la taza."
        with self.assertRaisesRegex(ValueError, "regression"):
            assess(report, first, plan, plan["scenes"], 2)
        finding["regression"] = "Se conserva la mirada del personaje."
        self.assertEqual(assess(report, first, plan, plan["scenes"], 2), 9)
        review["round"] = 4
        with self.assertRaisesRegex(ValueError, "ronda"):
            assess(report, first, plan, plan["scenes"], 2)


class ReleaseTests(unittest.TestCase):
    """Make tiny real MP4s with one retained label and one separate explanatory region."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.video = Path(folder.name, "3 Edited", "demo", "v2", "reel_v2.mp4")
        self.proof = proof_path(self.video, AUTONOMY)
        self.proof.parent.mkdir(parents=True)
        self.report_path = self.video.parent / "review" / "reel_v2.review.json"
        self.first_path = self.video.parent / "review" / "primera-mirada.json"
        self.transcript = self.video.with_suffix(".words.json")
        words = timed_words()
        save(self.transcript, words)
        self.words = [Word(word["word"], word["start"], word["end"]) for word in words]
        self.story, self.first, self.report = case()
        text = text_inventory(example()["scenes"])["entrada"]
        title = dict(text, id="text-0001", value="Mirá el trabajo", role="explicativo", source="rotulo")
        tag = dict(text, id="text-0002", value="Entrada", role="identificativo", source="rotulo")
        self.story["scenes"][0]["text"] = [title, tag]
        save(story_path(self.video), self.story)
        elements = (Element("text-0001-0001", KIND_TEXT, "Mirá el trabajo", {i: (20, 20, 160, 40) for i in range(50)}),
                    Element("text-0002-0001", KIND_TEXT, "Entrada", {i: (20, 80, 160, 100) for i in range(50)}))
        self.layout = Layout((180, 320), 25, 50, elements, False)
        self.review = self.report["narrative"]
        self.review["retained"] = ["text-0002"]
        self.review["scenes"][0]["shown"] = {"text-0001": "Mirá el trabajo", "text-0002": "Entrada"}
        self.movie(self.video, explanation=True, audio=True)
        self.audio_digest = self.stream("a:0")
        self.video_digest = self.stream("v:0")
        include_subtitles(self.video, self.transcript, 2, FFMPEG)
        self.movie(self.proof)
        self.seal()

    @staticmethod
    def movie(destination, *, explanation=False, tags=True, audio=False, seconds=2, color="navy"):
        source = f"color=c={color}:s=180x320:r=25:d={seconds}"
        if tags:
            source += ",drawbox=x=20:y=80:w=140:h=20:color=yellow:t=fill"
        if explanation:
            source += ",drawbox=x=20:y=20:w=140:h=20:color=white:t=fill"
        command = [FFMPEG, "-v", "error", "-nostdin", "-y", "-f", "lavfi", "-i", source]
        if audio:
            command.extend(["-f", "lavfi", "-i", "sine=frequency=240:duration=2", "-c:a", "aac"])
        subprocess.run([*command, "-c:v", "libx264", "-pix_fmt", "yuv420p", str(destination)], check=True)

    def stream(self, selector):
        return subprocess.check_output([FFMPEG, "-nostdin", "-v", "error", "-i", str(self.video),
                                        "-map", "0:" + selector, "-c", "copy", "-f", "hash", "-"])

    def seal(self):
        self.first["source_sha256"] = video_digest(self.proof)
        save(self.first_path, self.first)
        self.review.update(plan_sha256=video_digest(story_path(self.video)), reading_sha256=video_digest(self.first_path),
                           autonomy_sha256=video_digest(self.proof))
        self.report["video_sha256"] = video_digest(self.video)
        save(self.report_path, self.report)

    def verify(self):
        return check_visual_release(self.video, 2, self.layout, self.words)

    def test_first_reading_needs_only_the_muted_proof_and_cannot_be_overwritten(self):
        video = self.video.parent / "nueva" / "ejemplo.mp4"
        proof = proof_path(video, AUTONOMY)
        proof.parent.mkdir(parents=True)
        proof.write_bytes(self.proof.read_bytes())
        with self.assertRaisesRegex(ValueError, "otra prueba"):
            capture_reading(video, dict(self.first, source_sha256="0" * 64), 2)
        reading = self.first.copy()
        reading.pop("source_sha256")
        reading.pop("source_duration")
        with self.assertRaisesRegex(ValueError, "duración"):
            capture_reading(video, reading, 3)
        digest = capture_reading(video, reading, 2)
        with self.assertRaises(FileExistsError):
            capture_reading(video, dict(reading, result="Cambio posterior a conocer el guion"), 2)
        record = video.parent / "review" / "primera-mirada.json"
        self.assertEqual(video_digest(record), digest)
        self.assertEqual(json.loads(record.read_text(encoding="utf-8")), self.first)

    def test_archived_proof_must_match_a_separate_reviewers_original_digest(self):
        from folder_layout import folder_for
        from reel_contracts import WORK_SUFFIX
        controls = folder_for(self.video.with_suffix(WORK_SUFFIX), "trabajo", "controles")
        original = proof_path(controls / "first" / self.video.name, AUTONOMY)
        original.parent.mkdir(parents=True)
        self.first.pop("source_duration")
        self.seal()
        self.movie(original, seconds=3)
        self.assertIn("primera mirada", self.verify()[0].detail)
        original.write_bytes(self.proof.read_bytes())
        result = self.verify()[0]
        self.assertEqual(result.status, OK, result.detail)

    def test_a_missing_native_object_label_is_detected_before_grading(self):
        scenes = self.story["scenes"]
        scenes[0]["text"].append(dict(scenes[0]["text"][0], id="animated-shot-00000-clock", source="objeto"))
        with self.assertRaisesRegex(ValueError, "animated-shot"):
            check_layout_coverage(scenes, self.layout)

    def test_accessible_speech_track_is_optional_identical_to_the_reference_and_not_another_audio_encode(self):
        self.assertEqual(self.audio_digest, self.stream("a:0"))
        self.assertEqual(self.video_digest, self.stream("v:0"))
        result = subprocess.check_output([FFPROBE, "-v", "error", "-select_streams", "s", "-show_entries",
                                          "stream_disposition=default,forced:stream_tags=language", "-of", "json",
                                          str(self.video)])
        track, = json.loads(result)["streams"]
        self.assertEqual(track["tags"]["language"], "spa")
        self.assertEqual(track["disposition"], {"default": 0, "forced": 0})
        self.assertEqual(captions_path(self.video).read_text(encoding="utf-8"), subtitles(timed_words(), 2))
        self.assertFalse(self.video.with_suffix(".srt").exists())
        self.assertEqual([item.status for item in self.verify()], [OK, INFO])
        captions_path(self.video).write_text("Otra frase", encoding="utf-8")
        self.assertEqual(self.verify()[0].status, ERROR)

    def test_a_missing_or_corrupt_diagnostic_never_blocks_publication(self):
        proof_path(self.video, DIAGNOSTIC).write_bytes(b"bad")
        self.review["diagnostic"] = {"sha256": video_digest(proof_path(self.video, DIAGNOSTIC)),
                                     "observation": "Necesito el nombre de la herramienta."}
        self.seal()
        results = self.verify()
        self.assertEqual([item.status for item in results], [OK, INFO])
        self.assertIn("Diagnóstico", results[-1].detail)

    def test_even_a_fresh_signature_does_not_make_the_wrong_proof_valid(self):
        for options, reason in (({"audio": True}, "sin audio"), ({"seconds": 1}, "duración"),
                                ({"color": "white"}, "encuadre"), ({"explanation": True}, "intacta"),
                                ({"tags": False}, "identificativo")):
            with self.subTest(options=options):
                self.movie(self.proof, **options)
                self.seal()
                result = self.verify()[0]
                self.assertEqual(result.status, ERROR, result.detail)
                self.assertIn(reason, result.detail)

    def test_expired_reviews_do_not_follow_changed_artifacts(self):
        for path in (self.proof, self.video, story_path(self.video), self.first_path):
            with self.subTest(file=path.name):
                content = path.read_bytes()
                path.write_bytes(content + b" ")
                self.assertEqual(self.verify()[0].status, ERROR)
                path.write_bytes(content)
        self.review["retained"] = []
        self.seal()
        self.assertIn("capas", self.verify()[0].detail)

    def test_the_edit_must_cover_the_planned_layers_and_the_rendered_text(self):
        check_layout_coverage(self.story["scenes"], self.layout)
        for key, value in (("value", "Otro dato"), ("id", "text-0040")):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "texto"):
                story = copy.deepcopy(self.story)
                story["scenes"][0]["text"][0][key] = value
                check_layout_coverage(story["scenes"], self.layout)

    def test_missing_primary_media_keeps_a_text_only_assessment_provisional(self):
        self.proof.unlink()
        result = self.verify()[0]
        self.assertEqual(result.status, ERROR)
        self.assertIn("provisional", result.detail)
