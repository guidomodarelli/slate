"""Sound: review emphasis, clustered accents and breaths at full volume."""
import os
import re

from kinetic_audio import RecordedCue, ungrouped_bursts
from reel_contracts import (SOUND_EFFECT_LEVEL_KEY, SOUND_EFFECT_TIME_KEY, SOUND_EFFECTS_KEY, SOUND_LEVEL_MEDIUM,
                            SOUND_LEVEL_STRONG, SOUND_LEVEL_WINDOW_SECONDS, SOUND_OVERLAP_DB_KEY, SOUND_OVERLAP_END_KEY,
                            SOUND_OVERLAP_START_KEY, SOUND_SPEECH_OVERLAPS_KEY, SOUND_LEVEL_HOP_SECONDS,
                            SOUND_OVERLAP_WINDOWS_KEY)
from thresholds import ENERGY_WINDOW_SECONDS

from ..constants import BURST_SECONDS, COVERED_WORD_SHARE, KEPT_BREATH_ERROR_SECONDS, MEANING_WORDS, STRONG_SOUND_MIN_REEL_SECONDS
from ..model import SOUND_LAYER, ERROR, INFO, WARNING, Finding, rule, span_text


@rule("sound.no-strong-accent", "faltan acentos de intensidad media o fuerte", layer=SOUND_LAYER)
def check_strong_accent(context):
    if context.duration < STRONG_SOUND_MIN_REEL_SECONDS:
        return []
    if context.sound is None:
        return [Finding("sound.no-strong-accent", INFO, "sin <reel>.sound.json: no pude medir los sonidos",
                        "renderizá con el motor kinético actual")]
    effects = context.sound.get(SOUND_EFFECTS_KEY, [])
    if effects and not any(SOUND_EFFECT_LEVEL_KEY in effect for effect in effects):
        return []   # the 3D engine writes decibels, not how much each effect stands out
    if any(effect.get(SOUND_EFFECT_LEVEL_KEY) in (SOUND_LEVEL_MEDIUM, SOUND_LEVEL_STRONG) for effect in effects):
        return []
    return [Finding("sound.no-strong-accent", WARNING,
                    f"ninguno de los {len(effects)} efectos se destaca. Revisá si conviene marcar "
                    "el momento clave",
                    "probá un impacto medio en la palabra clave y compará con la voz")]


@rule("sound.speech-overlap", "efectos que pueden tapar una sílaba")
def check_speech_overlap(context):
    """Show an audible risk once, with every point to review, including intentional tap groups."""
    half_window = SOUND_LEVEL_WINDOW_SECONDS / 2
    peaks = [peak for peak in (context.sound or {}).get(SOUND_SPEECH_OVERLAPS_KEY, ())
             if 0 <= peak[SOUND_EFFECT_TIME_KEY] < context.duration]
    if not peaks:
        return []
    loudest = max(peaks, key=lambda peak: peak[SOUND_OVERLAP_DB_KEY])
    spans = tuple((max(0, time - half_window), min(context.duration, time + half_window))
                  for time in (peak[SOUND_EFFECT_TIME_KEY] for peak in peaks))
    return [Finding("sound.speech-overlap", WARNING,
                    f"Posible competencia con la voz en {len(peaks)} tramo(s). En {loudest[SOUND_EFFECT_TIME_KEY]:.3f} s "
                    f"los efectos sumados quedan a {loudest[SOUND_OVERLAP_DB_KEY]:+.1f} dB de la voz de ese instante. "
                    f"{span_text(spans)}",
                    "Escuchá la palabra con y sin efectos. Si se pierde, bajá, desplazá o quitá el gesto secundario.",
                    spans)]


