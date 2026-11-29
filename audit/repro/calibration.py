"""Calibración del verificador con los cortes reales de EXEN6302: la v2 tiene que fallar; la v3 y la v5, pasar.

La v2 se hizo con reel.py del kit a partir de EXEN6302_corte.mp4, que no tiene .cortes.json. Sus tramos se reconstruyen
alineando el audio del corte con el del crudo (correlación por FFT, sin librerías nuevas); el método se valida antes
contra el manifiesto real de la v3 (EXEN6302_corte_v3.cortes.json). Después:
  1. find_cut_problems con los tramos de v2, v3 y v5 (lo que mira el chequeo «Cortes»);
  2. qué tan cerca del umbral quedan los cortes buenos (margen de la calibración);
  3. verificar_reel.py de punta a punta sobre copias en una carpeta temporal (nada se escribe en «3 Editados»);
  4. el hook con la v2 real: sin .cortes.json al lado (como la dejó reel.py) y con el manifiesto reconstruido.

Uso, desde la raíz del repo:  ~/editar-con-ia/python/Scripts/python.exe audit/repro/calibration.py
"""
import json
import subprocess
import sys
import time

import numpy as np

import common
from audio_voz import analyze, load_mono, mean_db
from chequeos import find_cut_problems, load_words
from hook_antes_de_subir import EXIT_BLOCK, run
from umbrales import (ANALYSIS_SAMPLE_RATE, CUT_PROBE_SECONDS, MIN_LEAD_BEFORE_WORD_SECONDS, MIN_TAIL_AFTER_WORD_SECONDS,
                      SIBILANT_EXCESS_DB, VOICE_EXCESS_DB)

ALIGNMENT_WINDOW_SECONDS = 0.5
ALIGNMENT_HOP_SECONDS = 0.1
SILENT_WINDOW_RMS = 1e-3
SAME_OFFSET_TOLERANCE_SAMPLES = 8
SECONDS_TO_MILLISECONDS = 1000
V2_CUT_VIDEO = common.PROJECT_FOLDER / "EXEN6302_corte.mp4"
V3_CUT_VIDEO = common.PROJECT_FOLDER / "EXEN6302_corte_v3.mp4"
V3_MANIFEST = common.PROJECT_FOLDER / "EXEN6302_corte_v3.cortes.json"
V5_MANIFEST = common.PROJECT_FOLDER / "reel_v5.cortes.json"
VERIFIER = common.VERIFICATION_FOLDER / "verificar_reel.py"
EXPECTED_V2_WORD = "profesión"


def _sliding_energy(samples, window):
    cumulative = np.concatenate([[0.0], np.cumsum(samples.astype(np.float64) ** 2)])
    return cumulative[window:] - cumulative[:-window]


def _window_offsets(raw, cut, sample_rate):
    """Para cada ventana del corte, en qué muestra del crudo está (desplazamiento crudo − corte)."""
    window = int(ALIGNMENT_WINDOW_SECONDS * sample_rate)
    hop = int(ALIGNMENT_HOP_SECONDS * sample_rate)
    size = 1 << int(np.ceil(np.log2(len(raw) + window)))
    raw_spectrum = np.fft.rfft(raw.astype(np.float64), size)
    raw_energy = _sliding_energy(raw, window)
    offsets = []
    for start in range(0, len(cut) - window, hop):
        chunk = cut[start:start + window].astype(np.float64)
        if np.sqrt(np.mean(chunk ** 2)) < SILENT_WINDOW_RMS:
            continue
        correlation = np.fft.irfft(raw_spectrum * np.conj(np.fft.rfft(chunk, size)), size)[:len(raw_energy)]
        score = correlation / np.sqrt(np.maximum(raw_energy, 1e-12) * np.sum(chunk ** 2))
        offsets.append((start, int(np.argmax(score)) - start))
    return offsets, window


def _split_point(raw, cut, low, high, offset_before, offset_after):
    """Muestra del corte donde se pasa de un tramo del crudo al siguiente (mínimo error total)."""
    times = np.arange(low, high)
    error_before = (cut[times] - raw[np.clip(times + offset_before, 0, len(raw) - 1)]) ** 2
    error_after = (cut[times] - raw[np.clip(times + offset_after, 0, len(raw) - 1)]) ** 2
    total = np.concatenate([[0.0], np.cumsum(error_before)]) + (error_after.sum() - np.concatenate([[0.0], np.cumsum(error_after)]))
    return low + int(np.argmin(total))


