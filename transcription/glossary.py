"""Glosario de la transcripción: palabras que el modelo escribe mal y cómo tienen que quedar.

Formato (el mismo del kit), una regla por línea: `mal | otra variante => bien`. No distingue mayúsculas; una
variante puede tener varias palabras («cloud code => Claude Code») y entonces se juntan en una sola entrada.

Se leen tres archivos, y si dos reglas chocan gana la primera:
1. el de la persona (`profiles/<persona>.glossary.txt`): nombres, marcas y palabras de sus videos;
2. el del repo (`transcription/glossary.txt`): lo que vale para cualquier video;
3. el del kit (`~/ekia/tools/glossary.txt`): se reemplaza con cada actualización del kit, así que lo
   propio nunca se escribe ahí.
"""
import os
import re
from dataclasses import dataclass, replace
from reel_contracts import profile_file

RULE_SEPARATOR = "=>"
VARIANT_SEPARATOR = "|"
COMMENT_PREFIX = "#"
LEADING_PUNCTUATION = "¿¡«\"'(["
TRAILING_PUNCTUATION = ".,;:!?…»\"')]"
REPLACEMENT_PREFIX_PATTERN = re.compile(r"^[" + re.escape(LEADING_PUNCTUATION) + r"]*")
REPLACEMENT_SUFFIX_PATTERN = re.compile(r"[" + re.escape(TRAILING_PUNCTUATION) + r"]*$")


@dataclass(frozen=True)
class GlossaryRule:
    variants: tuple   # cada variante es una tupla de palabras normalizadas
    replacement: str
    origin: str       # «archivo:línea», para los avisos


def normalize(text):
    """Minúsculas y sin los signos de los bordes: «¿Cloud,» → «cloud»."""
    return text.strip().strip(LEADING_PUNCTUATION + TRAILING_PUNCTUATION).lower()


def parse_glossary(path):
    """Reglas de un archivo y la lista de líneas que no se entienden (sin cortar la transcripción por un error de tipeo)."""
    rules, problems = [], []
    if not os.path.exists(path):
        return rules, problems
    name = os.path.basename(path)
    with open(path, encoding="utf-8") as glossary_file:
        for line_number, raw_line in enumerate(glossary_file, start=1):
            line = raw_line.strip()
            if not line or line.startswith(COMMENT_PREFIX):
                continue
            origin = f"{name}:{line_number}"
            if line.count(RULE_SEPARATOR) != 1:
                problems.append(f"{origin}: la regla tiene que tener un solo «{RULE_SEPARATOR}» («mal | variante => bien»)")
                continue
            wrong, right = (part.strip() for part in line.split(RULE_SEPARATOR))
            variants = tuple(tuple(normalize(token) for token in variant.split() if normalize(token))
                             for variant in wrong.split(VARIANT_SEPARATOR))
            variants = tuple(variant for variant in variants if variant)
            if not variants or not right:
                problems.append(f"{origin}: falta lo que se reemplaza o por qué se reemplaza («mal => bien»)")
                continue
            rules.append(GlossaryRule(variants, right, origin))
    return rules, problems


def glossary_paths(person, people_folder, repo_glossary, kit_glossary, person_suffix):
    """Archivos de glosario en orden de prioridad (la persona primero). Los que no existen se saltean al leer."""
    paths = []
    if person:
        paths.append(str(profile_file(people_folder, person, person_suffix.removeprefix("."))))
    return paths + [repo_glossary, kit_glossary]


def load_glossaries(paths):
    """Todas las reglas en orden de prioridad, los problemas encontrados y los archivos que existían."""
    rules, problems, used = [], [], []
    for path in paths:
        file_rules, file_problems = parse_glossary(path)
        if os.path.exists(path):
            used.append(path)
        rules += file_rules
        problems += file_problems
    return rules, problems, used


def _merge(words, first, count, replacement):
    head, tail = words[first], words[first + count - 1]
    prefix = REPLACEMENT_PREFIX_PATTERN.match(head.text).group(0)
    suffix = REPLACEMENT_SUFFIX_PATTERN.search(tail.text).group(0)
    merged = replace(head, text=prefix + replacement + suffix, end=tail.end,
                     confidence=min(word.confidence for word in words[first:first + count]),
                     last_piece_start=tail.last_piece_start, model_end=tail.model_end)
    return words[:first] + [merged] + words[first + count:]


def apply_glossary(words, rules):
    """Aplica las reglas en orden; una variante de varias palabras junta esas palabras en una sola entrada.

    Devuelve las palabras nuevas y cuántos reemplazos hizo. Una palabra que ya reemplazó una regla no la vuelve a
    tocar otra (así gana la regla de la persona sobre la del kit)."""
    replaced = [False] * len(words)
    count = 0
    for rule in rules:
        for variant in sorted(rule.variants, key=len, reverse=True):
            size = len(variant)
            index = 0
            while index + size <= len(words):
                window = words[index:index + size]
                if not any(replaced[index:index + size]) and tuple(normalize(word.text) for word in window) == variant:
                    words = _merge(words, index, size, rule.replacement)
                    replaced = replaced[:index] + [True] + replaced[index + size:]
                    count += 1
                index += 1
    return words, count


def append_rule(path, wrong_variants, right):
    """Suma una regla al final de un glosario (lo crea si no existe). Devuelve la línea escrita."""
    variants = [variant.strip() for variant in wrong_variants if variant.strip()]
    if not variants or not right.strip():
        raise ValueError("glossary.append_rule: hacen falta lo que se escribe mal y cómo tiene que quedar")
    if any(RULE_SEPARATOR in text or VARIANT_SEPARATOR in text for text in variants + [right]):
        raise ValueError(f"glossary.append_rule: las palabras no pueden tener «{RULE_SEPARATOR}» ni «{VARIANT_SEPARATOR}»")
    line = f"{f' {VARIANT_SEPARATOR} '.join(variants)} {RULE_SEPARATOR} {right.strip()}"
    needs_newline = os.path.exists(path) and os.path.getsize(path) > 0 and not _ends_with_newline(path)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "a", encoding="utf-8") as glossary_file:
        glossary_file.write(("\n" if needs_newline else "") + line + "\n")
    return line


def _ends_with_newline(path):
    with open(path, "rb") as glossary_file:
        glossary_file.seek(-1, os.SEEK_END)
        return glossary_file.read(1) == b"\n"
