"""A covered negation blocks the delivery even when the mix level is right and everyone else approved."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

VERIFICATION = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(VERIFICATION), str(VERIFICATION.parent / "styles/kinetic"), str(VERIFICATION.parent / "transcription")]

import repo_paths  # noqa: E402,F401

import ff  # noqa: E402
from thresholds import FFMPEG  # noqa: E402
from editorial_lint.model import ERROR, WARNING, LintContext  # noqa: E402
from editorial_lint.rules.sound import check_masked_meaning  # noqa: E402

SAMPLE = Path(ff.MODEL_DIR) / "test_wavs/es.wav"   # «No preguntes qué puede hacer tu país por ti…»


class MaskedMeaningTests(unittest.TestCase):
    def context(self, folder, words, peaks):
        transcript = Path(folder, "reel.words.json")
        transcript.write_text(json.dumps([{"word": text, "start": start, "end": end} for text, start, end in words]),
                              encoding="utf-8")
        return LintContext(5, 25, (1080, 1920), (), transcript_path=str(transcript),
                           sound={"speech_overlaps": [
                               {"time": start + .025, "effects_above_speech_db": level, "start": start, "end": end,
                                "window_db": [level] * (round((end - start - .05) / .01) + 1)}
                               for start, end, level in peaks]})

    def test_only_a_covered_word_that_changes_the_meaning_is_reported(self):
        words = [("La", 0, .2), ("póliza", .2, .7), ("no", .8, 1.), ("cubre", 1.1, 1.5), ("«Hasta»", 2, 2.4), ("20.", 2.4, 3)]
        with tempfile.TemporaryDirectory() as folder:
            for start, end, level, expected in (
                    (.75, 1., 2., ERROR), (.75, 1., -1.5, WARNING), (.95, 1.3, 9., WARNING), (2.1, 2.5, .5, ERROR),
                    (1.1, 1.5, 6., None), (4, 4.2, 6., None)):
                with self.subTest(start=start, level=level):
                    found = check_masked_meaning(self.context(folder, words, [(start, end, level)]))
                    self.assertEqual([item.severity for item in found], [expected] if expected else [])
            finding, = check_masked_meaning(self.context(folder, words, [(.75, 1., 2.)]))
            self.assertIn("«no»", finding.message)
            self.assertEqual(finding.seconds, ((.8, 1.),))

    def test_a_peak_on_the_next_word_does_not_block_a_quiet_negation(self):
        import numpy as np
        from sound import SAMPLE_RATE, _speech_overlaps
        voice = np.full((SAMPLE_RATE, 2), .1)
        effects = voice * 10 ** (-2 / 20)
        effects[SAMPLE_RATE // 2:] = voice[SAMPLE_RATE // 2:] * 10 ** (4 / 20)
        peak, = _speech_overlaps(voice, effects, -20)
        with tempfile.TemporaryDirectory() as folder:
            context = self.context(folder, [("no", .1, .3), ("hasta", .6, .8)], [])
            context.sound["speech_overlaps"] = [peak]
            quiet, loud = check_masked_meaning(context)
            self.assertEqual((quiet.severity, loud.severity), (WARNING, ERROR))
            self.assertIn("-2.0 dB", quiet.message)
            self.assertIn("+4.0 dB", loud.message)

    def test_without_a_transcript_or_a_measured_mix_it_does_not_invent_a_result(self):
        self.assertEqual(check_masked_meaning(LintContext(5, 25, (1080, 1920), ())), [])
        self.assertEqual(check_masked_meaning(LintContext(5, 25, (1080, 1920), (), transcript_path="no-existe.json", sound={
            "speech_overlaps": [{"time": 1, "effects_above_speech_db": 3, "start": .9, "end": 1.1}]})), [])

    @unittest.skipUnless(SAMPLE.is_file(), "La distribución de Parakeet no incluye las muestras de audio.")
    def test_a_real_voice_loses_its_negation_and_moving_the_hit_brings_it_back(self):
        """The rest of the sentence stays intact, so it sounds finished and says the opposite."""
        from sound import SAMPLE_RATE, build_soundtrack, peak_sound
        from speech_model import load_recognizer
        from studio_audio import prepare_voice
        from transcriber import transcribe_file
        recognizer = load_recognizer()
        with tempfile.TemporaryDirectory() as folder:
            voice = os.path.join(folder, "voice.wav")
            subprocess.run([FFMPEG, "-v", "error", "-i", str(SAMPLE), "-af", "adelay=500:all=1", "-ar", str(SAMPLE_RATE),
                            "-ac", "2", voice], check=True)
            spoken = [(word.text, word.start, word.end) for word in transcribe_file(voice, recognizer, []).words]
            self.assertEqual(spoken[0][0], "No")
            middle = (spoken[0][1] + spoken[0][2]) / 2

            def mixed(at):
                target = os.path.join(folder, "mix.wav")
                events = [peak_sound(at + step * .008, "whoosh", "strong") for step in range(-20, 20)]
                report = build_soundtrack(prepare_voice(voice, voice, None, enabled=False), events, target)
                heard = [word.text for word in transcribe_file(target, recognizer, []).words]
                context = self.context(folder, spoken, [])
                context.sound["speech_overlaps"] = report.speech_overlaps
                return heard, [item.severity for item in check_masked_meaning(context)]

            heard, found = mixed(middle)
            self.assertNotEqual(heard[0], "No", heard)
            self.assertIn("preguntes", " ".join(heard).casefold())
            self.assertEqual(found, [ERROR])
            heard, found = mixed(2.66)
            self.assertEqual((heard[0], found), ("No", []))


if __name__ == "__main__":
    unittest.main()
