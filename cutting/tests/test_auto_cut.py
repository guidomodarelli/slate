"""Exercise the autonomous take selection and the real cut, with no external models in CI."""
import io
import json
import os
import subprocess
import tempfile
import sys
import unittest
from pathlib import Path

import numpy as np

CUTTING_FOLDER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CUTTING_FOLDER.parent))
sys.path.insert(0, str(CUTTING_FOLDER))

from cut_words import Word, plain_text
from media_probe import stream_durations
from take_selection import choose_takes
from cutting import cut
from cutting.auto_cut import NoSpeechError, _requests, prepare_cut
from cutting.action_review import review_action_pauses
from inner_pauses import write_mark
from reel_contracts import pause_id
from segment_requests import resolve_all
from terminal_report import Reporter
from checks import OK, check_cuts, check_ending, probe_video
from thresholds import ANALYSIS_SAMPLE_RATE, FFMPEG
from voice_analysis import load_mono
import ff


class RecordingModel:
    """Record the requests at the local inference boundary."""

    def __init__(self, choice):
        self.choice = choice
        self.prompts = []

    def ask(self, system, prompt, schema, *, images=(), max_tokens=512):
        self.system = system
        self.prompts.append(prompt)
        return {"choice": self.choice}


def takes(*sentences, gap=2.0):
    words = []
    start = 0.5
    for sentence in sentences:
        for text in sentence.split():
            words.append(Word(text, start, start + 0.2, 0.95))
            start += 0.23
        start += gap
    return words


def montage(words, model=None):
    spans, decisions = choose_takes(words, model)
    selected = [word for first, last in spans for word in words[first:last + 1]]
    return plain_text(selected), decisions


