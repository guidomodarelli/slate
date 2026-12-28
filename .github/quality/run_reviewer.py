"""Start one reviewer step with Python's isolated mode. Imports come only from this folder."""
from pathlib import Path
import runpy
import sys

MODULES = ('observer', 'sandbox', 'signer')

if __name__ == '__main__':
    module, *arguments = sys.argv[1:]
    if module not in MODULES:
        raise SystemExit('ERROR: Paso del revisor desconocido. POR QUÉ: Solo se admiten los controles propios. '
                         'CÓMO: Usá ' + ', '.join(MODULES) + '.')
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    sys.argv = [module, *arguments]
    runpy.run_module(module, run_name='__main__')
