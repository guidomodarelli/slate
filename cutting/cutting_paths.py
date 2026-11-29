"""Deja importables los módulos que el corte comparte con el resto del repo y con el kit.

- `transcription/`: las palabras del crudo, las máscaras de voz y lo común de los comandos (`cli_common.py`).
- `verification/` (lo suma `transcription/repo_paths.py`): el análisis de voz, los umbrales, el chequeo de cortes y la
  salida en la terminal, para que el corte y el verificador midan la voz con el mismo criterio.
- Las herramientas del kit (`~/editar-con-ia/herramientas`), al final: `ff.py`, que sabe dónde está ffmpeg.
"""
import os
import sys

CUTTING_FOLDER = os.path.dirname(os.path.abspath(__file__))
REPO_FOLDER = os.path.dirname(CUTTING_FOLDER)
TRANSCRIPTION_FOLDER = os.path.join(REPO_FOLDER, "transcription")

for _folder in (CUTTING_FOLDER, TRANSCRIPTION_FOLDER):
    if _folder not in sys.path:
        sys.path.insert(0, _folder)

import repo_paths  # noqa: E402,F401  (suma verification/ y las herramientas del kit)