class TestTakeSelection(unittest.TestCase):
    def test_semantic_choice_preserves_opening_and_end(self):
        words = takes('Te cuento una historia.', 'El lunes busqué la llave.', 'El lunes busqué las llaves.',
                      'Al final volví.')
        for choice, expected in [('1', 'El lunes busqué la llave.'), ('2', 'El lunes busqué las llaves.')]:
            with self.subTest(choice=choice):
                model = RecordingModel(choice)
                selected, decisions = montage(words, model)
                self.assertIn("contraprueba", model.system,
                              "ERROR: se omitió la contraprueba. POR QUÉ: se pueden perder diferencias entre tomas. "
                              "CÓMO: revisá el rol de cutting/take_selection.py.")
                self.assertEqual(selected, f'Te cuento una historia. {expected} Al final volví.',
                                 'ERROR: quedan dos tomas o se perdió contenido único. POR QUÉ: la historia cambia. '
                                 'CÓMO: revisá la selección de tomas en cutting/take_selection.py.')
                self.assertEqual(len(model.prompts), 1,
                                 'ERROR: la pareja de alternativas no tuvo una única consulta. POR QUÉ: el modelo '
                                 'solo decide entre tomas. CÓMO: revisá cutting/take_selection.py.')
                self.assertTrue(decisions and decisions[0]['reason'],
                                'ERROR: falta justificar el corte. POR QUÉ: no se puede auditar la versión. '
                                'CÓMO: conservá el motivo en cutting/take_selection.py.')

    def test_no_model_call_for_distinct_or_emphatic_speech(self):
        model = RecordingModel('1')
        for words in (takes('Pinté los bordes.', 'Miré la hora.'),
                      takes('Bajá la voz.', 'Bajá la voz.', gap=0.3)):
            with self.subTest(words=words):
                self.assertEqual(montage(words, model)[0], plain_text(words),
                                 'ERROR: se perdió una frase. POR QUÉ: no había tomas alternativas. '
                                 'CÓMO: revisá las pausas en cutting/take_selection.py.')
        self.assertFalse(model.prompts,
                         'ERROR: se pidió elegir sin alternativas. POR QUÉ: se arriesga un corte sin evidencia. '
                         'CÓMO: revisá la agrupación en cutting/take_selection.py.')


    def test_conflicts_are_not_alternatives(self):
        model = RecordingModel('1')
        for words in (takes('El tiempo de entrega es de 5 días.', 'El tiempo de entrega es de 10 días.'),
                      takes('Te puedo ayudar con esto.', 'No te puedo ayudar con esto.'),
                      takes('Al terminar bajá la palanca.', 'Al terminar bajá la palanca. Después salí.')):
            with self.subTest(words=words):
                self.assertEqual(montage(words, model)[0], plain_text(words),
                                 'ERROR: se descartó parte del relato. POR QUÉ: no son intentos equivalentes. '
                                 'CÓMO: protegé cifras, negaciones e ideas nuevas en cutting/take_selection.py.')
        self.assertFalse(model.prompts,
                         'ERROR: se pidió al modelo elegir entre frases incompatibles. POR QUÉ: podría '
                         'perderse un dato. CÓMO: filtrá las alternativas en cutting/take_selection.py.')

    def test_model_cannot_invent_an_index(self):
        words = takes('La mesa está lista.', 'La mesa está lista.')
        for bad in ('0', '-1', '3', True, None):
            with self.subTest(choice=bad):
                with self.assertRaisesRegex(ValueError, 'toma', msg='ERROR: la respuesta inválida se aceptó. '
                                            'POR QUÉ: podría cortarse otra toma. CÓMO: validá la opción en '
                                            'cutting/take_selection.py.'):
                    choose_takes(words, RecordingModel(bad))


    def test_only_complete_takes_compete_even_after_a_restart(self):
        words = takes('Es la misma historia de ayer.', 'De vuelta.', 'Es la misma', 'Es la misma historia de ayer.')
        model = RecordingModel('2')
        self.assertEqual(montage(words, model)[0], 'Es la misma historia de ayer.',
                         'ERROR: queda el aviso de retoma o una frase interrumpida. POR QUÉ: el video pierde fluidez. '
                         'CÓMO: agrupá los intentos en cutting/take_selection.py.')
        self.assertEqual(len(model.prompts), 1,
                         'ERROR: se separó una retoma en varias consultas. POR QUÉ: puede sobrevivir media frase. '
                         'CÓMO: unificá los intentos en cutting/take_selection.py.')

    def test_one_take_starts_with_an_isolated_cue(self):
        words = takes('Tengo una idea nueva.', 'Última.', 'Tengo una gran idea.')
        self.assertEqual(montage(words, RecordingModel('2'))[0], 'Tengo una gran idea.',
                         'ERROR: quedó la indicación de grabación. POR QUÉ: no es contenido. '
                         'CÓMO: reconocé las indicaciones en cutting/take_selection.py.')

    def test_contextual_restart_discards_fragments_and_keeps_significant_de_nuevo(self):
        words = takes('Agarrás la tabla, la mirás de nuevo y no gira.', 'De nuevo, agarrá la tabla.',
                      'La mirás de nuevo.', 'Agarrás la tabla, la mirás de nuevo y no entra.', 'Fin.')
        self.assertEqual(montage(words, RecordingModel('2'))[0], 'Agarrás la tabla, la mirás de nuevo y no entra. Fin.',
                         'ERROR: se perdió «de nuevo» o quedó una prueba. POR QUÉ: puede ser parte del relato. '
                         'CÓMO: distinguí las indicaciones del contenido en cutting/take_selection.py.')

    def test_retake_does_not_discard_a_unique_intermediate_idea(self):
        words = takes('Acá llega el tren.', 'Mañana salimos temprano.', 'Acá llega el tren.')
        model = RecordingModel('2')
        self.assertEqual(montage(words, model)[0], plain_text(words),
                         'ERROR: se perdió la frase intermedia. POR QUÉ: también se repite por énfasis. '
                         'CÓMO: limitá los descartes a bloques contiguos en cutting/take_selection.py.')

    def test_retake_cannot_bridge_a_phrase_with_the_opposite_meaning(self):
        for negative, affirmative in (
                ('No tenés que guardar este documento.', 'Tenés que guardar este documento.'),
                ('Ahora no tenés que guardar este documento.', 'Ahora tenés que guardar este documento.')):
            with self.subTest(negative=negative):
                words = takes(negative, affirmative, negative)
                model = RecordingModel('1')
                self.assertEqual(montage(words, model)[0], plain_text(words),
                                 'ERROR: desapareció la afirmación intermedia. POR QUÉ: cambia el sentido. '
                                 'CÓMO: protegé las negaciones de los fragmentos en cutting/take_selection.py.')
                self.assertFalse(model.prompts,
                                 'ERROR: se ofrecieron dos tomas separadas por una afirmación opuesta. '
                                 'POR QUÉ: elegir una borra el contraste. CÓMO: revisá cutting/take_selection.py.')

    def test_only_unfinished_prefix_is_dropped(self):
        words = takes('Arrancamos con el', 'Arrancamos con el material que ya tenés.')
        self.assertEqual(montage(words, RecordingModel('1'))[0], 'Arrancamos con el material que ya tenés.',
                         'ERROR: persiste un comienzo inconcluso. POR QUÉ: repite el inicio de la frase. '
                         'CÓMO: revisá los prefijos en cutting/take_selection.py.')

    def test_alternative_hooks_are_only_selected_when_labelled(self):
        words = takes('Gancho 1.', '¿Cansado de mover papeles?', 'Gancho 2.', 'Ordená tu día.', 'Empecemos.')
        self.assertEqual(montage(words, RecordingModel('2'))[0], 'Ordená tu día. Empecemos.',
                         'ERROR: se usaron varios ganchos explícitos. POR QUÉ: la entrega debe tener una apertura. '
                         'CÓMO: elegí entre las tomas rotuladas en cutting/take_selection.py.')


    def test_back_to_back_corrections_keep_the_complete_explanation(self):
        words = takes('Los mismos gastos, el mismo plazo.', 'De vuelta.', 'Los mismos gastos en menos días.',
                      'De nuevo.', 'El mismo gasto en menos días.')
        self.assertEqual(montage(words, RecordingModel('2'))[0], 'Los mismos gastos en menos días.',
                         'ERROR: quedó un intento anterior a una corrección. POR QUÉ: contradice el resultado. '
                         'CÓMO: compará las tomas consecutivas en cutting/take_selection.py.')

    def test_single_sentence_inside_longer_attempt_cannot_replace_the_full_message(self):
        words = takes('Hoy fui a la tienda para encontrar mi cuaderno de notas.',
                      'Encontrar mi cuaderno de notas.',
                      'Hoy fui a la tienda para encontrar mi cuaderno de notas.')
        selected, _ = montage(words, RecordingModel('2'))
        self.assertEqual(selected, 'Hoy fui a la tienda para encontrar mi cuaderno de notas.',
                         'ERROR: se eligió un fragmento intermedio. POR QUÉ: falta el comienzo de la historia. '
                         'CÓMO: ofrecé solo los intentos completos en cutting/take_selection.py.')


