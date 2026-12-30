"""Check the actual launchers, including a new reviewer added to only one client."""
from pathlib import Path
import shutil
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[2]
GUIDES = {"quality-reviewer": ".github/quality/reviewer.md", "revisor-guion": "skill-rules/revisor-guion.md",
          "revisor-reels": "skill-rules/revisor-reels.md", "revisor-realizacion": "skill-rules/revisor-reels.md"}


def _instructions(path):
    text = path.read_text(encoding="utf-8")
    return tomllib.loads(text)["developer_instructions"] if path.suffix == ".toml" else text.split("\n---\n", 1)[1]


def missing_rules(root):
    """What a reviewer of this copy would start without."""
    rules = [line for line in (root / "AGENTS.md").read_text(encoding="utf-8").splitlines() if line.startswith("Fijá tu dictamen")]
    if len(rules) != 1 or "contraprueba" not in rules[0]:
        return ["AGENTS.md"]
    entry = root / "CLAUDE.md"
    if not entry.is_file() or "@AGENTS.md" not in entry.read_text(encoding="utf-8").splitlines():
        return ["CLAUDE.md"]
    problems = []
    for folder, suffix in ((".codex/agents", ".toml"), (".claude/agents", ".md")):
        found = {path.stem.replace("_", "-"): path for path in (root / folder).glob(f"*{suffix}")}
        problems += [f"{folder}/{name}" for name in set(found) ^ set(GUIDES)]
        for name in set(found) & set(GUIDES):
            prompt = _instructions(found[name])
            if GUIDES[name] not in prompt or rules[0] not in prompt.splitlines() or not (root / GUIDES[name]).is_file():
                problems.append(f"{folder}/{name}")
    return problems


class ReviewerContractTests(unittest.TestCase):
    def test_reviewers_load_the_same_independent_rule_in_both_clients(self):
        self.assertEqual(missing_rules(ROOT), [])

    def test_a_launcher_that_loses_the_rule_or_its_guide_is_noticed(self):
        with tempfile.TemporaryDirectory() as folder:
            copy = Path(folder)
            for name in (".codex/agents", ".claude/agents"):
                shutil.copytree(ROOT / name, copy / name)
            for name in ("AGENTS.md", "CLAUDE.md", *set(GUIDES.values())):
                (copy / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(ROOT / name, copy / name)
            self.assertEqual(missing_rules(copy), [])
            entry = copy / "CLAUDE.md"
            entry.write_text("Solo contexto", encoding="utf-8")
            self.assertEqual(missing_rules(copy), ["CLAUDE.md"])
            shutil.copy(ROOT / "CLAUDE.md", entry)
            launchers = sorted([*copy.glob(".codex/agents/*.toml"), *copy.glob(".claude/agents/*.md")])
            self.assertEqual(len(launchers), 2 * len(GUIDES))
            for path in launchers:
                original, role = path.read_text(encoding="utf-8"), path.stem.replace("_", "-")
                for lost in ("Fijá tu dictamen", GUIDES[role]):
                    with self.subTest(launcher=path.name, lost=lost):
                        path.write_text(original.replace(lost, "Leé"), encoding="utf-8")
                        self.assertEqual(missing_rules(copy), [f"{path.parent.relative_to(copy).as_posix()}/{role}"])
                        path.write_text(original, encoding="utf-8")
            extra = copy / ".claude/agents/revisor-musica.md"
            extra.write_text("---\nname: revisor-musica\n---\nEscuchá la música.", encoding="utf-8")
            self.assertEqual(missing_rules(copy), [".claude/agents/revisor-musica"])


if __name__ == "__main__":
    unittest.main()
