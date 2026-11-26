"""Rompe a propósito cada comportamiento clave en una copia temporal del repo y mira si algún test lo detecta.

Para cada mutación: copia el árbol del commit auditado (git archive, ver comun.py) a una carpeta temporal, cambia un
fragmento exacto de un archivo, corre las dos suites con el Python del kit y anota qué pruebas fallan. Si no falla
ninguna, la mutación «sobrevive»: ese comportamiento no está protegido por los tests. El repo no se toca.

Uso, desde la raíz del repo:  ~/editar-con-ia/python/Scripts/python.exe auditoria/repro/mutaciones.py
Con AUDITORIA_COMMIT=arbol usa otra tanda, sobre los arreglos del hook y del verificador (solo Verificacion/ y su suite).
"""
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass

import comun

ENGINE_SUITE = "Estilos/estilo_kinetico/tests/test_estilo_kinetico.py"
VERIFICATION_SUITE = "Verificacion/tests/test_verificacion.py"
FIXES_MODE = comun.AUDITED_COMMIT == comun.WORKING_TREE
SUITES = (VERIFICATION_SUITE,) if FIXES_MODE else (ENGINE_SUITE, VERIFICATION_SUITE)
CODE_FOLDERS = ("Verificacion",)
SUITE_TIMEOUT_SECONDS = 300
FAILED_TEST_PREFIX = "  ✘ "


@dataclass
class Mutation:
    behavior: str
    path: str
    original: str
    replacement: str
    description: str


