"""Ayudas compartidas por las reproducciones de la auditoría: rutas, videos sintéticos y salida con color.

Ninguna reproducción escribe en «2 Crudos», «3 Editados», Estilos/ ni Verificacion/: todo lo que generan va a una
carpeta temporal nueva (la imprimen al final). Se corren desde la raíz del repo con el Python del kit, por ejemplo:
  ~/editar-con-ia/python/Scripts/python.exe audit/repro/hook_cases.py          (Windows, Git Bash)
  & "$HOME\\editar-con-ia\\python\\Scripts\\python.exe" audit\\repro\\hook_cases.py   (PowerShell)

El código que se prueba no es el del árbol de trabajo (puede estar cambiando): es el del commit auditado, exportado con
`git archive` a una carpeta temporal. Por defecto ba018ef; para otro: AUDITORIA_COMMIT=<commit> antes del comando.
Con AUDITORIA_COMMIT=despues se prueba 59aa08a: el último commit con la forma del auditado (Verificacion/, Estilos/…)
y con todos los arreglos de la auditoría. Las reproducciones usan los nombres de archivo del commit auditado, así que
no sirven para el árbol de trabajo, que desde el 26/11/2026 tiene los nombres en inglés (verification/, styles/…).
"""
import io
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
TEMP_PREFIX = "auditoria_slate_"
AUDITED_COMMIT = os.environ.get("AUDITORIA_COMMIT") or "ba018ef"
AFTER_FIXES = "despues"
AFTER_FIXES_COMMIT = "59aa08a"   # último commit con los nombres del auditado; trae todos los arreglos
WORKING_TREE = "arbol"
SNAPSHOT_COMMIT = AFTER_FIXES_COMMIT if AUDITED_COMMIT == AFTER_FIXES else AUDITED_COMMIT
FIXES_MODE = SNAPSHOT_COMMIT == AFTER_FIXES_COMMIT


def _export_commit(commit):
    """Exporta el árbol del commit (git archive) a una carpeta temporal nueva y devuelve su ruta."""
    if commit == WORKING_TREE:
        raise SystemExit("AUDITORIA_COMMIT=arbol ya no sirve: el árbol de trabajo tiene los nombres en inglés y las "
                         "reproducciones usan los del commit auditado. Para el después de los arreglos: "
                         f"AUDITORIA_COMMIT={AFTER_FIXES} ({AFTER_FIXES_COMMIT}).")
    archive = subprocess.run(["git", "archive", "--format=tar", commit], cwd=REPO, capture_output=True)
    if archive.returncode != 0:
        raise RuntimeError(f"common._export_commit: git archive {commit} falló: {archive.stderr.decode(errors='replace').strip()[:300]}")
    target = Path(tempfile.mkdtemp(prefix=f"{TEMP_PREFIX}commit_{commit}_"))
    with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as bundle:
        bundle.extractall(target)
    return target


SNAPSHOT = _export_commit(SNAPSHOT_COMMIT)
VERIFICATION_FOLDER = SNAPSHOT / "Verificacion"
ENGINE_FOLDER = SNAPSHOT / "Estilos" / "estilo_kinetico"
ENGINE_MODULES = sorted(path.stem for path in ENGINE_FOLDER.glob("*.py"))
PROJECT_FOLDER = REPO / "3 Editados" / "EXEN6302"
FROZEN_PLAN = Path(__file__).resolve().parent / "data" / "reel_plan_v5.py"
RAW_VIDEO = REPO / "2 Crudos" / "EXEN6302.MP4"
RAW_WORDS = PROJECT_FOLDER / "EXEN6302.words.json"
KIT_FOLDER = Path.home() / "editar-con-ia"
KIT_TOOLS_FOLDER = KIT_FOLDER / "herramientas"
SYNTHETIC_TONE_HZ = 220
SYNTHETIC_FPS = 25

for _folder in (VERIFICATION_FOLDER, ENGINE_FOLDER):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

from informe import COLORS, RESET, Reporter, supports_color  # noqa: E402  (misma paleta y detección que el verificador)
from umbrales import FFMPEG  # noqa: E402

