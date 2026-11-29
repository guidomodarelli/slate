"""El modelo de transcripción del kit (Parakeet TDT v3 con sherpa-onnx), en tu compu y sin internet."""
import os

import repo_paths  # noqa: F401  (deja importable ff.py del kit)
import ff  # noqa: E402
from word_timing import Piece  # noqa: E402

MODEL_FILES = {"encoder": "encoder.int8.onnx", "decoder": "decoder.int8.onnx", "joiner": "joiner.int8.onnx",
               "tokens": "tokens.txt"}
MODEL_TYPE = "nemo_transducer"
MIN_THREADS = 2
MAX_THREADS = 8
FALLBACK_CPU_COUNT = 4


def model_folder():
    return ff.MODEL_DIR


def missing_model_files():
    return [name for name in MODEL_FILES.values() if not os.path.exists(os.path.join(ff.MODEL_DIR, name))]


def load_recognizer():
    """Carga el modelo una vez (tarda unos segundos). RuntimeError si falta o si sherpa-onnx es viejo."""
    missing = missing_model_files()
    if missing:
        raise RuntimeError(f"speech_model.load_recognizer: faltan {', '.join(missing)} en «{ff.MODEL_DIR}». "
                           "Pedile a Claude que corra de nuevo el instalador del kit.")
    import sherpa_onnx
    threads = max(MIN_THREADS, min(MAX_THREADS, os.cpu_count() or FALLBACK_CPU_COUNT))
    paths = {key: os.path.join(ff.MODEL_DIR, name) for key, name in MODEL_FILES.items()}
    return sherpa_onnx.OfflineRecognizer.from_transducer(model_type=MODEL_TYPE, num_threads=threads, **paths)


def decode(recognizer, samples, sample_rate):
    """Pedazos de palabra de un tramo de audio (float entre -1 y 1), con tiempos en segundos del tramo."""
    stream = recognizer.create_stream()
    stream.accept_waveform(sample_rate, samples)
    recognizer.decode_stream(stream)
    result = stream.result
    durations = list(getattr(result, "durations", []) or [])
    log_probabilities = list(getattr(result, "ys_log_probs", []) or [])
    if result.tokens and (len(durations) != len(result.tokens) or len(log_probabilities) != len(result.tokens)):
        raise RuntimeError("speech_model.decode: esta versión de sherpa-onnx no devuelve la duración y la confianza de cada "
                           "pedazo de palabra (hace falta la 1.13 o más nueva, la que instala el kit)")
    return [Piece(text, float(start), float(duration), float(log_probability))
            for text, start, duration, log_probability in zip(result.tokens, result.timestamps, durations,
                                                               log_probabilities)]
