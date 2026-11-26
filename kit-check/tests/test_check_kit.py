"""Pruebas de kit-check/: la versión del kit con la que se probó slate y las skills que deja el instalador.

Correr con el Python del kit:  python kit-check/tests/test_check_kit.py
Todo se prueba en carpetas temporales. Dos pruebas usan el instalador real de la carpeta (instalador/instalar.py) y la
última mira el kit instalado de verdad (sin cambiarlo); si no están en esta compu, se omiten.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import traceback

KIT_CHECK_FOLDER = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
REPO_FOLDER = os.path.dirname(KIT_CHECK_FOLDER)
sys.path.insert(0, KIT_CHECK_FOLDER)

import kit_state  # noqa: E402
import skill_copies  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

PROGRAM = os.path.join(KIT_CHECK_FOLDER, "check_kit.py")
REAL_INSTALLER = os.path.join(REPO_FOLDER, "instalador", "instalar.py")
# Como feedback-doom: nombra la marca en una oración y no tiene la sección «Mis reglas»
SENTENCE_SKILL = ("---\nname: feedback-doom\n---\n# Feedback\n\n1. Subí la versión con "
                  "`~/editar-con-ia/python/bin/python doom.py subir`.\n"
                  "2. Guardá lo aprendido en la sección `## Mis reglas` de la skill que corresponda.\n"
                  "- Una viñeta del kit.\n- Otra viñeta del kit.\n\n## Después\nAbrí la carpeta con `open \"<carpeta>\"`.\n")
SECTION_SKILL = ("---\nname: editar-reels\n---\n# Reels\n\n## 1. Método\n- Paso del kit.\n\n## Mis reglas\n"
                 "(Acá se suman las correcciones que dejes en DOOM, con la fecha. Si alguna choca, gana la tuya.)\n")
POINTER = ("- **Las reglas propias de esta skill están en el repo de la carpeta de trabajo: `skill-rules/editar-reels.md`.** "
           "Leelas antes de usar la skill.")


class Skipped(Exception):
    """La prueba no se puede correr en esta compu: se informa, no cuenta como falla."""


def _write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as target:
        target.write(text)


def _read(path):
    with open(path, encoding="utf-8") as source:
        return source.read()


def _run(*arguments, environment=None):
    env = {**os.environ, "NO_COLOR": "1", **(environment or {})}
    env.pop("PYTHONIOENCODING", None)
    return subprocess.run([sys.executable, PROGRAM, *arguments], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env)


def _fake_kit(root, version="2.7.4", doom_text="print('doom')\n", sherpa="1.13.8"):
    """Un kit mínimo: el marcador de versión, un archivo seguido y el .dist-info de un paquete."""
    kit_home = os.path.join(root, "editar-con-ia")
    _write(os.path.join(kit_home, kit_state.INSTALLED_MARKER), f"version={version} (2026-11-23)\nsistema=Windows\n")
    _write(os.path.join(kit_home, "herramientas", "doom.py"), doom_text)
    os.makedirs(os.path.join(kit_home, "python", "Lib", "site-packages", f"sherpa_onnx-{sherpa}.dist-info"))
    return kit_home


def _tested_file(root, kit_home):
    tested = {"version": "2.7.4", "tested_on": "2026-11-26",
              "files": {"~/editar-con-ia/herramientas/doom.py": {
                  "sha256": kit_state.fingerprint(os.path.join(kit_home, "herramientas", "doom.py")),
                  "used_by": ["verification/pre_upload_hook.py"], "review": "la gramática de doom.py subir"}},
              "packages": {"sherpa-onnx": {"version": "1.13.8", "review": "la transcripción"}}}
    path = os.path.join(root, "tested_kit.json")
    _write(path, json.dumps(tested, ensure_ascii=False, indent=2))
    return path


def _work_folder(root, skills):
    """Carpeta de trabajo con instalador/skills y las skills instaladas (texto del instalador → texto instalado)."""
    work, installed = os.path.join(root, "carpeta"), os.path.join(root, "skills")
    for name, (installer_text, installed_text) in skills.items():
        _write(os.path.join(work, "instalador", "skills", name, "SKILL.md"), installer_text)
        if installed_text is not None:
            _write(os.path.join(installed, name, "SKILL.md"), installed_text)
    os.makedirs(installed, exist_ok=True)
    os.makedirs(work, exist_ok=True)
    return work, installed


INSTALLER_ADAPTATIONS = {"win32": "installer.adaptar_a_windows(folder)\n",
                         "linux": "installer.adaptar_a_linux(folder)\n",
                         "darwin": ""}       # en Mac el instalador deja las skills como vienen


def _platform_key(platform):
    return next((key for key in INSTALLER_ADAPTATIONS if platform.startswith(key)), "darwin")


def _install_with_real_installer(installer_text, previous_text, platform="win32"):
    """Lo que deja el instalador real del kit al actualizar una skill (instalar.py, función «skills»), con la
    adaptación del sistema que se pide (la del instalador real para ese sistema)."""
    if not os.path.exists(REAL_INSTALLER):
        raise Skipped("no está instalador/instalar.py en esta carpeta")
    with tempfile.TemporaryDirectory() as root:
        old_skill, new_skill = os.path.join(root, "vieja", "SKILL.md"), os.path.join(root, "nueva", "SKILL.md")
        _write(old_skill, previous_text)
        _write(new_skill, installer_text)
        snippet = (
            "import importlib.util, os, sys\n"
            f"spec = importlib.util.spec_from_file_location('kit_installer', {REAL_INSTALLER!r})\n"
            "installer = importlib.util.module_from_spec(spec); spec.loader.exec_module(installer)\n"
            f"kept = installer.reglas_guardadas({old_skill!r})\n"
            f"folder = {os.path.dirname(new_skill)!r}\n"
            + INSTALLER_ADAPTATIONS[_platform_key(platform)] +
            "if kept:\n"
            f"    text = open({new_skill!r}, encoding='utf-8').read()\n"
            f"    open({new_skill!r}, 'w', encoding='utf-8', newline='\\n').write(text.rstrip() + '\\n' + kept + '\\n')\n")
        result = subprocess.run([sys.executable, "-c", snippet], capture_output=True, text=True, encoding="utf-8",
                                errors="replace")
        assert result.returncode == 0, f"no pude correr el instalador real:\n{result.stderr}"
        return _read(new_skill)


def test_the_fingerprint_does_not_depend_on_line_endings():
    with tempfile.TemporaryDirectory() as root:
        unix, windows = os.path.join(root, "unix.py"), os.path.join(root, "windows.py")
        with open(unix, "wb") as target:
            target.write(b"a = 1\nb = 2\n")
        with open(windows, "wb") as target:
            target.write(b"a = 1\r\nb = 2\r\n")
        assert kit_state.fingerprint(unix) == kit_state.fingerprint(windows)
        with open(windows, "wb") as target:
            target.write(b"a = 1\r\nb = 3\r\n")
        assert kit_state.fingerprint(unix) != kit_state.fingerprint(windows)


def test_the_real_installer_duplicates_a_skill_that_names_the_section_in_a_sentence_and_the_check_repairs_it():
    # El comando compara con la adaptación del sistema en el que corre: la skill se instala con esa misma.
    adapted = skill_copies.adapt(SENTENCE_SKILL, sys.platform)
    broken = _install_with_real_installer(SENTENCE_SKILL, adapted, sys.platform)
    assert len(broken) > len(adapted), "el instalador real ya no repite el texto: K1 se puede cerrar"
    comparison = skill_copies.compare("feedback-doom", SENTENCE_SKILL, broken, sys.platform)
    assert comparison.outcome == skill_copies.DUPLICATED_TAIL, comparison
    assert comparison.repaired_text == adapted, "la reparación deja la skill igual a la copia del instalador"
    with tempfile.TemporaryDirectory() as root:
        work, installed = _work_folder(root, {"feedback-doom": (SENTENCE_SKILL, broken)})
        kit_home = _fake_kit(root)
        tested = _tested_file(root, kit_home)
        before = _run("--check", "--kit", kit_home, "--carpeta", work, "--skills", installed, "--probado", tested)
        repaired = _run("--reparar", "--kit", kit_home, "--carpeta", work, "--skills", installed, "--probado", tested)
        after = _run("--check", "--kit", kit_home, "--carpeta", work, "--skills", installed, "--probado", tested)
        repaired_text = _read(os.path.join(installed, "feedback-doom", "SKILL.md"))
        backups = os.listdir(os.path.join(kit_home, skill_copies.BACKUP_FOLDER))
    assert before.returncode == 1 and "--reparar" in before.stdout, before.stdout
    assert repaired.returncode == 0 and "reparada" in repaired.stdout, repaired.stdout
    assert after.returncode == 0, after.stdout
    assert repaired_text == adapted and len(backups) == 1


def test_a_skill_with_its_rules_section_survives_the_real_installer_with_the_pointer():
    for platform in ("win32", "linux", "darwin"):
        previous = skill_copies.adapt(SECTION_SKILL, platform) + POINTER + "\n"
        updated = _install_with_real_installer(SECTION_SKILL, previous, platform)
        assert POINTER in updated, platform
        assert skill_copies.compare("editar-reels", SECTION_SKILL, updated, platform).outcome == skill_copies.SAME, platform


def test_the_duplicated_tail_is_detected_with_every_system_adaptation():
    # Codex en el PR 1: en Mac o Linux, una skill adaptada a Windows salía «distinta» y no se reparaba.
    for platform in ("win32", "linux", "darwin"):
        adapted = skill_copies.adapt(SENTENCE_SKILL, platform)
        broken = _install_with_real_installer(SENTENCE_SKILL, adapted, platform)
        comparison = skill_copies.compare("feedback-doom", SENTENCE_SKILL, broken, platform)
        assert comparison.outcome == skill_copies.DUPLICATED_TAIL and comparison.repaired_text == adapted, platform


def test_the_adaptation_matches_what_the_real_installer_writes_on_windows():
    installed = _install_with_real_installer(SENTENCE_SKILL, "")
    assert installed == skill_copies.adapt(SENTENCE_SKILL, "win32")
    assert "Scripts/python.exe" in installed and 'explorer "<carpeta>"' in installed


def test_linux_and_mac_adaptations():
    linux = skill_copies.adapt(SENTENCE_SKILL, "linux")
    assert 'xdg-open "<carpeta>"' in linux and "python/bin/python" in linux
    assert skill_copies.adapt(SENTENCE_SKILL, "darwin") == SENTENCE_SKILL


def test_a_hand_edited_skill_is_reported_and_never_repaired():
    edited = skill_copies.adapt(SENTENCE_SKILL, "win32").replace("Una viñeta del kit.", "Una viñeta cambiada a mano.")
    comparison = skill_copies.compare("feedback-doom", SENTENCE_SKILL, edited, "win32")
    assert comparison.outcome == skill_copies.DIFFERENT and "línea" in comparison.detail
    try:
        skill_copies.repair(comparison, tempfile.gettempdir(), tempfile.gettempdir())
    except ValueError as error:
        assert "feedback-doom" in str(error)
    else:
        raise AssertionError("una skill cambiada a mano no se repara sola")


def test_a_missing_skill_is_reported():
    comparison = skill_copies.compare("ugly-ads", SENTENCE_SKILL, None, "win32")
    assert comparison.outcome == skill_copies.NOT_INSTALLED


def test_a_changed_file_or_package_says_what_to_review_and_anotar_records_the_new_kit():
    with tempfile.TemporaryDirectory() as root:
        kit_home = _fake_kit(root)
        tested = _tested_file(root, kit_home)
        work, installed = _work_folder(root, {})
        same = _run("--check", "--kit", kit_home, "--carpeta", work, "--skills", installed, "--probado", tested)
        _write(os.path.join(kit_home, kit_state.INSTALLED_MARKER), "version=2.8.0 (2026-12-01)\n")
        _write(os.path.join(kit_home, "herramientas", "doom.py"), "print('doom nuevo')\n")
        shutil.rmtree(os.path.join(kit_home, "python", "Lib", "site-packages", "sherpa_onnx-1.13.8.dist-info"))
        os.makedirs(os.path.join(kit_home, "python", "Lib", "site-packages", "sherpa_onnx-1.14.0.dist-info"))
        changed = _run("--check", "--kit", kit_home, "--carpeta", work, "--skills", installed, "--probado", tested)
        as_json = _run("--check", "--json", "--kit", kit_home, "--carpeta", work, "--skills", installed, "--probado", tested)
        recorded = _run("--anotar", "--kit", kit_home, "--carpeta", work, "--skills", installed, "--probado", tested)
        after = _run("--check", "--kit", kit_home, "--carpeta", work, "--skills", installed, "--probado", tested)
        saved = json.loads(_read(tested))
    assert same.returncode == 0, same.stdout
    assert changed.returncode == 1
    assert "2.8.0" in changed.stdout and "doom.py: cambió" in changed.stdout and "la gramática de doom.py subir" in changed.stdout
    assert "1.13.8 → 1.14.0" in changed.stdout
    document = json.loads(as_json.stdout)
    assert document["ok"] is False and {finding["status"] for finding in document["findings"]} >= {"aviso"}
    assert recorded.returncode == 0 and after.returncode == 0, after.stdout
    assert saved["version"] == "2.8.0" and saved["packages"]["sherpa-onnx"]["version"] == "1.14.0"
    assert saved["files"]["~/editar-con-ia/herramientas/doom.py"]["review"] == "la gramática de doom.py subir"


def test_without_carpeta_it_uses_the_work_folder_the_kit_wrote_in_its_marker():
    # Desde un worktree o un clon no hay instalador/: vale la carpeta que anotó el kit al instalarse («kit=…»).
    with tempfile.TemporaryDirectory() as root:
        work, installed = _work_folder(root, {"feedback-doom": (SENTENCE_SKILL, skill_copies.adapt(SENTENCE_SKILL) + "x\n")})
        kit_home = _fake_kit(root)
        with open(os.path.join(kit_home, kit_state.INSTALLED_MARKER), "a", encoding="utf-8") as marker:
            marker.write(f"kit={work}\n")
        tested = _tested_file(root, kit_home)
        result = _run("--check", "--kit", kit_home, "--skills", installed, "--probado", tested)
    assert kit_state.installed_work_folder(kit_home) is None, "la carpeta temporal ya no existe"
    assert result.returncode == 1 and "feedback-doom" in result.stdout and "instalador/skills" not in result.stdout, result.stdout


def test_without_the_kit_there_is_nothing_to_compare_and_usage_errors_exit_2():
    with tempfile.TemporaryDirectory() as root:
        empty_kit = os.path.join(root, "sin-kit")
        os.makedirs(empty_kit)
        result = _run("--check", "--kit", empty_kit, "--carpeta", root)
        wrong = _run("--kit", os.path.join(root, "no-existe"))
        unknown = _run("--anota")
    assert result.returncode == 0 and "no está instalado" in result.stdout, result.stdout
    assert wrong.returncode == 2 and "no es una carpeta" in wrong.stderr
    assert unknown.returncode == 2 and "no conozco" in unknown.stderr


def test_the_installed_kit_is_the_one_slate_was_tested_with():
    if kit_state.installed_version() is None:
        raise Skipped("el kit no está instalado en esta compu")
    result = _run("--check")
    assert result.returncode == 0, ("el kit instalado no es el que se probó con slate: revisá lo que dice y después "
                                    f"corré python kit-check/check_kit.py --anotar\n{result.stdout}")


def run_all():
    tests = [(name, function) for name, function in sorted(globals().items()) if name.startswith("test_") and callable(function)]
    failures = skipped = 0
    for name, function in tests:
        try:
            function()
            print(f"  ✔ {name}")
        except Skipped as reason:
            skipped += 1
            print(f"  · {name} (omitida: {reason})")
        except Exception:
            failures += 1
            print(f"  ✘ {name}\n{traceback.format_exc()}")
    ran = len(tests) - skipped
    print(f"{ran - failures}/{ran} pruebas pasaron" + (f", {skipped} omitida(s)" if skipped else ""))
    return failures


if __name__ == "__main__":
    sys.exit(1 if run_all() else 0)
