"""Verifica un reel terminado antes de mostrarlo o subirlo a Reloop.

Revisa: formato y peso, volumen, que ningún corte se coma el principio o el final de una palabra (con la lista
de cortes <reel>.cuts.json) y el ruido de la habitación del crudo, que la
última palabra suene completa y, si el motor dejó <reel>.layout.json, que ningún texto se salga del cuadro, se encime
con otro, caiga en una zona de Instagram o tape la cara. Compara la franja de lectura y el tiempo útil del grupo. Arma una hoja de cuadros en <carpeta del reel>/review/ con un
cuadro por cada cambio de texto, las zonas de Instagram en rojo y la de precaución de arriba en amarillo, para revisar
a ojo los espacios entre palabras; y, para la revisión como director (AGENTS.md), una hoja a tamaño celu
(<reel>_phone.jpg) y tiras de cuadros seguidos en cada momento de movimiento rápido (<reel>_motion.jpg).
El linter editorial (editorial_lint/, también con lint_reel.py) falla si el reel kinético está pobre: ritmo, zoom, gráficos, sonido.
Sin lista de cortes da error, salvo que la lista diga «sin_cortes_verificables» con el motivo.
Una pieza que el motor marcó sin voz (styles/kinetic/short_text.py) se controla con silent_piece.py: que cada frase se
alcance a leer y que dure de 7 a 15 s. Lo que depende de la voz sale como «no aplica».

Uso:
  python verify_reel.py <reel.mp4> [--transcripcion <reel>.words.json] [--cortes <reel>.cuts.json]

Código de salida: 0 si no hay errores (puede haber avisos), 1 si hay errores o no se pudo verificar.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from checks import ERROR, verify_reel  # noqa: E402
from reel_contracts import CUTS_MANIFEST_SUFFIX  # noqa: E402
from terminal_report import Reporter  # noqa: E402

VERIFICATION_STEPS = 9
EXIT_OK = 0
EXIT_PROBLEMS = 1

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass


def main(arguments=None):
    parser = argparse.ArgumentParser(description="Verifica un reel terminado antes de subirlo a Reloop.")
    parser.add_argument("reel", help="el video terminado (mp4)")
    parser.add_argument("--transcripcion", help="palabras del reel con sus tiempos (por defecto <reel>.words.json)")
    parser.add_argument("--cortes", help=f"lista de cortes del crudo (por defecto <reel>{CUTS_MANIFEST_SUFFIX})")
    options = parser.parse_args(arguments)
    reporter = Reporter(sys.stdout, VERIFICATION_STEPS)
    if not os.path.exists(options.reel):
        reporter.fatal(f"no existe el archivo «{options.reel}»")
        return EXIT_PROBLEMS
    reporter.banner(f"Verificación de {os.path.basename(options.reel)}")
    try:
        results, _ = verify_reel(options.reel, options.transcripcion, options.cortes, on_step=reporter.step)
    except (RuntimeError, OSError, KeyError, ValueError) as error:
        reporter.fatal(str(error))
        return EXIT_PROBLEMS
    finally:
        reporter.stop()
    reporter.results(results)
    reporter.summary(results)
    return EXIT_PROBLEMS if any(result.status == ERROR for result in results) else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