def reconstruct_segments(raw, cut, sample_rate=ANALYSIS_SAMPLE_RATE):
    """Tramos del crudo (en segundos) que forman el corte, a partir de su audio."""
    offsets, window = _window_offsets(raw, cut, sample_rate)
    runs = []
    for start, offset in offsets:
        if runs and abs(offset - runs[-1]["offset"]) <= SAME_OFFSET_TOLERANCE_SAMPLES:
            runs[-1]["last"] = start
        else:
            runs.append({"offset": offset, "first": start, "last": start})
    boundaries = [0]
    for previous, following in zip(runs, runs[1:]):
        boundaries.append(_split_point(raw, cut, previous["last"], following["first"] + window,
                                       previous["offset"], following["offset"]))
    boundaries.append(len(cut))
    return [[(boundaries[index] + run["offset"]) / sample_rate, (boundaries[index + 1] + run["offset"]) / sample_rate]
            for index, run in enumerate(runs)]


def _manifest_segments(path):
    with open(path, encoding="utf-8") as manifest_file:
        return json.load(manifest_file)["segmentos"]


def _boundary_margins(analysis, words, segments):
    """Para cada punto de corte cerca de una palabra: cuánto sube la voz y la «s» en la ventana que mira el chequeo."""
    rows = []
    for start, end in segments:
        for cut, side in ((start, "entrada"), (end, "salida")):
            if side == "salida":
                before = [word for word in words if word.start < cut]
                word = max(before, key=lambda item: item.end) if before else None
                near = word is not None and cut - word.end < MIN_TAIL_AFTER_WORD_SECONDS
                probe = (cut - CUT_PROBE_SECONDS, cut)
            else:
                after = [word for word in words if word.end > cut]
                word = min(after, key=lambda item: item.start) if after else None
                near = word is not None and word.start - cut < MIN_LEAD_BEFORE_WORD_SECONDS
                probe = (cut, cut + CUT_PROBE_SECONDS)
            if not near:
                continue
            voice = mean_db(analysis.voice_band, *probe) - analysis.room_voice_db
            sibilant = mean_db(analysis.sibilant_band, *probe) - analysis.room_sibilant_db
            rows.append((cut, side, word.text, voice, sibilant))
    return rows


