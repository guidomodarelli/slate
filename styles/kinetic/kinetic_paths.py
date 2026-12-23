"""Deja importables, desde el motor, los módulos que comparte con el verificador (verification/).

El motor y el verificador tienen que nombrar y medir las cosas igual, así que el motor usa los mismos módulos:
  · reel_contracts.py: el tamaño del reel, el volumen, la lista de cortes, la transcripción y el layout;
  · instagram_zones.py: las zonas que tapa Instagram y el área segura (safe_layout.py);
  · thresholds.py: cuándo se lee un texto de detrás de la persona (legibility.py) y desde cuánto un gráfico tapa la
    cara (face_avoidance.py);
  · layout_checks.py: el chequeo de las zonas de Instagram, con el que el render avisa antes de dibujar si un gráfico
    de una escena cae en una zona (safe_layout.warn_about_scenes), y qué parte del óvalo de la cara tapa una caja
    (face_cover_share), con la que el render corre los gráficos que van al costado de la cara (face_avoidance.py).
Los módulos del motor que usan alguno de esos lo importan antes (`import kinetic_paths  # noqa: F401`), como hace el
corte con cutting/cutting_paths.py. verification/ va al final de sys.path: un módulo del motor nunca queda tapado por
uno del verificador (hoy no hay nombres repetidos).
"""
import os
import sys

ENGINE_FOLDER = os.path.dirname(os.path.abspath(__file__))
REPO_FOLDER = os.path.dirname(os.path.dirname(ENGINE_FOLDER))
VERIFICATION_FOLDER = os.path.join(REPO_FOLDER, "verification")

if not os.path.isdir(VERIFICATION_FOLDER):
    raise RuntimeError(f"kinetic_paths: no encuentro la carpeta del verificador en «{VERIFICATION_FOLDER}»: el motor usa "
                       "sus contratos y las zonas de Instagram (viene con el repo)")
# The engine goes first: the cut puts the kit's tools ahead, and there is another «motion» there.
if sys.path[0] != ENGINE_FOLDER:
    sys.path[:] = [ENGINE_FOLDER] + [folder for folder in sys.path if folder != ENGINE_FOLDER]
if VERIFICATION_FOLDER not in sys.path:
    sys.path.append(VERIFICATION_FOLDER)

# Concept selection can run before the automatic planner has been imported.
from thresholds import KIT_FOLDER  # noqa: E402

KIT_TOOLS_FOLDER = os.path.join(KIT_FOLDER, "tools")
if KIT_TOOLS_FOLDER not in sys.path:
    sys.path.append(KIT_TOOLS_FOLDER)
if not os.path.isfile(os.path.join(KIT_TOOLS_FOLDER, "segments.py")):
    raise RuntimeError(f"kinetic_paths: el kit de «{KIT_FOLDER}» no tiene tools/segments.py, con el que se dibuja el reel. "
                       "Actualizalo (git pull en el kit y volvé a instalar tools/requirements.txt).")