class TestActionBetweenTakes(unittest.TestCase):
    def _cut_for_pause(self, root, moving, *, short_voice=False, keep=False):
        """Build a take with a real three-second break between voiced words."""
        source = root / "demo.mp4"
        output = root / "cut"
        output.mkdir()
        audio_path = root / "words.raw"
        samples = np.arange(6 * ANALYSIS_SAMPLE_RATE) / ANALYSIS_SAMPLE_RATE
        audio = np.random.default_rng(1).normal(0, 0.0002, len(samples))
        # Leave the word tails aligned with the measured 10 ms voice mask after AAC.
        speech = ((samples > 0.5) & (samples < 1.16)) | ((samples > 4.24) & (samples < 4.66))
        if short_voice:
            # A single brief syllable missed by the recognizer should not become an edit point.
            speech |= (samples > 2.2) & (samples < 2.28)
        audio[speech] += 0.1 * np.sin(2 * np.pi * 260 * samples[speech])
        audio.astype("float32").tofile(audio_path)
        motion = "x='20+60*(t-1.2)':y=42:enable='between(t,1.2,4.2)'" if moving else "x=20:y=42"
        subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=gray:s=256x144:r=25:d=6",
                        "-f", "lavfi", "-i", "color=white:s=52x52:r=25:d=6",
                        "-f", "f32le", "-ar", str(ANALYSIS_SAMPLE_RATE), "-ac", "1", "-i", str(audio_path),
                        "-filter_complex", f"[0:v][1:v]overlay={motion}[picture]",
                        "-map", "[picture]", "-map", "2:a", "-c:v", "libx264", "-preset", "ultrafast",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", str(source)], check=True)
        words = [Word("Ahora", 0.45, 0.9, 1.0), Word("sirvo.", 0.9, 1.2, 1.0), Word("Listo.", 4.15, 4.7, 1.0)]
        (output / "demo.words.json").write_text(json.dumps(cut.to_json_items(words)), encoding="utf-8")
        options = cut.build_parser().parse_args([str(source), "--salida", str(output)])
        spans, _ = choose_takes(words, None)
        options.requests = _requests(words, spans)
        reporter = Reporter(io.StringIO(), force_plain=True)
        paths = cut.resolve_paths(options)
        if keep:
            write_mark(str(output / "demo.pause_marks.json"), source.name,
                       pause_id(source.name, 1, words[1].text, words[2].text), "keep", "persona",
                       "2026-12-10T13:15:00Z")

        def review(plan, analysis):
            if keep or short_voice:
                review_action_pauses(self, plan, analysis, None, [])

        plan = cut.build_plan(paths, options, reporter, review_pauses=review)
        cut.render_plan(plan, paths, options, reporter, plain_progress=False)
        return plan

    def ask(self, *args, **kwargs):
        self.fail("ERROR: se pidió recortar voz o una pausa marcada. POR QUÉ: la revisión visual no debe borrar "
                  "ninguna de las dos. CÓMO: revisá los candidatos en cutting/action_review.py.")

    def test_uncertain_visual_evidence_is_not_an_instruction_to_cut(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from cutting import action_review

        words = takes("Mirá.", "Listo.")
        gap = SimpleNamespace(start=1, duration=2, before_index=0, after_index=1)
        plan = SimpleNamespace(media=SimpleNamespace(path="clip.mp4", duration=4))
        for count in (action_review.PORTRAIT_FRAMES, action_review.LANDSCAPE_FRAMES):
            with self.subTest(count=count), patch.object(action_review, "contact_sheet", return_value=b"frames"):
                facts = {"subject": "person", "change": "offscreen"}
                model = unittest.mock.Mock()
                model.ask.side_effect = [{"row_1": facts}, {"demonstration": "unsure"}]
                seen, = action_review._observe(model, plan, [gap], count)
                self.assertEqual(action_review._evaluate(model, words, gap, seen), action_review.UNSURE)
                visual, context = model.ask.call_args_list
                self.assertNotIn("Mirá", visual.args[1])
                self.assertIn("Mirá", context.args[1])
                self.assertNotIn("offscreen", context.args[1])
                for request in (visual, context):
                    self.assertIn("independently", request.args[0])
                    self.assertIn("prior", request.args[0])

    def test_a_real_syllable_or_manual_mark_preserves_the_whole_pause(self):
        for marked in (True, False):
            with self.subTest(marked=marked), tempfile.TemporaryDirectory() as temporary:
                plan = self._cut_for_pause(Path(temporary), moving=True, short_voice=not marked, keep=marked)
                self.assertGreater(plan.cut_words[-1].start - plan.cut_words[-2].end, 2.8,
                                   "ERROR: se acortó un intervalo protegido. POR QUÉ: se pierde voz o una decisión. "
                                   "CÓMO: revisá la prioridad en cutting/action_review.py.")

    def test_only_confirmed_preparation_shortens_an_ambiguous_visual_pause(self):
        speech = Path(ff.MODEL_DIR) / "test_wavs"
        if not all((speech / name).is_file() for name in ("es.wav", "en.wav")):
            self.skipTest("La distribución de Parakeet no incluye las muestras de audio.")

        class Review:
            def __init__(self, answer):
                self.answer = answer
                self.requests = []

            def ask(self, system, prompt, schema, *, images=(), max_tokens=512):
                self.requests.append((prompt, images, system))
                if images:
                    return {key: {"subject": "person", "change": "offscreen"}
                            for key in schema["properties"]}
                return {"demonstration": self.answer}

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "movement.mp4"
            subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=s=256x144:c=gray:r=25:d=18",
                            "-f", "lavfi", "-i", "color=s=52x52:c=white:r=25:d=18", "-i", str(speech / "es.wav"),
                            "-i", str(speech / "en.wav"), "-filter_complex",
                            "[0:v][1:v]overlay=x='20+60*(t-6)':y=42:enable='between(t,6,9)'[image];"
                            "[2:a]adelay=600:all=1[before];[3:a]adelay=9100:all=1,apad=pad_dur=1[after];"
                            "[before][after]amix=inputs=2:duration=longest:normalize=0[sound]",
                            "-map", "[image]", "-map", "[sound]", "-shortest", "-c:v", "libx264", "-preset",
                            "ultrafast", "-c:a", "aac", str(source)], check=True)
            for answer in ("no", "yes", "unsure"):
                with self.subTest(answer=answer):
                    reviewer = Review(answer)
                    result = prepare_cut(reviewer, source, root / answer)
                    trimmed = json.loads(Path(result["words"]).read_text(encoding="utf-8"))
                    gaps = [after["start"] - before["end"] for before, after in zip(trimmed, trimmed[1:])]
                    self.assertEqual(max(gaps) > 2, answer != "no",
                                     "ERROR: se confundió preparación con acción. POR QUÉ: queda tiempo muerto o "
                                     "falta la demostración. CÓMO: revisá el análisis visual de cutting/auto_cut.py.")
                    self.assertTrue(len(reviewer.requests) == 2 and reviewer.requests[0][1][0] and
                                    not reviewer.requests[1][1] and result["decisions"],
                                    "ERROR: faltan fotogramas, contexto o motivo de la decisión. POR QUÉ: el movimiento "
                                    "solo no distingue una espera. CÓMO: revisá el análisis en cutting/auto_cut.py.")
                    self.assertTrue(all("independently of prior suggestions" in request[2] for request in reviewer.requests),
                                    "ERROR: una consulta perdió el criterio propio. POR QUÉ: el modelo sigue la primera "
                                    "sugerencia. CÓMO: sumá INDEPENDENT_CHECK en cutting/action_review.py.")
                    raw = json.loads((root / answer / "movement.words.json").read_text(encoding="utf-8"))
                    phrase = raw[len(raw) // 2 - 1]["word"]
                    self.assertTrue(phrase not in reviewer.requests[0][0] and phrase in reviewer.requests[1][0],
                                    "ERROR: se indujo el resultado de la observación con texto. POR QUÉ: el modelo "
                                    "puede imaginar lo narrado. CÓMO: separá las consultas en cutting/action_review.py.")
                    self.assertEqual(check_cuts(result["cuts"]).status, OK,
                                     "ERROR: la decisión afectó la voz. POR QUÉ: se perdió una palabra. "
                                     "CÓMO: controlá los bordes en cutting/cut.py.")


    def test_movement_between_consecutive_utterances_survives_the_cut(self):
        with tempfile.TemporaryDirectory() as temporary:
            plan = self._cut_for_pause(Path(temporary), moving=True)
            self.assertTrue(any(pause.kind == "action" and not pause.shortened for pause in plan.pauses),
                            "ERROR: falta clasificar la acción entre frases conservadas. POR QUÉ: se pierde la "
                            "demostración. CÓMO: agrupá índices contiguos en cutting/auto_cut.py.")
            self.assertGreater(plan.cut_words[-1].start - plan.cut_words[-2].end, 2.8,
                               "ERROR: se recortó la acción. POR QUÉ: no se ve el paso. "
                               "CÓMO: aplicá el clasificador de cutting/inner_pauses.py antes de cortar.")
            frame = subprocess.check_output([FFMPEG, "-v", "error", "-ss", "2", "-i", plan.written["video"],
                                             "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-"])
            self.assertGreater(np.frombuffer(frame, np.uint8).max(), 200,
                               "ERROR: falta la figura en movimiento. POR QUÉ: el corte pierde la demostración. "
                               "CÓMO: verificá cutting/auto_cut.py con el video de salida.")

    def test_stationary_pause_between_consecutive_utterances_can_be_shortened(self):
        with tempfile.TemporaryDirectory() as temporary:
            plan = self._cut_for_pause(Path(temporary), moving=False)
            self.assertTrue(any(pause.kind == "sentence" and pause.shortened for pause in plan.pauses),
                            "ERROR: se omitió medir una pausa sin acción. POR QUÉ: se pierde su duración natural. "
                            "CÓMO: dejá que cutting/inner_pauses.py clasifique los tramos conservados.")

    def test_a_discarded_take_breaks_the_request_between_adjacent_ranges(self):
        words = takes("Abrimos.", "Primera frase útil.", "Tengo una idea genial.",
                      "Tengo una idea nueva.", "Cerramos.")
        spans, _ = choose_takes(words, RecordingModel("2"))
        resolved = resolve_all(words, _requests(words, spans))
        self.assertEqual([(part.first_index, part.last_index) for part in resolved], [(0, 3), (8, 12)],
                         "ERROR: se fragmentó el diálogo o se reinsertó un descarte. POR QUÉ: cada bloque continuo "
                         "necesita su propio control de pausas. CÓMO: revisá los pedidos de cutting/auto_cut.py.")


class TestAutomaticCut(unittest.TestCase):
    def test_source_folder_and_previous_exports_are_never_overwritten(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / 'nueva toma.mp4'
            source.write_bytes(b'raw')
            output = root / 'version'
            output.mkdir()
            previous = output / 'nueva toma.words.json'
            previous.write_bytes(b'conservar')
            for folder in (root, output):
                with self.subTest(folder=folder):
                    with self.assertRaisesRegex(ValueError, 'carpeta', msg='ERROR: no se rechazó la carpeta ocupada. '
                                                'POR QUÉ: se puede pisar material. CÓMO: controlá las salidas en '
                                                'cutting/auto_cut.py antes de transcribir.'):
                        prepare_cut(None, source, folder)
            self.assertEqual((source.read_bytes(), previous.read_bytes()), (b'raw', b'conservar'),
                             'ERROR: se pisaron archivos. POR QUÉ: se pierde material. CÓMO: revisá las rutas '
                             'en cutting/auto_cut.py.')

    def _media(self, root, audio):
        video = root / 'toma de prueba.mp4'
        subprocess.run([FFMPEG, '-v', 'error', '-f', 'lavfi', '-i', 'color=blue:s=160x240:r=25',
                        *audio, '-af', 'adelay=700:all=1,apad=pad_dur=1', '-shortest', '-c:v', 'libx264',
                        '-preset', 'ultrafast', '-c:a', 'aac', str(video)], check=True)
        return video

    def test_no_words_is_distinct_from_transcription_failure(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = self._media(root, ['-f', 'lavfi', '-i', 'anullsrc=d=1.5'])
            with self.assertRaises(NoSpeechError, msg='ERROR: no se identificó el silencio. POR QUÉ: requiere '
                                   'un montaje visual. CÓMO: distinguí el resultado vacío en cutting/auto_cut.py.'):
                prepare_cut(None, source, root / 'version')

    def test_initial_voice_preserves_the_source_boundary_and_reports_it(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            speech = Path(ff.MODEL_DIR) / 'test_wavs' / 'es.wav'
            if not speech.is_file():
                self.skipTest('La distribución local de Parakeet no incluye test_wavs/es.wav.')
            source = root / 'inicio.mp4'
            subprocess.run([FFMPEG, '-v', 'error', '-f', 'lavfi', '-i', 'color=blue:s=160x240:r=25',
                            '-ss', '0.02', '-i', str(speech), '-af', 'apad=pad_dur=1', '-shortest',
                            '-c:v', 'libx264', '-preset', 'ultrafast', '-c:a', 'aac', str(source)], check=True)
            result = prepare_cut(None, source, root / 'version')
            cuts = json.loads(Path(result['cuts']).read_text(encoding='utf-8'))
            self.assertEqual(cuts['segmentos'][0][0], 0, 'ERROR: se cortó la primera sílaba. POR QUÉ: el crudo '
                             'empieza con voz. CÓMO: conservá el segundo cero en cutting/cut_points.py.')
            self.assertTrue(any(item.get('warning') and 'original' in item['reason'] for item in result['decisions']),
                            'ERROR: no se avisó sobre la voz al inicio del original. POR QUÉ: el archivo de origen '
                            'podría estar incompleto. CÓMO: informalo en cutting/auto_cut.py.')

    def test_a_continuous_score_survives_the_complete_source_timeline(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            speech = Path(ff.MODEL_DIR) / "test_wavs" / "es.wav"
            if not speech.is_file():
                self.skipTest("La distribución local de Parakeet no incluye test_wavs/es.wav.")
            source = root / "score.mp4"
            # A two-note accompaniment before, underneath and after the actual voice.
            music = "aevalsrc=0.011*sin(2*PI*392*t)+0.008*sin(2*PI*620*t):s=48000:d=10"
            # The first video timestamp is one frame after the start of the soundtrack.
            subprocess.run([FFMPEG, "-v", "error", "-f", "lavfi", "-i", "color=green:s=160x240:r=25:d=9.96",
                            "-i", str(speech), "-f", "lavfi", "-i", music, "-filter_complex",
                            "[0:v]setpts=PTS+1[image];[1:a]adelay=1700:all=1,apad=whole_dur=10[voice];"
                            "[voice][2:a]amix=inputs=2:duration=shortest:normalize=0[scored]",
                            "-map", "[image]", "-map", "[scored]", "-fps_mode", "passthrough",
                            "-c:v", "libx264", "-preset", "ultrafast",
                            "-c:a", "aac", "-b:a", "192k", str(source)], check=True)
            output = root / "version"
            result = prepare_cut(None, source, output)
            cuts = json.loads(Path(result["cuts"]).read_text(encoding="utf-8"))
            words = json.loads(Path(result["words"]).read_text(encoding="utf-8"))
            raw_words = json.loads((output / "score.words.json").read_text(encoding="utf-8"))
            with self.subTest("timeline"):
                self.assertEqual(cuts["segmentos"], [[0, 10]],
                                 "ERROR: se recortó la música de la toma. POR QUÉ: se pierde continuidad. "
                                 "CÓMO: respetá el intervalo completo en cutting/auto_cut.py.")
            with self.subTest("picture"):
                video_duration, audio_duration = stream_durations(result["video"])
                self.assertEqual((video_duration, audio_duration), (10, 10),
                                 "ERROR: la imagen quedó más corta que la música. POR QUÉ: al unir se pierde "
                                 "el último pulso. CÓMO: respetá los tiempos iniciales en cutting/cut_render.py.")
            with self.subTest("words"):
                self.assertTrue(words and words == raw_words,
                                "ERROR: se desplazaron los subtítulos. POR QUÉ: cambia su sincronía con la voz. "
                                "CÓMO: conservá los tiempos al preservar música en cutting/auto_cut.py.")
            with self.subTest("sound"):
                before = load_mono(str(source))
                after = load_mono(result["video"])
                window = ANALYSIS_SAMPLE_RATE // 100  # Measure each 10 ms, including both ends.
                count = 10 * ANALYSIS_SAMPLE_RATE
                def levels(samples):
                    frames = samples[:count].reshape(-1, window)
                    return 10 * np.log10(np.mean(frames ** 2, axis=1) + 1e-12)
                self.assertTrue(len(after) >= count and np.max(abs(levels(before) - levels(after))) < 1.5,
                                "ERROR: se apagó o alteró la música original. POR QUÉ: un fundido de 12 ms ya "
                                "puede cortar un pulso. CÓMO: revisá el audio en cutting/cut_render.py.")
            self.assertTrue(any("música" in item["reason"] for item in result["decisions"]),
                            "ERROR: no se registró la decisión musical. POR QUÉ: falta explicar la duración. "
                            "CÓMO: guardá la decisión en cutting/auto_cut.py.")
            self.assertEqual(check_cuts(result["cuts"]).status, OK,
                             "ERROR: no se puede verificar el corte musical. POR QUÉ: falta trazabilidad. "
                             "CÓMO: revisá la lista de segmentos en cutting/auto_cut.py.")

    def test_spanish_recording_produces_a_verifiable_cut_with_original_timing(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            speech = Path(ff.MODEL_DIR) / 'test_wavs' / 'es.wav'
            if not speech.is_file():
                self.skipTest('La distribución local de Parakeet no incluye test_wavs/es.wav.')
            source = self._media(root, ['-i', str(speech)])
            progress = []
            output = root / 'version'
            result = prepare_cut(None, source, output, progress=progress.append)
            self.assertNotEqual(Path(result['video']), source,
                                'ERROR: se devolvió el crudo. POR QUÉ: faltan cortes y verificación. '
                                'CÓMO: dirigí el flujo de cutting/auto_cut.py a cutting/cut.py.')
            for key in ('video', 'words', 'cuts'):
                self.assertTrue(Path(result[key]).is_file() and Path(result[key]).is_absolute(),
                                f'ERROR: falta {key}. POR QUÉ: se rompe la edición. CÓMO: revisá cutting/auto_cut.py.')
            cut_info = probe_video(result['video'])
            self.assertLess(cut_info['duration'], probe_video(str(source))['duration'] - 0.5,
                            'ERROR: no se acortó el silencio. POR QUÉ: hay aire en exceso. '
                            'CÓMO: revisá los márgenes de cutting/auto_cut.py.')
            self.assertEqual(check_cuts(result['cuts']).status, OK,
                             'ERROR: no se verificaron los bordes del corte. POR QUÉ: podría comerse una palabra. '
                             'CÓMO: comprobá cutting/cut_points.py.')
            self.assertEqual(check_ending(result['video'], cut_info['duration'], result['words']).status, OK,
                             'ERROR: se perdió el final. POR QUÉ: la última palabra queda incompleta. '
                             'CÓMO: revisá el aire del último tramo en cutting/cut.py.')
            raw_words = json.loads((output / (source.stem + '.words.json')).read_text(encoding='utf-8'))
            cut_words = json.loads(Path(result['words']).read_text(encoding='utf-8'))
            self.assertEqual([item['word'] for item in cut_words], [item['word'] for item in raw_words],
                             'ERROR: cambió la transcripción. POR QUÉ: el discurso es único. '
                             'CÓMO: mantené la secuencia original en cutting/auto_cut.py.')
            self.assertTrue(progress and all('conf' in word for word in cut_words),
                            'ERROR: falta progreso o confianza por palabra. POR QUÉ: el director usa esos datos. '
                            'CÓMO: revisá el contrato de cutting/auto_cut.py.')


class TestPreserveMeaning(unittest.TestCase):
    def test_protected_facts_cannot_be_eliminated_by_an_alternative_or_its_fragments(self):
        for sentences in (
                ('Tenés que guardar este documento.', 'No guardar este documento.', 'Tenés que guardar este documento.'),
                ('No te lo dije ayer.', 'Hoy te lo dije.', 'No te lo dije ayer.'),
                ('La cuota de enero sale diez pesos.', 'La cuota de enero sale treinta pesos.'),
                ('Mi nombre es Ramón Pérez.', 'Mi nombre es Elena Díaz.')):
            words = takes(*sentences)
            with self.subTest(sentences=sentences):
                self.assertEqual(montage(words, RecordingModel('1'))[0], plain_text(words),
                                 'ERROR: se descartó un nombre, una cifra o un contraste. POR QUÉ: cambia el '
                                 'sentido de lo dicho. CÓMO: revisá las alternativas y los fragmentos en '
                                 'cutting/take_selection.py.')


class TestRetakeFragments(unittest.TestCase):
    def test_malformed_partial_takes_between_complete_versions_do_not_survive(self):
        words = takes('Armé la carta y puse el despertador una hora antes.',
                      'Armé la carta y puse el desper.',
                      'Puse el despertador una hora antes.',
                      'Armé la carta y puse el despertador una hora antes.')
        self.assertEqual(montage(words, RecordingModel('2'))[0], 'Armé la carta y puse el despertador una hora antes.',
                         'ERROR: persistió el intento inconcluso. POR QUÉ: corta y repite el relato. '
                         'CÓMO: verificá los fragmentos de cutting/take_selection.py.')

    def test_indefinite_article_can_vary_across_takes(self):
        words = takes('Te voy a mostrar cómo hacer cada receta.', 'Cómo hacer esa receta.',
                      'Te voy a mostrar cómo hacer una receta.')
        self.assertEqual(montage(words, RecordingModel('2'))[0], 'Te voy a mostrar cómo hacer una receta.',
                         'ERROR: se confundió el artículo con una cantidad. POR QUÉ: quedó el reinicio incompleto. '
                         'CÓMO: revisá las alternativas en cutting/take_selection.py.')


class TestModuleBoundary(unittest.TestCase):
    def test_import_preserves_kit_transcriber_lookup(self):
        invocation = subprocess.run(
            [sys.executable, '-c',
             'import importlib.util; before=importlib.util.find_spec("transcribe").origin; '
             'import cutting.auto_cut; print(before); print(importlib.util.find_spec("transcribe").origin)'],
            cwd=CUTTING_FOLDER.parent, env={**os.environ, 'PYTHONPATH': str(Path(ff.__file__).parent)},
            capture_output=True, check=True, text=True)
        before, after = invocation.stdout.splitlines()
        self.assertEqual(before, after,
                         'ERROR: cambió la herramienta de transcripción al importar el corte. POR QUÉ: el kit y '
                         'Slate incluyen transcribe.py. CÓMO: conservá la prioridad del kit en cutting/auto_cut.py.')


if __name__ == '__main__':
    unittest.main()
