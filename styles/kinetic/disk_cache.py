"""Caché en disco de lo que cuesta calcular y no cambia entre corridas (seguimiento de ojos, pergaminos del mapa).

Cada entrada se guarda con una clave que incluye todo lo que la determina: el archivo de entrada (ruta, tamaño y fecha
de modificación), los parámetros y una huella del código que la calcula. Si cambia cualquiera de esas cosas, la clave
es otra y se vuelve a calcular: la caché nunca devuelve algo viejo. Vive fuera del repo y de los proyectos (en la
carpeta temporal del sistema, o en KINETIC_CACHE_DIR), así que borrarla solo hace que la próxima corrida tarde más.
"""
import hashlib
import os
import tempfile

import numpy as np
from PIL import Image

CACHE_FOLDER_VARIABLE = "KINETIC_CACHE_DIR"
CACHE_FOLDER_NAME = "slate_kinetic_cache"
ENGINE_FOLDER = os.path.dirname(os.path.abspath(__file__))
TEMPORARY_SUFFIX = ".tmp"
# Lo que puede dar leer una entrada a medio escribir o rota: un .npy vacío da EOFError, uno cortado ValueError, un PNG
# cortado OSError (o SyntaxError en algunos formatos de PIL).
BROKEN_ENTRY_ERRORS = (OSError, ValueError, EOFError, SyntaxError)
_warned_about_folder = False


def cache_folder():
    return os.environ.get(CACHE_FOLDER_VARIABLE) or os.path.join(tempfile.gettempdir(), CACHE_FOLDER_NAME)


def file_identity(path):
    """Lo que identifica un archivo de entrada sin leerlo entero: ruta absoluta, tamaño y fecha de modificación."""
    status = os.stat(path)
    return os.path.abspath(path), status.st_size, status.st_mtime_ns


def source_fingerprint(*module_names):
    """Huella del código de los módulos del motor nombrados (si cambia el código, cambia la clave)."""
    digest = hashlib.sha256()
    for name in module_names:
        with open(os.path.join(ENGINE_FOLDER, name + ".py"), "rb") as source:
            digest.update(source.read())
    return digest.hexdigest()


def cache_key(*parts):
    return hashlib.sha256(repr(parts).encode("utf-8")).hexdigest()[:32]


def _warn_once(error):
    global _warned_about_folder
    if not _warned_about_folder:
        _warned_about_folder = True
        print(f"  · aviso: no puedo usar la caché en «{cache_folder()}» ({error}); calculo todo de nuevo", flush=True)


def _store(path, write):
    """Escribe a un temporal propio de este escritor (en la misma carpeta) y lo renombra: una corrida cortada a la mitad,
    o dos procesos llenando la misma clave a la vez, nunca dejan una entrada rota."""
    temporary = None
    try:
        folder = os.path.dirname(path)
        os.makedirs(folder, exist_ok=True)
        handle, temporary = tempfile.mkstemp(dir=folder, prefix=os.path.basename(path) + ".", suffix=TEMPORARY_SUFFIX)
        os.close(handle)
        write(temporary)
        os.replace(temporary, path)
        temporary = None
    except OSError as error:
        # En Windows, si otro proceso publicó la misma clave en el mismo momento, el renombre falla: su entrada vale
        # igual (es la misma cuenta), así que no hay nada que avisar.
        if not os.path.exists(path):
            _warn_once(error)
    finally:
        if temporary is not None and os.path.exists(temporary):
            try:
                os.remove(temporary)
            except OSError:
                pass


def cached_array(kind, key, compute):
    """Un arreglo de numpy: lo lee de la caché o lo calcula y lo guarda (.npy, idéntico bit a bit)."""
    path = os.path.join(cache_folder(), f"{kind}_{key}.npy")
    if os.path.exists(path):
        try:
            return np.load(path)
        except BROKEN_ENTRY_ERRORS:
            pass   # entrada rota (por ejemplo, de una versión anterior que se cortó al escribir): se recalcula
    array = compute()

    def write(temporary):
        with open(temporary, "wb") as target:
            np.save(target, array)
    _store(path, write)
    return array


def cached_image(kind, key, compute):
    """Una imagen de PIL: la lee de la caché o la calcula y la guarda (.png, sin pérdida)."""
    path = os.path.join(cache_folder(), f"{kind}_{key}.png")
    if os.path.exists(path):
        try:
            with Image.open(path) as stored:
                return stored.copy()
        except BROKEN_ENTRY_ERRORS:
            pass   # entrada rota: se recalcula
    image = compute()
    _store(path, lambda temporary: image.save(temporary, format="PNG"))
    return image
