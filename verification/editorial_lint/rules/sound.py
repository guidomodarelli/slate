"""Sonido: que haya al menos un acento fuerte en los reels largos."""
from reel_contracts import (SOUND_EFFECT_LEVEL_KEY, SOUND_EFFECTS_KEY, SOUND_LEVEL_STRONG)

from ..constants import STRONG_SOUND_MIN_REEL_SECONDS
from ..model import INFO, WARNING, Finding, rule


@rule("sound.no-strong-accent", "ningún sonido fuerte en todo el reel")
def check_strong_accent(context):
    if context.duration < STRONG_SOUND_MIN_REEL_SECONDS:
        return []
    if context.sound is None:
        return [Finding("sound.no-strong-accent", INFO, "sin <reel>.sound.json: no pude medir los sonidos",
                        "renderizá con el motor kinético actual")]
    effects = context.sound.get(SOUND_EFFECTS_KEY, [])
    if any(effect.get(SOUND_EFFECT_LEVEL_KEY) == SOUND_LEVEL_STRONG for effect in effects):
        return []
    return [Finding("sound.no-strong-accent", WARNING,
                    f"ninguno de los {len(effects)} efectos es fuerte: todo suena igual de bajo, sin un golpe que marque "
                    "el momento clave",
                    "elegí la palabra o el corte más importante y pedí peak_sound(segundo, \"impact\", \"strong\") "
                    "(styles/kinetic/sound.py); el motor lo deja a 0 dB de la voz, nunca por encima")]
