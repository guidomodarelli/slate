"""Lo que acompaña al video cortado y a cada reel: la lista de cortes, la transcripción y el texto.

La lista de cortes (`<video>.cuts.json`) tiene la forma que lee el verificador (CLAUDE.md, «Verificar siempre»):
`fuente` y `transcripcion_fuente` relativas a la lista y con «/», y `segmentos` en segundos del crudo (los nombres y
las claves son los de verification/reel_contracts.py). Suma qué se pidió y con qué opciones, para que otra sesión
sepa cómo se armó (el verificador ignora esas claves).
"""
import json
import os

import cutting_paths  # noqa: F401
from checks import cuts_manifest_for, load_cuts_manifest  # noqa: E402
from cut_settings import CUT_SUFFIX, SEGMENT_DECIMALS, TEMPORARY_SUFFIX, TOOL_VERSION, VIDEO_EXTENSION  # noqa: E402
from reel_contracts import (CUTS_MANIFEST_SUFFIX, MANIFEST_PATH_KEYS, MANIFEST_SEGMENTS_KEY,  # noqa: E402
                            MANIFEST_SOURCE_KEY, MANIFEST_TRANSCRIPTION_KEY, MANIFEST_UNVERIFIABLE_KEY, WORDS_SUFFIX,
                            companion_path)

DESCRIPTION_KEY = "descripcion"
REQUEST_KEY = "pedido"
TOOL_KEY = "herramienta"
OPTIONS_KEY = "opciones"
TEXT_EXTENSION = ".txt"
TOOL_LABEL = f"cutting/cut.py {TOOL_VERSION}"
STAGING_PREFIX = ".armando-"
PUBLISH_ORDER = ("video", "words", "txt")   # la lista de cortes va aparte, última


class ManifestError(ValueError):
    """La lista de cortes no se puede leer o escribir donde se pidió: el mensaje dice qué hacer."""


def relative_path(target, folder):
    """target relativo a folder, con «/» (sirve en Windows, Mac y Linux). En otra unidad de Windows, la ruta entera."""
    target, folder = os.path.abspath(target), os.path.abspath(folder)
    try:
        return os.path.relpath(target, folder).replace(os.sep, "/")
    except ValueError:
        return target.replace(os.sep, "/")


def output_paths(folder, base):
    """Las cuatro salidas del corte: <base>.mp4, <base>.cuts.json, <base>.words.json y <base>.txt."""
    stem = os.path.join(folder, base)
    return {"video": stem + VIDEO_EXTENSION, "cuts": stem + CUTS_MANIFEST_SUFFIX, "words": stem + WORDS_SUFFIX,
            "txt": stem + TEXT_EXTENSION}


def same_file(first, second):
    """¿Las dos rutas son el mismo archivo (aunque se escriban distinto, o en Windows con otras mayúsculas)?"""
    if os.path.exists(first) and os.path.exists(second):
        return os.path.samefile(first, second)
    return os.path.normcase(os.path.realpath(first)) == os.path.normcase(os.path.realpath(second))


def staging_paths(outputs):
    """Dónde se arma cada salida antes de publicarla: al lado, con un prefijo (mismo disco, así publicar es renombrar)."""
    return {key: os.path.join(os.path.dirname(path), STAGING_PREFIX + os.path.basename(path)) for key, path in outputs.items()}


def publish(staged, outputs):
    """Pone las salidas armadas en su lugar. Primero saca la lista de cortes vieja: si un paso falla a mitad de camino,
    nunca queda una lista vieja pegada a un video nuevo. La lista nueva va última: si está, el corte está entero."""
    if os.path.exists(outputs["cuts"]):
        os.remove(outputs["cuts"])
    for key in PUBLISH_ORDER:
        os.replace(staged[key], outputs[key])
    os.replace(staged["cuts"], outputs["cuts"])


def discard(staged):
    """Borra lo que haya quedado armado y sin publicar (si algo falló)."""
    for path in staged.values():
        for leftover in (path, path + TEMPORARY_SUFFIX):
            if os.path.exists(leftover):
                os.remove(leftover)


def default_base(raw_path):
    return os.path.splitext(os.path.basename(raw_path))[0] + CUT_SUFFIX


def build_manifest(video_name, raw_path, raw_words_path, manifest_folder, segments, requests, options):
    return {DESCRIPTION_KEY: f"Tramos del crudo que forman {video_name}, en orden (segundos del crudo).",
            MANIFEST_SOURCE_KEY: relative_path(raw_path, manifest_folder),
            MANIFEST_TRANSCRIPTION_KEY: relative_path(raw_words_path, manifest_folder),
            MANIFEST_SEGMENTS_KEY: [[round(start, SEGMENT_DECIMALS), round(end, SEGMENT_DECIMALS)] for start, end in segments],
            REQUEST_KEY: [request.as_dict() for request in requests],
            OPTIONS_KEY: options,
            TOOL_KEY: TOOL_LABEL}


def write_text_atomically(path, content):
    temporary = path + TEMPORARY_SUFFIX
    with open(temporary, "w", encoding="utf-8", newline="\n") as output_file:
        output_file.write(content)
    os.replace(temporary, path)


def write_json_atomically(path, data):
    write_text_atomically(path, json.dumps(data, ensure_ascii=False, indent=1) + "\n")


def rebase_manifest(manifest, from_folder, to_folder):
    """La misma lista, con las rutas relativas a to_folder en vez de from_folder."""
    rebased = dict(manifest)
    for key in MANIFEST_PATH_KEYS:
        if isinstance(rebased.get(key), str):
            rebased[key] = relative_path(os.path.normpath(os.path.join(from_folder, rebased[key])), to_folder)
    return rebased


def attach_to_reel(reel_path, cut_video_path, force=False):
    """Deja <reel>.cuts.json al lado del reel, con la lista del video cortado que usó (las rutas reescritas).

    reel.py del kit no recorta: el reel dura lo mismo que el corte, así que los tramos son los mismos. ManifestError
    si el corte no tiene lista o si el reel ya tiene otra distinta (salvo force)."""
    source = cuts_manifest_for(cut_video_path)
    if not os.path.exists(source):
        raise ManifestError(f"«{os.path.basename(cut_video_path)}» no tiene lista de cortes al lado "
                            f"(<corte>{CUTS_MANIFEST_SUFFIX}): cortá el crudo con cutting/cut.py")
    try:
        manifest = load_cuts_manifest(source)
    except ValueError as error:
        raise ManifestError(str(error)) from error
    target = companion_path(reel_path, CUTS_MANIFEST_SUFFIX)
    rebased = manifest if MANIFEST_UNVERIFIABLE_KEY in manifest else rebase_manifest(
        manifest, os.path.dirname(os.path.abspath(source)), os.path.dirname(os.path.abspath(target)))
    if os.path.exists(target) and not force:
        with open(target, encoding="utf-8") as existing_file:
            try:
                existing = json.load(existing_file)
            except json.JSONDecodeError:
                existing = None
        if existing != rebased:
            raise ManifestError(f"«{os.path.basename(target)}» ya existe y es otra lista: si es la vieja, pasá --force "
                                "para reemplazarla")
    write_json_atomically(target, rebased)
    return target, source
