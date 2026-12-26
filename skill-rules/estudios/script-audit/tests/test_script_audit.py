"""Verify the published report and the evidence a reader can inspect offline."""
from collections import Counter
from html.parser import HTMLParser
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("script_audit", ROOT / "build.py")
builder = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(builder)


class Report(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows = []
        self.sources = Counter()
        self.links = []
        self.row = None

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "details" and "data-kind" in attributes:
            self.row = attributes["id"]
            self.rows.append(self.row)
        if tag == "a":
            self.links.append(attributes)
            if self.row:
                self.sources[self.row] += 1

    def handle_endtag(self, tag):
        if tag == "details":
            self.row = None


class AuditTests(unittest.TestCase):
    def test_published_report_is_current(self):
        self.assertEqual((ROOT / "index.html").read_text(encoding="utf-8"), builder.render(),
                         "Regenerá el informe con python skill-rules/estudios/script-audit/build.py.")

    def test_every_finding_has_its_sources_on_the_audited_revisions(self):
        report = Report()
        report.feed(builder.render())
        self.assertEqual(len(report.rows), 41)
        self.assertEqual(len(set(report.rows)), len(report.rows))
        for row in report.rows:
            self.assertGreaterEqual(report.sources[row], 2, row)
        for link in report.links:
            self.assertRegex(link["href"], r"^https://github\.com/guidomodarelli/(slate|ekia)/blob/[a-f0-9]{40}/.+#L[0-9]+")
            self.assertEqual(link["target"], "_blank")
            self.assertIn("noopener", link["rel"].split())
            self.assertIn("noreferrer", link["rel"].split())


if __name__ == "__main__":
    unittest.main()
