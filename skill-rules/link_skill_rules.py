"""Mantiene las reglas propias de las skills del kit dentro del repo.

Las skills del kit (editar-reels, feedback-reloop…) viven en ~/.claude/skills y el instalador del kit las reemplaza
en cada actualización, conservando solo la sección «## Mis reglas». Esas reglas son de esta carpeta, así que su
fuente única es el repo: skill-rules/<skill>.md. En la skill instalada, «Mis reglas» queda con una sola línea que
apunta al archivo del repo (y esa línea sobrevive a las actualizaciones del kit).

Sin opciones: en cada skill del kit, pasa al repo las reglas que hayan quedado sueltas en «Mis reglas» (sin
duplicarlas) y deja el puntero. Con --check no cambia nada: sale con 1 si hay reglas sueltas o falta un puntero. En
una compu sin las skills del kit no hay nada que revisar (lo corre el hook de pre-commit, githooks/pre-commit).
"""
import os
import re
import sys

SKILL_RULES_FOLDER = os.path.dirname(os.path.abspath(__file__))
REPO_FOLDER = os.path.dirname(SKILL_RULES_FOLDER)
sys.path.insert(0, os.path.join(REPO_FOLDER, "transcription"))

from cli_common import SpanishParser, UsageError, add_standard_options, use_utf8_output  # noqa: E402

use_utf8_output()

PROGRAM = "link_skill_rules.py"
TOOL_VERSION = "1.0.0"
DEFAULT_SKILLS_FOLDER = os.path.join(os.path.expanduser("~"), ".claude", "skills")
SKILL_FILENAME = "SKILL.md"
KIT_RULES_HEADER = "## Mis reglas"      # la marca que conserva el instalador del kit (instalar.py, «MARCA»)
KIT_INTRO_PREFIX = "(Acá se suman"      # la línea del kit que explica la sección; el instalador la vuelve a poner
# El título tiene que estar solo en su línea: el texto de algunas skills nombra «## Mis reglas» en una oración
# (feedback-reloop, línea 60) y ahí no empieza ninguna sección.
KIT_RULES_HEADER_PATTERN = re.compile(r"^## Mis reglas[ \t]*\r?$", re.MULTILINE)
NEXT_SECTION_PATTERN = re.compile(r"^#{1,2} ", re.MULTILINE)
REPO_RULES_HEADER = "## Reglas"
RULES_SUFFIX = ".md"
BULLET = "- "
EXIT_OK, EXIT_PROBLEMS, EXIT_USAGE = 0, 1, 2
POINTER_TEMPLATE = ("- **Las reglas propias de esta skill están en el repo de la carpeta de trabajo: "
                    "`skill-rules/{skill}.md`.** Leelas antes de usar la skill (si chocan con lo de arriba, ganan ellas). "
                    "Las nuevas se suman ahí, no acá.")
REPO_FILE_TEMPLATE = """# Reglas propias de la skill «{skill}»

Lo que se aprendió con los videos de esta carpeta y vale para cualquier video hecho con la skill `{skill}` del kit.
La skill vive en `~/.claude/skills/{skill}` y el kit la reemplaza en cada actualización; estas reglas son de la
carpeta y su fuente única es este archivo. Si alguna choca con lo que dice la skill, gana la de acá. Lo que es de un
estilo va a su ficha (`styles/<estilo>/STYLE.md`) y lo que es de una persona, a la suya (`profiles/<nombre>.md`).

En «Mis reglas» de la skill instalada queda solo una línea que apunta acá. Si aparecen reglas sueltas ahí,
`python skill-rules/link_skill_rules.py` las pasa a este archivo.

{header}
"""


def pointer_for(skill):
    return POINTER_TEMPLATE.format(skill=skill)


def _is_pointer(line, skill):
    return line.startswith(BULLET) and f"skill-rules/{skill}{RULES_SUFFIX}" in line


def _normalize(rule):
    return re.sub(r"\s+", " ", rule.strip())


def split_kit_rules(skill_text, skill):
    """(texto antes de «Mis reglas», líneas de la sección que no son reglas, reglas sueltas, tiene puntero, texto
    después de la sección).

    None si la skill no tiene el título «## Mis reglas» en su propia línea: no es una skill del kit."""
    header = KIT_RULES_HEADER_PATTERN.search(skill_text)
    if header is None:
        return None
    before = skill_text[:header.start()]
    rest = skill_text[header.end():]
    next_section = NEXT_SECTION_PATTERN.search(rest)
    after = rest[next_section.start():] if next_section else ""
    section = rest[:next_section.start()] if next_section else rest
    lines = section.replace("\r\n", "\n").strip("\n").split("\n")
    other, rules, has_pointer = [], [], False
    for line in lines:
        if _is_pointer(line, skill):
            has_pointer = True
        elif line.startswith(BULLET):
            rules.append(line)
        elif line.strip():
            if rules:   # continuación de una regla en varias líneas
                rules[-1] += "\n" + line
            else:
                other.append(line)
    return before, other, rules, has_pointer, after


