"""Private, optional comparisons in the script report. All observations are synthetic."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import unittest

from test_script_critique import critiqued
from test_script_lint import check
import script_report


class CalibrationTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        packet = critiqued()
        result = check(packet)
        self.review = self.save("review", packet["review"])
        self.checked = self.save("check", result)
        self.case = dict(fingerprint=result["fingerprint"], opening="G2", account="taller", cut="v2", synthetic=True)
        self.data = dict(case=self.case, critique=result["reading"]["critique"],
                         predictedAt="2026-11-01", conditions="Teléfono con sonido.",
                         participants=[], platform=None, contrast="Tal vez se detuvieron a releer el papel.",
                         experiment="Dejar un segundo más el papel y pedir que expliquen qué prueba.")
        self.window = dict(network="Red", publishedAt="2026-11-02", start="2026-11-02", end="2026-11-03")
        self.metrics = dict(case=self.case.copy(), window=self.window.copy(), capturedAt="2026-11-04",
                            source="export", views=100, averageSeconds=17, initialRetention=0)
        self.data["window"] = self.window

    def save(self, kind, value):
        path = self.root / f"v2.{kind}.json"
        path.write_text(json.dumps(value), encoding="utf-8")
        return path

    def report(self):
        self.save("calibration", self.data)
        with redirect_stdout(StringIO()) as output:
            self.assertEqual(script_report.main([str(self.review)]), 0)
        return output.getvalue()

    def test_the_report_requires_the_current_rubric(self):
        result = json.loads(self.checked.read_text())
        for rubric in (None, "b" * 16):
            if rubric is None:
                del result["reading"]["rubric"]
            else:
                result["reading"]["rubric"] = rubric
            self.save("check", result)
            with self.subTest(rubric=rubric), self.assertRaisesRegex(script_report.ReportError, "rúbrica"):
                script_report.load(self.review)

    def test_a_matching_digest_does_not_replace_the_transfer_test(self):
        review = json.loads(self.review.read_text(encoding="utf-8"))
        del review["critique"]["transfer"]
        result = json.loads(self.checked.read_text(encoding="utf-8"))
        result["reading"]["critique"] = script_report.critique_key(review["critique"])
        self.save("review", review)
        self.save("check", result)
        with self.assertRaisesRegex(script_report.ReportError, "transfer"):
            script_report.load(self.review)

    def test_partial_then_complete_is_repeatable_and_preserves_the_decision(self):
        previous = script_report.load(self.review)
        originals = self.review.read_bytes(), self.checked.read_bytes()
        self.data["platform"] = self.metrics
        complete = self.report()
        self.assertIn("SINTÉTICO", complete)
        self.assertIn("taller · v2 · G2", complete)
        self.assertIn("17,2 s estimados", complete)
        self.assertIn("Retención a los 3 s · 0 %", complete)
        self.assertIn("Sin participantes", complete)
        self.assertIn(self.data["experiment"], complete)
        del self.metrics["initialRetention"]
        partial = self.report()
        self.assertIn("Retención a los 3 s pendiente", partial)
        self.assertIn("17 s de promedio", partial)
        self.assertNotIn("17 %", partial)
        self.metrics["initialRetention"] = 0
        self.assertEqual(self.report(), complete)
        self.assertEqual(originals, (self.review.read_bytes(), self.checked.read_bytes()))
        self.assertEqual(script_report.load(self.review)["decision"], previous["decision"])

    def response(self, group="target", mode="free"):
        return dict(code="p1", source="participant", authorized=True, group=group, mode=mode,
                    case=self.case.copy(), date="2026-11-02", conditions="En el teléfono, con sonido.",
                    understood="Recuerda el sello.", expects="Ver la fecha.", transfer="No puede explicar la acción.")

    def test_disagreement_keeps_the_two_audiences_and_separate_exposures(self):
        self.data["platform"] = self.metrics
        self.data["participants"] = [dict(self.response(), continued=True, stop="Al final.", replay=True),
                                     dict(self.response("outside"), code="p2", continued=False,
                                          transfer="Puede aplicar la comparación."),
                                     self.response(mode="informed"),
                                     dict(self.response(mode="interrupted"), code="p3"),
                                     dict(self.response(mode="forced"), code="p4")]
        text = self.report()
        for phrase in ("público buscado · libre · 1", "otro público · libre · 1", "con pausas", "interrumpida",
                       "obligatoria", "No puede explicar", "Puede aplicar", "17 s de promedio", self.data["contrast"]):
            self.assertIn(phrase, text)
        self.assertEqual(text.count("Quiso seguir"), 2)
        self.assertNotIn("p1", text)

    def reject(self):
        self.save("calibration", self.data)
        with self.assertRaises(script_report.ReportError):
            script_report.load(self.review)

    def test_no_agents_duplicates_or_forced_interest(self):
        for change in [dict(source="agent"), dict(authorized=1), dict(mode="forced", continued=True),
                       dict(mode="interrupted", continued=False), dict(date="2026-10-31"), dict(case={})]:
            with self.subTest(change=change):
                self.data["participants"] = [dict(self.response(), **change)]
                self.reject()
        self.data["participants"] = [self.response(), self.response(mode="forced")]
        self.reject()

    def test_wrong_version_window_or_impossible_numbers_are_not_observations(self):
        for field in self.case:
            with self.subTest(field=field):
                self.data["platform"] = dict(self.metrics, case={**self.case, field: "otra"})
                self.reject()
        for change in [dict(window=dict(self.window, end="2026-11-04")), dict(initialRetention=True),
                       dict(initialRetention=101), dict(averageSeconds=float("nan")), dict(capturedAt="2026-11-01")]:
            with self.subTest(change=change):
                self.data["platform"] = dict(self.metrics, **change)
                self.reject()
        self.data["platform"] = None
        self.data["critique"] = "otra"
        self.reject()

    def test_no_cut_no_people_no_platform_and_no_upgrade(self):
        self.case["cut"] = None
        self.data["window"] = None
        self.case["synthetic"] = False
        text = self.report()
        self.assertIn("Sin publicación", text)
        self.assertIn("Retención a los 3 s pendiente", text)
        self.assertIn("Sin participantes", text)
        self.assertNotIn("SINTÉTICO", text)
        self.assertNotIn(self.data["contrast"], text)

    def test_keep_original_and_never_merge_earlier_evidence_into_another_round(self):
        self.data["participants"] = [dict(self.response(), continued=True, transfer="Distingue los dos sellos.")]
        self.data["contrast"] = "Posible falso positivo. El lector temió una demora y la persona siguió."
        self.data["experiment"] = "Conservar el original y repetir la prueba libre con otra persona."
        self.report()
        calibrated = script_report.load(self.review)
        other = dict(calibrated, name="otra", calibration=None)
        text = script_report.write([other, calibrated])
        self.assertIs(script_report.prevailing([other, calibrated]), other)
        self.assertEqual(text.count(self.data["contrast"]), 1)
        self.assertIn(self.data["experiment"], text)
        self.assertIn("Calibración de v2", text)
        self.assertNotIn("Calibración de otra", text)

    def test_measured_drop_does_not_prove_the_reason(self):
        packet = critiqued()
        packet["review"]["critique"]["risk"].update(basis="measured", source="Curva del segundo cuatro.")
        self.save("review", packet["review"])
        self.save("check", check(packet))
        text = script_report.write([script_report.load(self.review)])
        self.assertIn("Curva del segundo cuatro.", text)
        self.assertIn("Explicación por comprobar", text)
        self.assertNotIn("Dato medido", text)

    def test_first_viewing_cannot_follow_an_informed_one_regardless_of_row_order(self):
        self.data["participants"] = [dict(self.response(), continued=True, conditions="Primera pasada libre."),
                                     dict(self.response(mode="informed"), conditions="Segunda pasada con pausas.")]
        first, later = self.data["participants"]
        for mode in ("informed", "comparison"):
            later["mode"] = mode
            for rows in ([first, later], [later, first]):
                with self.subTest(mode=mode, order=rows[0]["mode"]):
                    self.data["participants"] = rows
                    first["date"] = "2026-11-03"
                    self.reject()
                    first["date"] = "2026-11-02"
                    self.assertEqual(self.report().count("Quiso seguir"), 1)
                    first["date"] = "2026-11-01"
                    self.assertEqual(self.report().count("Quiso seguir"), 1)
