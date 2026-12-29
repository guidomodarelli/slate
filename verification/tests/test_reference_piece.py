"""The original is told apart by its content, and what is missing stays pending."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import reference_piece as reference  # noqa: E402
from reel_contracts import video_digest  # noqa: E402
from script_lint.critique import openings_key  # noqa: E402

SAID = "marca, modelo y año"
SCRIPT = {"gancho": {"dice": "¿Vos grabarías esta pregunta?"}, "partes": []}
REACTION = {"seconds": {"1": "Alguien me habla a mí.", "3": "Me pregunta por un video.", "6": "Hay una pregunta para grabar."},
            "understood": "Quiere que decida si la pregunta sirve.", "expects": "Ver cuál es la pregunta.",
            "leave": "Si tarda en mostrarla.", "secondLine": "No, la primera ya me hace decidir."}


class ReferencePieceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.raw = self.root / "toma.mov"
        self.raw.write_bytes(b"synthetic take")
        self.video = self.root / "reel_v2.mp4"
        self.video.write_bytes(b"synthetic export")
        self.save("reel_v2.words.json", [{"word": word} for word in "Por ejemplo, marca, modelo y año.".split()])
        self.save("reel_v2.cuts.json", {"fuente": "toma.mov", "segmentos": [[0, 1]]})
        self.script = self.save("guion.json", SCRIPT)
        self.comments = self.save("comentarios.json", {"video_sha256": video_digest(self.video), "comments": []})
        self.reading = self.save("lectura.json", self.reading_of(SCRIPT))
        self.record = self.root / "registro.json"

    def save(self, name, data):
        path = self.root / name
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return path

    def reading_of(self, script, by="Lectora"):
        return {"first": {"by": by, "context": "clean", "medium": "script",
                          "version": reference.reading_version(script, reference.openings_of(script)),
                          "openings": openings_key([script["gancho"]]), "shown": ["G1"], "reactions": {"G1": REACTION}}}

    def pin(self, video=None, **given):
        return reference.pin(video or self.video, self.record, author="Autor", said=[SAID], **given)

    def pin_all(self):
        return self.pin(script=self.script, comments=self.comments, reading=self.reading)

    def states(self):
        return {role: state for role, (state, _) in reference.check(self.record).items()}

    def command(self, *arguments):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            code = reference.main([str(argument) for argument in arguments])
        return code, output.getvalue()

    def test_every_link_of_the_original_is_confirmed(self):
        self.pin_all()
        self.assertEqual({role: "pending" if role == "results" else "confirmed" for role in self.states()}, self.states())
        self.assertEqual(0, self.command("check", self.record)[0])

    def test_a_rebuilt_copy_is_never_the_original(self):
        self.pin_all()
        rebuilt = self.root / "reel_v2_copy.mp4"
        rebuilt.write_bytes(b"synthetic export rebuilt")
        code, output = self.command("compare", self.record, rebuilt)
        self.assertEqual(1, code)
        self.assertIn("reconstrucción", output)
        self.assertEqual(0, self.command("compare", self.record, video_digest(self.video))[0])

    def test_missing_material_is_named_and_not_inferred(self):
        self.raw.rename(self.root / "otra.mov")
        self.pin(script=self.script)
        code, output = self.command("check", self.record)
        self.assertEqual(1, code)
        for role in ("raw", "comments", "reading", "results"):
            self.assertEqual("pending", self.states()[role])
            self.assertIn(reference.CONTROLS[role][1], output)

    def test_the_piece_is_found_by_what_is_said(self):
        with self.assertRaisesRegex(reference.ReferenceProblem, "patente"):
            reference.pin(self.video, self.record, author="Autor", said=["la patente del auto"])
        with self.assertRaisesRegex(reference.ReferenceProblem, "--said"):
            reference.pin(self.video, self.record, author="Autor", said=[])
        self.assertFalse(self.record.exists())

    def test_a_reading_must_be_independent_complete_and_of_this_script(self):
        other = self.reading_of({"gancho": {"dice": "Otra apertura."}})
        partial = self.reading_of(SCRIPT)
        partial["first"]["reactions"]["G1"] = {**REACTION, "seconds": {"1": "Algo."}}
        for reading, reason in ((other, "otras aperturas"), (self.reading_of(SCRIPT, by="autor"), "no escribió"),
                                (partial, "incompleta"), ({}, "incompleta")):
            with self.subTest(reason=reason), self.assertRaisesRegex(reference.ReferenceProblem, reason):
                self.pin(script=self.script, reading=self.save("ajena.json", reading))
        with self.assertRaisesRegex(reference.ReferenceProblem, "--script"):
            self.pin(reading=self.reading)

    def test_only_a_blind_reading_of_the_complete_version_can_be_confirmed(self):
        changed = self.reading_of({**SCRIPT, "partes": [{"texto": "Otro desarrollo."}]})
        for fields in ({"version": changed["first"]["version"]}, {"medium": "video"},
                       {"context": "exposed", "saw": "Ya conocía el dictamen del autor."},
                       {"saw": "Ya conocía la respuesta."}):
            note = self.reading_of(SCRIPT)
            note["first"].update(fields)
            with self.subTest(fields=fields), self.assertRaises(reference.ReferenceProblem):
                self.pin(script=self.script, reading=self.save("otra.json", note))
        self.assertFalse(self.record.exists())

    def test_another_author_cannot_certify_the_original_author_as_a_reader(self):
        self.pin(script=self.script)
        before = self.record.read_bytes()
        self.save(self.reading, self.reading_of(SCRIPT, by="Autor"))
        with self.assertRaises(reference.ReferenceProblem):
            reference.pin(self.video, self.record, author="Otro", said=[SAID], reading=self.reading)
        self.assertEqual(before, self.record.read_bytes())

    def test_a_matching_digest_does_not_replace_the_second_reaction(self):
        script = {**SCRIPT, "ganchos_extra": [{"dice": "Otra pregunta."}]}
        self.save(self.script, script)
        note = self.reading_of(script)
        first = note["first"]
        first["openings"] = openings_key(reference.openings_of(script))
        first["shown"] = ["G2", "G1"]
        with self.assertRaises(reference.ReferenceProblem):
            self.pin(script=self.script, reading=self.save(self.reading, note))
        first["reactions"]["G2"] = REACTION
        first["shown"] = ["G1", "G1"]
        with self.assertRaises(reference.ReferenceProblem):
            self.pin(script=self.script, reading=self.save(self.reading, note))
        first["shown"] = ["G2", "G1"]
        self.pin(script=self.script, reading=self.save(self.reading, note))
        self.assertEqual("confirmed", self.states()["reading"])

    def test_recovery_checks_the_original_quote_before_confirming_dialogue(self):
        words = self.root / "reel_v2.words.json"
        moved = words.rename(self.root / "pending.json")
        reference.pin(self.video, self.record, author="Autor", said=["una frase ajena"])
        before = self.record.read_bytes()
        moved.rename(words)
        with self.assertRaisesRegex(reference.ReferenceProblem, "una frase ajena"):
            self.pin()
        self.assertEqual(before, self.record.read_bytes())
        self.assertEqual("pending", self.states()["words"])

    def test_a_changed_script_cannot_lend_its_reading_to_the_original(self):
        self.pin(script=self.script)
        before = self.record.read_bytes()
        changed = dict(SCRIPT, gancho={"dice": "Otra pregunta"})
        self.save(self.script, changed)
        with self.assertRaises(reference.ReferenceProblem):
            self.pin(reading=self.save(self.reading, self.reading_of(changed)))
        self.save(self.script, SCRIPT)
        self.assertEqual(before, self.record.read_bytes())
        self.assertEqual("pending", self.states()["reading"])

    def test_comments_require_the_same_cut(self):
        for data in ({"comments": []}, {"comments": [], "video_sha256": "a" * 64},
                     {"comments": "sin datos", "video_sha256": video_digest(self.video)}):
            with self.subTest(data=data), self.assertRaises(reference.ReferenceProblem):
                self.pin(comments=self.save("otro.json", data))
        self.assertFalse(self.record.exists())

    def test_metrics_must_be_observations(self):
        valid = dict(video_sha256=video_digest(self.video), date="2026-01-01", source="Panel de ejemplo")
        for change in ({}, {"views": 2, "date": "mañana"}, {"views": -1}, {"views": True},
                       {"views": 2, "source": "Estimación no observada"}):
            with self.subTest(change=change), self.assertRaises(reference.ReferenceProblem):
                self.pin(results=self.save("metricas.json", {**valid, **change}))
        self.assertFalse(self.record.exists())

    def test_results_need_this_export_and_a_source(self):
        digest = video_digest(self.video)
        for results in ({"source": "Estimación", "date": "2026-01-01"},
                        {"video_sha256": "0" * 64, "source": "Panel", "date": "2026-01-01"},
                        {"video_sha256": digest, "views": 10}):
            with self.subTest(results=results), self.assertRaises(reference.ReferenceProblem):
                self.pin(results=self.save("resultados.json", results))
        self.pin(results=self.save("resultados.json", {"video_sha256": digest, "source": "Panel de ejemplo", "date": "2026-01-01", "views": 0}))
        self.assertEqual("confirmed", self.states()["results"])

    def test_pinned_results_are_required_even_though_unpublished_results_are_optional(self):
        self.pin_all()
        self.assertEqual(0, self.command("check", self.record)[0])
        data = dict(video_sha256=video_digest(self.video), source="Panel de ejemplo", date="2026-01-01", views=3)
        path = self.save("medicion.json", data)
        self.pin(results=path)
        self.assertEqual(0, self.command("check", self.record)[0])
        self.save(path, dict(data, views=4))
        self.assertEqual(1, self.command("check", self.record)[0])
        path.rename(self.root / "otro.json")
        self.assertEqual(1, self.command("check", self.record)[0])
        self.save(path, data)
        self.assertEqual(0, self.command("check", self.record)[0])

    def test_recovery_keeps_the_work_and_fills_only_what_was_pending(self):
        self.pin(script=self.script)
        before = json.loads(self.record.read_text(encoding="utf-8"))
        self.pin(comments=self.comments, reading=self.reading)
        after = self.record.read_bytes()
        for role, entries in before["files"].items():
            self.assertEqual(entries, json.loads(after)["files"][role])
        self.pin_all()
        self.assertEqual(after, self.record.read_bytes())

    def test_nothing_pinned_is_replaced(self):
        self.pin_all()
        before = self.record.read_bytes()
        other = self.root / "reel_v3.mp4"
        other.write_bytes(b"another export")
        with self.assertRaisesRegex(reference.ReferenceProblem, "otro original"):
            self.pin(video=other)
        with self.assertRaisesRegex(reference.ReferenceProblem, "No se reemplaza"):
            self.pin(comments=self.save("nuevos.json", {"video_sha256": video_digest(self.video), "comments": [{"text": "Otro"}]}))
        self.assertEqual(before, self.record.read_bytes())

    def test_a_changed_or_moved_original_is_reported(self):
        self.pin_all()
        self.raw.write_bytes(b"edited take")
        self.script.rename(self.root / "guion-movido.json")
        self.assertEqual("changed", self.states()["raw"])
        self.assertEqual("lost", self.states()["script"])
        self.assertEqual(1, self.command("check", self.record)[0])


if __name__ == "__main__":
    unittest.main()
