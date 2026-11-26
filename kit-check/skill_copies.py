"""Compara cada skill instalada del kit con su copia del instalador (instalador/skills/<skill>/SKILL.md).

Al actualizar, el instalador del kit copia cada skill de nuevo, la adapta al sistema (en Windows, la ruta del Python
y «explorer» para abrir carpetas) y le vuelve a pegar al final lo que encuentra después de «## Mis reglas». Pero busca
esa marca en cualquier parte del texto (instalar.py, «reglas_guardadas», con find()): en feedback-doom, que la nombra
en una oración y no tiene la sección, le pega al final unas 25 líneas de su propio texto (K1 del registro). Este
módulo detecta eso (y cualquier otra diferencia) y sabe sacar el pedazo repetido.
"""
import os
import shutil
import sys
import time
from dataclasses import dataclass

KIT_CHECK_FOLDER = os.path.dirname(os.path.abspath(__file__))
REPO_FOLDER = os.path.dirname(KIT_CHECK_FOLDER)
sys.path.insert(0, os.path.join(REPO_FOLDER, "skill-rules"))

import link_skill_rules as skill_rules  # noqa: E402

INSTALLER_SKILLS_FOLDER = os.path.join("instalador", "skills")     # relativa a la carpeta de trabajo
SKILL_FILENAME = skill_rules.SKILL_FILENAME
BACKUP_FOLDER = os.path.join("respaldos")                         # dentro de ~/editar-con-ia, como hace el kit
BACKUP_STAMP_FORMAT = "%Y%m%d-%H%M%S"
# Lo mismo que hace el instalador al copiar las skills (instalar.py, «adaptar_a_windows» y «adaptar_a_linux»)
WINDOWS_ADAPTATION = (("~/editar-con-ia/python/bin/python", "~/editar-con-ia/python/Scripts/python.exe"),
                      ('open "<carpeta>"', 'explorer "<carpeta>"'))
LINUX_PLACEHOLDER = "\x00"
LINUX_ADAPTATION = (('xdg-open "<carpeta>"', LINUX_PLACEHOLDER), ('open "<carpeta>"', 'xdg-open "<carpeta>"'),
                    (LINUX_PLACEHOLDER, 'xdg-open "<carpeta>"'))

SAME, DUPLICATED_TAIL, DIFFERENT, NOT_INSTALLED = "same", "duplicated_tail", "different", "not_installed"


@dataclass
class SkillComparison:
    skill: str
    outcome: str
    detail: str = ""
    repaired_text: str = None      # solo con DUPLICATED_TAIL: el texto sin el pedazo repetido


def adaptation_for(platform=sys.platform):
    if platform.startswith("win"):
        return WINDOWS_ADAPTATION
    if platform.startswith("linux"):
        return LINUX_ADAPTATION
    return ()


def adapt(text, platform=sys.platform):
    for old, new in adaptation_for(platform):
        text = text.replace(old, new)
    return text


def _lines(text):
    lines = [line.rstrip() for line in text.replace("\r\n", "\n").split("\n")]
    while lines and not lines[-1]:
        lines.pop()
    return lines


def without_rules(text, skill):
    """El texto sin las viñetas de «Mis reglas» (las reglas y el puntero al repo, que no vienen del kit)."""
    parts = skill_rules.split_kit_rules(text, skill)
    if parts is None:
        return _lines(text)
    before, other, _rules, _has_pointer, after = parts
    rebuilt = before.rstrip("\n") + "\n\n" + "\n".join([skill_rules.KIT_RULES_HEADER] + other) + "\n"
    return _lines(rebuilt + ("\n" + after.lstrip("\n") if after else ""))


def compare(skill, installer_text, installed_text, platform=sys.platform):
    """Cómo quedó la skill instalada respecto de la copia del instalador, adaptada al sistema."""
    if installed_text is None:
        return SkillComparison(skill, NOT_INSTALLED, "está en el instalador pero no en ~/.claude/skills")
    expected_text = adapt(installer_text.replace("\r\n", "\n"), platform)
    expected, installed = without_rules(expected_text, skill), without_rules(installed_text, skill)
    if expected == installed:
        return SkillComparison(skill, SAME)
    tail = installed[len(expected):]
    known_text = "\n".join(expected)     # la primera línea repetida empieza a mitad de una línea del kit
    # Solo pasa en las skills que nombran la marca en una oración y no tienen la sección (como feedback-doom): ahí
    # el texto instalado es línea por línea el de la comparación y alcanza con cortar la cola.
    has_rules_section = skill_rules.split_kit_rules(expected_text, skill) is not None
    if (not has_rules_section and installed[:len(expected)] == expected
            and all(not line or line in known_text for line in tail)):
        written = sum(1 for line in tail if line)
        return SkillComparison(skill, DUPLICATED_TAIL,
                               f"el instalador del kit le pegó al final {written} líneas de su propio texto (K1)",
                               repaired_text="\n".join(installed_text.replace("\r\n", "\n").split("\n")[:len(expected)]) + "\n")
    first = next((index for index, (want, have) in enumerate(zip(expected, installed)) if want != have),
                 min(len(expected), len(installed)))
    return SkillComparison(skill, DIFFERENT, f"distinta de la copia del instalador desde la línea {first + 1} "
                                             f"({len(installed)} líneas instaladas, {len(expected)} en el instalador)")


def _read(path):
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as source:
        return source.read()


def compare_all(work_folder, skills_folder, platform=sys.platform):
    """Una comparación por skill del instalador. Lista vacía si la carpeta no tiene el instalador del kit."""
    installer_folder = os.path.join(work_folder, INSTALLER_SKILLS_FOLDER)
    if not os.path.isdir(installer_folder):
        return []
    comparisons = []
    for skill in sorted(os.listdir(installer_folder)):
        installer_text = _read(os.path.join(installer_folder, skill, SKILL_FILENAME))
        if installer_text is None:
            continue
        installed_text = _read(os.path.join(skills_folder, skill, SKILL_FILENAME))
        comparisons.append(compare(skill, installer_text, installed_text, platform))
    return comparisons


def repair(comparison, skills_folder, kit_home):
    """Saca el pedazo repetido de una skill (DUPLICATED_TAIL) y guarda antes una copia en ~/editar-con-ia/respaldos.

    Devuelve la ruta de la copia."""
    if comparison.outcome != DUPLICATED_TAIL:
        raise ValueError(f"skill_copies.repair: «{comparison.skill}» no tiene un pedazo repetido para sacar "
                         f"(está {comparison.outcome})")
    skill_path = os.path.join(skills_folder, comparison.skill, SKILL_FILENAME)
    backup_folder = os.path.join(kit_home, BACKUP_FOLDER)
    os.makedirs(backup_folder, exist_ok=True)
    backup_path = os.path.join(backup_folder, f"{comparison.skill}-{time.strftime(BACKUP_STAMP_FORMAT)}-{SKILL_FILENAME}")
    shutil.copy2(skill_path, backup_path)
    with open(skill_path, "w", encoding="utf-8", newline="\n") as target:
        target.write(comparison.repaired_text)
    return backup_path
