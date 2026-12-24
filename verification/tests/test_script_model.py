"""Compare each abstract submission with the real editorial gate, without requiring Java for daily work."""
from itertools import product
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

from test_script_lint import VERIFICATION, check, refresh, reviewed

MODEL = VERIFICATION / "script_lint" / "model"
JAR = os.environ.get("TLA2TOOLS_JAR")
LEVELS = ("missing", "unlinked", "mismatch", "backed")


def accepts(levels, current):
    """Construct concrete, independent versions for a given tuple of abstract evidence."""
    packet = reviewed()
    openings = packet["openings"]
    reviews = packet["review"]["openings"]
    openings.append({"dice": "¿Qué dato necesitás del taller?"})
    reviews.append({**reviews[0], "trigger": "Qué dato", "clue": {"at": "G", "quote": "del taller"}})
    del openings[len(levels):]
    del reviews[len(levels):]
    refresh(packet)
    for index, level in enumerate(levels):
        if level == "missing":
            reviews[index] = None
        if level == "unlinked":
            reviews[index]["answer"] = "unknown"
        if level == "mismatch":
            reviews[index]["expects"] = "cause"
    if not current:
        packet["script"]["partes"][-1]["texto"] += " Miralo otra vez."
    return not check(packet)["errors"]


def expected_decisions():
    """The kit can create or replace with 1–3 openings, and append to reach 2 or 3."""
    for route in ("save", "replace", "hook"):
        for count in range(2 if route == "hook" else 1, 4):
            for levels in product(LEVELS, repeat=count):
                for current in (False, True):
                    yield (route, levels, current), current and all(level == "backed" for level in levels)


class ReviewGateTests(unittest.TestCase):
    def test_all_abstract_submissions_in_python(self):
        for (route, levels, current), allowed in expected_decisions():
            with self.subTest(route=route, levels=levels, current=current):
                self.assertEqual(accepts(levels, current), allowed)


@unittest.skipUnless(JAR, "La comprobación formal aparte necesita TLA2TOOLS_JAR y Java.")
class ModelCheckerTests(unittest.TestCase):
    def run_model(self, directory, *extra):
        return subprocess.run(["java", "-XX:+UseParallelGC", "-cp", str(Path(JAR).resolve()), "tlc2.TLC",
                               "-cleanup", "-noGenerateSpecTE", *extra, "review_gate.tla"], cwd=directory,
                              capture_output=True, text=True, encoding="utf-8", timeout=60)

    def test_every_reachable_write_and_refusal_agrees_with_python(self):
        with tempfile.TemporaryDirectory() as directory:
            for name in ("review_gate.tla", "review_gate.cfg"):
                shutil.copy(MODEL / name, directory)
            run = self.run_model(directory, "-dump", "states")
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            decisions = {}
            for state in Path(directory, "states.dump").read_text(encoding="utf-8").split("\n\n"):
                values = dict(re.findall(r"/\\ (\w+) = (.+)", state))
                if values.get("outcome") in ('"written"', '"refused"'):
                    levels = tuple(re.findall(r'"(\w+)"', values["evidence"]))
                    current = values["current"] == "TRUE"
                    key = (values["route"].strip('"'), levels, current)
                    self.assertNotIn(key, decisions)
                    decisions[key] = values["outcome"] == '"written"'
                    self.assertEqual(decisions[key], accepts(levels, current), key)
            self.assertEqual(decisions, dict(expected_decisions()))

    def test_tlc_catches_three_unsafe_alternatives(self):
        with tempfile.TemporaryDirectory() as directory:
            shutil.copy(MODEL / "review_gate.tla", directory)
            config = (MODEL / "review_gate.cfg").read_text(encoding="utf-8")
            for alternative, invariant in (("SkipHook", "NoStaleWrite"), ("IgnoreEdit", "NoStaleWrite"),
                                           ("OnlyFirst", "EveryOpening")):
                with self.subTest(alternative=alternative):
                    Path(directory, "negative.cfg").write_text(
                        f"{config}\nCONSTANT CanWrite <- {alternative}\n", encoding="utf-8")
                    run = self.run_model(directory, "-config", "negative.cfg")
                    self.assertNotEqual(run.returncode, 0)
                    self.assertIn(f"Invariant {invariant} is violated", run.stdout)