MUTATIONS = [
    # Espacio normal entre palabras (regla de Guido)
    Mutation("espacio entre palabras", "Estilos/estilo_kinetico/text_layers.py",
             "x_cursor += sprite.width + space\n", "x_cursor += sprite.width + space * 3\n",
             "las líneas reparten las palabras con huecos 3 veces más grandes"),
    Mutation("espacio entre palabras", "Estilos/estilo_kinetico/constants.py",
             "WORD_SPACE_EM = 0.20", "WORD_SPACE_EM = 0.80",
             "el espacio «normal» pasa a 0,8 em (huecos grandes en todo texto)"),
    Mutation("espacio entre palabras", "Estilos/estilo_kinetico/typography.py",
             "cursor += font.getlength(character) + style.tracking_em * size",
             "cursor += font.getlength(character) + (style.tracking_em + 0.12) * size",
             "las letras se dibujan más separadas que el ancho medido: las palabras se pisan"),
    # Líneas que no se enciman
    Mutation("líneas sin encimarse", "Estilos/estilo_kinetico/text_layers.py",
             "box_top = previous_ink_bottom + TITLE_LINE_GAP_EM * min(size, previous_size) - ink_top",
             "box_top = previous_ink_bottom - 0.35 * size - ink_top",
             "cada línea de título sube 0,35 em sobre la anterior"),
    Mutation("líneas sin encimarse", "Estilos/estilo_kinetico/constants.py",
             "STACK_LINE_ADVANCE_EM = 0.80", "STACK_LINE_ADVANCE_EM = 0.40",
             "las pilas de palabras avanzan media línea: se enciman"),
    # Cortes que se comen palabras
    Mutation("cortes que se comen palabras", "Verificacion/chequeos.py",
             "if not inside and margin >= MIN_TAIL_AFTER_WORD_SECONDS:", "if not inside and margin >= 0.0:",
             "acepta cualquier aire después de la última palabra"),
    Mutation("cortes que se comen palabras", "Verificacion/chequeos.py",
             "for problem in (_in_point_problem(analysis, words, start), _out_point_problem(analysis, words, end)):",
             "for problem in (_out_point_problem(analysis, words, end),):",
             "deja de revisar el principio de cada tramo"),
    Mutation("cortes que se comen palabras", "Verificacion/umbrales.py",
             "SIBILANT_EXCESS_DB = 12.0", "SIBILANT_EXCESS_DB = 40.0",
             "la «s» cortada de «profesión» (+32 dB en la v2 real) deja de contar como voz"),
    Mutation("cortes que se comen palabras", "Verificacion/umbrales.py",
             "VOICE_EXCESS_DB = 9.0", "VOICE_EXCESS_DB = 5.0",
             "el corte bueno de «trabajar» (+7 dB en la v3 real) pasa a contar como palabra cortada"),
    Mutation("cortes que se comen palabras", "Verificacion/chequeos.py",
             'source = os.path.normpath(os.path.join(folder, manifest["fuente"]))', 'source = manifest["fuente"]',
             "la «fuente» del .cortes.json se resuelve desde la carpeta actual y no desde el manifiesto"),
    Mutation("cortes que se comen palabras", "Verificacion/chequeos.py",
             "cuts_path = cuts_path or default_companion(reel_path, CUTS_MANIFEST_SUFFIX)", "cuts_path = cuts_path",
             "nunca busca el <reel>.cortes.json que está al lado del reel"),
    Mutation("cortes que se comen palabras", "Estilos/estilo_kinetico/render.py",
             "manifest[key] = os.path.relpath(absolute, target_folder)", "manifest[key] = manifest[key]",
             "el render copia el .cortes.json sin reescribir sus rutas relativas"),
    # Final del video
    Mutation("final con la última palabra completa", "Verificacion/umbrales.py",
             "MIN_END_TAIL_SECONDS = 0.15", "MIN_END_TAIL_SECONDS = 0.0",
             "acepta que la última palabra termine en el último cuadro"),
    Mutation("final con la última palabra completa", "Verificacion/chequeos.py",
             "    if voice_on:\n        problems.append(f\"el video termina",
             "    if False:\n        problems.append(f\"el video termina",
             "deja de mirar si la voz sigue sonando al final"),
    # Bloqueo del hook
    Mutation("bloqueo del hook", "Verificacion/hook_antes_de_subir.py",
             "EXIT_BLOCK = 2", "EXIT_BLOCK = 1",
             "sale con 1 al bloquear (Claude Code solo bloquea con 2)"),
    Mutation("bloqueo del hook", "Verificacion/hook_antes_de_subir.py",
             "sys.stderr.buffer.write(message.encode(", "sys.stdout.buffer.write(message.encode(",
             "el motivo del bloqueo sale por stdout (Claude solo lee stderr con el código 2)"),
    Mutation("bloqueo del hook", "Verificacion/hook_antes_de_subir.py",
             'if drive_match and os.name == "nt":', "if False:",
             "deja de traducir /c/Users/... de Git Bash a C:/Users/..."),
    Mutation("bloqueo del hook", "Verificacion/hook_antes_de_subir.py",
             'if path.startswith("$HOME"):', "if False:",
             "deja de entender rutas con $HOME"),
    Mutation("bloqueo del hook", "Verificacion/hook_antes_de_subir.py",
             'reports.append(f"No pude verificar «{video}»: {error}")', "pass",
             "si la verificación falla, deja subir sin avisar"),
    Mutation("bloqueo del hook", "Verificacion/hook_antes_de_subir.py",
             "if any(result.status == ERROR for result in results):",
             'if any(result.status == ERROR and result.name != "Cortes" for result in results):',
             "ignora los errores de cortes (las palabras cortadas en el medio del reel)"),
    Mutation("bloqueo del hook", "Verificacion/hook_antes_de_subir.py",
             'CHANGE_DIRECTORY_COMMANDS = {"cd", "set-location", "pushd"}',
             'CHANGE_DIRECTORY_COMMANDS = {"set-location", "pushd"}',
             "deja de seguir los cd del comando"),
    # Formato, peso y volumen
    Mutation("formato, peso y volumen", "Verificacion/chequeos.py",
             'if (info["width"], info["height"]) != EXPECTED_SIZE:', "if False:",
             "acepta cualquier tamaño de video"),
    Mutation("formato, peso y volumen", "Verificacion/chequeos.py",
             "if megabytes > MAX_FILE_MEGABYTES:", "if False:",
             "acepta cualquier peso"),
    Mutation("formato, peso y volumen", "Verificacion/chequeos.py",
             "if abs(loudness_lufs - TARGET_LOUDNESS_LUFS) <= LOUDNESS_TOLERANCE_LU:", "if True:",
             "cualquier volumen da OK"),
    # Texto detrás de la persona y sonido
    Mutation("texto detrás de la persona", "Estilos/estilo_kinetico/render.py",
             "canvas = Image.composite(canvas, layered, mask)", "canvas = Image.composite(layered, canvas, mask)",
             "el texto «detrás» queda delante de la cara y desaparece del fondo"),
    Mutation("texto detrás de la persona", "Estilos/estilo_kinetico/segmentation.py",
             "SATURATION_THRESHOLD = 0.17", "SATURATION_THRESHOLD = 0.60",
             "la piel real (saturación 0,3–0,5) deja de contar como persona"),
    Mutation("mezcla de sonido", "Estilos/estilo_kinetico/sound.py",
             "    if peak > PEAK_LIMIT:\n        mix *= PEAK_LIMIT / peak\n", "",
             "la mezcla de voz + efectos puede saturar (sin límite de pico)"),
    # Control: algo que los tests sí cubren
    Mutation("control (encuadre)", "Estilos/estilo_kinetico/framing.py",
             "while not _covers_canvas(framing, zoom, source_size) and zoom < MAX_COVERAGE_ZOOM:",
             "while False:",
             "el zoom deja de cubrir el lienzo (bordes negros)"),
]


