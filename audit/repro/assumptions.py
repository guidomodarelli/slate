"""Supuestos que solo valen para el crudo EXEN6302: se reproduce qué pasa cuando cambian.

  1. FACE_SOURCE_POINT (constants.py): todos los encuadres suponen la cara del crudo en (650, 650).
  2. La máscara de la persona (segmentation.py) con la pared gris real y con la misma pared pintada de beige.
  3. Los umbrales del verificador (umbrales.py) con ruido o música sumados al audio real del crudo, con los cortes
     reales de la v2 (tiene que fallar por «profesión») y de la v3 (no tiene que fallar).
  4. reel_plan.py elige palabras por posición (word(9), start(22)…): qué pasa si la transcripción cambia una palabra.
  5. reel_plan.py copia a mano los tiempos de corte del .cortes.json (6.18, 12.91…).

Uso, desde la raíz del repo:  ~/editar-con-ia/python/Scripts/python.exe audit/repro/assumptions.py
Las imágenes de la máscara quedan en una carpeta temporal (la imprime al final).
"""
import ast
import json
import subprocess
import sys

import numpy as np
from PIL import Image

import common
import calibration
from audio_voz import analyze, load_mono
from chequeos import find_cut_problems, load_words
from constants import ANALYSIS_SIZE, FACE_SOURCE_POINT
from framing import Framing, coverage_zoom, map_point
from segmentation import person_mask
from umbrales import ANALYSIS_SAMPLE_RATE, FFMPEG

PLAN_PATH = common.FROZEN_PLAN   # el plan v5 (el que renderizó reel_v5.mp4), congelado en datos/
CUTS_MANIFEST = common.PROJECT_FOLDER / "EXEN6302_corte_v3.cortes.json"
CUT_WORDS = common.PROJECT_FOLDER / "EXEN6302_corte_v3.words.json"
REAL_EYE_CENTER = (654, 639)            # EYE_TRACKING_START del plan (medido a mano en el crudo)
OTHER_RAW_EYE_CENTER = (430, 820)       # otra grabación: la persona más a la izquierda y más abajo
PLAN_FRAMINGS = (Framing(1.08, 640, 690), Framing(1.30, 700, 790, rotation_deg=1.2), Framing(1.44, 470, 850, rotation_deg=-1.2))
MASK_FRAME_SECONDS = 3.0
BEIGE_WALL = (205, 170, 130)            # pared beige (saturación 0,37): muy común en casas
INDEXED_HELPERS = ("word", "yellow", "start")
CUT_MATCH_TOLERANCE_SECONDS = 0.01
MUSIC_PARTIALS_HZ = (196, 247, 294, 392, 494, 587, 784, 988, 1175)
NOISE_LEVELS_BELOW_VOICE_DB = (40, 30, 20, 15, 10, 5)
EXPECTED_V2_WORD = "profesión"


def framing_section():
    common.section(1, 6, "Encuadres: la cara se supone en FACE_SOURCE_POINT del crudo")
    print(f"  FACE_SOURCE_POINT = {FACE_SOURCE_POINT} (constants.py:85); el plan mide los ojos en {REAL_EYE_CENTER} "
          f"(EYE_TRACKING_START), pero el encuadre no usa esa medida")
    for framing in PLAN_FRAMINGS:
        zoom = coverage_zoom(framing, framing.zoom)
        requested = (framing.face_x, framing.face_y)
        for label, eyes in (("EXEN6302", REAL_EYE_CENTER), ("otra grabación", OTHER_RAW_EYE_CENTER)):
            landed = map_point(framing, zoom, eyes)
            distance = float(np.hypot(landed[0] - requested[0], landed[1] - requested[1]))
            print(f"  pedido {requested} con zoom {zoom:.2f} · ojos de {label:<14} caen en ({landed[0]:5.0f}, {landed[1]:5.0f}):"
                  f" {distance:4.0f} px del lugar pedido")


