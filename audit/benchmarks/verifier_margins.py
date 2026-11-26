"""Calibración del verificador con cualquier crudo: cortes buenos ajustados y cortes malos simulados.

Los cortes reales de EXEN6302 (v2 mala, v3 y v5 buenas) son pocos y de una sola grabación. Esto simula, en cada
pausa de un crudo, los cortes que haría un editor confiando en la transcripción precisa (transcription/), y le
pregunta al verificador (verification/checks.py) si se comen una palabra:
  · buenos ajustados: salida GOOD_OUT_AIR_SECONDS después del fin de la palabra y entrada GOOD_IN_LEAD_SECONDS antes
    del principio de la siguiente. No tendrían que marcarse (si se marcan, es un falso positivo).
  · malos: salida BAD_OUT_INSIDE_SECONDS antes del fin (se come el final) y entrada BAD_IN_INSIDE_SECONDS después
    del principio (se come el principio). Tendrían que marcarse todos.
También muestra qué tan cerca del umbral quedan (la ventana que mira el chequeo, en dB sobre el tono de la
habitación) y el margen entre la voz y el ruido de la habitación del crudo.

Uso, desde la raíz del repo, con el Python del kit (lee el crudo; no escribe nada):
  python audit/benchmarks/verifier_margins.py "<crudo>" ["<crudo>.words.json"] ["<otro crudo>" …]
Si después de un crudo no va su .words.json, lo transcribe en memoria con transcription/.
"""
import json
import os
import sys

REPO_FOLDER = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO_FOLDER, "transcription"))

import repo_paths  # noqa: E402,F401  (pone verification/ y las herramientas del kit en sys.path)
from checks import Word, find_cut_problems, load_words  # noqa: E402
from thresholds import CUT_PROBE_SECONDS, ENERGY_WINDOW_SECONDS, SIBILANT_EXCESS_DB, VOICE_EXCESS_DB  # noqa: E402
from voice_analysis import analyze, load_mono, mean_db  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

MIN_PAUSE_SECONDS = 0.40
GOOD_OUT_AIR_SECONDS = 0.10
GOOD_IN_LEAD_SECONDS = 0.02   # menos que MIN_LEAD_BEFORE_WORD_SECONDS: así el chequeo mira la voz
BAD_OUT_INSIDE_SECONDS = 0.08
BAD_IN_INSIDE_SECONDS = 0.10   # el principio de la precisa va 0,05 s antes de la voz (ONSET_LEAD_SECONDS)
CLOSEST_SHOWN = 5
WORDS_SUFFIX = ".words.json"


def _probe_excess(analysis, start, end):
    voice = mean_db(analysis.voice_band, start, end) - analysis.room_voice_db
    sibilant = mean_db(analysis.sibilant_band, start, end) - analysis.room_sibilant_db
    return voice, sibilant


def _words_for(raw, words_path):
    if words_path:
        return load_words(words_path)
    from speech_model import load_recognizer
    from transcriber import transcribe_file
    return [Word(word.text, word.start, word.end) for word in transcribe_file(raw, load_recognizer(), []).words]


def _voice_starts_within(analysis, start, end):
    """¿Hay voz (banda de 150–1000 Hz sobre el umbral) entre esos dos tiempos?"""
    first, last = int(start / ENERGY_WINDOW_SECONDS), int(end / ENERGY_WINDOW_SECONDS) + 1
    return bool((analysis.voice_band[first:last] - analysis.room_voice_db >= VOICE_EXCESS_DB).any())


def simulated_cuts(analysis, words):
    """(etiqueta, esperado_malo, tramo, palabra) por cada pausa de al menos MIN_PAUSE_SECONDS entre dos palabras, y
    cuántas palabras tienen su principio antes de la voz (la entrada mala no se come nada y no se cuenta).

    Cada tramo pone a prueba un solo borde: las salidas empiezan en 0 y las entradas terminan con aire después de la
    última palabra, así el otro borde nunca cae adentro de una palabra."""
    cuts, early_starts = [], []
    after_everything = words[-1].end + 1.0
    for word, following in zip(words, words[1:]):
        if following.start - word.end < MIN_PAUSE_SECONDS:
            continue
        cuts.append(("salida buena", False, [0.0, word.end + GOOD_OUT_AIR_SECONDS], word))
        cuts.append(("entrada buena", False, [following.start - GOOD_IN_LEAD_SECONDS, after_everything], following))
        if word.end - word.start > 2 * BAD_OUT_INSIDE_SECONDS:
            cuts.append(("salida mala", True, [0.0, word.end - BAD_OUT_INSIDE_SECONDS], word))
        bad_in = following.start + BAD_IN_INSIDE_SECONDS
        if following.end - following.start > 2 * BAD_IN_INSIDE_SECONDS:
            if _voice_starts_within(analysis, following.start, bad_in + CUT_PROBE_SECONDS):
                cuts.append(("entrada mala", True, [bad_in, after_everything], following))
            else:
                early_starts.append(following)
    return cuts, early_starts


