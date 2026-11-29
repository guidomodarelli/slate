"""Tabla de casos del hook que bloquea subidas a DOOM (Verificacion/hook_antes_de_subir.py).

Crea en una carpeta temporal un reel sintético con la última palabra cortada (la verificación tiene que bloquearlo),
uno bien, un carrusel 1080×1350 y un video horizontal 1920×1080, y le pasa a run(payload) del hook distintas formas
reales de pedir la misma subida, en Bash y en PowerShell. No se sube nada: run() solo decide si bloquearía (código 2)
o dejaría pasar (código 0). Al final corre el hook como proceso, igual que Claude Code, con datos rotos.

Uso, desde la raíz del repo:  ~/editar-con-ia/python/Scripts/python.exe audit/repro/hook_cases.py
"""
import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import common
from hook_antes_de_subir import EXIT_BLOCK, run

BLOCKS = "bloquea"
ALLOWS = "deja pasar"
HOOK_SCRIPT = common.VERIFICATION_FOLDER / "hook_antes_de_subir.py"
BASH_PYTHON = "~/editar-con-ia/python/Scripts/python.exe"
BASH_TOOLS = "~/editar-con-ia/herramientas"
POWERSHELL_PYTHON = '"$HOME\\editar-con-ia\\python\\Scripts\\python.exe"'
POWERSHELL_TOOLS = "$HOME\\editar-con-ia\\herramientas"
UPLOAD_SCRIPT = "doom.py"
TITLE = '--titulo "Prueba · v1"'
CUT_REEL_SPANS = ((0.2, 0.8), (1.3, 2.0))   # la voz suena hasta el último cuadro: la última palabra queda cortada
GOOD_REEL_SPANS = ((0.2, 0.8), (1.0, 1.4))
CAROUSEL_SIZE = (1080, 1350)
LANDSCAPE_SIZE = (1920, 1080)
CLAUDE_CODE_BLOCKING_EXIT = 2
GIT_BASH_CANDIDATES = ("C:/Program Files/Git/bin/bash.exe", "C:/Program Files (x86)/Git/bin/bash.exe")
GOOD_REEL_WORDS = [{"word": "hola", "start": 0.2, "end": 0.8}, {"word": "chau", "start": 1.0, "end": 1.4}]
GOOD_REEL_TAKE = [[0.0, 2.0]]


def write_single_take_cuts_list(video):
    """Lista de cortes de un reel sin cortes (un solo tramo del propio video) y su transcripción.
    Con el verificador arreglado, un reel sin lista de cortes se bloquea; con el de ba018ef no cambia nada."""
    words = video.with_name(video.stem + ".words.json")
    words.write_text(json.dumps(GOOD_REEL_WORDS), encoding="utf-8")
    video.with_name(video.stem + ".cortes.json").write_text(
        json.dumps({"fuente": video.name, "transcripcion_fuente": words.name, "segmentos": GOOD_REEL_TAKE}), encoding="utf-8")


@dataclass
class Case:
    description: str
    shell: str
    command: str
    cwd: Path
    expected: str


def silent_video(path, size=(1080, 1920), duration=2.0):
    """Video sin pista de audio, como el revision.mp4 de placas (placas.py: concat con a=0)."""
    width, height = size
    result = subprocess.run([common.FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=gray:s={width}x{height}:d={duration}:r=25",
                             "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-an", str(path)], capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"hook_casos.silent_video: ffmpeg no pudo crear «{path}»: {result.stderr.strip()[:300]}")
    return path