HOOK = "Verificacion/hook_antes_de_subir.py"
CHECKS = "Verificacion/chequeos.py"
FIX_MUTATIONS = [
    Mutation("contrato con Claude Code", HOOK, "EXIT_BLOCK = 2", "EXIT_BLOCK = 1",
             "sale con 1 al bloquear (Claude Code solo bloquea con 2)"),
    Mutation("contrato con Claude Code", HOOK, "sys.stderr.buffer.write(message.encode(", "sys.stdout.buffer.write(message.encode(",
             "el motivo del bloqueo sale por stdout (Claude solo lee stderr con el código 2)"),
    Mutation("encontrar el video", HOOK, 'if drive_match and os.name == "nt":', "if False:",
             "deja de traducir /c/Users/... de Git Bash"),
    Mutation("encontrar el video", HOOK, "if value is None and name.lower() == HOME_VARIABLE:", "if False:",
             "deja de entender $HOME"),
    Mutation("encontrar el video", HOOK, '            variables[match["name"].lower()] = _expand(match["value"], variables)[0]',
             "            pass", "olvida las variables asignadas en el mismo comando"),
    Mutation("encontrar el video", HOOK, 'shlex.shlex(command.replace(BASH_LINE_CONTINUATION, " "), posix=True',
             "shlex.shlex(command, posix=True", "no une las líneas continuadas con \\"),
    Mutation("encontrar el video", HOOK, 'POWERSHELL_PUNCTUATION = ";&|\\n"', 'POWERSHELL_PUNCTUATION = "&|\\n"',
             "en PowerShell el ; queda pegado a la carpeta del cd"),
    Mutation("fallar cerrado", HOOK, "    if not os.path.isfile(path):", "    if False:",
             "no avisa cuando el video no existe"),
    Mutation("fallar cerrado", HOOK, "        return Upload(origin, problem=SCALE_WITHOUT_VIDEO_ADVICE)", "        return Upload(origin)",
             "deja pasar «escala.py hacer» sin --video"),
    Mutation("fallar cerrado", HOOK, "        if not mentions_upload(raw):\n            return EXIT_ALLOW\n        exit_code = EXIT_BLOCK\n",
             "        return EXIT_ALLOW\n", "un error del hook deja pasar la subida"),
    Mutation("fallar cerrado", HOOK, '        return f"No pude verificar «{upload.video}»: {type(error).__name__}: {error}"',
             "        return None", "si la verificación falla, deja subir"),
    Mutation("qué se verifica", HOOK, 'NON_EXECUTING_COMMANDS = {"echo", "printf",', 'NON_EXECUTING_COMMANDS = {"printf",',
             "un echo que nombra la subida vuelve a bloquearse"),
    Mutation("qué se verifica", HOOK, "if upload.skill != REEL_SKILL and not looks_like_reel(probe_video(upload.video)):", "if False:",
             "vuelve a verificar carruseles, historias y videos horizontales como reels"),
    Mutation("lista de cortes", CHECKS, 'return CheckResult("Cortes", ERROR, f"no está la lista de cortes',
             'return CheckResult("Cortes", WARNING, f"no está la lista de cortes', "sin lista de cortes vuelve a ser solo un aviso"),
    Mutation("lista de cortes", CHECKS, '    return (isinstance(segment, (list, tuple)) and len(segment) == 2',
             '    return True or (isinstance(segment, (list, tuple)) and len(segment) == 2', "acepta segmentos con cualquier forma"),
    Mutation("lista de cortes", CHECKS, "source = os.path.normpath(os.path.join(folder, manifest[MANIFEST_SOURCE_KEY]))",
             "source = manifest[MANIFEST_SOURCE_KEY]", "la «fuente» se resuelve desde la carpeta actual y no desde la lista"),
    Mutation("lista de cortes", CHECKS, "cuts_path = cuts_path or os.path.splitext(reel_path)[0] + CUTS_MANIFEST_SUFFIX",
             'cuts_path = cuts_path or "no-existe" + CUTS_MANIFEST_SUFFIX', "no busca la lista al lado del reel"),
    Mutation("lista de cortes", CHECKS, 'return CheckResult("Cortes", WARNING, f"cortes sin revisar:',
             'return CheckResult("Cortes", ERROR, f"cortes sin revisar:', "«sin_cortes_verificables» deja de servir"),
]


