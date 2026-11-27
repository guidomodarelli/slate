"""Mutaciones del verificador con los nombres de hoy: rompe a propósito cada comportamiento y mira si la suite lo ve.

mutations.py trabaja sobre el commit auditado (con sus nombres de entonces, Verificacion/…). Este trabaja sobre
verification/: el árbol de trabajo (por defecto) o un commit (--commit <ref>, exportado con git archive). Para cada
mutación copia la carpeta a una carpeta temporal, cambia un fragmento exacto, corre verification/tests y anota qué
pruebas fallan. Si no falla ninguna, la mutación «sobrevive»: ese comportamiento no está protegido. Una mutación
cuyo fragmento no está en esa versión del código se informa como «no aplica». El repo no se toca.

Uso, desde la raíz del repo, con el Python del kit (tarda un par de minutos; corre varias mutaciones a la vez):
  python audit/repro/verifier_mutations.py                 (árbol de trabajo)
  python audit/repro/verifier_mutations.py --commit b02d194 (antes de un cambio, para comparar)
"""
import argparse
import io
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
FOLDER = "verification"
SUITE = "verification/tests/test_verification.py"
SUITE_TIMEOUT_SECONDS = 300
FAILED_TEST_PREFIX = "  ✘ "
PARALLEL_RUNS = 4
TEMP_PREFIX = "slate_mutaciones_verificador_"
CHECKS = "verification/checks.py"
THRESHOLDS = "verification/thresholds.py"
HOOK = "verification/pre_upload_hook.py"
ZONES = "verification/instagram_zones.py"
LAYOUT = "verification/layout_checks.py"
CONTACT_SHEET = "verification/contact_sheet.py"
CONTRACTS = "verification/reel_contracts.py"
DETECTED, SURVIVED, NOT_APPLICABLE, BROKEN = "LA DETECTAN", "SOBREVIVE", "no aplica", "ROMPE LA SUITE"

sys.path.insert(0, str(REPO / FOLDER))
from terminal_report import COLORS, RESET, Reporter, supports_color  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass


@dataclass(frozen=True)
class Mutation:
    behavior: str
    path: str
    original: str
    replacement: str
    description: str


