"""Mide la transcripción precisa contra la del kit con un criterio que no es el suyo: el del verificador.

Para cada palabra que termina antes de una pausa (al menos MIN_PAUSE_SECONDS hasta la siguiente), simula el corte
más ajustado que haría un editor confiando en la transcripción: CUT_AIR_SECONDS después del fin que dice. Después le
pregunta al verificador (verification/checks.py, calibrado con los cortes reales de EXEN6302) si ese corte se come el
final de la palabra. También cuenta los bordes de tramo que caen adentro de una palabra y las palabras que cambian.

Uso, desde la raíz del repo, con el Python del kit (lee el crudo; no escribe en «2 Crudos» ni en «3 Editados»):
  python audit/benchmarks/transcription_vs_kit.py ["2 Crudos/EXEN6302.MP4"]
"""
import json
import os
import subprocess
import sys
import tempfile

REPO_FOLDER = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO_FOLDER, "transcription"))

import repo_paths  # noqa: E402,F401
from checks import Word, find_cut_problems  # noqa: E402
from speech_model import load_recognizer  # noqa: E402
from transcriber import transcribe_file  # noqa: E402
from voice_analysis import analyze, load_mono  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

DEFAULT_RAW = os.path.join(REPO_FOLDER, "2 Crudos", "EXEN6302.MP4")
KIT_TRANSCRIBER = os.path.join(repo_paths.KIT_TOOLS_FOLDER, "transcribir.py")
MIN_PAUSE_SECONDS = 0.30
CUT_AIR_SECONDS = 0.05


def kit_words(raw):
    """La transcripción del kit, en una carpeta temporal (el crudo no se toca)."""
    with tempfile.TemporaryDirectory() as folder:
        subprocess.run([sys.executable, KIT_TRANSCRIBER, raw, "--salida", folder], check=True, capture_output=True)
        with open(os.path.join(folder, os.path.splitext(os.path.basename(raw))[0] + ".words.json"), encoding="utf-8") as words_file:
            return [Word(item["word"], item["start"], item["end"]) for item in json.load(words_file)]


def clipped_endings(analysis, words):
    """Palabras antes de una pausa cuyo corte ajustado (fin + CUT_AIR_SECONDS) el verificador marca como cortado."""
    candidates, clipped = [], []
    for word, following in zip(words, words[1:]):
        if following.start - word.end < MIN_PAUSE_SECONDS:
            continue
        candidates.append(word)
        if find_cut_problems(analysis, words, [[0.0, word.end + CUT_AIR_SECONDS]]):
            clipped.append(word)
    return candidates, clipped


def main(arguments):
    raw = os.path.abspath(arguments[0]) if arguments else DEFAULT_RAW
    if not os.path.exists(raw):
        sys.exit(f"No encuentro el crudo «{raw}»")
    analysis = analyze(load_mono(raw))
    precise = transcribe_file(raw, load_recognizer(), [])
    versions = {"kit (transcribir.py)": kit_words(raw),
                "precisa (transcription/)": [Word(word.text, word.start, word.end) for word in precise.words]}
    print(f"Crudo: {os.path.relpath(raw, REPO_FOLDER)}\n")
    print(f"Corte simulado: {CUT_AIR_SECONDS * 1000:.0f} ms después del fin de cada palabra seguida de una pausa de "
          f"{MIN_PAUSE_SECONDS:.2f} s o más; juez: verification/checks.py\n")
    for name, words in versions.items():
        candidates, clipped = clipped_endings(analysis, words)
        print(f"{name}: {len(words)} palabras; {len(clipped)} de {len(candidates)} cortes ajustados se comen el final")
        for word in clipped:
            print(f"    «{word.text}» termina en {word.end:.2f} s según la transcripción")
    inside = [(chunk.end, word.text) for chunk in precise.chunks[:-1] for word in precise.words
              if word.start < chunk.end < word.end]
    print(f"\nTramos de la precisa: {len(precise.chunks)}; bordes adentro de una palabra: {len(inside)}")
    kit_text = [word.text.strip(".,;:¿?¡!").lower() for word in versions["kit (transcribir.py)"]]
    precise_text = [word.text.strip(".,;:¿?¡!").lower() for word in precise.words]
    changed = sorted(set(precise_text) ^ set(kit_text))
    print(f"Palabras que aparecen en una sola de las dos: {', '.join(changed) or 'ninguna'}")
    print(f"Dudosas de la precisa: {', '.join(f'{word.text} ({word.confidence:.2f})' for word in precise.doubtful)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