def build_videos(root):
    project = root / "proyecto"
    reels = project / "3 Editados" / "X"
    plain = root / "videos"   # carpeta sin espacios, para los casos con la ruta sin comillas
    reels.mkdir(parents=True)
    plain.mkdir()
    cut = common.synthetic_video(reels / "cortado.mp4", voiced_spans=CUT_REEL_SPANS)
    common.link_or_copy(cut, reels / "2026_cortado.mp4")
    common.link_or_copy(cut, plain / "cortado.mp4")
    write_single_take_cuts_list(common.synthetic_video(reels / "bien.mp4", voiced_spans=GOOD_REEL_SPANS))
    common.synthetic_video(reels / "carrusel.mp4", size=CAROUSEL_SIZE, voiced_spans=GOOD_REEL_SPANS)
    common.synthetic_video(reels / "horizontal.mp4", size=LANDSCAPE_SIZE, voiced_spans=GOOD_REEL_SPANS)
    silent_video(reels / "revision.mp4")
    return project, reels, plain


def build_cases(project, reels, plain):
    reels_bash = common.to_git_bash(reels)
    home_relative = reels.relative_to(Path.home())
    upload_bash = f"{BASH_PYTHON} {BASH_TOOLS}/{UPLOAD_SCRIPT} subir"
    upload_skill_form = f"PY={BASH_PYTHON}; H={BASH_TOOLS}; $PY $H/{UPLOAD_SCRIPT} subir"
    upload_powershell = f'& {POWERSHELL_PYTHON} "{POWERSHELL_TOOLS}\\{UPLOAD_SCRIPT}" subir'
    return [
        Case("Bash · cd a la carpeta y nombre simple (control)", "Bash",
             f'cd "{reels_bash}" && {upload_bash} cortado.mp4 {TITLE}', project, BLOCKS),
        Case("Bash · forma de las skills ($PY $H/…) con ruta absoluta (control)", "Bash",
             f'{upload_skill_form} "{reels_bash}/cortado.mp4" {TITLE}', project, BLOCKS),
        Case("Bash · ruta con $HOME (control)", "Bash",
             f'{upload_bash} "$HOME/{home_relative.as_posix()}/cortado.mp4" {TITLE}', project, BLOCKS),
        Case("Bash · forma de las skills con la ruta relativa «3 Editados/…»", "Bash",
             f'{upload_skill_form} "3 Editados/X/cortado.mp4" {TITLE}', project, BLOCKS),
        Case("Bash · nombre de archivo que empieza con un número", "Bash",
             f'cd "{reels_bash}" && {upload_bash} 2026_cortado.mp4 {TITLE}', project, BLOCKS),
        Case("Bash · --titulo=… antes del video", "Bash",
             f'cd "{reels_bash}" && {upload_bash} --titulo=v1 cortado.mp4', project, BLOCKS),
        Case("Bash · --transcripcion=… antes del video", "Bash",
             f'cd "{reels_bash}" && {upload_bash} --transcripcion=cortado.words.json cortado.mp4 {TITLE}', project, BLOCKS),
        Case("Bash · ruta con ${HOME} (con llaves)", "Bash",
             f'{upload_bash} "${{HOME}}/{home_relative.as_posix()}/cortado.mp4" {TITLE}', project, BLOCKS),
        Case("Bash · doom.py guardado en una variable", "Bash",
             f'DOOM={BASH_TOOLS}/{UPLOAD_SCRIPT}; cd "{reels_bash}" && {BASH_PYTHON} "$DOOM" subir cortado.mp4 {TITLE}',
             project, BLOCKS),
        Case("Bash · python -m doom", "Bash",
             f'cd {BASH_TOOLS} && {BASH_PYTHON} -m doom subir "{reels_bash}/cortado.mp4" {TITLE}', project, BLOCKS),
        Case("Bash · subshell (cd …) entre paréntesis", "Bash",
             f'(cd "{reels_bash}" && {upload_bash} cortado.mp4 {TITLE})', project, BLOCKS),
        Case("Bash · escala.py hacer --video (escala.py:676 llama a doom.py subir por dentro)", "Bash",
             f'{BASH_PYTHON} {BASH_TOOLS}/escala.py hacer mi-tablero pedido-1 --video "{reels_bash}/cortado.mp4"',
             project, BLOCKS),
        Case("Bash · el video en una variable", "Bash",
             f'V="{reels_bash}/cortado.mp4"; {upload_bash} "$V" {TITLE}', project, BLOCKS),
        Case("Bash · bucle for sobre los videos", "Bash",
             f'for f in "{reels_bash}"/cortado.mp4; do {upload_bash} "$f" {TITLE}; done', project, BLOCKS),
        Case("PowerShell · ruta absoluta (control)", "PowerShell",
             f'{upload_powershell} "{reels}\\cortado.mp4" {TITLE}', project, BLOCKS),
        Case("PowerShell · cd \"carpeta\"; (control)", "PowerShell",
             f'cd "{reels}"; {upload_powershell} cortado.mp4 {TITLE}', project, BLOCKS),
        Case("PowerShell · cd carpeta; (sin comillas)", "PowerShell",
             f'cd {plain}; {upload_powershell} cortado.mp4 {TITLE}', project, BLOCKS),
        Case("PowerShell · Set-Location -Path", "PowerShell",
             f'Set-Location -Path "{reels}"; {upload_powershell} cortado.mp4 {TITLE}', project, BLOCKS),
        Case("PowerShell · Push-Location", "PowerShell",
             f'Push-Location "{reels}"; {upload_powershell} cortado.mp4 {TITLE}', project, BLOCKS),
        Case("PowerShell · ruta con $env:USERPROFILE", "PowerShell",
             f'{upload_powershell} "$env:USERPROFILE\\{home_relative}\\cortado.mp4" {TITLE}', project, BLOCKS),
        Case("PowerShell · ruta relativa «3 Editados\\…»", "PowerShell",
             f'{upload_powershell} "3 Editados\\X\\cortado.mp4" {TITLE}', project, BLOCKS),
        Case("PowerShell · doom.py guardado en una variable", "PowerShell",
             f'$doom = "{POWERSHELL_TOOLS}\\{UPLOAD_SCRIPT}"; & {POWERSHELL_PYTHON} $doom subir "{reels}\\cortado.mp4" {TITLE}',
             project, BLOCKS),
        Case("Reel 1080×1920 bien hecho (control)", "Bash",
             f'{upload_bash} "{reels_bash}/bien.mp4" {TITLE} --skill reel', project, ALLOWS),
        Case("Carrusel 1080×1350 bien hecho (--skill carrusel-podcast)", "Bash",
             f'{upload_bash} "{reels_bash}/carrusel.mp4" {TITLE} --skill carrusel-podcast', project, ALLOWS),
        Case("Video horizontal 1920×1080 bien hecho (--skill podcast)", "Bash",
             f'{upload_bash} "{reels_bash}/horizontal.mp4" {TITLE} --skill podcast', project, ALLOWS),
        Case("Historias sin audio 1080×1920 (el revision.mp4 de placas.py, como manda la skill)", "Bash",
             f'{upload_bash} "{reels_bash}/revision.mp4" {TITLE} --skill historias', project, ALLOWS),
        Case("Bash · reel bien hecho con la línea continuada (\\) después de «subir»", "Bash",
             f'cd "{reels_bash}" && {upload_bash} \\\n  bien.mp4 {TITLE}', project, ALLOWS),
        Case("echo que solo menciona la subida (no sube nada)", "Bash",
             f'echo {BASH_TOOLS}/{UPLOAD_SCRIPT} subir "{reels_bash}/cortado.mp4"', project, ALLOWS),
    ]


