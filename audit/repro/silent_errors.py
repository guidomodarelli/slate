"""Errores que se tragan en silencio fuera del hook (el hook tiene su propia tabla en hook_cases.py).

  1. video_io.FrameReader: si el video se acaba antes (o ffmpeg falla a la mitad), repite el último cuadro sin avisar,
     y close() no mira el código de salida de ffmpeg (que además corre con «-v fatal»).
  2. verificar_reel.py --cortes con una ruta mal escrita: no es un error, es un aviso, y el reel «pasa».

Uso, desde la raíz del repo:  ~/editar-con-ia/python/Scripts/python.exe audit/repro/silent_errors.py
"""
import subprocess
import sys

import numpy as np

import common
from video_io import FrameReader

SHORT_VIDEO_SECONDS = 2.0
FRAMES_REQUESTED = 100
TINY_SIZE = (108, 192)
GOOD_REEL_SPANS = ((0.2, 0.8), (1.0, 1.4))


def reader_section(temp):
    common.section(1, 2, f"FrameReader: pedir {FRAMES_REQUESTED} cuadros a un video de {SHORT_VIDEO_SECONDS:.0f} s")
    video = common.synthetic_video(temp / "corto.mp4", duration=SHORT_VIDEO_SECONDS, faststart=True)
    reader = FrameReader(str(video), TINY_SIZE, common.SYNTHETIC_FPS)
    frames = [reader.read().copy() for _ in range(FRAMES_REQUESTED)]
    reader.close()
    real = int(SHORT_VIDEO_SECONDS * common.SYNTHETIC_FPS)
    repeated = sum(np.array_equal(frame, frames[real - 1]) for frame in frames[real:])
    print(f"  devolvió {len(frames)} cuadros sin error: {real} reales y {repeated} copias del último (sin ningún aviso)")
    broken = temp / "roto.mp4"
    broken.write_bytes(video.read_bytes()[: video.stat().st_size // 2])
    reader = FrameReader(str(broken), TINY_SIZE, common.SYNTHETIC_FPS)
    try:
        frames = [reader.read().copy() for _ in range(real)]
        reader.close()
        frozen = sum(np.array_equal(frame, frames[-1]) for frame in frames)
        print(f"  con el mp4 (índice al principio) cortado a la mitad: {len(frames)} cuadros sin error, los últimos {frozen} "
              f"iguales (video congelado); ffmpeg salió con código {reader.process.returncode} y close() no lo mira")
    except RuntimeError as error:
        print(f"  con el mp4 cortado a la mitad: {error}")


def cuts_flag_section(temp):
    common.section(2, 2, "verificar_reel.py con --cortes mal escrito")
    reel = common.synthetic_video(temp / "reel.mp4", voiced_spans=GOOD_REEL_SPANS)
    result = subprocess.run([sys.executable, str(common.VERIFICATION_FOLDER / "verificar_reel.py"), str(reel), "--cortes",
                             str(temp / "reel.cortes.jsn")], capture_output=True, text=True, encoding="utf-8", errors="replace",
                            env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"})
    cuts_line = next((line for line in result.stdout.splitlines() if line.startswith(("✔ Cortes", "⚠ Cortes", "✘ Cortes"))), "")
    print(f"  código {result.returncode} (0 = «se puede subir») · {cuts_line.strip()}")


def main():
    common.banner("Errores que se tragan en silencio")
    temp = common.new_temp_folder("silenciosos")
    reader_section(temp)
    cuts_flag_section(temp)
    common.summary([f"Carpeta temporal: {temp}"], ok=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
