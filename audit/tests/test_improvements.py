"""Pruebas del registro de mejoras (audit/improvements.json → audit/IMPROVEMENTS.md).

Correr con el Python del kit:  python audit/tests/test_improvements.py
"""
import copy
import json
import os
import subprocess
import sys
import tempfile
import traceback

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import improvements  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

PROGRAM = os.path.join(improvements.REGISTRY_FOLDER, "improvements.py")
VALID = {
    "schema_version": 1,
    "items": [
        {"id": "T1", "title": "Algo hecho", "area": "transcription", "impact": "high", "status": "done",
         "source": "prueba", "evidence": "medido | con barra", "date": "2026-11-26", "commit": None,
         "verified_by": "una prueba", "files": ["audit/improvements.py"]},
        {"id": "C1", "title": "Algo pendiente", "area": "cutting", "impact": "medium", "status": "pending",
         "source": "prueba", "evidence": "visto", "depends_on": ["T1"], "next_step": "hacerlo"},
        {"id": "C2", "title": "Otro pendiente más urgente", "area": "cutting", "impact": "high", "status": "pending",
         "source": "prueba", "evidence": "visto"},
    ],
    "renamed_paths": [["viejo/", "audit/"], ["viejo/<x>.md", "audit/<x>.md"]],
}


def _with(change):
    registry = copy.deepcopy(VALID)
    change(registry)
    return registry


def _fake_audit_folder(repository):
    """Un repo de prueba con su carpeta audit/ (las rutas del registro se validan contra la carpeta de arriba)."""
    folder = os.path.join(repository, "audit")
    os.makedirs(folder)
    return folder


def _run(*arguments):
    env = dict(os.environ)
    env.pop("PYTHONIOENCODING", None)
    return subprocess.run([sys.executable, PROGRAM, *arguments], capture_output=True, text=True, encoding="utf-8", env=env)


def test_the_real_registry_is_valid_and_its_markdown_is_up_to_date():
    result = _run("--check")
    assert result.returncode == 0, result.stderr + result.stdout


def test_a_valid_registry_has_no_problems():
    assert improvements.validate(VALID, improvements.REPO_FOLDER) == []


def test_a_regenerated_folder_that_git_ignores_is_valid_in_a_fresh_clone():
    # audit/outputs/ no se versiona (la arma audit/repro/run_all.py): en un clon nuevo no existe y el hook de
    # pre-commit no tiene que frenar los commits por eso.
    registry = _with(lambda registry: registry["renamed_paths"].append(["auditoria/salidas/", "audit/outputs/"]))
    with tempfile.TemporaryDirectory() as fresh_clone:
        _fake_audit_folder(fresh_clone)
        problems = improvements.validate(registry, fresh_clone)
    assert not any("audit/outputs/" in problem for problem in problems), problems


def test_each_kind_of_mistake_is_reported():
    cases = [
        (lambda registry: registry["items"].append(copy.deepcopy(registry["items"][0])), "el id está repetido"),
        (lambda registry: registry["items"][1].update(status="hecho"), "«status» vale «hecho»"),
        (lambda registry: registry["items"][0].pop("verified_by"), "una mejora hecha necesita «verified_by»"),
        (lambda registry: registry["items"][0].pop("commit"), "necesita «commit»"),
        (lambda registry: registry["items"][1].update(depends_on=["Z9"]), "depende de «Z9»"),
        (lambda registry: registry["items"][0].update(files=["no/existe.py"]), "nombra «no/existe.py», que no existe"),
        (lambda registry: registry["items"][0].update(date="26/11/2026"), "AAAA-MM-DD"),
        (lambda registry: registry["items"][0].update(commit="no-es-un-hash"), "hash del commit"),
        (lambda registry: registry["renamed_paths"].append(["a/", "tampoco/existe/"]), "«tampoco/existe/» no existe"),
        (lambda registry: registry["items"][2].update(id="c2"), "letra mayúscula y un número"),
    ]
    for change, expected in cases:
        problems = improvements.validate(_with(change), improvements.REPO_FOLDER)
        assert any(expected in problem for problem in problems), f"esperaba «{expected}» en {problems}"


def test_the_markdown_lists_done_work_with_its_proof_and_pending_work_by_area_and_impact():
    markdown = improvements.render(VALID)
    assert "*sin commit todavía*" in markdown and "medido \\| con barra" in markdown
    assert "**Resumen:** 1 hechas (1 sin commit todavía) · 0 en curso · 2 pendientes (alto 1, medio 1, bajo 0)." in markdown
    pending = markdown.split("## Pendiente (2)")[1]
    assert "### Corte" in pending and pending.index("C2.") < pending.index("C1."), "lo de impacto alto va primero"
    assert "*Depende de:* T1." in pending and "*Próximo paso:* hacerlo" in pending
    assert "| `viejo/<x>.md` | `audit/<x>.md` |" in markdown


def test_check_fails_when_the_markdown_is_stale_and_writing_fixes_it():
    with tempfile.TemporaryDirectory() as repository:
        folder = _fake_audit_folder(repository)
        registry_path = os.path.join(folder, "improvements.json")
        markdown_path = os.path.join(folder, "IMPROVEMENTS.md")
        registry = _with(lambda registry: registry["items"][0].update(files=[]))
        with open(registry_path, "w", encoding="utf-8") as registry_file:
            json.dump(registry, registry_file)
        stale = _run("--check", "--registro", registry_path, "--markdown", markdown_path)
        written = _run("--registro", registry_path, "--markdown", markdown_path)
        fresh = _run("--check", "--registro", registry_path, "--markdown", markdown_path)
    assert stale.returncode == 1 and "no está al día" in stale.stderr and "audit/improvements.py" in stale.stderr
    assert written.returncode == 0 and "actualizado" in written.stdout
    assert fresh.returncode == 0


def test_an_invalid_registry_exits_1_listing_every_problem():
    with tempfile.TemporaryDirectory() as repository:
        folder = _fake_audit_folder(repository)
        registry_path = os.path.join(folder, "improvements.json")
        broken = _with(lambda registry: (registry["items"][0].update(files=[]), registry["items"][1].update(status="x"),
                                         registry["items"][2].pop("evidence")))
        with open(registry_path, "w", encoding="utf-8") as registry_file:
            json.dump(broken, registry_file)
        result = _run("--check", "--registro", registry_path, "--markdown", os.path.join(folder, "IMPROVEMENTS.md"))
    assert result.returncode == 1 and "2 problema(s)" in result.stderr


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