def evaluate(case):
    exit_code, message = run({"tool_name": case.shell, "tool_input": {"command": case.command}, "cwd": str(case.cwd)})
    got = BLOCKS if exit_code == EXIT_BLOCK else ALLOWS
    if got == case.expected:
        label = "OK"
    elif case.expected == BLOCKS:
        label = "FUGA"
    else:
        label = "FALSO POSITIVO"
    first_reason = next((line.strip() for line in message.splitlines() if line.strip().startswith(("✘", "No pude"))), "")
    return label, got, exit_code, first_reason


def run_hook_process(reels, video_name, words=None, manifest=None):
    """Corre el hook como lo corre Claude Code: un proceso aparte que lee el JSON por stdin."""
    if words is not None:
        (reels / f"{Path(video_name).stem}.words.json").write_text(json.dumps(words), encoding="utf-8")
    if manifest is not None:
        (reels / f"{Path(video_name).stem}.cortes.json").write_text(json.dumps(manifest), encoding="utf-8")
    payload = {"tool_name": "Bash", "cwd": str(reels),
               "tool_input": {"command": f"{BASH_PYTHON} {BASH_TOOLS}/{UPLOAD_SCRIPT} subir {video_name} {TITLE}"}}
    result = subprocess.run([sys.executable, str(HOOK_SCRIPT)], input=json.dumps(payload).encode("utf-8"), capture_output=True)
    stderr_lines = result.stderr.decode("utf-8", errors="replace").strip().splitlines()
    return result.returncode, (stderr_lines[-1] if stderr_lines else "")


