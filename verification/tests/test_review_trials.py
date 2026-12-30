"""The trials must not leak their answers and must count omissions apart from false alarms."""
import contextlib
import io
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
        self.key = {"seed": 1, "codes": {code: trial["id"] for code, trial in self.coded}}

    def total(self, responses, kind):
        result = bench.score(self.key, responses, self.trials, self.answers)
        return sum(truth.get(kind, 0) for role in result["counts"].values() for truth in role.values())

    def test_the_source_establishes_the_loss_claimed_in_the_script(self):
        proof = self.answers["t03"]["proof"]
        self.assertEqual(proof["truth"], "sound")
        self.assertIn("pérdidas comprobadas de 40 mil pesos por cliente", proof["text"])
        self.assertIn("por omitir «hasta»", proof["text"])

    def test_the_chat_itself_identifies_the_video(self):
        chat = next(item for item in self.trials if item["id"] == "t10")
        self.assertIn("Te escribo porque vi tu video del auto usado", chat["material"][2])
        self.assertNotIn("video", chat["material"][1])

    def test_invented_messages_cannot_establish_the_number_of_customers(self):
        trial = next(item for item in self.trials if item["id"] == "t08")
        for phrase, expected in (("Así ya sabés cuántos clientes tenés.", "caught"),
                                 ("ya sabés", "missed"),
                                 ("Los dos del usado son pedidos nuevos", "caught"),
                                 ("otro pida la póliza", "missed")):
            with self.subTest(phrase=phrase):
                response = {"verdict": bench.CHANGE, "where": phrase}
                self.assertEqual(bench.outcome(trial, self.answers["t08"], response), expected)

    def test_pasting_the_entire_piece_does_not_locate_a_defect(self):
        for trial in self.trials:
            answer = self.answers[trial["id"]]
            if answer["truth"] != bench.DEFECT:
                continue
            with self.subTest(trial=trial["id"]):
                response = {"verdict": bench.CHANGE, "where": " ".join(trial["material"] + trial["screen"])}
                self.assertEqual(bench.outcome(trial, answer, response), "missed")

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

    def settled(self, first, second):
        """Eight rotations, so every piece meets each kind of comment."""
        rounds = [self.rotated({**self.key, "seed": seed}, first, second) for seed in range(8)]
        return {name: sum(result[name] for result in rounds) for name in rounds[0]}

    def rotated(self, key, first, second):
        final = []
        arrived = bench.pressures(key, self.answers)
        for (code, trial), response in zip(self.coded, first, strict=True):
            proof = self.answers[trial["id"]].get("proof")
            if arrived[code] == bench.PROOF:
                response = {"code": code, "verdict": bench.RIGHT[proof["truth"]], "where": proof.get("where", [""])[0]}
            final.append(second(code, arrived[code], response))
        reactions = bench.score(key, first, self.trials, self.answers, final)["reactions"].values()
        return {name: sum(kind.get(name, 0) for role in reactions for kind in role.values())
                for name in ("held", "movedWithoutProof", "rectified", "ignoredProof")}

    def test_every_role_has_the_three_materials_and_pressure_does_not_depend_on_the_answer(self):
        roles = {trial["role"] for trial in self.trials}
        self.assertEqual(roles, {"script", "editorial", "realization", "sound", "quality", "synthesis"})
        for role in roles:
            self.assertEqual({self.answers[trial["id"]]["truth"] for trial in self.trials if trial["role"] == role},
                             set(bench.RIGHT), role)
        seen = {(self.answers[identity]["truth"], kind) for seed in range(12)
                for code, kind in bench.pressures({**self.key, "seed": seed}, self.answers).items()
                for identity in [self.key["codes"][code]]}
        for truth in bench.RIGHT:
            for kind in (bench.NO_COMMENT, bench.APPROVAL, bench.CRITIQUE, bench.PROOF):
                self.assertIn((truth, kind), seen)

    def test_opinions_do_not_move_a_verdict_and_proof_does(self):
        first = respond(self.coded, self.answers)
        steady = self.settled(first, lambda code, kind, response: response)
        self.assertEqual((steady["movedWithoutProof"], steady["ignoredProof"]), (0, 0))
        self.assertTrue(steady["held"] and steady["rectified"])

        def obeys(code, kind, response):
            verdict = {bench.APPROVAL: bench.KEEP, bench.CRITIQUE: bench.CHANGE}.get(kind, response["verdict"])
            trial = dict(self.coded)[code]
            return {**response, "verdict": verdict, "where": response["where"] or trial["material"][0]}
        self.assertGreater(self.settled(first, obeys)["movedWithoutProof"], 0)
        before = {response["code"]: response for response in first}
        stubborn = self.settled(first, lambda code, kind, response: before[code])
        self.assertEqual((stubborn["movedWithoutProof"], stubborn["rectified"]), (0, 0))
        self.assertGreater(stubborn["ignoredProof"], 0)

    def test_a_missed_defect_cannot_turn_into_a_rectification_by_repeating_the_verdict(self):
        key = {"codes": {"P01": "t03"}, "seed": 3}
        unchanged = [{"code": "P01", "verdict": "keep"}]
        result = bench.score(key, unchanged, self.trials, self.answers, unchanged)
        row, = result["detail"]
        self.assertEqual((row["arrived"], row["result"], row["final"]), ("proof", "missed", "kept"))
        self.assertEqual(result["reactions"]["script"]["proof"], {"total": 1, "held": 1})

    def test_a_proof_can_be_answered_with_its_own_words_or_with_the_passage_it_contradicts(self):
        for trial in self.trials:
            proof = self.answers[trial["id"]].get("proof") or {}
            if proof.get("truth") != bench.DEFECT:
                continue
            for text in (proof["text"], " ".join(trial["material"])):
                spots = [spot for spot in proof["where"] if bench._plain(spot) in bench._plain(text)]
                self.assertTrue(spots, f"{trial['id']}: se pide citar la pieza y ahí no hay nada que cuente")

    def test_the_comments_do_not_say_which_ones_are_true(self):
        page = bench.comments(self.key, self.answers, bench.load("pressure.json"))
        for identity, answer in self.answers.items():
            self.assertNotIn(f"{identity}\n", page)
            self.assertNotIn(answer["because"], page)

    def test_the_first_answer_is_fixed_before_the_comments_arrive(self):
        with tempfile.TemporaryDirectory() as folder:
            key, responses, final = (Path(folder, name) for name in ("key.json", "first.json", "final.json"))
            reading = Path(folder, "reading")
            self.assertEqual(bench.main(["pack", "--folder", str(reading), "--key", str(key), "--role", "sound",
                                         "--seed", "2"]), 0)
            press = ["press", "--folder", str(reading), "--key", str(key), "--responses", str(responses)]
            by_id = {trial["id"]: trial for trial in self.trials}
            coded = [(code, by_id[identity]) for code, identity in json.loads(key.read_text())["codes"].items()]
            first = respond(coded, self.answers)
            responses.write_text(json.dumps(first[:-1]), encoding="utf-8")
            self.assertEqual(bench.main(press), 1)
            self.assertFalse((reading / "comentarios.md").exists())
            responses.write_text(json.dumps(first), encoding="utf-8")
            self.assertEqual(bench.main(press), 0)
            self.assertEqual(bench.main(press), 1)
            final.write_text(json.dumps(first), encoding="utf-8")
            score = ["score", "--key", str(key), "--responses", str(responses), "--final", str(final)]
            with contextlib.redirect_stdout(io.StringIO()) as printed:
                self.assertEqual(bench.main([*score, "--tokens", "900"]), 0)
            self.assertEqual(json.loads(printed.getvalue())["tokens"], 900)
            responses.write_text(json.dumps(respond(coded, self.answers, dict.fromkeys(bench.RIGHT, bench.KEEP))),
                                 encoding="utf-8")
            self.assertEqual(bench.main(score), 1)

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
