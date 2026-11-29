"""Deja importables los módulos que la transcripción comparte con el resto del repo y con el kit.

- `verification/`: el análisis de voz (`voice_analysis.py`), los umbrales y la salida en la terminal (`terminal_report.py`), para
  que el transcriptor y el verificador midan la voz con el mismo criterio.
- Las herramientas del kit (`~/editar-con-ia/herramientas`): `ff.py`, que sabe dónde está el modelo y ffmpeg.
"""
import os
import sys

TRANSCRIPTION_FOLDER = os.path.dirname(os.path.abspath(__file__))
REPO_FOLDER = os.path.dirname(TRANSCRIPTION_FOLDER)
VERIFICATION_FOLDER = os.path.join(REPO_FOLDER, "verification")

for _folder in (TRANSCRIPTION_FOLDER, VERIFICATION_FOLDER):
    if _folder not in sys.path:
        sys.path.insert(0, _folder)

from thresholds import KIT_FOLDER  # noqa: E402

KIT_TOOLS_FOLDER = os.path.join(KIT_FOLDER, "herramientas")
if KIT_TOOLS_FOLDER not in sys.path:
    sys.path.append(KIT_TOOLS_FOLDER)   # al final: un módulo del repo nunca queda tapado por uno del kit
