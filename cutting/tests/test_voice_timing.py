"""Timing and pause regressions for synchronized channels."""
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from voice_timing import TimingChange, phrase_tempo, retime_voiceover  # noqa: E402

RATE = 16000


def tone(rate=RATE, seconds=1):
    time = np.arange(round(rate * seconds)) / rate
    signal = np.sin(2 * np.pi * 137 * time) * .14
    return np.column_stack((signal / 2, signal)).astype(np.float32)


class VoiceTimingTests(unittest.TestCase):
    def setUp(self):
        self.audio = np.concatenate([tone(), np.zeros((3200, 2), dtype='f'), tone()])
        self.words = [dict(word="¿Cuándo?", start=0, end=1), dict(word="Hoy.", start=1.2, end=2.2)]
        self.room = np.full((3200, 2), .0001, dtype="f")

    def test_duration_without_pitch_shift_or_channel_drift(self):
        for rate in (16000, 44100, 48000):
            original = tone(rate)
            for factor in (.95, 1, 1.07):
                with self.subTest(rate=rate, factor=factor):
                    target = round(rate * factor)
                    result = phrase_tempo(original, target, rate)
                    self.assertEqual(result.shape, (target, 2))
                    self.assertFalse(np.shares_memory(original, result))
                    np.testing.assert_allclose(result[:, 1], result[:, 0]*2, atol=1e-7)
                    power = abs(np.fft.rfft(result[:, 1]))
                    self.assertAlmostEqual(np.argmax(power) * rate / target, 137., delta=1)
                    np.testing.assert_array_equal(result[:120], original[:120])
                    np.testing.assert_array_equal(result[-120:], original[-120:])

    def test_give_the_pause_time_from_the_phrase_and_return_to_the_same_clock(self):
        before = self.audio.copy()
        changes = [TimingChange(0, 1, .95, "Unir la preparación"),
                   TimingChange(1.1, 1.1, .05, "Dejar entrar la respuesta")]
        result, words = retime_voiceover(self.audio, RATE, self.words, changes, self.room)
        self.assertEqual(self.words[0]["end"], 1)
        self.assertEqual(words[0]["end"], .95)
        self.assertEqual(words[1], self.words[1])
        self.assertEqual(len(result), len(before))
        np.testing.assert_array_equal(self.audio, before)
        np.testing.assert_array_equal(result[-RATE:], before[-RATE:])
        self.assertAlmostEqual(result[int(RATE*1.07), 0], .0001)

    def test_inserted_air_separates_touching_words(self):
        audio = np.concatenate((tone(), tone(), self.room))
        words = [dict(word="Por", start=0, end=1), dict(word="ejemplo", start=1, end=2)]
        result, after = retime_voiceover(audio, RATE, words, [
            TimingChange(1, 1, .11, "Distinguir las voces"),
            TimingChange(2.02, 2.13, 0, "Recuperar aire de fondo")], self.room)
        self.assertEqual([1, 1.11], [after[0]["end"], after[1]["start"]])
        self.assertEqual(after[-1]["end"], 2.11)
        self.assertEqual(result.shape, audio.shape)

    def test_rejects_intraword_cut_loud_filler_scripts_that_drift_or_reorder_and_extreme_tempo(self):
        for steps in [[(.7, .7, .1)], [(1.01, 1.01, .1)], [(1.10, 1.15, 0), (1.02, 1.02, .05)],
                      [(1.05, 1.05, .26)], [(0, 1, .5)], [(0, 1, 1.5)], [(float("nan"), 1, .8)]]:
            with self.subTest(steps=steps), self.assertRaises(ValueError):
                retime_voiceover(self.audio, RATE, self.words, [TimingChange(*step, "Prueba") for step in steps], self.room)
        with self.assertRaisesRegex(ValueError, "fondo"):
            retime_voiceover(self.audio, RATE, self.words, [], tone())
        with self.assertRaisesRegex(ValueError, "señal"):
            retime_voiceover(np.concatenate([tone(),tone(),tone()]),RATE,self.words,
                             [TimingChange(1.05, 1.10, 0, "Retirar silencio")], self.room)
        with self.assertRaisesRegex(ValueError, "motivo"):
            retime_voiceover(self.audio, RATE, self.words, [TimingChange(1., 1., .1, "")], self.room)


if __name__ == "__main__":
    unittest.main()
