"""Portabilidad del commit auditado contra lo que promete el kit (Windows, Mac y Linux).

  1. git grep de rutas absolutas y de cosas que solo existen en Windows.
  2. Las fuentes del motor salen de C:/Windows/Fonts: se simula una compu sin esa carpeta (WINDIR inexistente).
  3. reel_v5.cortes.json guarda rutas con «\\»: se resuelven como lo haría Python en Mac o Linux (posixpath).
  4. .claude/settings.json apunta a una carpeta fija: en otra copia del repo, el hook corre el script de otra carpeta.

Uso, desde la raíz del repo:  ~/editar-con-ia/python/Scripts/python.exe audit/repro/portability.py
"""
import json
import os
import posixpath
import subprocess
import sys
from pathlib import Path

import common

PORTABILITY_PATTERN = r"C:/|C:\\\\|WINDIR|Users/guido|python\.exe|ffmpeg\.exe|Windows/Fonts"
FONT_CONSTANTS = ("FONT_GROTESK", "FONT_HEAVY", "FONT_SERIF", "FONT_UI", "FONT_UI_SEMIBOLD")
MISSING_WINDOWS_FOLDER = "C:/carpeta-que-no-existe"
MAC_PROJECT_FOLDER = "/Users/persona/Documents/Editar con IA/3 Editados/EXEN6302"
MANIFEST = common.PROJECT_FOLDER / "reel_v5.cortes.json"
HAND_WRITTEN_MANIFEST = common.PROJECT_FOLDER / "EXEN6302_corte_v3.cortes.json"
RENDER_SPRITE_PROBE = ("import sys; sys.path.insert(0, sys.argv[1]); import typography; "
                       "typography.render_sprite('hola', typography.GROTESK, 80, (255, 255, 255))")


def grep_section():
    common.section(1, 4, f"git grep en {common.SNAPSHOT_COMMIT}: rutas absolutas y cosas solo de Windows")
    result = subprocess.run(["git", "grep", "-n", "-E", PORTABILITY_PATTERN, common.SNAPSHOT_COMMIT, "--", ".", ":!auditoria"],
                            cwd=common.REPO, capture_output=True, text=True, encoding="utf-8", errors="replace")
    lines = [line.split(":", 1)[1] if line.startswith(common.SNAPSHOT_COMMIT) else line for line in result.stdout.splitlines()]
    for line in lines:
        print(f"  {line[:150]}")
    print(f"  {len(lines)} líneas")


def fonts_section():
    common.section(2, 4, "Fuentes: el motor sin C:/Windows/Fonts (lo que pasa en Mac y en Linux)")
    import constants
    for name in FONT_CONSTANTS:
        path = getattr(constants, name)
        print(f"  {name:<17} {path}  {'(existe acá)' if os.path.exists(path) else '(no existe)'}")
    kit_fonts = sorted(path.name for path in (common.KIT_FOLDER / "fuentes").glob("*.*tf"))
    print(f"  fuentes que trae el kit en ~/editar-con-ia/fuentes: {', '.join(kit_fonts) or 'ninguna'}")
    environment = {**os.environ, "WINDIR": MISSING_WINDOWS_FOLDER, "PYTHONIOENCODING": "utf-8"}
    result = subprocess.run([sys.executable, "-c", RENDER_SPRITE_PROBE, str(common.ENGINE_FOLDER)], capture_output=True, text=True,
                            encoding="utf-8", errors="replace", env=environment)
    last_line = (result.stderr.strip().splitlines() or ["(sin error)"])[-1]
    print(f"  con WINDIR={MISSING_WINDOWS_FOLDER}: código {result.returncode} · {last_line}")


def manifest_section():
    common.section(3, 4, "reel_v5.cortes.json (lo escribió render.py:112 con os.path.relpath) leído en Mac o Linux")
    for path in (MANIFEST, HAND_WRITTEN_MANIFEST):
        manifest = json.loads(path.read_text(encoding="utf-8"))
        source = manifest["fuente"]
        resolved = posixpath.normpath(posixpath.join(MAC_PROJECT_FOLDER, source))
        reaches_raw = resolved.endswith("/2 Crudos/EXEN6302.MP4") and ".." not in resolved
        outcome = "apunta al crudo" if reaches_raw else "no existe: las barras invertidas quedan como parte del nombre"
        print(f"  {path.name}: «fuente» = {source!r}")
        print(f"      en Mac/Linux se resuelve a {resolved!r} → {outcome}")


def settings_section():
    common.section(4, 4, ".claude/settings.json: el hook apunta a esta compu y a esta carpeta")
    settings = json.loads((common.SNAPSHOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    hook = settings["hooks"]["PreToolUse"][0]["hooks"][0]
    script = Path(hook["args"][0])
    print(f"  command: {hook['command']}")
    print(f"  args:    {hook['args'][0]}")
    print(f"  copia del repo en {common.SNAPSHOT}:")
    inside = common.SNAPSHOT in script.parents
    print(f"      su hook correría {script} → {'el de la copia' if inside else 'el script de OTRA carpeta (la original), no el de la copia'}")
    print("  en Mac, Linux u otro usuario de Windows ese python.exe no existe: según la documentación de hooks,")
    print("  un comando que no arranca es un error no bloqueante y el comando sigue (la subida pasa sin verificar)")


def main():
    common.banner("Portabilidad (Windows, Mac y Linux)")
    grep_section()
    fonts_section()
    manifest_section()
    settings_section()
    return 0


if __name__ == "__main__":
    sys.exit(main())
