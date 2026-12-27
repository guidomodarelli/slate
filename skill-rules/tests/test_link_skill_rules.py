"""Pruebas de skill-rules/link_skill_rules.py: las reglas propias de las skills del kit viven en el repo.

Correr con el Python del kit:  python skill-rules/tests/test_link_skill_rules.py
Prueba con carpetas temporales y con las entradas reales de cada proyecto, sin depender del home.
"""
import os
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

SKILL_RULES_FOLDER = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, SKILL_RULES_FOLDER)

import link_skill_rules as linker  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

PROGRAM = os.path.join(SKILL_RULES_FOLDER, "link_skill_rules.py")
KIT_BODY = "---\nname: {name}\n---\n# Skill del kit\n\n## 1. Método\n- Paso del kit uno.\n- Paso del kit dos.\n\n"
KIT_INTRO = "(Acá se suman las correcciones que dejes en Reloop, con la fecha. Si alguna choca, gana la tuya.)"
RULE_A = "- 2026-11-25 · **Regla A** de la carpeta."
RULE_B = "- 2026-11-26 · **Regla B**, larga,\n  que sigue en otra línea."


def _skill(folder, name, rules=(), extra_body=""):
    path = os.path.join(folder, name, "SKILL.md")
    os.makedirs(os.path.dirname(path))
    section = "\n".join(["## Mis reglas", KIT_INTRO, *rules]) + "\n"
    with open(path, "w", encoding="utf-8") as skill_file:
        skill_file.write(KIT_BODY.format(name=name) + extra_body + section)
    return path


def _read(path):
    with open(path, encoding="utf-8") as source:
        return source.read()


def _folders(root):
    skills, rules = os.path.join(root, "skills"), os.path.join(root, "skill-rules")
    os.makedirs(skills)
    os.makedirs(rules)
    return skills, rules


def _run(*arguments):
    env = dict(os.environ)
    env.pop("PYTHONIOENCODING", None)
    return subprocess.run([sys.executable, PROGRAM, *arguments], capture_output=True, text=True, encoding="utf-8", env=env)


def test_loose_rules_move_to_the_repo_and_the_skill_keeps_its_kit_text_and_a_pointer():
    with tempfile.TemporaryDirectory() as root:
        skills, rules = _folders(root)
        skill_path = _skill(skills, "editar-reels", [RULE_A, RULE_B])
        done, problems = linker.sync(skills, rules, check_only=False)
        skill_text = _read(skill_path)
        repo_text = _read(os.path.join(rules, "editar-reels.md"))
        again, _ = linker.sync(skills, rules, check_only=False)
        unchanged = _read(skill_path) == skill_text
    assert not problems and len(done) == 1 and "2 regla(s)" in done[0]
    assert RULE_A in repo_text and RULE_B in repo_text, repo_text
    assert "Regla A" not in skill_text and "Regla B" not in skill_text
    assert "- Paso del kit uno." in skill_text and KIT_INTRO in skill_text, "el texto del kit no se toca"
    assert linker.pointer_for("editar-reels") in skill_text
    assert again == [] and unchanged, "la segunda corrida no cambia nada"


def test_a_skill_that_only_names_the_section_inside_a_sentence_is_not_touched():
    # Como feedback-reloop: el texto dice «sumala en ## Mis reglas» en una oración y después vienen viñetas del kit.
    with tempfile.TemporaryDirectory() as root:
        skills, rules = _folders(root)
        path = os.path.join(skills, "feedback-reloop", "SKILL.md")
        os.makedirs(os.path.dirname(path))
        original = ("# Feedback\n\n1. Guardá lo aprendido en la sección `## Mis reglas` de la skill.\n"
                    "- Viñeta del kit que no es una regla.\n- Otra viñeta del kit.\n")
        with open(path, "w", encoding="utf-8") as skill_file:
            skill_file.write(original)
        done, problems = linker.sync(skills, rules, check_only=False)
        assert _read(path) == original and done == [] and problems == []
        assert linker.kit_skills(skills) == [] and os.listdir(rules) == []


def test_rules_already_in_the_repo_are_not_repeated_and_later_sections_are_kept():
    with tempfile.TemporaryDirectory() as root:
        skills, rules = _folders(root)
        skill_path = _skill(skills, "ugly-ads", [RULE_A])
        with open(skill_path, "a", encoding="utf-8") as skill_file:
            skill_file.write("\n## Apéndice del kit\nTexto que sigue después.\n")
        repo_path = os.path.join(rules, "ugly-ads.md")
        with open(repo_path, "w", encoding="utf-8") as repo_file:
            repo_file.write("# Reglas\n\n## Reglas\n" + RULE_A + "\n")
        done, _ = linker.sync(skills, rules, check_only=False)
        repo_text, skill_text = _read(repo_path), _read(skill_path)
    assert repo_text.count("Regla A") == 1 and "1 ya estaban" in done[0], done
    assert "## Apéndice del kit\nTexto que sigue después." in skill_text


