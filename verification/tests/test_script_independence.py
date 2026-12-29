"""Check the actual launchers, including a new reviewer added to only one client."""
from pathlib import Path
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[2]


class ReviewerContractTests(unittest.TestCase):
    def test_reviewers_load_the_same_independent_rule_in_both_clients(self):
        codex = {p.stem.replace("_", "-"): p for p in (ROOT / ".codex/agents").glob("*.toml")}
        claude = {p.stem: p for p in (ROOT / ".claude/agents").glob("*.md")}
        expected = {"quality-reviewer", "revisor-guion", "revisor-reels", "revisor-realizacion"}
        self.assertEqual(set(codex), expected)
        self.assertEqual(set(claude), expected)
        policy = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
        rules = [line for line in policy.splitlines() if line.startswith("Fijá tu dictamen")]
        self.assertEqual(len(rules), 1)
        self.assertIn("contraprueba", rules[0])
        for name in sorted(expected):
            with self.subTest(role=name):
                guide = (".github/quality/reviewer.md" if name == "quality-reviewer" else
                         "skill-rules/revisor-guion.md" if name == "revisor-guion" else "skill-rules/revisor-reels.md")
                self.assertTrue((ROOT / guide).is_file())
                instructions = tomllib.loads(codex[name].read_text(encoding="utf-8"))["developer_instructions"]
                body = claude[name].read_text(encoding="utf-8").split("\n---\n", 1)[1]
                for prompt in (instructions, body):
                    self.assertIn(guide, prompt)
                    self.assertIn(rules[0], prompt.splitlines())