def rebuild_skill(before, other, skill, after=""):
    """La skill con «Mis reglas» reducida a la explicación del kit y el puntero al repo (lo que siga, igual)."""
    section = [KIT_RULES_HEADER] + other + [pointer_for(skill)]
    rebuilt = before.rstrip("\n") + "\n\n" + "\n".join(section) + "\n"
    return rebuilt + ("\n" + after.lstrip("\n") if after else "")


def repo_rules(repo_text):
    return [line for line in repo_text.split("\n") if line.startswith(BULLET)]


def add_to_repo_file(repo_text, skill, rules):
    """El archivo del repo con las reglas nuevas al final (las que ya estaban no se repiten)."""
    text = repo_text or REPO_FILE_TEMPLATE.format(skill=skill, header=REPO_RULES_HEADER)
    known = {_normalize(rule) for rule in repo_rules(text)}
    fresh = [rule for rule in rules if _normalize(rule) not in known]
    if not fresh:
        return text, 0
    return text.rstrip("\n") + "\n" + "\n".join(fresh) + "\n", len(fresh)


def _read(path):
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as source:
        return source.read()


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as target:
        target.write(text)


def kit_skills(skills_folder):
    """Las skills instaladas que tienen «Mis reglas» (la marca de las skills del kit)."""
    if not os.path.isdir(skills_folder):
        return []
    names = []
    for name in sorted(os.listdir(skills_folder)):
        text = _read(os.path.join(skills_folder, name, SKILL_FILENAME))
        if text and KIT_RULES_HEADER_PATTERN.search(text):
            names.append(name)
    return names


def sync(skills_folder, rules_folder, check_only):
    """Pasa las reglas sueltas al repo y deja los punteros. Devuelve (hechos, problemas) como listas de líneas."""
    done, problems = [], []
    installed = kit_skills(skills_folder)
    with_file = sorted(name[:-len(RULES_SUFFIX)] for name in os.listdir(rules_folder)
                       if name.endswith(RULES_SUFFIX) and name.lower() != "readme.md")
    for skill in with_file:
        if skill not in installed:
            problems.append(f"skill-rules/{skill}.md: la skill «{skill}» no está instalada en {skills_folder}")
    for skill in installed:
        skill_path = os.path.join(skills_folder, skill, SKILL_FILENAME)
        repo_path = os.path.join(rules_folder, skill + RULES_SUFFIX)
        before, other, loose, has_pointer, after = split_kit_rules(_read(skill_path), skill)
        if not loose and (has_pointer or skill not in with_file):
            continue
        if check_only:
            if loose:
                problems.append(f"{skill}: {len(loose)} regla(s) sueltas en «Mis reglas» de la skill (van a skill-rules/{skill}.md)")
            if not has_pointer:
                problems.append(f"{skill}: falta el puntero a skill-rules/{skill}.md en la skill instalada")
            continue
        repo_text, added = add_to_repo_file(_read(repo_path), skill, loose)
        if added or not os.path.exists(repo_path):
            _write(repo_path, repo_text)
        _write(skill_path, rebuild_skill(before, other, skill, after))
        done.append(f"{skill}: {added} regla(s) pasadas a skill-rules/{skill}.md"
                    + (f", {len(loose) - added} ya estaban" if len(loose) > added else "") + "; puntero en la skill")
    return done, problems


def build_parser():
    parser = SpanishParser(prog=PROGRAM, description=(__doc__ or "").split("\n", 1)[0],
                           epilog="códigos de salida:\n  0  todo en su lugar\n  1  con --check: hay reglas sueltas o falta "
                                  "un puntero\n  2  uso incorrecto")
    parser.add_argument("--check", action="store_true", help="no cambia nada: sale con 1 si hay algo para pasar al repo")
    parser.add_argument("--skills", default=DEFAULT_SKILLS_FOLDER, metavar="CARPETA",
                        help="las skills instaladas (por defecto ~/.claude/skills)")
    parser.add_argument("--reglas", default=SKILL_RULES_FOLDER, metavar="CARPETA",
                        help="las reglas del repo (por defecto skill-rules/)")
    add_standard_options(parser, PROGRAM, TOOL_VERSION)
    return parser


def main(arguments=None):
    try:
        options = build_parser().parse_args(arguments)
        if not os.path.isdir(options.reglas):
            raise UsageError(f"--reglas «{options.reglas}» no es una carpeta")
    except UsageError as error:
        sys.stderr.write(f"✘ {error}. Corré {PROGRAM} --help\n")
        return EXIT_USAGE
    if not kit_skills(options.skills):
        print(f"· No hay skills del kit instaladas en {options.skills}: nada que revisar en esta compu")
        return EXIT_OK
    done, problems = sync(options.skills, options.reglas, options.check)
    for line in done:
        print(f"✔ {line}")
    for line in problems:
        print(f"⚠ {line}")
    if not done and not problems:
        print("✔ Las reglas de las skills del kit están en el repo y cada skill apunta a su archivo")
    return EXIT_PROBLEMS if options.check and problems else EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
