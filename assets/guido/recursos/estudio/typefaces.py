"""Rebuild the chosen variable-font instances and the matching contours for Blender."""

from pathlib import Path
from fontTools.ttLib import TTFont
from fontTools.ttLib.removeOverlaps import removeOverlaps
from fontTools.varLib.instancer import instantiateVariableFont

FONTS = Path(__file__).resolve().parents[1] / "fuentes"
# The head timestamps are part of the original TrueType bytes, measured from the 1904 epoch.
BLENDER_TIMESTAMP = 3881228020
INSTANCES = {
    "anton": ("Anton-Regular.ttf", {}, 3881227798),
    "archivo": ("Archivo-Italic[wdth,wght].ttf", {"wght": 900, "wdth": 105}, 3881227799),
    "bricolagegrotesque": (
        "BricolageGrotesque[opsz,wdth,wght].ttf",
        {"opsz": 96, "wght": 800, "wdth": 96},
        3881227801,
    ),
    "fraunces": (
        "Fraunces-Italic[SOFT,WONK,opsz,wght].ttf",
        {"opsz": 92, "wght": 812, "SOFT": 10, "WONK": 1},
        3881227803,
    ),
}


def rebuild(destination):
    """Create the ordinary and solid-letter outputs in a fresh directory, keeping sources untouched."""
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=False)
    for family, (filename, axes, timestamp) in INSTANCES.items():
        regular = destination / f"{family}.ttf"
        with TTFont(FONTS / filename, recalcTimestamp=False) as font:
            if axes:
                instantiateVariableFont(font, axes, inplace=True)
            font["head"].modified = timestamp
            font.save(regular)
        with TTFont(regular, recalcTimestamp=False) as solid:
            removeOverlaps(solid)
            solid["head"].modified = BLENDER_TIMESTAMP
            solid.save(destination / f"{family}-3d.ttf")
