"""Tests of the content limits research: python skill-rules/estudios/content-limits/tests/test_content_limits.py"""
import copy
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("content_limits", ROOT / "build.py")
build = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(build)


class ContentLimitsTest(unittest.TestCase):
    def setUp(self):
        self.research = build.load_research()

    def test_saved_research_is_valid_and_page_is_current(self):
        self.assertEqual(build.validate(self.research), [])
        with open(build.PAGE_PATH, encoding="utf-8") as page_file:
            self.assertEqual(page_file.read(), build.render(self.research),
                             "ERROR: index.html quedó viejo. POR QUÉ: se lee la página, no el JSON. "
                             "CÓMO: python skill-rules/estudios/content-limits/build.py")

    def test_every_source_link_reaches_the_page(self):
        page = build.render(self.research)
        for source in self.research["sources"]:
            self.assertIn(build.escape(source["url"]), page)

    def test_invalid_sources_are_reported(self):
        cases = {
            "url repetida": lambda sources: sources.append(copy.deepcopy(sources[0])),
            "sin https": lambda sources: sources[0].update(url="javascript:alert(1)"),
            "tema inexistente": lambda sources: sources[0]["claims"][0].update(topic="nope"),
            "tipo inexistente": lambda sources: sources[0].update(kind="nope"),
            "fecha inválida": lambda sources: sources[0].update(checked="21/12/2026"),
            "publicación inválida": lambda sources: sources[0].update(published="junio 2026"),
            "sin afirmaciones": lambda sources: sources[0].update(claims=[]),
        }
        for name, break_sources in cases.items():
            with self.subTest(name):
                broken = copy.deepcopy(self.research)
                break_sources(broken["sources"])
                self.assertTrue(build.validate(broken))

    def test_text_from_sources_is_escaped(self):
        research = copy.deepcopy(self.research)
        research["sources"][0]["claims"][0]["text"] = "<script>x</script>"
        self.assertNotIn("<script>x</script>", build.render(research))


if __name__ == "__main__":
    unittest.main()
