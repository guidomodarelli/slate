"""Build reusable Blender actions from their approved components. No rendering is performed here."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from escena import save
from direccion import clean_curves
from contactos import inspect_motion
from seleccion import unlock, choose

from corte import trim
from recorrido import route, twin_release, incoming
from relevo import distribution, quotation
from advisor import form, signed_quote
from showroom import dialogue
from publishing import reading, post, another, buyer_request

ACTIONS = {
    "apertura-control": unlock,
    "datos-marcados": choose,
    "corte-directo": trim,
    "cinta-ruta": route,
    "dos-salidas": twin_release,
    "pedido-precio": incoming,
    "mirada-cinta": distribution,
    "presupuesto": quotation,
    "consulta-presencial": dialogue,
    "hoja-del-asesor": form,
    "lista-guion": reading,
    "pie-publicacion": post,
    "proxima-salida": another,
    "consulta-recibida": buyer_request,
    "firma-del-asesor": signed_quote,
}


def build(name):
    scene = ACTIONS[name]()
    scene["uso"] = "Acción editable para Guido. Revisá los diseños elegidos en el catálogo."
    clean_curves()
    inspect_motion(scene, name)
    save(scene, name, variant="apoyo" if name == "mirada-cinta" else None)
    print("Acción guardada", name, scene.frame_end, flush=True)


if __name__ == "__main__":
    for slug in sys.argv[sys.argv.index("--") + 1 :]:
        build(slug)