USE_COLOR = supports_color(sys.stdout)
VERDICT_STYLES = {"OK": "ok", "FUGA": "error", "FALSO POSITIVO": "aviso", "FALLA ABIERTO": "error", "BLOQUEA TODO": "error",
                  "SOBREVIVE": "error", "LA DETECTAN": "ok", "ESPERADO": "ok", "INESPERADO": "error"}


def paint(text, style):
    """Pinta el texto con la paleta del verificador, o lo deja plano sin color (NO_COLOR, pipe, terminal vieja)."""
    return f"{COLORS[style]}{text}{RESET}" if USE_COLOR else text


def verdict(text):
    return paint(text, VERDICT_STYLES.get(text, "bold"))


def banner(title):
    Reporter(sys.stdout).banner(f"{title} · commit {SNAPSHOT_COMMIT}")


def preload_engine():
    """Importa el motor del commit auditado antes que el plan, que pone el del árbol de trabajo primero en sys.path."""
    import importlib
    for module in ENGINE_MODULES:
        importlib.import_module(module)


def load_plan():
    """El plan v5 de EXEN6302 (copia congelada en datos/, igual al que renderizó reel_v5.mp4), como si estuviera en su
    carpeta: así encuentra el video y la transcripción. Usa el motor del commit auditado (preload_engine)."""
    import types
    preload_engine()
    module = types.ModuleType("reel_plan")
    module.__file__ = str(PROJECT_FOLDER / "reel_plan.py")
    sys.modules["reel_plan"] = module
    exec(compile(FROZEN_PLAN.read_text(encoding="utf-8"), str(FROZEN_PLAN), "exec"), module.__dict__)
    return module


def section(number, total, title):
    print("\n" + paint(f"[{number}/{total}] {title}", "title"), flush=True)


def summary(lines, ok):
    """Recuadro final con el resultado (verde si salió lo esperado, rojo si no)."""
    width = max(len(line) for line in lines) + 4
    style = "ok" if ok else "error"
    body = "\n".join(f"║  {line.ljust(width - 4)}  ║" for line in lines)
    print("\n" + paint(f"╔{'═' * width}╗\n{body}\n╚{'═' * width}╝", style), flush=True)


def new_temp_folder(label):
    return Path(tempfile.mkdtemp(prefix=f"{TEMP_PREFIX}{label}_"))


def synthetic_video(path, size=(1080, 1920), duration=2.0, voiced_spans=((0.2, 0.8),), faststart=False):
    """Video real (H.264 + AAC) con un tono que hace de voz en los tramos dados y silencio en el resto.
    faststart pone el índice del mp4 al principio (así un archivo truncado se puede decodificar a medias)."""
    width, height = size
    voiced = "+".join(f"between(t,{start},{end})" for start, end in voiced_spans) or "0"
    video_source = f"testsrc2=s={width}x{height}:d={duration}:r={SYNTHETIC_FPS}" if faststart else \
        f"color=c=gray:s={width}x{height}:d={duration}:r={SYNTHETIC_FPS}"
    command = [FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", video_source,
               "-f", "lavfi", "-i", f"sine=frequency={SYNTHETIC_TONE_HZ}:duration={duration}",
               "-af", f"volume='if({voiced},1,0)':eval=frame", "-map", "0:v", "-map", "1:a", "-c:v", "libx264",
               "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-t", str(duration)]
    command += ["-movflags", "+faststart", str(path)] if faststart else [str(path)]
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"common.synthetic_video: ffmpeg no pudo crear «{path}»: {result.stderr.strip()[:300]}")
    return Path(path)


def link_or_copy(source, target):
    """Pone el archivo en la carpeta temporal sin duplicar los MB si se puede (enlace duro); si no, lo copia."""
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(source, target)
    except OSError:
        shutil.copy2(source, target)
    return target


def to_git_bash(path):
    """C:\\Users\\x → /c/Users/x (como escribe las rutas Claude en Git Bash)."""
    text = str(path).replace("\\", "/")
    if len(text) > 1 and text[1] == ":":
        return f"/{text[0].lower()}{text[2:]}"
    return text