MUTATIONS = [
    # Cortes que se comen palabras
    Mutation("cortes", CHECKS, "if not inside and margin >= MIN_TAIL_AFTER_WORD_SECONDS:", "if not inside and margin >= 0.0:",
             "acepta cualquier aire después de la última palabra"),
    Mutation("cortes", CHECKS,
             "for problem in (_in_point_problem(analysis, words, start), _out_point_problem(analysis, words, end)):",
             "for problem in (_out_point_problem(analysis, words, end),):", "deja de revisar el principio de cada tramo"),
    Mutation("cortes", THRESHOLDS, "SIBILANT_EXCESS_DB = 12.0", "SIBILANT_EXCESS_DB = 40.0",
             "la «s» cortada de «profesión» (+32 dB en la v2 real) deja de contar como voz"),
    Mutation("cortes", THRESHOLDS, "SIBILANT_EXCESS_DB = 12.0", "SIBILANT_EXCESS_DB = 8.0",
             "una cola de agudos de +10 dB pasa a contar como voz"),
    Mutation("cortes", THRESHOLDS, "VOICE_EXCESS_DB = 9.0", "VOICE_EXCESS_DB = 5.0",
             "un golpe con +7 dB en la banda de la voz pasa a contar como palabra cortada"),
    Mutation("cortes", CHECKS, "source = os.path.normpath(os.path.join(folder, manifest[MANIFEST_SOURCE_KEY]))",
             "source = manifest[MANIFEST_SOURCE_KEY]", "la «fuente» se resuelve desde la carpeta actual y no desde la lista"),
    Mutation("cortes", CHECKS, "cuts_path = cuts_path or cuts_manifest_for(reel_path)", "cuts_path = cuts_path",
             "no busca la lista de cortes al lado del reel"),
    Mutation("cortes", CONTRACTS, "CUTS_MANIFEST_SUFFIXES = (CUTS_MANIFEST_SUFFIX, LEGACY_CUTS_MANIFEST_SUFFIX)",
             "CUTS_MANIFEST_SUFFIXES = (CUTS_MANIFEST_SUFFIX,)", "deja de leer la lista con el nombre viejo (.cortes.json)"),
    # Respiraciones (Q1) y «s» en una habitación ruidosa
    Mutation("respiraciones", THRESHOLDS, "BREATH_PAUSE_AFTER_VOICE_SECONDS = 0.12", "BREATH_PAUSE_AFTER_VOICE_SECONDS = 0.05",
             "una «s» final separada 0,07 s de la vocal pasa a ser una respiración"),
    Mutation("respiraciones", THRESHOLDS, "BREATH_PAUSE_AFTER_VOICE_SECONDS = 0.12", "BREATH_PAUSE_AFTER_VOICE_SECONDS = 0.20",
             "una respiración 0,18 s después de la palabra vuelve a contar como voz"),
    Mutation("respiraciones", THRESHOLDS, "BREATH_PAUSE_BEFORE_VOICE_SECONDS = 0.05", "BREATH_PAUSE_BEFORE_VOICE_SECONDS = 0.02",
             "una «s» inicial pegada a la vocal pasa a ser una respiración"),
    Mutation("respiraciones", THRESHOLDS, "BREATH_PAUSE_BEFORE_VOICE_SECONDS = 0.05", "BREATH_PAUSE_BEFORE_VOICE_SECONDS = 0.12",
             "una respiración con 0,1 s de silencio antes de la voz vuelve a contar como voz"),
    Mutation("respiraciones", CHECKS, "if not voiced and hissing and breath_side and is_breath(analysis, start, end, breath_side):",
             "if False:", "deja de reconocer las respiraciones"),
    Mutation("respiraciones", CHECKS, "hissing = sibilant_excess >= SIBILANT_EXCESS_DB and (still_sounding if cut is not None else loud)",
             "hissing = sibilant_excess >= SIBILANT_EXCESS_DB and loud",
             "la «s» de un corte vuelve a pedir volumen total (en una habitación ruidosa se escapa)"),
    Mutation("respiraciones", CHECKS, "and is_breath_by_timbre(analysis, start, end):", "and False:",
             "deja de reconocer por el timbre una inhalación pegada a la voz (X4)"),
    Mutation("respiraciones", "verification/voice_analysis.py",
             "        and _sounds_like_breath(analysis, max(run_first, first), min(run_end, last))\n", "",
             "una inhalación que pasa sin silencio a una «s» perdona un corte adentro de la «s»"),
    Mutation("respiraciones", THRESHOLDS, "BREATH_MAX_TILT_DB = 0.0", "BREATH_MAX_TILT_DB = 40.0",
             "una «s» pegada a la vocal pasa a ser una inhalación"),
    Mutation("respiraciones", THRESHOLDS, "BREATH_MIN_TIMBRE_SECONDS = 0.12", "BREATH_MIN_TIMBRE_SECONDS = 0.0",
             "una «j» o una «h» aspirada pegada a la vocal pasa a ser una inhalación"),
    Mutation("respiraciones", THRESHOLDS, "CUT_SIBILANT_PROBE_SECONDS = 0.02", "CUT_SIBILANT_PROBE_SECONDS = 0.04",
             "una «s» que se apagó 30 ms antes del corte vuelve a contar como cortada"),
    # Final del video
    Mutation("final", THRESHOLDS, "MIN_END_TAIL_SECONDS = 0.15", "MIN_END_TAIL_SECONDS = 0.0",
             "acepta que la última palabra termine en el último cuadro"),
    Mutation("final", CHECKS, "    if voice_on:\n        problems.append(f\"el video termina",
             "    if False:\n        problems.append(f\"el video termina", "deja de mirar si la voz sigue sonando al final"),
    # Ruido de la habitación (S2)
    Mutation("ruido", THRESHOLDS, "MIN_ROOM_MARGIN_DB = 20.0", "MIN_ROOM_MARGIN_DB = 5.0",
             "una habitación a 12 dB de la voz deja de avisar"),
    # Formato, peso y volumen
    Mutation("formato", CHECKS, 'if (info["width"], info["height"]) != REEL_SIZE:', "if False:",
             "acepta cualquier tamaño de video"),
    Mutation("formato", CHECKS, "if abs(loudness_lufs - TARGET_LOUDNESS_LUFS) <= LOUDNESS_TOLERANCE_LU:", "if True:",
             "cualquier volumen da OK"),
    # Zonas de Instagram, layout y hoja de cuadros (V1, V2, V3, E1)
    Mutation("zonas", ZONES, "SIDE_MARGIN_PX = 130 ", "SIDE_MARGIN_PX = 0 ", "sin aire a los costados"),
    Mutation("zonas", ZONES, "RIGHT_BUTTONS_TOP_PX = 900 ", "RIGHT_BUTTONS_TOP_PX = 1460 ", "sin la columna de íconos de la derecha"),
    Mutation("zonas", ZONES, "CAUTION_WHITE_MIN_HEIGHT_PX = 2 * INSTAGRAM_UI_TEXT_HEIGHT_PX",
             "CAUTION_WHITE_MIN_HEIGHT_PX = 0", "un texto blanco chico en la zona de precaución deja de avisar"),
    Mutation("layout", LAYOUT, "if _overlap_ratio(first_box, second_box) >= TEXT_OVERLAP_RATIO:",
             "if _overlap_ratio(first_box, second_box) >= 2.0:", "deja de ver textos encimados"),
    Mutation("layout", THRESHOLDS, "TEXT_OVERLAP_RATIO = 0.50", "TEXT_OVERLAP_RATIO = 0.30",
             "dos líneas bien apiladas (36 % de encime de cajas) pasan a estar encimadas"),
    Mutation("layout", THRESHOLDS, "MIN_LAYOUT_ISSUE_SECONDS = 0.30", "MIN_LAYOUT_ISSUE_SECONDS = 0.0",
             "una entrada de 0,16 s que pasa por el borde cuenta como texto cortado"),
    Mutation("layout", LAYOUT, "if element.kind == KIND_TEXT and not element.behind_person", "if False",
             "deja de mirar si un texto tapa la cara"),
    Mutation("layout", LAYOUT, "outside = _outside_frame(box, width, height)", "outside = 0",
             "deja de ver textos cortados en el borde"),
    Mutation("layout", LAYOUT, "if MIN_GRAPHIC_SECONDS > seconds:", "if False:",
             "deja de avisar de un gráfico que se ve muy poco"),
    Mutation("layout", LAYOUT, "if gap_seconds >= REPEATED_SCENE_GAP_SECONDS:", "if False:",
             "deja de avisar de una escena gráfica repetida"),
    Mutation("hoja de cuadros", CONTACT_SHEET, "change_frames = _change_frames(", "change_frames = [0] or (",
             "la hoja deja de tener un cuadro por cambio de texto"),
    # Bloqueo del hook
    Mutation("hook", HOOK, "EXIT_BLOCK = 2", "EXIT_BLOCK = 1", "sale con 1 al bloquear (Claude Code solo bloquea con 2)"),
    Mutation("hook", HOOK, "sys.stderr.buffer.write(message.encode(", "sys.stdout.buffer.write(message.encode(",
             "el motivo del bloqueo sale por stdout"),
    Mutation("hook", HOOK, 'if drive_match and os.name == "nt":', "if False:", "deja de traducir /c/Users/... de Git Bash"),
    Mutation("hook", HOOK, "if value is None and name.lower() == HOME_VARIABLE:", "if False:", "deja de entender $HOME"),
    Mutation("hook", HOOK, "    if not os.path.isfile(path):", "    if False:", "no avisa cuando el video no existe"),
    Mutation("hook", HOOK, "        return Upload(origin, problem=SCALE_WITHOUT_VIDEO_ADVICE)", "        return Upload(origin)",
             "deja pasar «escala.py hacer» sin --video"),
    Mutation("hook", HOOK, '        return f"No pude verificar «{upload.video}»: {type(error).__name__}: {error}"',
             "        return None", "si la verificación falla, deja subir"),
    Mutation("hook", HOOK, "if upload.skill != REEL_SKILL and not looks_like_reel(probe_video(upload.video)):", "if False:",
             "vuelve a verificar carruseles, historias y videos horizontales como reels"),
]


