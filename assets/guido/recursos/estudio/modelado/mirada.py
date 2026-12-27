import sys
from pathlib import Path


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from taller import draw, pivot, studio
    from personaje import face

    kind = sys.argv[-1]
    head = pivot("Cabeza", (0, 0, 2.22), rotation=(0.04, 0.073, 0.04))
    eyes = face(head, kind)
    studio(
        {
            "A": ("14243b", "649ccf", "459cff", "ffc082"),
            "B": ("171622", "d2884c", "fc8b42", "ffdfa9"),
            "C": ("4c272e", "ffbc87", "ff7959", "ffddaa"),
        }[kind],
        head,
        8.58,
        0.51,
        3.43,
        2.29 if kind != "C" else 2.42,
        57,
    )
    draw("detalle-" + kind, 534, 18)
