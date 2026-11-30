"""Chequeos del sonido y las transiciones de un reel del motor kinético, con lo que el motor guardó en <reel>.sound.json.

Guido (30/11/2026), mirando «La cocina» v2: «Quiero sacar el efecto visual de transición» y, de los efectos de sonido,
«Hay dos tipos de efectos: uno que es como un boom y otro que es como el de que aparece un ícono. El boom está bueno
que aparezca de vez en cuando […]. Pero si aparece todo el tiempo, es molesto». El motor mide cada efecto contra la voz
al mezclarlo (la mezcla real, antes de llevar el reel a −14 LUFS, que sube o baja todo igual) y lo deja en el registro
(contrato en reel_contracts.py). Acá se controla:
  · Destellos (error): un reel nuevo no lleva destellos (LightLeak) en los cortes.
  · Efectos de interfaz (error): pop, tick, click, soft_whoosh y chime no suenan a menos de
    INTERFACE_MAX_ABOVE_VOICE_DB por debajo de la voz.
  · Booms (error): los golpes y whoosh no van más cerca que BOOM_MIN_GAP_SECONDS ni son más de uno cada
    BOOM_SECONDS_PER_ALLOWED segundos de reel. Su volumen no se controla: un «boom» puede ir fuerte.
Un reel sin registro se renderizó antes del 30/11/2026 (o no es del motor kinético): pasa, con una línea que lo dice.
"""
import json
import os

from reel_contracts import (SOUND_EFFECT_ABOVE_VOICE_KEY, SOUND_EFFECT_FAMILY_KEY, SOUND_EFFECT_KIND_KEY,
                            SOUND_EFFECT_TIME_KEY, SOUND_EFFECTS_KEY, SOUND_FAMILY_ACCENT, SOUND_FAMILY_INTERFACE,
                            SOUND_LIGHT_LEAKS_KEY, SOUND_SCHEMA, SOUND_SUFFIX, companion_path)
from results import ERROR, INFO, OK, CheckResult
from thresholds import BOOM_MIN_GAP_SECONDS, BOOM_SECONDS_PER_ALLOWED, INTERFACE_MAX_ABOVE_VOICE_DB

SOUND_CHECK_NAME = "Sonido"
LIGHT_LEAKS_CHECK_NAME = "Destellos"
INTERFACE_CHECK_NAME = "Efectos de interfaz"
BOOMS_CHECK_NAME = "Booms"
MAX_LISTED_PROBLEMS = 5
PLAN_FIX = "volvé a renderizar en una versión nueva (subí VERSION en el plan) y verificala"


def booms_allowed(duration_seconds):
    """Cuántos «boom» entran en un reel de esa duración (al menos uno)."""
    return max(1, round(duration_seconds / BOOM_SECONDS_PER_ALLOWED))


def _listed(items):
    shown = ", ".join(items[:MAX_LISTED_PROBLEMS])
    return shown + (f" y {len(items) - MAX_LISTED_PROBLEMS} más" if len(items) > MAX_LISTED_PROBLEMS else "")


def load_sound_record(reel_path):
    """(registro, ruta) del <reel>.sound.json, o (None, ruta) si no hay. Un registro roto es un error explícito."""
    path = companion_path(reel_path, SOUND_SUFFIX)
    if not os.path.exists(path):
        return None, path
    try:
        with open(path, encoding="utf-8") as record_file:
            record = json.load(record_file)
    except (OSError, ValueError) as error:
        raise ValueError(f"sound_checks.load_sound_record: no pude leer «{path}»: {error}") from error
    if not isinstance(record, dict) or record.get("schema") != SOUND_SCHEMA:
        raise ValueError(f"sound_checks.load_sound_record: «{path}» no es un registro {SOUND_SCHEMA}")
    return record, path


def check_light_leaks(record):
    leaks = [float(time) for time in record.get(SOUND_LIGHT_LEAKS_KEY, [])]
    if not leaks:
        return CheckResult(LIGHT_LEAKS_CHECK_NAME, OK, "sin destellos en los cortes")
    times = _listed([f"{time:.1f} s" for time in leaks])
    return CheckResult(LIGHT_LEAKS_CHECK_NAME, ERROR,
                       f"ERROR: el reel tiene {len(leaks)} destellos (LightLeak) en {times}. POR QUÉ: Guido los sacó del "
                       f"estilo kinético el 30/11/2026 («Quiero sacar el efecto visual de transición»). CÓMO: en el "
                       f"reel_plan.py dejá light_leaks=[] (o sacá el argumento) y los sonidos que iban con cada destello; "
                       f"{PLAN_FIX}.")


