from pathlib import Path
import sys


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from taller import pivot
    from biblioteca import expose, product_stage
    from cierre import airplane, paper, tan

    root = pivot("Envío", (0, 0, 1.694))
    plane = airplane(root, paper, tan)
    product_stage(root, 1.731, 0.222, 6.56, 60, "gris", 2.455)
    for index, pose in enumerate(
        (
            (-0.184, -0.17, 0.115),
            (-0.514, -0.092, 0.422),
            (0.065, -0.235, 0.679),
            (-0.173, -0.341, -0.252),
            (-0.232, 0.16, 0.49),
            (0.184, -0.035, 0.185),
        )
    ):
        plane.rotation_euler = pose
        expose(root, "papel" + str(index), "Envío", "bocetos", 240, 240, 7, False)
