"""Instala el modelo de RNNoise que usa el corte para limpiar la voz (arnndn), una vez por compu.

El modelo no va al repo (no tiene licencia declarada): se instala en ~/.slate/models/arnndn/std.rnnn (o donde diga
SLATE_ARNNDN_MODEL). Se baja solo de una dirección fija (github.com/richardpl/arnndn-models, en el commit 0fda24c) o se
copia de un archivo que ya tengas (--desde), y en los dos casos se comprueba su sha256 antes de dejarlo en su lugar:
si no coincide, no se instala nada.
"""
import json
import os
import shutil
import sys
import tempfile
import urllib.error
import urllib.request

import cutting_paths  # noqa: F401
from cli_common import SpanishParser, UsageError, add_standard_options, use_utf8_output  # noqa: E402
from cli_support import display_path, fail, make_reporter  # noqa: E402
from cut_settings import (ARNNDN_MODEL_BYTES, ARNNDN_MODEL_SHA256, ARNNDN_MODEL_URL, EXIT_FAILED, EXIT_OK,  # noqa: E402
                          EXIT_USAGE, MODEL_DOWNLOAD_TIMEOUT_SECONDS, TOOL_VERSION)
from denoisers import arnndn_model_path, sha256_of  # noqa: E402

use_utf8_output()

PROGRAM = "install_models.py"
EPILOG = f"""ejemplos:
  python cutting/{PROGRAM}                         baja el modelo y comprueba su sha256
  python cutting/{PROGRAM} --desde "<std.rnnn>"     lo copia de un archivo que ya tenés
  python cutting/{PROGRAM} --check                  dice si está instalado y es el esperado

de dónde y a dónde:
  {ARNNDN_MODEL_URL}
  → {display_path(arnndn_model_path())}  (o lo que diga SLATE_ARNNDN_MODEL)
  sha256 esperado: {ARNNDN_MODEL_SHA256}

códigos de salida:
  0    instalado (o ya estaba y es el esperado)
  1    no se pudo bajar, o el archivo no es el esperado (no se instaló nada); con --check, falta o es otro
  2    uso incorrecto (--desde no existe)
"""


class InstallError(RuntimeError):
    """El modelo no se pudo instalar: el mensaje dice por qué y qué probar."""


def build_parser():
    parser = SpanishParser(prog=PROGRAM, description=(__doc__ or "").split("\n", 1)[0], epilog=EPILOG)
    parser.add_argument("--desde", metavar="ARCHIVO", help="copia el modelo de este archivo en vez de bajarlo")
    parser.add_argument("--check", action="store_true", help="no instala nada: sale con 1 si falta o no es el esperado")
    parser.add_argument("-f", "--force", action="store_true", help="lo instala de nuevo aunque ya esté")
    parser.add_argument("--json", action="store_true", help="un solo documento JSON en stdout")
    add_standard_options(parser, PROGRAM, TOOL_VERSION)
    return parser


def installed_ok(target):
    return os.path.isfile(target) and sha256_of(target) == ARNNDN_MODEL_SHA256


def _download(destination):
    try:
        with urllib.request.urlopen(ARNNDN_MODEL_URL, timeout=MODEL_DOWNLOAD_TIMEOUT_SECONDS) as response, \
                open(destination, "wb") as model_file:
            shutil.copyfileobj(response, model_file)
    except (urllib.error.URLError, OSError) as error:
        raise InstallError(f"no pude bajar el modelo de {ARNNDN_MODEL_URL} ({error}). Sin internet, o con un antivirus "
                           "que bloquea la conexión, bajalo a mano de esa dirección y corré "
                           f"python cutting/{PROGRAM} --desde <archivo>") from error


def install(target, source=None):
    """Deja el modelo en target, solo si su sha256 es el esperado. Devuelve de dónde salió."""
    folder = os.path.dirname(os.path.abspath(target))
    os.makedirs(folder, exist_ok=True)
    handle, temporary = tempfile.mkstemp(prefix="std.rnnn.", suffix=".tmp", dir=folder)
    os.close(handle)
    try:
        if source:
            shutil.copyfile(source, temporary)
        else:
            _download(temporary)
        actual = sha256_of(temporary)
        if actual != ARNNDN_MODEL_SHA256:
            size = os.path.getsize(temporary)
            raise InstallError(f"«{source or ARNNDN_MODEL_URL}» no es el modelo esperado: sha256 {actual[:12]}… "
                               f"({size} bytes) y tiene que ser {ARNNDN_MODEL_SHA256[:12]}… ({ARNNDN_MODEL_BYTES} "
                               "bytes). No instalé nada")
        os.replace(temporary, target)
        return source or ARNNDN_MODEL_URL
    finally:
        if os.path.exists(temporary):
            os.remove(temporary)


def main(arguments=None):
    arguments = sys.argv[1:] if arguments is None else arguments
    reporter, json_mode, _ = make_reporter(arguments)
    target = arnndn_model_path()
    document = {"ok": True, "version": TOOL_VERSION, "modelo": target, "sha256": ARNNDN_MODEL_SHA256}
    try:
        options = build_parser().parse_args(arguments)
        if options.desde and not os.path.isfile(options.desde):
            raise UsageError(f"--desde «{options.desde}» no existe")
        if options.check:
            if installed_ok(target):
                document["estado"] = "instalado"
            else:
                state = "otro archivo" if os.path.isfile(target) else "falta"
                return fail(reporter, json_mode, dict(document, estado=state), "modelo",
                            f"el modelo de arnndn {'no es el esperado' if os.path.isfile(target) else 'no está'} en "
                            f"«{display_path(target)}»: instalalo con python cutting/{PROGRAM}", EXIT_FAILED, PROGRAM)
        elif installed_ok(target) and not options.force:
            document["estado"] = "ya estaba"
        else:
            reporter.step("Instalando el modelo de arnndn y comprobando su sha256")
            document.update(estado="instalado", desde=install(target, options.desde))
            reporter.stop()
    except UsageError as error:
        return fail(reporter, json_mode, document, "uso", f"{error}. Corré {PROGRAM} --help", EXIT_USAGE, PROGRAM)
    except InstallError as error:
        return fail(reporter, json_mode, dict(document, estado="no instalado"), "instalacion", str(error), EXIT_FAILED,
                    PROGRAM)
    if json_mode:
        print(json.dumps(document, ensure_ascii=False))
    else:
        print(display_path(target))
        reporter.line(f"✔ modelo de arnndn {document['estado']}, sha256 comprobado", "ok")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