def check_interface_effects(record):
    loud = [effect for effect in record.get(SOUND_EFFECTS_KEY, [])
            if effect.get(SOUND_EFFECT_FAMILY_KEY) == SOUND_FAMILY_INTERFACE
            and float(effect[SOUND_EFFECT_ABOVE_VOICE_KEY]) > INTERFACE_MAX_ABOVE_VOICE_DB]
    if not loud:
        return CheckResult(INTERFACE_CHECK_NAME, OK, f"todos a {-INTERFACE_MAX_ABOVE_VOICE_DB:g} dB o más por debajo de "
                                                     f"la voz")
    described = _listed([f"{effect[SOUND_EFFECT_KIND_KEY]} en {float(effect[SOUND_EFFECT_TIME_KEY]):.1f} s "
                         f"({float(effect[SOUND_EFFECT_ABOVE_VOICE_KEY]):+.1f} dB)" for effect in loud])
    return CheckResult(INTERFACE_CHECK_NAME, ERROR,
                       f"ERROR: {len(loud)} efectos de interfaz suenan a menos de {-INTERFACE_MAX_ABOVE_VOICE_DB:g} dB "
                       f"por debajo de la voz: {described}. POR QUÉ: los de aparición van sutiles; Guido, con «La "
                       f"cocina» v2: «están más altos que el volumen de mi voz». CÓMO: el motor los pone bien con "
                       f"level=\"subtle\" o \"medium\" (styles/kinetic/sound.py, SOUND_LEVEL_DB); si sale esto, el "
                       f"motor los está mezclando mal: arreglalo ahí y {PLAN_FIX}.")


def check_booms(record, duration_seconds):
    times = sorted(float(effect[SOUND_EFFECT_TIME_KEY]) for effect in record.get(SOUND_EFFECTS_KEY, [])
                   if effect.get(SOUND_EFFECT_FAMILY_KEY) == SOUND_FAMILY_ACCENT)
    allowed = booms_allowed(duration_seconds)
    close = [f"{first:.1f} y {second:.1f} s" for first, second in zip(times, times[1:])
             if second - first < BOOM_MIN_GAP_SECONDS]
    problems = []
    if len(times) > allowed:
        problems.append(f"hay {len(times)} «boom» (golpes y whoosh) y en {duration_seconds:.0f} s entran {allowed}")
    if close:
        problems.append(f"van separados por menos de {BOOM_MIN_GAP_SECONDS:g} s en {_listed(close)}")
    if not problems:
        return CheckResult(BOOMS_CHECK_NAME, OK, f"{len(times)} de {allowed} posibles, separados al menos "
                                                 f"{BOOM_MIN_GAP_SECONDS:g} s")
    return CheckResult(BOOMS_CHECK_NAME, ERROR,
                       f"ERROR: {'; '.join(problems)}. POR QUÉ: Guido (30/11/2026): «si aparece uno fuerte una vez cada "
                       f"tanto, o en una palabra realmente importante, está bien. Pero si aparece todo el tiempo, es "
                       f"molesto». CÓMO: en el reel_plan.py dejá el golpe o el whoosh solo en las palabras que de "
                       f"verdad lo piden (un «boom» cada {BOOM_SECONDS_PER_ALLOWED:g} s como mucho, a "
                       f"{BOOM_MIN_GAP_SECONDS:g} s o más del anterior); lo demás, sin efecto o con uno de interfaz "
                       f"sutil; {PLAN_FIX}.")


def check_sound(reel_path, duration_seconds):
    """Los chequeos de destellos y efectos de sonido del reel (lista de CheckResult)."""
    record, path = load_sound_record(reel_path)
    if record is None:
        return [CheckResult(SOUND_CHECK_NAME, INFO,
                            f"sin {os.path.basename(path)}: el reel se renderizó antes del 30/11/2026 o no es del "
                            f"motor kinético, así que no se controlaron destellos ni efectos de sonido")]
    return [check_light_leaks(record), check_interface_effects(record), check_booms(record, duration_seconds)]