def _verify_copy(folder, reel_name, words_source, manifest_segments):
    """Copia (enlace duro) el reel y su transcripción, escribe un .cortes.json con rutas absolutas y corre el CLI."""
    reel = common.link_or_copy(common.PROJECT_FOLDER / reel_name, folder / reel_name)
    common.link_or_copy(words_source, folder / reel_name.replace(".mp4", ".words.json"))
    manifest = {"fuente": str(common.RAW_VIDEO), "transcripcion_fuente": str(common.RAW_WORDS), "segmentos": manifest_segments}
    (folder / reel_name.replace(".mp4", ".cortes.json")).write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    started = time.monotonic()
    result = subprocess.run([sys.executable, str(VERIFIER), str(reel)], capture_output=True, text=True, encoding="utf-8",
                            errors="replace", env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"})
    elapsed = time.monotonic() - started
    lines = [line for line in result.stdout.splitlines() if line.startswith(("✔", "⚠", "✘", "    "))]
    return result.returncode, elapsed, lines


def main():
    common.banner("Calibración del verificador con EXEN6302 (v2 falla, v3 y v5 pasan)")
    temp = common.new_temp_folder("calibracion")
    common.section(1, 5, "Reconstruir los tramos de la v2 y validar el método con la v3")
    raw = load_mono(str(common.RAW_VIDEO))
    v3_reconstructed = reconstruct_segments(raw, load_mono(str(V3_CUT_VIDEO)))
    v3_manifest = _manifest_segments(V3_MANIFEST)
    if len(v3_reconstructed) != len(v3_manifest):
        print(common.paint(f"  ✘ la v3 reconstruida tiene {len(v3_reconstructed)} tramos y el manifiesto {len(v3_manifest)}", "error"))
        return 1
    worst_ms = max(abs(found - stored) * SECONDS_TO_MILLISECONDS
                   for found_pair, stored_pair in zip(v3_reconstructed, v3_manifest)
                   for found, stored in zip(found_pair, stored_pair))
    print(f"  v3: {len(v3_reconstructed)} tramos, error máximo contra EXEN6302_corte_v3.cortes.json: {worst_ms:.0f} ms")
    v2_segments = reconstruct_segments(raw, load_mono(str(V2_CUT_VIDEO)))
    print(f"  v2: {len(v2_segments)} tramos reconstruidos: " + ", ".join(f"[{start:.3f}, {end:.3f}]" for start, end in v2_segments))
    (temp / "reel_v2.segmentos.json").write_text(json.dumps(v2_segments, indent=1), encoding="utf-8")

    common.section(2, 5, "Chequeo «Cortes» (find_cut_problems) con el audio y la transcripción del crudo")
    analysis = analyze(raw)
    words = load_words(str(common.RAW_WORDS))
    outcomes = {}
    for label, segments, should_fail in (("v2", v2_segments, True), ("v3", v3_manifest, False),
                                         ("v5", _manifest_segments(V5_MANIFEST), False)):
        problems = find_cut_problems(analysis, words, segments)
        failed = bool(problems)
        as_expected = failed == should_fail and (not should_fail or any(EXPECTED_V2_WORD in problem for problem in problems))
        outcomes[label] = as_expected
        state = "ESPERADO" if as_expected else "INESPERADO"
        print(f"  {common.verdict(state)} {label}: {len(problems)} problema(s)" + ("".join(f"\n      {problem}" for problem in problems)))

    common.section(3, 5, "Margen de la calibración: cortes buenos (v3) que el chequeo tuvo que mirar")
    print(f"  umbrales: voz ≥ +{VOICE_EXCESS_DB:.0f} dB o «s» ≥ +{SIBILANT_EXCESS_DB:.0f} dB sobre el tono de la habitación = voz sonando")
    for cut, side, text, voice, sibilant in _boundary_margins(analysis, words, v3_manifest):
        closest = min(VOICE_EXCESS_DB - voice, SIBILANT_EXCESS_DB - sibilant)
        print(f"  {side:<7} {cut:7.3f} s junto a «{text}»: voz {voice:+5.1f} dB, «s» {sibilant:+5.1f} dB → "
              f"le faltan {closest:.1f} dB para contar como palabra cortada")

    common.section(4, 5, "verificar_reel.py de punta a punta (copias en la carpeta temporal)")
    cli_ok = {}
    for label, reel_name, words_source, segments, expected_exit in (
            ("v2", "reel_v2.mp4", common.PROJECT_FOLDER / "reel_v2.words.json", v2_segments, 1),
            ("v3", "reel_v3.mp4", common.PROJECT_FOLDER / "reel_v3.words.json", v3_manifest, 0),
            ("v5", "reel_v5.mp4", common.PROJECT_FOLDER / "reel_v5.words.json", _manifest_segments(V5_MANIFEST), 0)):
        folder = temp / label
        exit_code, elapsed, lines = _verify_copy(folder, reel_name, words_source, segments)
        cli_ok[label] = exit_code == expected_exit
        state = "ESPERADO" if cli_ok[label] else "INESPERADO"
        print(f"  {common.verdict(state)} {label}: código {exit_code} (esperado {expected_exit}) en {elapsed:.1f} s")
        for line in lines:
            print(f"      {line}")

    common.section(5, 5, "El hook con la v2 real: sin .cortes.json (como la dejó reel.py) y con el reconstruido")
    without_manifest = temp / "v2_sin_cortes"
    common.link_or_copy(common.PROJECT_FOLDER / "reel_v2.mp4", without_manifest / "reel_v2.mp4")
    common.link_or_copy(common.PROJECT_FOLDER / "reel_v2.words.json", without_manifest / "reel_v2.words.json")
    hook_results = {}
    for label, folder in (("sin .cortes.json", without_manifest), ("con .cortes.json", temp / "v2")):
        command = (f'cd "{common.to_git_bash(folder)}" && ~/editar-con-ia/python/Scripts/python.exe '
                   f'~/editar-con-ia/herramientas/doom.py subir reel_v2.mp4 --titulo "v2" --transcripcion reel_v2.words.json')
        started = time.monotonic()
        exit_code, message = run({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(folder)})
        hook_results[label] = exit_code
        verdict_text = "bloquea" if exit_code == EXIT_BLOCK else "deja pasar, sin decir nada" if not message else "deja pasar"
        print(f"  {label}: {verdict_text} (código {exit_code}, {time.monotonic() - started:.1f} s)")
    calibration_ok = all(outcomes.values()) and all(cli_ok.values())
    common.summary([f"Calibración v2/v3/v5 (chequeo de cortes): {'como se espera' if all(outcomes.values()) else 'NO da lo esperado'}",
                   f"CLI de punta a punta: {'como se espera' if all(cli_ok.values()) else 'NO da lo esperado'}",
                   f"Hook con la v2 sin manifiesto: {'la deja pasar' if hook_results['sin .cortes.json'] != EXIT_BLOCK else 'la bloquea'}",
                   f"Carpeta temporal: {temp}"], ok=calibration_ok)
    return 0 if calibration_ok else 1


if __name__ == "__main__":
    sys.exit(main())
