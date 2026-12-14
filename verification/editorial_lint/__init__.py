"""Linter editorial de reels del estilo kinetic: falla cuando el video está pobre aunque pase los controles técnicos.

Cada regla (rules/) mide algo del <reel>.layout.json, el <reel>.sound.json o el video, tiene un id estable
(«familia.nombre»), una severidad, un umbral en constants.py y un mensaje que dice qué falta, en qué segundos y cómo se
arregla con el motor. La guía para otra IA está en README.md. Se corre con verification/lint_reel.py y también dentro de
verify_reel.py y del hook de subida.
"""
from .model import REGISTRY, Finding  # noqa: F401
from .runner import CHECK_NAME, as_check_results, check_editorial_lint, lint_reel  # noqa: F401
