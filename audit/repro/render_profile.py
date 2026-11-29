"""Perfil del render del motor kinético: cProfile más el tiempo por cuadro de cada escena, sin tocar el proyecto.

Uso, desde la raíz del repo y con el Python del kit:
  python audit/repro/render_profile.py cuadros 1.0 8.4 14.5 22.5 29.5    cuadros sueltos del plan de EXEN6302
  python audit/repro/render_profile.py completo                         el reel entero (unos 4 minutos)

Los PNG, el mp4 y el .prof van a una carpeta temporal: en «3 Editados» no se escribe nada (el plan escribiría
reel_v5.mp4 encima del existente, por eso acá se le cambia la salida antes de renderizar).
"""
import cProfile
import os
import pstats
import statistics
import sys
import time
from collections import defaultdict

import common

DEFAULT_STILL_TIMES = (1.0, 8.4, 14.5, 22.5, 29.5)
TOP_FUNCTIONS = 18
MILLISECONDS = 1000
PERCENTILE_95 = 0.95
STAGE_FUNCTIONS = {"seguimiento de ojos (track_eye_band)": "track_eye_band",
                   "mezcla de sonido (build_soundtrack)": "build_soundtrack",
                   "pergaminos del mapa (make_parchment)": "make_parchment",
                   "máscara de la persona (person_mask)": "person_mask",
                   "tarjetas con sombra (make_card)": "make_card",
                   "destellos (LightLeak.apply)": "apply",
                   "desenfoque de movimiento de palabras (directional_blur)": "directional_blur",
                   "desenfoque gaussiano premultiplicado (gaussian_blur_rgba)": "gaussian_blur_rgba"}
READER_NAMES = {(480, 270): "lector de seguimiento 270×480 gris", (1920, 1080, 3): "lector de pantalla 1080×1920 + color",
                (960, 540, 3): "lector de análisis 540×960"}


def _cumulative(stats, function_name, file_hint="estilo_kinetico"):
    return sum(entry[3] for (filename, _, name), entry in stats.stats.items()
               if name == function_name and file_hint in filename)


def _instrument(render, video_io):
    compose_times = defaultdict(list)
    read_seconds = defaultdict(float)
    write_seconds = [0.0]
    original_compose, original_read, original_write = render._compose, video_io.FrameReader.read, video_io.FrameWriter.write

    def timed_compose(plan, context):
        scene_name = type(render._scene_at(plan.scenes, context.time)).__name__
        begin = time.perf_counter()
        frame = original_compose(plan, context)
        compose_times[scene_name].append(time.perf_counter() - begin)
        return frame

    def timed_read(reader):
        begin = time.perf_counter()
        frame = original_read(reader)
        read_seconds[reader.shape] += time.perf_counter() - begin
        return frame

    def timed_write(writer, frame):
        begin = time.perf_counter()
        original_write(writer, frame)
        write_seconds[0] += time.perf_counter() - begin

    render._compose, video_io.FrameReader.read, video_io.FrameWriter.write = timed_compose, timed_read, timed_write
    return compose_times, read_seconds, write_seconds


def main(arguments):
    mode = arguments[0] if arguments else "cuadros"
    temp = common.new_temp_folder("perfil")
    os.environ["CUADROS_DIR"] = str(temp / "cuadros")
    common.banner(f"Perfil del render ({mode})")
    begin = time.perf_counter()
    reel_plan = common.load_plan()   # arma el plan (fuentes, sprites, pergaminos): también se mide
    plan_seconds = time.perf_counter() - begin
    import render  # noqa: E402
    import video_io  # noqa: E402
    compose_times, read_seconds, write_seconds = _instrument(render, video_io)
    profiler = cProfile.Profile()
    begin = time.perf_counter()
    if mode == "completo":
        reel_plan.PLAN.output_path = str(temp / "reel_perfil.mp4")
        profiler.runcall(render.render, reel_plan.PLAN)
    else:
        times = [float(value) for value in arguments[1:]] or list(DEFAULT_STILL_TIMES)
        profiler.runcall(render.render_stills, reel_plan.PLAN, times, str(temp / "cuadros"))
    render_seconds = time.perf_counter() - begin
    profile_path = temp / f"{mode}.prof"
    profiler.dump_stats(str(profile_path))
    stats = pstats.Stats(str(profile_path))

    composed = sum(len(values) for values in compose_times.values())
    common.section(1, 4, "Totales")
    print(f"  armar el plan (importar reel_plan.py): {plan_seconds:6.1f} s")
    print(f"  render ({'reel entero' if mode == 'completo' else 'cuadros sueltos'}): {render_seconds:6.1f} s, "
          f"{composed} cuadros compuestos")
    common.section(2, 4, "Etapas (tiempo acumulado, con el plan incluido)")
    for label, function_name in STAGE_FUNCTIONS.items():
        print(f"  {label:<58} {_cumulative(stats, function_name):6.1f} s")
    for shape, seconds in read_seconds.items():
        print(f"  {READER_NAMES.get(shape, str(shape)):<58} {seconds:6.1f} s esperando a ffmpeg")
    if mode == "completo":
        print(f"  {'escritura al codificador (FrameWriter.write)':<58} {write_seconds[0]:6.1f} s esperando a ffmpeg")
    print(f"  {'composición de cuadros (_compose)':<58} {sum(map(sum, compose_times.values())):6.1f} s")
    common.section(3, 4, "Composición por escena (ms por cuadro)")
    for scene_name, values in sorted(compose_times.items(), key=lambda item: -sum(item[1])):
        ordered = sorted(values)
        p95 = ordered[min(len(ordered) - 1, int(len(ordered) * PERCENTILE_95))]
        print(f"  {scene_name:<18} {len(values):4d} cuadros · {sum(values):6.1f} s · media {statistics.mean(values) * MILLISECONDS:6.0f} ms"
              f" · p95 {p95 * MILLISECONDS:6.0f} ms")
    common.section(4, 4, f"Las {TOP_FUNCTIONS} funciones con más tiempo propio (cProfile)")
    stats.sort_stats("tottime").print_stats(TOP_FUNCTIONS)
    common.summary([f"Plan {plan_seconds:.1f} s + render {render_seconds:.1f} s",
                   f"Perfil: {profile_path}"], ok=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