def room_margin_db(analysis):
    """Cuánto está la voz (mediana de las ventanas con voz) por encima del tono de la habitación."""
    import numpy as np
    voiced = analysis.voice_band - analysis.room_voice_db >= VOICE_EXCESS_DB
    if not voiced.any():
        return float("nan")
    return float(np.median(analysis.energy[voiced]) - analysis.floor_db)


def report(raw, words_path):
    analysis = analyze(load_mono(raw))
    words = _words_for(raw, words_path)
    print(f"\n{os.path.basename(raw)}: {len(words)} palabras; la voz está {room_margin_db(analysis):.1f} dB sobre el tono "
          f"de la habitación (umbrales: voz +{VOICE_EXCESS_DB:.0f} dB, «s» +{SIBILANT_EXCESS_DB:.0f} dB)")
    tallies, closest_good, weakest_bad = {}, [], []
    cuts, early_starts = simulated_cuts(analysis, words)
    for label, should_flag, segment, word in cuts:
        flagged = bool(find_cut_problems(analysis, words, [segment]))
        hits, total = tallies.get(label, (0, 0))
        tallies[label] = (hits + (flagged == should_flag), total + 1)
        is_out = label.startswith("salida")
        cut = segment[1] if is_out else segment[0]
        probe = (cut - CUT_PROBE_SECONDS, cut) if is_out else (cut, cut + CUT_PROBE_SECONDS)
        voice, sibilant = _probe_excess(analysis, *probe)
        distance = max(voice - VOICE_EXCESS_DB, sibilant - SIBILANT_EXCESS_DB)
        row = (distance, label, cut, word.text, voice, sibilant, flagged)
        (weakest_bad if should_flag else closest_good).append(row)
    for label in ("salida buena", "entrada buena", "salida mala", "entrada mala"):
        hits, total = tallies.get(label, (0, 0))
        verdict = "sin marcar" if label.endswith("buena") else "marcados"
        print(f"  {label:<14} {hits}/{total} {verdict} como corresponde")
    if early_starts:
        print(f"  {len(early_starts)} palabra(s) después de una pausa empiezan, según la transcripción, más de "
              f"{BAD_IN_INSIDE_SECONDS + CUT_PROBE_SECONDS:.2f} s antes de su voz (sin entrada mala que probar): "
              + ", ".join(f"«{word.text}» {word.start:.2f} s" for word in early_starts))
    print("  buenos más cerca de marcarse (dB por encima del umbral; negativo = no llega):")
    for distance, label, cut, text, voice, sibilant, flagged in sorted(closest_good, reverse=True)[:CLOSEST_SHOWN]:
        print(f"    {distance:+5.1f}  {label} en {cut:7.2f} s junto a «{text}»: voz {voice:+5.1f}, «s» {sibilant:+5.1f}"
              f"{'  ← MARCADO (falso positivo)' if flagged else ''}")
    print("  malos más cerca de pasar:")
    for distance, label, cut, text, voice, sibilant, flagged in sorted(weakest_bad)[:CLOSEST_SHOWN]:
        print(f"    {distance:+5.1f}  {label} en {cut:7.2f} s adentro de «{text}»: voz {voice:+5.1f}, «s» {sibilant:+5.1f}"
              f"{'' if flagged else '  ← NO MARCADO (se escapa)'}")


def main(arguments):
    if not arguments:
        sys.exit(__doc__)
    pairs, index = [], 0
    while index < len(arguments):
        raw = os.path.abspath(arguments[index])
        words_path = None
        if index + 1 < len(arguments) and arguments[index + 1].endswith(WORDS_SUFFIX):
            words_path = os.path.abspath(arguments[index + 1])
            index += 1
        pairs.append((raw, words_path))
        index += 1
    for raw, words_path in pairs:
        if not os.path.exists(raw):
            sys.exit(f"verifier_margins: no encuentro el crudo «{raw}»")
        report(raw, words_path)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