def _covered_words(context, peaks):
    """Words that decide the meaning of a sentence and share their time with an effect."""
    if not peaks or not context.transcript_path or not os.path.isfile(context.transcript_path):
        return
    from checks import load_words   # checks imports this package: import it when measuring
    for word in load_words(context.transcript_path):
        if re.sub(r"\W", "", word.text).casefold() not in MEANING_WORDS:
            continue
        for peak in peaks:
            shared = min(word.end, peak[SOUND_OVERLAP_END_KEY]) - max(word.start, peak[SOUND_OVERLAP_START_KEY])
            if shared > 0:
                first = peak[SOUND_OVERLAP_START_KEY] + SOUND_LEVEL_WINDOW_SECONDS / 2
                levels = (db for index, db in enumerate(peak[SOUND_OVERLAP_WINDOWS_KEY])
                          if word.start <= round(first + index * SOUND_LEVEL_HOP_SECONDS, 3) < word.end)
                yield word, max(levels, default=None), shared / (word.end - word.start)


@rule("sound.masked-meaning", "un efecto tapa una palabra que cambia el sentido")
def check_masked_meaning(context):
    """An average level hides it and everyone else may have approved. Without that word the sentence says the opposite."""
    peaks = [peak for peak in (context.sound or {}).get(SOUND_SPEECH_OVERLAPS_KEY, ())
             if 0 <= peak[SOUND_EFFECT_TIME_KEY] < context.duration]
    findings = []
    for word, level, share in _covered_words(context, peaks):
        severity = ERROR if level is not None and level > 0 and share >= COVERED_WORD_SHARE else WARNING
        detail = f"llegan a {level:+.1f} dB de la voz" if level is not None else "no hay una ventana centrada en esa palabra"
        findings.append(Finding("sound.masked-meaning", severity,
                    f"En {word.start:.2f} s los efectos ocupan el {share:.0%} de «{word.text}» y {detail}. "
                    "Si no se oye, la frase dice otra cosa",
                    "corré o bajá el efecto. Si al escuchar en mono y bajo la palabra se entiende, dejalo por escrito como "
                    "excepción con el segundo", ((word.start, word.end),)))
    return findings


@rule("sound.burst", "tres o más efectos en un segundo")
def check_burst(context):
    """Catch clustered peaks, even when each individual effect is quiet."""
    if not context.sound:
        return []
    cues = (RecordedCue.from_record(effect) for effect in context.sound.get(SOUND_EFFECTS_KEY, ())
            if SOUND_EFFECT_TIME_KEY in effect and 0 <= float(effect[SOUND_EFFECT_TIME_KEY]) < context.duration)
    bursts = list(ungrouped_bursts(cues, BURST_SECONDS))
    if not bursts:
        return []
    return [Finding("sound.burst", WARNING, f"Tres efectos en un segundo desde {bursts[0][0]:.2f} s.",
                    "Conservá el gesto principal y dejá en silencio las entradas secundarias.", tuple(bursts))]


@rule("sound.breath-kept", "una respiración quedó a todo volumen en el reel")
def check_kept_breaths(context):
    if not context.kept_breaths:
        return []
    spans = [(start, end) for start, end, _ in context.kept_breaths]
    longest = max(end - start for start, end in spans)
    # in whole 10 ms windows: 13.1 - 12.8 is 0.29999… in floating point, and the same breath must not change severity
    severity = (ERROR if round(longest / ENERGY_WINDOW_SECONDS) >= round(KEPT_BREATH_ERROR_SECONDS / ENERGY_WINDOW_SECONDS)
                else WARNING)
    return [Finding("sound.breath-kept", severity,
                    f"{len(spans)} respiración(es) quedaron a todo volumen (la más larga, {longest:.2f} s): {span_text(spans)}. "
                    "El corte baja las de las pausas, pero no la que abre un tramo antes de la voz ni la que la "
                    "transcripción tomó como parte de una palabra",
                    "corregí en el .words.json del crudo el inicio (o el fin) de esa palabra donde arranca su voz y "
                    "volvé a cortar con cutting/cut.py; si el corte igual arranca en la respiración, fijá ese borde con "
                    "--tiempos INICIO FIN en el segundo donde empieza la voz",
                    tuple(spans))]
