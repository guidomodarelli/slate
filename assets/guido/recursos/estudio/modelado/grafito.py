import sys
from pathlib import Path


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from taller import draw, pivot, studio
    from personaje import face

    kind = sys.argv[-1]
    head = pivot("Cabeza", (0, 0, 2.22), rotation=(0.04, 0.073, 0.04))
    eyes = face(head, kind)
    studio(("171622", "d2884c", "fc8b42", "ffdfa9"), head, 8.58, 0.51, 3.43, 2.29, 57)
    draw("detalle-" + kind, 610, 18)
