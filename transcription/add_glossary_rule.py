"""Suma una regla al glosario de la transcripción: desde la próxima transcripción, esa palabra sale bien sola.

Sin --persona va al glosario del repo (transcription/glossary.txt, para cualquier video); con --persona, al de esa
persona (profiles/<persona>.glossary.txt), que es donde van su nombre, su marca y las palabras de sus videos.
Si la regla ya estaba, no la repite.
"""
import os
import sys

import repo_paths  # noqa: F401
from reel_contracts import profile_file
from cli_common import SpanishParser, UsageError, add_standard_options, use_utf8_output  # noqa: E402
from glossary import VARIANT_SEPARATOR, append_rule, normalize, parse_glossary  # noqa: E402
from settings import (EXIT_FAILED, EXIT_OK, EXIT_USAGE, PROFILES_FOLDER, PERSON_GLOSSARY_SUFFIX,  # noqa: E402
                        PERSON_NAME_PATTERN, REPO_GLOSSARY, TOOL_VERSION)
from repo_paths import REPO_FOLDER  # noqa: E402

use_utf8_output()

PROGRAM = "add_glossary_rule.py"
EPILOG = f"""ejemplos:
  python transcription/{PROGRAM} "guido acesor | guido asesor" "guidoasesor.ia" --persona guido
  python transcription/{PROGRAM} "cap cut" "CapCut"

códigos de salida:
  0  regla sumada (o ya estaba)
  1  no se pudo escribir el archivo
  2  uso incorrecto: faltan las palabras, tienen «=>» o «|» de más, o --persona no es válida
"""


def build_parser():
    parser = SpanishParser(prog=PROGRAM, description=(__doc__ or "").split("\n", 1)[0], epilog=EPILOG)
    parser.add_argument("mal", help=f"cómo lo escribe mal el transcriptor; varias variantes separadas con «{VARIANT_SEPARATOR}»")
    parser.add_argument("bien", help="cómo tiene que quedar")
    parser.add_argument("--persona", metavar="NOMBRE", help="el glosario propio de la persona o de persona/proyecto")
    add_standard_options(parser, PROGRAM, TOOL_VERSION)
    return parser


def target_glossary(person):
    if not person:
        return REPO_GLOSSARY
    person = person.strip().lower()
    if not PERSON_NAME_PATTERN.fullmatch(person):
        raise UsageError(f"--persona «{person}» no es un nombre de ficha válido (letras minúsculas, números, - o _)")
    return str(profile_file(PROFILES_FOLDER, person, PERSON_GLOSSARY_SUFFIX.removeprefix(".")))


def main(arguments=None):
    try:
        options = build_parser().parse_args(arguments)
        path = target_glossary(options.persona)
        relative = os.path.relpath(path, REPO_FOLDER)
        variants = [variant.strip() for variant in options.mal.split(VARIANT_SEPARATOR) if variant.strip()]
        wanted = {tuple(normalize(token) for token in variant.split()) for variant in variants}
        existing, _ = parse_glossary(path)
        repeated = [rule for rule in existing if wanted <= set(rule.variants) and rule.replacement == options.bien.strip()]
        if repeated:
            print(f"Ya estaba en {relative} ({repeated[0].origin}): no la repito.")
            return EXIT_OK
        try:
            line = append_rule(path, variants, options.bien)
        except ValueError as error:
            raise UsageError(str(error).split(": ", 1)[-1]) from error
    except UsageError as error:
        sys.stderr.write(f"✘ {error}. Corré {PROGRAM} --help\n")
        return EXIT_USAGE
    except OSError as error:
        sys.stderr.write(f"✘ no pude escribir el glosario: {error}\n")
        return EXIT_FAILED
    print(f"✔ Sumada a {relative}: {line}")
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