def _paint(text, style):
    return f"{COLORS[style]}{text}{RESET}" if supports_color(sys.stdout) else text


def _copy_source(target, commit):
    """verification/ del árbol de trabajo o de un commit (git archive), en target."""
    if commit is None:
        shutil.copytree(REPO / FOLDER, target / FOLDER, ignore=shutil.ignore_patterns("__pycache__", "review"))
        return
    archive = subprocess.run(["git", "archive", "--format=tar", commit, FOLDER], cwd=REPO, capture_output=True)
    if archive.returncode != 0:
        raise SystemExit(f"verifier_mutations: git archive {commit} {FOLDER} falló: "
                         f"{archive.stderr.decode(errors='replace').strip()[:300]}")
    with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as bundle:
        bundle.extractall(target)


def _run_suite(root):
    result = subprocess.run([sys.executable, str(root / SUITE)], cwd=root, capture_output=True, text=True, encoding="utf-8",
                            errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8", "NO_COLOR": "1"},
                            timeout=SUITE_TIMEOUT_SECONDS)
    failing = [line[len(FAILED_TEST_PREFIX):].strip() for line in result.stdout.splitlines() if line.startswith(FAILED_TEST_PREFIX)]
    return failing, result.returncode != 0 and not failing


def _try(mutation, pristine_root, work_folder):
    target = pristine_root / mutation.path
    if not target.exists():
        return mutation, NOT_APPLICABLE, []
    text = target.read_text(encoding="utf-8")
    if text.count(mutation.original) != 1:
        return mutation, NOT_APPLICABLE, []
    root = Path(tempfile.mkdtemp(prefix="m_", dir=work_folder))
    shutil.copytree(pristine_root / FOLDER, root / FOLDER)
    (root / mutation.path).write_text(text.replace(mutation.original, mutation.replacement), encoding="utf-8")
    failing, crashed = _run_suite(root)
    if crashed:
        return mutation, BROKEN, []
    return mutation, DETECTED if failing else SURVIVED, failing