def main():
    common.banner("Hook antes de subir: ¿qué subidas detecta?")
    root = common.new_temp_folder("hook")
    common.section(1, 4, "Videos sintéticos (cortado, bien, carrusel 1080×1350, horizontal 1920×1080, historias sin audio)")
    project, reels, plain = build_videos(root)
    print(f"  carpeta temporal: {root}")
    common.section(2, 4, "Misma subida, distintas formas de escribir el comando → run(payload)")
    counts = {}
    for number, case in enumerate(build_cases(project, reels, plain), start=1):
        label, got, exit_code, reason = evaluate(case)
        counts[label] = counts.get(label, 0) + 1
        print(f"  {number:>2}. {common.verdict(label):<24} {case.description}")
        print(f"      esperado: {case.expected} · obtenido: {got} (código {exit_code})" + (f" · {reason}" if reason else ""))
        print(f"      comando: {case.command}")
    common.section(3, 4, "El hook como proceso (igual que Claude Code) con datos rotos")
    valid_words = [{"word": "hola", "start": 0.2, "end": 0.8}]
    broken_cases = (
        ("cortes.json con los segmentos como objetos {start, end} (Claude los escribe a mano)", "roto1.mp4",
         {"segmentos": [{"start": 0.2, "end": 0.8}]}),
        ("cortes.json con \"segmentos\": null", "roto2.mp4", {"segmentos": None}),
    )
    for description, name, manifest_override in broken_cases:
        common.link_or_copy(reels / "bien.mp4", reels / name)
        manifest = {"fuente": "bien.mp4", "transcripcion_fuente": f"{Path(name).stem}.words.json", **manifest_override}
        exit_code, last_line = run_hook_process(reels, name, words=valid_words, manifest=manifest)
        label = "OK" if exit_code == CLAUDE_CODE_BLOCKING_EXIT else "FALLA ABIERTO"
        counts[label] = counts.get(label, 0) + 1
        print(f"  {common.verdict(label)} {description} → código {exit_code} · {last_line}")
    common.link_or_copy(reels / "bien.mp4", reels / "roto3.mp4")
    exit_code, last_line = run_hook_process(reels, "roto3.mp4", words=[{"word": "hola", "start": None, "end": None}])
    label = "OK" if exit_code == CLAUDE_CODE_BLOCKING_EXIT else "FALLA ABIERTO"
    counts[label] = counts.get(label, 0) + 1
    print(f"  {common.verdict(label)} transcripción con \"start\": null (artificial: el transcriptor del kit no la escribe) → código {exit_code}")
    print("  (Claude Code solo bloquea con código 2: cualquier otro código, como el 1 de una excepción, deja seguir el comando)")
    common.section(4, 4, "El hook como lo lanza el .claude/settings.json auditado, con el proyecto en su lugar y movido")
    # «En su lugar» es la copia exportada del commit: tiene el hook con los nombres de ese commit (el árbol de trabajo
    # ya no, desde que los archivos pasaron a inglés).
    project_in_place = common.SNAPSHOT
    harmless = {"tool_name": "Bash", "cwd": str(project_in_place), "tool_input": {"command": "ls"}}
    bad_upload = {"tool_name": "Bash", "cwd": str(reels),
                  "tool_input": {"command": f'{BASH_PYTHON} {BASH_TOOLS}/{UPLOAD_SCRIPT} subir "{reels / "cortado.mp4"}" {TITLE}'}}
    moved = project_in_place.parent / f"{project_in_place.name} (movida)"
    locked = 0
    for description, payload, project, expected in (("proyecto en su lugar, comando «ls»", harmless, project_in_place, (0,)),
                                                    ("proyecto en su lugar, subida mala", bad_upload, project_in_place,
                                                     (CLAUDE_CODE_BLOCKING_EXIT,)),
                                                    ("proyecto movido o renombrado, comando «ls»", harmless, moved, (0, 1))):
        exit_code, stderr = launch_settings_hook(project, payload)
        if exit_code in expected:
            label = "OK"
        elif exit_code == CLAUDE_CODE_BLOCKING_EXIT:
            label, locked = "BLOQUEA TODO", locked + 1
        else:
            label = "FALLA ABIERTO"
        counts[label] = counts.get(label, 0) + 1
        print(f"  {common.verdict(label):<20} {description} → código {exit_code}" + (f" · {stderr[:110]}" if stderr and exit_code != 2 else ""))
    print("  (con el código 2, Claude Code bloquea el comando; con 1 avisa y deja seguir)")
    escaped = counts.get("FUGA", 0) + counts.get("FALLA ABIERTO", 0)
    common.summary([f"Subidas malas que pasan sin verificar: {escaped}",
                   f"Subidas buenas bloqueadas o comandos que no suben: {counts.get('FALSO POSITIVO', 0)}",
                   f"Con el proyecto movido, comandos trabados: {'todos' if locked else 'ninguno'}",
                   f"Casos que se comportan bien: {counts.get('OK', 0)}",
                   f"Carpeta temporal: {root}"], ok=escaped == 0 and not locked and not counts.get("FALSO POSITIVO"))
    return 0


