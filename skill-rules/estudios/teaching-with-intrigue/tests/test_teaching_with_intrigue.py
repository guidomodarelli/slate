"""Tests of the study: python skill-rules/estudios/teaching-with-intrigue/tests/test_teaching_with_intrigue.py"""
import copy
import importlib.util
import re
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("teaching_with_intrigue", ROOT / "build.py")
build = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(build)


class TeachingWithIntrigueTest(unittest.TestCase):
    def setUp(self):
        self.study = build.load_study()
        self.report = build.load_report()

    def test_saved_study_is_valid_and_page_is_current(self):
        self.assertEqual(build.validate(self.study, self.report), [])
        with open(build.PAGE_PATH, encoding="utf-8") as page_file:
            self.assertTrue(page_file.read() == build.render(self.study, self.report),
                            "ERROR: index.html quedó viejo. POR QUÉ: Guido lee la página, no el Markdown ni el JSON. "
                            "CÓMO: python skill-rules/estudios/teaching-with-intrigue/build.py")

    def test_every_source_video_and_answer_reaches_the_page(self):
        page = build.render(self.study, self.report)
        expected = [f'<a href="{build.escape(source["url"])}">' for source in self.study["sources"]]
        expected += [f'shorts/{video["id"]}"' for channel in self.study["channels"] for video in channel["videos"]]
        expected += [build.render_inline(answer["answer"], {}) for answer in self.study["questions"]]
        self.assertEqual([content for content in expected if content not in page], [])

    def test_page_has_no_leftover_marks_and_its_menu_leads_somewhere(self):
        page = build.render(self.study, self.report)
        body = page.split("</style>")[1]
        self.assertIsNone(re.search(r"\{\{|@@|:::|\]\[|\[\[|\*\*|\{#", body))
        for anchor in re.findall(r'href="#([\w-]+)"', page):
            self.assertIn(f'id="{anchor}"', page)

    def test_problems_are_reported_with_the_place_to_fix(self):
        def first_video(study):
            return study["channels"][0]["videos"][0]

        cases = {
            "fuente repetida": lambda study: study["sources"].append(copy.deepcopy(study["sources"][0])),
            "fuente sin https": lambda study: study["sources"][0].update(url="javascript:alert(1)"),
            "fuente sin lectura": lambda study: study["sources"][0].update(reading=""),
            "respuesta sin sección": lambda study: study["questions"][0].update(section="nope"),
            "video repetido": lambda study: study["channels"][1]["videos"].append(copy.deepcopy(first_video(study))),
            "rendimiento inexistente": lambda study: first_video(study).update(performance="nope"),
            "fecha inválida": lambda study: first_video(study).update(published="23/12/2026"),
            "pregunta que cierra antes de abrir": lambda study: study["timelines"][0]["questions"][0].update(closes=0),
        }
        for name, break_study in cases.items():
            with self.subTest(name):
                broken = copy.deepcopy(self.study)
                break_study(broken)
                self.assertTrue(build.validate(broken, self.report))

    def test_report_marks_that_lead_nowhere_are_reported(self):
        for name, extra in {"cita sin fuente": "Un dato [de nadie][nope].", "tabla inexistente": "@@nope",
                            "etiqueta sin nivel": "Un dato. [[Z · media]]"}.items():
            with self.subTest(name):
                self.assertTrue(build.validate(self.study, self.report + "\n" + extra + "\n"))

    def test_unmeasured_videos_are_left_out_and_measured_zeros_count(self):
        figures = build.cut_figures(self.study)
        self.assertEqual((figures["high"], figures["low"]), ((17, 8.8), (18, 5.45)))
        self.assertEqual((figures["missing"], figures["more"], figures["less"]), (4, 4, 5))
        as_zero = copy.deepcopy(self.study)
        for channel in as_zero["channels"]:
            for video in channel["videos"]:
                video["cuts_per_minute"] = video["cuts_per_minute"] or 0
        self.assertEqual((build.cut_figures(as_zero)["high"], build.cut_figures(as_zero)["low"]), ((19, 4.2), (20, 4.75)))
        self.assertTrue(any("cortes" in problem for problem in build.validate(as_zero, self.report)))
        self.assertTrue(any("cortes" in problem for problem in
                            build.validate(self.study, self.report.replace("8,8 cortes", "4,2 cortes"))))

    def test_text_from_the_data_is_escaped(self):
        study = copy.deepcopy(self.study)
        study["channels"][0]["videos"][0]["first_frame"] = "<script>x</script>"
        study["sources"][0]["supports"] = "<script>x</script>"
        study["timelines"][0]["questions"][0]["text"] = '"><script>x</script>'
        self.assertNotIn("<script>x</script>", build.render(study, self.report))


if __name__ == "__main__":
    unittest.main()
