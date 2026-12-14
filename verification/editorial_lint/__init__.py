"""Editorial linter for kinetic-style reels: fails when the video is poor even if it passes the technical checks.

Each rule (rules/) measures something from <reel>.layout.json, <reel>.sound.json or the video, has a stable id
("family.name"), a severity, a threshold in constants.py and a message saying what is missing, in which seconds and how
to fix it with the engine. The guide for another AI is in README.md. It runs with verification/lint_reel.py and also
inside verify_reel.py and the upload hook.
"""
from .model import REGISTRY, Finding  # noqa: F401
from .runner import CHECK_NAME, as_check_results, check_editorial_lint, lint_reel  # noqa: F401