def _raw_frame(seconds):
    width, height = ANALYSIS_SIZE
    result = subprocess.run([FFMPEG, "-v", "error", "-ss", str(seconds), "-i", str(common.RAW_VIDEO), "-frames:v", "1",
                             "-vf", f"scale={width}:{height}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    if result.returncode != 0 or len(result.stdout) != width * height * 3:
        raise RuntimeError(f"supuestos._raw_frame: ffmpeg no pudo sacar el cuadro {seconds}s de «{common.RAW_VIDEO}»")
    return np.frombuffer(result.stdout, np.uint8).reshape(height, width, 3).copy()


def mask_section(temp):
    common.section(2, 6, "Máscara de la persona: pared gris real contra la misma pared pintada de beige")
    frame = _raw_frame(MASK_FRAME_SECONDS)
    gray_mask = np.asarray(person_mask(frame, REAL_EYE_CENTER), np.float32) / 255
    wall_small = np.asarray(Image.fromarray((gray_mask * 255).astype(np.uint8)).resize(ANALYSIS_SIZE), np.float32) / 255 < 0.5
    repainted = frame.copy()
    repainted[wall_small] = BEIGE_WALL
    beige_mask = np.asarray(person_mask(repainted, REAL_EYE_CENTER), np.float32) / 255
    wall = gray_mask < 0.5
    swallowed = float(np.mean(beige_mask[wall] > 0.5) * 100)
    print(f"  pared gris (la de EXEN6302): {np.mean(gray_mask > 0.5) * 100:4.1f} % del cuadro es persona")
    print(f"  misma pared en beige:        {np.mean(beige_mask > 0.5) * 100:4.1f} % del cuadro es persona → el {swallowed:.0f} % de la "
          f"pared pasa a contar como persona, y ahí el texto «detrás de la cabeza» no se ve")
    for name, image in (("cuadro_pared_gris", frame), ("cuadro_pared_beige", repainted),
                        ("mascara_pared_gris", (gray_mask * 255).astype(np.uint8)), ("mascara_pared_beige", (beige_mask * 255).astype(np.uint8))):
        Image.fromarray(image).save(temp / f"{name}.png")


def _words_rms(samples, words):
    spans = [samples[int(word.start * ANALYSIS_SAMPLE_RATE):int(word.end * ANALYSIS_SAMPLE_RATE)] for word in words]
    return float(np.sqrt(np.mean(np.concatenate(spans) ** 2)))


def thresholds_section():
    common.section(3, 6, "Umbrales del verificador con ruido o música sumados al audio real (cortes reales de v2 y v3)")
    raw = load_mono(str(common.RAW_VIDEO))
    words = load_words(str(common.RAW_WORDS))
    v2_segments = calibration.reconstruct_segments(raw, load_mono(str(calibration.V2_CUT_VIDEO)))
    v3_segments = json.loads(CUTS_MANIFEST.read_text(encoding="utf-8"))["segmentos"]
    voice_rms = _words_rms(raw, words)
    rng = np.random.default_rng(7)
    seconds = np.arange(raw.size) / ANALYSIS_SAMPLE_RATE
    beds = {"soplido (ruido blanco)": rng.standard_normal(raw.size),
            "música (acordes de 196 a 1175 Hz)": sum(np.sin(2 * np.pi * frequency * seconds + index)
                                                    for index, frequency in enumerate(MUSIC_PARTIALS_HZ))}
    variants = [("audio original", raw)]
    for name, bed in beds.items():
        bed = bed / np.sqrt(np.mean(bed ** 2))
        for below in NOISE_LEVELS_BELOW_VOICE_DB:
            variants.append((f"{name} {below} dB debajo de la voz", (raw + bed * voice_rms * 10 ** (-below / 20)).astype(np.float32)))
    for label, samples in variants:
        analysis = analyze(samples)
        v2_found = any(EXPECTED_V2_WORD in problem for problem in find_cut_problems(analysis, words, v2_segments))
        v3_problems = find_cut_problems(analysis, words, v3_segments)
        v2_text = "v2 detectada" if v2_found else common.paint("v2 NO detectada", "error")
        v3_text = "v3 limpia" if not v3_problems else common.paint(f"v3 con {len(v3_problems)} falso(s) positivo(s)", "aviso")
        print(f"  {label:<52} {v2_text} · {v3_text}")


def _indexed_references(tree):
    references = []
    for node in ast.walk(tree):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in INDEXED_HELPERS and node.args
                and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, int)):
            references.append((node.lineno, node.func.id, node.args[0].value))
    return references