def test_check_reports_without_writing_and_passes_once_everything_is_in_place():
    with tempfile.TemporaryDirectory() as root:
        skills, rules = _folders(root)
        skill_path = _skill(skills, "editar-reels", [RULE_A])
        before = _read(skill_path)
        pending = _run("--check", "--skills", skills, "--reglas", rules)
        untouched = _read(skill_path) == before and os.listdir(rules) == []
        fixed = _run("--skills", skills, "--reglas", rules)
        clean = _run("--check", "--skills", skills, "--reglas", rules)
    assert pending.returncode == 1 and "1 regla(s) sueltas" in pending.stdout and untouched
    assert fixed.returncode == 0 and clean.returncode == 0, clean.stdout


def test_a_rules_file_whose_skill_is_not_installed_is_reported():
    with tempfile.TemporaryDirectory() as root:
        skills, rules = _folders(root)
        _skill(skills, "editar-reels")      # hay skills del kit, pero no la de este archivo
        with open(os.path.join(rules, "intro-podcast.md"), "w", encoding="utf-8") as repo_file:
            repo_file.write("# Reglas\n")
        result = _run("--check", "--skills", skills, "--reglas", rules)
    assert result.returncode == 1 and "no está instalada" in result.stdout


def test_a_computer_without_the_kit_skills_has_nothing_to_check():
    # Un clon de slate en otra compu: el hook de pre-commit no tiene que frenar los commits por eso.
    with tempfile.TemporaryDirectory() as root:
        skills, rules = _folders(root)
        with open(os.path.join(rules, "editar-reels.md"), "w", encoding="utf-8") as repo_file:
            repo_file.write("# Reglas\n")
        result = _run("--check", "--skills", skills, "--reglas", rules)
    assert result.returncode == 0 and "nada que revisar" in result.stdout, result.stdout


def _project(root):
    folder = Path(root)
    rules = folder / "skill-rules"
    rules.mkdir()
    for name in ("editar-reels", "feedback-reloop"):
        (rules / f"{name}.md").write_text("# Reglas compartidas", encoding="utf-8")
        for runtime in (".agents", ".claude"):
            path = folder / runtime / "skills" / name / "SKILL.md"
            path.parent.mkdir(parents=True)
            path.write_text(f"---\nname: {name}\ndescription: Probar las reglas.\n---\n# Operación\n\n"
                            f"## Mis reglas\n{linker.pointer_for(name)}\n", encoding="utf-8")
    return rules


def test_the_project_skills_are_checked_even_on_a_new_computer():
    result = _run("--check")
    assert result.returncode == 0 and "editar-reels" in result.stdout and "feedback-reloop" in result.stdout, result.stdout


def test_missing_or_divergent_project_instructions_cannot_pass_the_commit_gate():
    with tempfile.TemporaryDirectory() as root:
        rules = _project(root)
        assert _run("--check", "--reglas", str(rules)).returncode == 0
        entry = Path(root) / ".agents/skills/editar-reels/SKILL.md"
        original = entry.read_text(encoding="utf-8")
        for bad in ("", original.replace("editar-reels", "otro"), original+"- Preferencia suelta\n",
                    original.replace("# Operación", "# Otro flujo"), original.replace("skill-rules/", "otra/")):
            entry.write_text(bad, encoding="utf-8")
            result = _run("--check", "--reglas", str(rules))
            assert result.returncode == 1 and "editar-reels" in result.stdout, (bad, result.stdout)
            assert entry.read_text(encoding="utf-8") == bad
        entry.unlink()
        assert _run("--check", "--reglas", str(rules)).returncode == 1


def test_a_missing_project_guide_breaks_both_pointers():
    with tempfile.TemporaryDirectory() as root:
        rules = _project(root)
        (rules / "feedback-reloop.md").unlink()
        result = _run("--check", "--reglas", str(rules))
        assert result.returncode == 1 and "feedback-reloop" in result.stdout, result.stdout


def run_all():
    tests = [(name, function) for name, function in sorted(globals().items()) if name.startswith("test_") and callable(function)]
    failures = 0
    for name, function in tests:
        try:
            function()
            print(f"  ✔ {name}")
        except Exception:
            failures += 1
            print(f"  ✘ {name}\n{traceback.format_exc()}")
    print(f"{len(tests) - failures}/{len(tests)} pruebas pasaron")
    return failures


if __name__ == "__main__":
    sys.exit(1 if run_all() else 0)