def main(arguments=None):
    parser = argparse.ArgumentParser(description="Mutaciones del verificador (verification/) con los nombres de hoy.")
    parser.add_argument("--commit", help="probar la carpeta verification/ de este commit en vez del árbol de trabajo")
    options = parser.parse_args(arguments)
    where = options.commit or "árbol de trabajo"
    Reporter(sys.stdout).banner(f"Mutaciones del verificador · {where}")
    work_folder = Path(tempfile.mkdtemp(prefix=TEMP_PREFIX))
    pristine = work_folder / "original"
    _copy_source(pristine, options.commit)
    baseline, crashed = _run_suite(pristine)
    if baseline or crashed:
        print(_paint(f"  ✘ la copia sin cambios ya falla ({baseline or 'error al correr'}): no se puede medir", "error"))
        return 1
    with ThreadPoolExecutor(PARALLEL_RUNS) as pool:
        outcomes = list(pool.map(lambda mutation: _try(mutation, pristine, work_folder), MUTATIONS))
    counts = {}
    for number, (mutation, verdict, failing) in enumerate(outcomes, start=1):
        counts[verdict] = counts.get(verdict, 0) + 1
        style = {DETECTED: "ok", SURVIVED: "error", BROKEN: "aviso"}.get(verdict, "dim")
        print(f"  {number:>2}. {_paint(verdict, style):<20} [{mutation.behavior}] {mutation.description}")
        if failing:
            print(f"      fallan: {', '.join(failing[:3])}{' …' if len(failing) > 3 else ''}")
    applied = len(MUTATIONS) - counts.get(NOT_APPLICABLE, 0)
    summary = (f"{counts.get(DETECTED, 0)} de {applied} mutaciones detectadas, {counts.get(SURVIVED, 0)} sobreviven, "
               f"{counts.get(BROKEN, 0)} rompen la suite, {counts.get(NOT_APPLICABLE, 0)} no aplican a esta versión")
    Reporter(sys.stdout).box(summary, "ok" if not counts.get(SURVIVED) else "error")
    shutil.rmtree(work_folder, ignore_errors=True)
    return 0 if not counts.get(SURVIVED) else 1


if __name__ == "__main__":
    sys.exit(main())
