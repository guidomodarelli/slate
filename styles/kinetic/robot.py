"""Pose del robotito de Guido: brazos, piernitas para correr, hacia dónde mira, ojos felices y el fueguito.

La usan el robotito en pixel art (pixel_robot.py) y sus animaciones (overlays.py: RobotWave, RobotTeach y RobotRun).
Los ángulos de brazos y piernas van en grados de pantalla: 0 = derecha, 90 = abajo, -90 = arriba.

La versión dibujada anterior del robotito (con disfraces de fechas) se borró el 2026-11-26: sus disfraces pasaron
al pixel art (PIXEL_OUTFITS de pixel_robot.py) y nadie más la usaba.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class RobotPose:
    """Pose del robotito. right_arm_reach < 1 acorta el brazo derecho; legs_deg (dos ángulos) le saca piernitas
    para correr; look mueve los ojos (-1 izquierda, 1 derecha); glow es la altura del fueguito (1 = alto)."""
    left_arm_deg: float = 112.0
    right_arm_deg: float = 68.0
    happy_eyes: bool = False
    glow: float = 1.0
    right_arm_reach: float = 1.0
    legs_deg: tuple = None
    look: float = 0.0