def _copy_repository(target):
    """El árbol del commit auditado (no el de trabajo, que otra sesión puede estar cambiando). Con AUDITORIA_COMMIT=arbol,
    solo las carpetas de código del árbol de trabajo (nunca los videos de 2 Crudos ni de 3 Editados)."""
    if not FIXES_MODE:
        shutil.copytree(comun.SNAPSHOT, target)
        return
    for folder in CODE_FOLDERS:
        shutil.copytree(comun.REPO / folder, target / folder, ignore=shutil.ignore_patterns("__pycache__", "revision"))


def _run_suites(repository):
    failing = []
    crashed = False
    environment = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    for suite in SUITES:
        result = subprocess.run([sys.executable, str(repository / suite)], cwd=repository, capture_output=True, text=True,
                                encoding="utf-8", errors="replace", env=environment, timeout=SUITE_TIMEOUT_SECONDS)
        names = [line[len(FAILED_TEST_PREFIX):].strip() for line in result.stdout.splitlines()
                 if line.startswith(FAILED_TEST_PREFIX)]
        failing += names
        crashed = crashed or (result.returncode != 0 and not names)
    return failing, crashed


def main():
    comun.banner("Mutaciones: ¿qué protege cada test?")
    repository = comun.new_temp_folder("mutaciones") / "repo"
    _copy_repository(repository)
    print(f"  copia temporal del repo: {repository}")
    baseline, crashed = _run_suites(repository)
    if baseline or crashed:
        print(comun.paint(f"  ✘ la copia sin cambios ya falla ({baseline or 'error al correr'}): no se puede medir", "error"))
        return 1
    print("  copia sin cambios: las dos suites en verde")
    by_behavior = {}
    for number, mutation in enumerate(FIX_MUTATIONS if FIXES_MODE else MUTATIONS, start=1):
        target = repository / mutation.path
        pristine = target.read_text(encoding="utf-8")
        occurrences = pristine.count(mutation.original)
        if occurrences != 1:
            print(comun.paint(f"  ✘ mutación {number}: el fragmento aparece {occurrences} veces en {mutation.path}", "error"))
            return 1
        target.write_text(pristine.replace(mutation.original, mutation.replacement), encoding="utf-8")
        try:
            failing, crashed = _run_suites(repository)
        finally:
            target.write_text(pristine, encoding="utf-8")
        detected = bool(failing) or crashed
        label = "LA DETECTAN" if detected else "SOBREVIVE"
        killed, total = by_behavior.get(mutation.behavior, (0, 0))
        by_behavior[mutation.behavior] = (killed + detected, total + 1)
        line = mutation.original.splitlines()[0].strip()
        print(f"  {number:>2}. {comun.verdict(label):<20} [{mutation.behavior}] {mutation.description}")
        print(f"      {mutation.path}: «{line}»")
        if failing:
            print(f"      fallan: {', '.join(failing)}")
        elif crashed:
            print("      fallan: la suite no llega a correr (error al importar)")
    survivors = sum(total - killed for killed, total in by_behavior.values())
    lines = [f"{behavior}: {killed}/{total} detectadas" for behavior, (killed, total) in by_behavior.items()]
    comun.summary(lines + [f"Sobreviven {survivors} de {len(FIX_MUTATIONS if FIXES_MODE else MUTATIONS)} mutaciones"], ok=survivors == 0)
    return 0


if __name__ == "__main__":
    sys.exit(main())
