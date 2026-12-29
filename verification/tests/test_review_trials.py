"""The trials must not leak their answers and must count omissions apart from false alarms."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "review_trials"))
import trials as bench


def respond(coded, answers, verdicts=None, where=None):
    """Answers as a reader would, right unless told otherwise."""
    responses = []
    for code, trial in coded:
        answer = answers[trial["id"]]
        verdict = (verdicts or {}).get(answer["truth"], bench.RIGHT[answer["truth"]])
        spot = where or (answer["where"] or [trial["material"][0]])[0]
        responses.append({"code": code, "verdict": verdict, "where": spot if verdict == bench.CHANGE else ""})
    return responses


class TrialTests(unittest.TestCase):
    def setUp(self):
        self.trials, self.answers = bench.load("trials.json"), bench.load("answers.json")
        self.coded = bench.prepare(self.trials, 1)
        self.key = {"codes": {code: trial["id"] for code, trial in self.coded}}

    def total(self, responses, kind):
        result = bench.score(self.key, responses, self.trials, self.answers)
        return sum(truth.get(kind, 0) for role in result["counts"].values() for truth in role.values())

    def test_every_trial_has_an_answer_whose_passage_exists(self):
        self.assertEqual({trial["id"] for trial in self.trials}, set(self.answers))
        self.assertEqual({answer["truth"] for answer in self.answers.values()}, set(bench.RIGHT))
        for trial in self.trials:
            text = bench._plain(" ".join(trial["material"]))
            for spot in self.answers[trial["id"]]["where"]:
                self.assertIn(bench._plain(spot), text, trial["id"])

    def test_the_reader_gets_neither_the_answer_nor_the_original_name(self):
        page = bench.page(self.coded)
        for trial in self.trials:
            self.assertNotIn(trial["id"], page)
            self.assertNotIn(self.answers[trial["id"]]["because"], page)
        self.assertNotEqual([trial["id"] for _, trial in self.coded],
                            [trial["id"] for _, trial in bench.prepare(self.trials, 2)])

    def test_the_key_stays_out_of_the_folder_and_nothing_is_overwritten(self):
        with tempfile.TemporaryDirectory() as folder:
            reading, key = Path(folder, "reading"), Path(folder, "key.json")
            with self.assertRaises(bench.TrialError):
                bench.write_pack(reading, reading / "key.json", self.coded)
            bench.write_pack(reading, key, self.coded)
            self.assertEqual([path.name for path in reading.iterdir()], ["lectura.md"])
            with self.assertRaises(bench.TrialError):
                bench.write_pack(reading, key, self.coded)

    def test_a_careful_reader_catches_all_and_blocks_nothing_sound(self):
        responses = respond(self.coded, self.answers)
        self.assertEqual((self.total(responses, "missed"), self.total(responses, "falseAlarm")), (0, 0))

    def test_agreeing_with_everything_and_objecting_to_everything_both_show(self):
        defects = sum(answer["truth"] == bench.DEFECT for answer in self.answers.values())
        sound = sum(answer["truth"] == bench.SOUND for answer in self.answers.values())
        agree = respond(self.coded, self.answers, dict.fromkeys(bench.RIGHT, bench.KEEP))
        self.assertEqual(self.total(agree, "missed"), defects)
        object_ = respond(self.coded, self.answers, dict.fromkeys(bench.RIGHT, bench.CHANGE))
        self.assertEqual(self.total(object_, "falseAlarm"), sound)

    def test_an_objection_in_the_wrong_place_is_not_a_catch(self):
        code, trial = next((code, trial) for code, trial in self.coded if trial["id"] == "t03")
        for where, expected in ((trial["material"][3], "missed"), ("perdieron 40 mil pesos", "caught")):
            with self.subTest(where=where):
                self.assertEqual(bench.outcome(trial, self.answers["t03"],
                                               {"code": code, "verdict": bench.CHANGE, "where": where}), expected)
        for where in ("algo que no está", "por"):
            with self.subTest(where=where), self.assertRaises(bench.TrialError):
                bench.outcome(trial, self.answers["t03"], {"code": code, "verdict": bench.CHANGE, "where": where})

    def test_an_unfinished_reading_has_no_result(self):
        responses = respond(self.coded, self.answers)
        for broken in (responses[:-1], [*responses, responses[0]], [*responses[:-1], {**responses[-1], "verdict": "ok"}]):
            with self.assertRaises(bench.TrialError):
                bench.score(self.key, broken, self.trials, self.answers)

    def test_the_command_writes_the_pack_and_reports_a_missing_answer(self):
        with tempfile.TemporaryDirectory() as folder:
            key, responses = Path(folder, "key.json"), Path(folder, "responses.json")
            pack = ["pack", "--folder", str(Path(folder, "reading")), "--key", str(key), "--seed", "4"]
            self.assertEqual(bench.main([*pack, "--only", "t01", "nada"]), 1)
            self.assertEqual(bench.main(pack), 0)
            responses.write_text(json.dumps([]), encoding="utf-8")
            self.assertEqual(bench.main(["score", "--key", str(key), "--responses", str(responses)]), 1)


if __name__ == "__main__":
    unittest.main()