def index_section():
    common.section(4, 6, "reel_plan.py (v5) elige las palabras por posición en la transcripción")
    tree = ast.parse(PLAN_PATH.read_text(encoding="utf-8"))
    references = _indexed_references(tree)
    words = json.loads(CUT_WORDS.read_text(encoding="utf-8"))
    shifted = words[:3] + [{"word": "eh", "start": words[3]["start"], "end": words[3]["start"]}] + words[3:]
    changed = [(line, helper, index) for line, helper, index in references if words[index]["word"] != shifted[index]["word"]]
    print(f"  {len(references)} referencias por número (word/yellow/start), a {len({ref[2] for ref in references})} palabras distintas")
    print(f"  si una transcripción nueva suma un «eh» después de la palabra 3: {len(changed)} referencias muestran otra palabra, sin ningún error")
    for line, helper, index in changed[:4]:
        print(f"      línea {line}: {helper}({index}) «{words[index]['word']}» → «{shifted[index]['word']}»")


def cuts_section():
    common.section(5, 6, "reel_plan.py (v5) repite a mano los tiempos de corte del .cortes.json")
    segments = json.loads(CUTS_MANIFEST.read_text(encoding="utf-8"))["segmentos"]
    boundaries, elapsed = [], 0.0
    for start, end in segments[:-1]:
        elapsed += end - start
        boundaries.append(elapsed)
    literals = [(node.lineno, node.value) for node in ast.walk(ast.parse(PLAN_PATH.read_text(encoding="utf-8")))
                if isinstance(node, ast.Constant) and isinstance(node.value, float)]
    matched = 0
    for boundary in boundaries:
        lines = sorted({line for line, value in literals if abs(value - boundary) <= CUT_MATCH_TOLERANCE_SECONDS})
        matched += bool(lines)
        print(f"  corte en {boundary:6.3f} s del reel → escrito a mano en las líneas {lines or '—'}")
    print(f"  {matched} de {len(boundaries)} cortes están copiados como números: si se recorta un tramo, esos tiempos quedan corridos")


def stretch_section(temp):
    common.section(6, 6, "video_io.FrameReader estira cualquier grabación a 1080×1920 (no respeta la proporción)")
    from video_io import FrameReader
    from constants import CANVAS_SIZE
    path = temp / "horizontal_circulo.mp4"
    circle = "geq=lum='if(lt(hypot(X-960,Y-540),300),235,16)':cb=128:cr=128"
    subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=1920x1080:d=0.2:r=25", "-vf", circle,
                    "-pix_fmt", "yuv420p", "-c:v", "libx264", str(path)], check=True, capture_output=True)
    reader = FrameReader(str(path), CANVAS_SIZE, common.SYNTHETIC_FPS)
    frame = reader.read()
    reader.close()
    rows, columns = np.nonzero(frame.max(axis=2) > 128)
    width, height = columns.max() - columns.min() + 1, rows.max() - rows.min() + 1
    print(f"  un círculo de 600×600 px en una grabación horizontal 1920×1080 llega al motor como {width}×{height} px "
          f"(alto/ancho = {height / width:.2f}): la persona sale estirada (video_io.py:26, scale={CANVAS_SIZE[0]}:{CANVAS_SIZE[1]})")


def main():
    common.banner("Supuestos que solo valen para EXEN6302")
    temp = common.new_temp_folder("supuestos")
    framing_section()
    mask_section(temp)
    thresholds_section()
    index_section()
    cuts_section()
    stretch_section(temp)
    common.summary([f"Imágenes de la máscara: {temp}"], ok=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