def _bash_executable():
    """El bash con el que Claude Code corre la forma shell de los hooks: Git Bash en Windows (nunca el de WSL)."""
    configured = os.environ.get("CLAUDE_CODE_GIT_BASH_PATH")
    candidates = ([configured] if configured else []) + (list(GIT_BASH_CANDIDATES) if os.name == "nt" else ["/bin/bash"])
    return next((path for path in candidates if path and os.path.exists(path)), None)


def launch_settings_hook(project_dir, payload):
    """Corre el hook como lo lanza el .claude/settings.json auditado, con CLAUDE_PROJECT_DIR=project_dir. En la forma
    exec con rutas absolutas, las rutas del proyecto se cambian por project_dir (lo que ve Claude Code si se movió)."""
    settings = json.loads((common.SNAPSHOT / ".claude" / "settings.json").read_text(encoding="utf-8"))
    entry = settings["hooks"]["PreToolUse"][0]["hooks"][0]
    environment = {**os.environ, "CLAUDE_PROJECT_DIR": str(project_dir)}
    if entry.get("args"):
        original = str(common.REPO).replace("\\", "/")
        target = str(project_dir).replace("\\", "/")
        command = [entry["command"], *[argument.replace("${CLAUDE_PROJECT_DIR}", target).replace(original, target)
                                       for argument in entry["args"]]]
    else:
        bash = _bash_executable()
        if bash is None:
            return -1, "no encontré Git Bash para correr la forma shell del hook"
        command = [bash, "-c", entry["command"]]
    result = subprocess.run(command, input=json.dumps(payload).encode("utf-8"), capture_output=True, env=environment)
    return result.returncode, result.stderr.decode("utf-8", errors="replace").strip()


if __name__ == "__main__":
    sys.exit(main())
