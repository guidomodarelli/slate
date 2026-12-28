"""Select the trusted worktrees before importing either project's public entry points."""
import os
from pathlib import Path
import sys

SLATE = Path(__file__).resolve().parents[2]
EKIA = Path(os.environ.get('EKIA_CHECKOUT', ''))
SURFACE = os.environ.get('QUALITY_SURFACE')
if not EKIA.is_absolute() or EKIA.resolve() == SLATE or not (EKIA / 'tools/editorial/plan.py').is_file():
    raise ValueError('Indicá en EKIA_CHECKOUT la ruta absoluta de una copia de confianza del kit.')
if SURFACE not in ('slate', 'ekia'):
    raise ValueError('Indicá slate o ekia en QUALITY_SURFACE y ejecutá cada prueba en un proceso separado.')

CHECKOUT = SLATE if SURFACE == 'slate' else EKIA
TESTS = CHECKOUT / '.github/quality/tests'
if not TESTS.is_dir():
    raise ValueError(f'Faltan los controles de {SURFACE}. Verificá la versión y la copia de .github/quality.')
sys.path[:0] = [str(TESTS), str(SLATE / 'verification'), str(EKIA / 'tools')]
