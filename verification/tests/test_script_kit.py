"""Opt-in acceptance test of the real two-repository contract on an isolated HTTP service."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

PROJECT = Path(__file__).resolve().parents[2]
EXAMPLE = PROJECT / "skill-rules/estudios/hook-example.json"
FIRST_DRAFT = EXAMPLE.with_name("first-draft.json")
KIT = os.environ.get("EKIA_TEST_KIT")


@unittest.skipUnless(KIT, "Definí EKIA_TEST_KIT para comprobar el contrato con el kit.")
class KitTests(unittest.TestCase):
    def test_both_repositories_read_the_same_amounts(self):
        """The kit warns while drafting and Slate decides. A figure cannot exist for only one of them."""
        texts = ("Ahorra 30 minutos, treinta minutos o media hora.", "De nueve a cinco, y la foto es de las 23.", "Vi un auto A3.",
                 "Entre 10 y 15 ventas por $ 1.500 o el 20 por ciento.", "Un día te llega. Lo hacés en un día y medio.")
        read = ("import json, sys; sys.path.insert(0, sys.argv[1])\n"
                "from {package}.quantities import amounts, hours_between, hours_outside, stated, supported\n"
                "print(json.dumps([[repr(amounts(text)), hours_between(text), hours_outside(text, [(540, 1020)]), "
                "sorted(map(str, stated(text))), sorted(map(str, supported(text)))] for text in json.loads(sys.argv[2])]))")
        ours, kits = (json.loads(subprocess.run(
            [sys.executable, "-B", "-c", read.format(package=package), str(folder), json.dumps(texts)],
            check=True, capture_output=True, text=True, encoding="utf-8").stdout)
            for package, folder in (("script_lint", PROJECT / "verification"),
                                    ("editorial", Path(KIT).expanduser().resolve() / "tools")))
        self.assertEqual(ours, kits)

    def test_the_guide_works_with_the_real_cli_and_a_changed_opening_is_refused_before_writing(self):
        tools = Path(KIT).expanduser().resolve() / "tools"
        sys.path.insert(0, str(tools / "tests"))
        from test_preproduction_recording_command import FakeReloop

        boundary = FakeReloop({"id": "20261224-090000"}, pace={"valor": 2.58})
        self.addCleanup(boundary.stop)
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, ".instalado").write_text(f"kit={PROJECT}\n", encoding="utf-8")
            review = EXAMPLE.with_suffix(".review.json")
            evidence = json.loads(review.read_text(encoding="utf-8"))

            def command(*options, script="preproduction.py"):
                return subprocess.run(
                    [sys.executable, str(tools / script), *options],
                    env={**os.environ, "EKIA_HOME": folder, "RELOOP_URL": boundary.url, "PYTHONIOENCODING": "utf-8"},
                    cwd=folder, text=True, encoding="utf-8", capture_output=True, timeout=20)

            def save(path, *options):
                return command("save", str(path), *options)

            # The service lacks a catalog. Report the failed read without inventing results.
            results = command("learnings", "--profile", "guido")
            self.assertEqual(results.returncode, 1, results.stdout + results.stderr)
            self.assertIn(("GET", "/api/production/catalog", None), boundary.requests)
            upload = command("upload", "--script-id", boundary.script["id"], "reel.mp4", "--title", "Ejemplo",
                             script="reloop.py")
            self.assertEqual(upload.returncode, 1, upload.stdout + upload.stderr)
            self.assertIn("reel.mp4", upload.stderr)

            refused = save(EXAMPLE)
            self.assertEqual(refused.returncode, 1)
            self.assertIn("review.missing", refused.stderr)
            preview = save(EXAMPLE, "--review", str(review), "--check")
            self.assertEqual(preview.returncode, 0, preview.stderr + preview.stdout)
            report = json.loads(preview.stdout)
            self.assertEqual(report["fingerprint"], evidence["fingerprint"])
            self.assertEqual([row["answerAt"] for row in report["variants"]], ["B3", "B2", "B2"])
            self.assertEqual([choice["id"] for choice in report["patterns"]], [11, 3, 8])
            self.assertEqual(report["comparedPairs"], ["G1/G2", "G1/G3", "G2/G3"])
            self.assertNotIn(evidence["discardedPatterns"][0]["reason"], preview.stdout)

            missing_purpose = Path(folder, "missing-purpose.json")
            missing_purpose.write_text(json.dumps({key: value for key, value in evidence.items() if key != "purpose"}),
                                       encoding="utf-8")
            incomplete = save(EXAMPLE, "--review", str(missing_purpose))
            self.assertEqual(incomplete.returncode, 1)
            self.assertIn("purpose.change", incomplete.stderr)
            self.assertFalse([entry for entry in boundary.requests if entry[0] != "GET"])

            marked = json.loads(EXAMPLE.read_text(encoding="utf-8"))
            marked["profile"] = "guido"
            marked["titulo"] = "Qué responder cuando te piden precio por WhatsApp"
            marked["descripcion"] = "Yo reviso la ficha."
            marked["ganchos_extra"][0]["dice"] = "¿Cómo cotizás una flota?"
            off_topic = Path(folder, "off-topic.json")
            off_topic.write_text(json.dumps(marked), encoding="utf-8")
            first_pass = save(off_topic, "--check")
            self.assertEqual(first_pass.returncode, 1, first_pass.stderr + first_pass.stdout)
            errors = json.loads(first_pass.stdout)["errors"]
            for issue in ("titulo profile.role", "D profile.voice", "G2 profile.niche"):
                self.assertTrue(any(issue in error for error in errors), errors)
            self.assertFalse([entry for entry in boundary.requests if entry[0] != "GET"])

            changed = json.loads(EXAMPLE.read_text(encoding="utf-8"))
            changed["ganchos_extra"][1]["placa"] = "Otra apertura"
            modified = Path(folder, "changed.json")
            modified.write_text(json.dumps(changed), encoding="utf-8")
            stale = save(modified, "--review", str(review))
            self.assertEqual(stale.returncode, 1)
            self.assertIn("review.stale", stale.stderr)
            self.assertFalse([entry for entry in boundary.requests if entry[0] != "GET"])

            unread = json.loads(EXAMPLE.read_text(encoding="utf-8"))
            unread.pop("estado")
            without_status = Path(folder, "without-status.json")
            without_status.write_text(json.dumps(unread), encoding="utf-8")
            ready = save(without_status, "--review", str(review))
            self.assertEqual(ready.returncode, 1)
            self.assertIn("critique.missing", ready.stderr)
            self.assertFalse([entry for entry in boundary.requests if entry[0] != "GET"])

            saved = save(EXAMPLE, "--review", str(review))
            self.assertEqual(saved.returncode, 0, saved.stderr)
            write, = [entry for entry in boundary.requests if entry[0] != "GET"]
            self.assertEqual(write[0], "PUT")
            self.assertNotIn("review", write[2])
            self.assertNotIn("audience", write[2])
            self.assertNotIn(evidence["viewer"], str(write[2]))
            self.assertNotIn(evidence["purpose"]["change"], str(write[2]))
            self.assertNotIn(evidence["openings"][0]["pattern"]["fit"], str(write[2]))
            self.assertEqual(len(write[2]["variantes"]), 2)

            # Reopen a stored copy without the last variant. The final hook alone cannot vouch for G1 or G2.
            previous, extra = write[2]["variantes"]
            boundary.script.update(write[2], variantes=[previous], editado=42)
            hook = ["hook", boundary.script["id"], "--says", extra["dice"], "--angle", extra["angulo"]]
            preview = command(*hook, "--check", "--review", str(review))
            self.assertEqual(preview.returncode, 1, preview.stdout + preview.stderr)
            report = json.loads(preview.stdout)
            self.assertIn("review.stale", str(report["errors"]))
            updated = Path(folder, "hook.review.json")
            evidence["fingerprint"] = report["fingerprint"]
            first = evidence["openings"][0]
            evidence["openings"][0] = None
            updated.write_text(json.dumps(evidence), encoding="utf-8")
            refused = command(*hook, "--review", str(updated))
            self.assertEqual(refused.returncode, 1)
            self.assertIn("G1 review.missing", refused.stderr)
            self.assertEqual([entry for entry in boundary.requests if entry[0] != "GET"], [write])

            evidence["openings"][0] = first
            third = evidence["openings"][2]["pattern"]
            motive = third["motive"]
            third["motive"] = first["pattern"]["motive"]
            updated.write_text(json.dumps(evidence), encoding="utf-8")
            repeated = command(*hook, "--review", str(updated))
            self.assertEqual(repeated.returncode, 1)
            self.assertIn("G1/G3 variety.motive", repeated.stderr)
            self.assertEqual([entry for entry in boundary.requests if entry[0] != "GET"], [write])
            third["motive"] = motive
            updated.write_text(json.dumps(evidence), encoding="utf-8")
            appended = command(*hook, "--review", str(updated))
            self.assertEqual(appended.returncode, 0, appended.stderr)
            edit, = [entry[2] for entry in boundary.requests if entry[0] == "POST"]
            self.assertEqual(set(edit), {"editado_base", "variantes", "readingBasis"})
            self.assertEqual(set(edit["readingBasis"]), {"audience", "references"})
            self.assertNotIn(evidence["viewer"], str(edit["readingBasis"]))
            self.assertEqual(edit["editado_base"], 42)
            self.assertEqual(edit["variantes"][0], previous)
            self.assertEqual(edit["variantes"][1]["dice"], extra["dice"])

            # In a batch each script needs its own review. The one next to it does not count.
            other = json.loads(EXAMPLE.read_text(encoding="utf-8"))
            other["titulo"] = "Otra pieza"
            Path(folder, "other.json").write_text(json.dumps(other), encoding="utf-8")
            batch = Path(folder, "batch.json")
            batch.write_text(json.dumps([{"script": str(EXAMPLE), "review": str(review)}, {"script": "other.json"}]),
                             encoding="utf-8")
            checked = command("batch", str(batch), "--check")
            self.assertEqual(checked.returncode, 1, checked.stderr)
            report = json.loads(checked.stdout)
            self.assertEqual(report["observed"], ["other.json"])
            self.assertEqual(report["pieces"][0]["fingerprint"], json.loads(review.read_text(encoding="utf-8"))["fingerprint"])
            self.assertIn("review.missing", str(report["pieces"][1]["errors"]))

    def test_the_first_draft_is_saved_reopened_and_rewritten_without_inheriting_approval(self):
        tools = Path(KIT).expanduser().resolve() / "tools"
        sys.path.insert(0, str(tools / "tests"))
        from test_preproduction_recording_command import FakeReloop

        boundary = FakeReloop({"id": "20261224-090000"}, pace={"valor": 2.58})
        self.addCleanup(boundary.stop)
        draft = json.loads(FIRST_DRAFT.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, ".instalado").write_text(f"kit={PROJECT}\n", encoding="utf-8")

            def save(script, *options):
                path = Path(folder, "script.json")
                path.write_text(json.dumps(script), encoding="utf-8")
                return subprocess.run(
                    [sys.executable, str(tools / "preproduction.py"), "save", str(path),
                     "--review", str(FIRST_DRAFT.with_suffix(".review.json")), *options],
                    env={**os.environ, "EKIA_HOME": folder, "RELOOP_URL": boundary.url, "PYTHONIOENCODING": "utf-8"},
                    cwd=folder, text=True, encoding="utf-8", capture_output=True, timeout=20)

            saved = save(draft)
            self.assertEqual(saved.returncode, 0, saved.stderr)
            stored, = [entry[2] for entry in boundary.requests if entry[0] == "PUT"]
            spoken = [line["texto"] for line in stored["partes"]]
            self.assertEqual(spoken, [line["texto"] for line in draft["lineas"]])
            self.assertNotIn("Te sacó una palabra", str([line["tomas"] for line in stored["partes"]]))
            self.assertEqual(len(stored["variantes"]), 2)

            for change in ({"titulo": "Otra versión"}, {"profile": "otra-marca"}, {"estado": "por grabar"}):
                with self.subTest(change=change):
                    refused = save({**draft, **change})
                    self.assertEqual(refused.returncode, 1, refused.stdout)
            self.assertEqual(len([entry for entry in boundary.requests if entry[0] != "GET"]), 1)
