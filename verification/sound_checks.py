"""Chequeos del sonido y las transiciones de un reel del motor kinético, con lo que el motor guardó en <reel>.sound.json.

The engine measures every effect and the background music against the voice when it mixes them (the real mix, before
taking the reel to -14 LUFS, which moves everything by the same gain) and leaves it in the record (contract in
reel_contracts.py). Guido, 03/12/2026: "siento como que le falta algo. Incluso pensaba poner alguna música de fondo",
and he chose "Muchos, sin tapar la voz": many effects again, none of them louder than the voice. Checked here:
  · Destellos (error): a new reel has no light leaks (LightLeak) on its cuts (Guido, 30/11/2026; still out).
  · Efectos de interfaz (error): pop, tick, click, soft_whoosh and chime stay at least -INTERFACE_MAX_ABOVE_VOICE_DB
    under the voice.
  · Booms (error): an impact or whoosh is never louder than the voice (EFFECT_MAX_ABOVE_VOICE_DB) and two of them never
    step on each other (closer than BOOM_MIN_GAP_SECONDS). There is no cap on how many since 03/12/2026.
  · Música (error): the background music stays MUSIC_MAX_ABOVE_VOICE_DB under the voice while it sounds and
    MUSIC_MAX_PAUSE_ABOVE_VOICE_DB in the pauses. A reel without music says so (info).
Un reel sin registro se renderizó antes del 30/11/2026 (o no es del motor kinético): pasa, con una línea que lo dice.
"""
import json
import os

from reel_contracts import (SOUND_EFFECT_ABOVE_VOICE_KEY, SOUND_EFFECT_FAMILY_KEY, SOUND_EFFECT_KIND_KEY,
                            SOUND_EFFECT_TIME_KEY, SOUND_EFFECTS_KEY, SOUND_FAMILY_ACCENT, SOUND_FAMILY_INTERFACE,
                            SOUND_LIGHT_LEAKS_KEY, SOUND_MUSIC_ABOVE_VOICE_KEY, SOUND_MUSIC_FILE_KEY, SOUND_MUSIC_KEY,
                            SOUND_MUSIC_PAUSE_ABOVE_VOICE_KEY, SOUND_MUSIC_START_KEY, SOUND_SCHEMA, SOUND_SUFFIX,
                            companion_path)
from results import ERROR, INFO, OK, CheckResult
from thresholds import (BOOM_MIN_GAP_SECONDS, EFFECT_MAX_ABOVE_VOICE_DB, INTERFACE_MAX_ABOVE_VOICE_DB,
                        MUSIC_MAX_ABOVE_VOICE_DB, MUSIC_MAX_PAUSE_ABOVE_VOICE_DB)

SOUND_CHECK_NAME = "Sonido"
LIGHT_LEAKS_CHECK_NAME = "Destellos"
INTERFACE_CHECK_NAME = "Efectos de interfaz"
BOOMS_CHECK_NAME = "Booms"
MUSIC_CHECK_NAME = "Música"
MAX_LISTED_PROBLEMS = 5
PLAN_FIX = "volvé a renderizar en una versión nueva (subí VERSION en el plan) y verificala"
ENGINE_LEVELS = "styles/kinetic/sound.py, SOUND_LEVEL_DB"


def _listed(items):
    shown = ", ".join(items[:MAX_LISTED_PROBLEMS])
    return shown + (f" y {len(items) - MAX_LISTED_PROBLEMS} más" if len(items) > MAX_LISTED_PROBLEMS else "")


def _described(effects):
    """«pop en 2.0 s (+8.9 dB)», for each effect, listed."""
    return _listed([f"{effect[SOUND_EFFECT_KIND_KEY]} en {float(effect[SOUND_EFFECT_TIME_KEY]):.1f} s "
                    f"({float(effect[SOUND_EFFECT_ABOVE_VOICE_KEY]):+.1f} dB)" for effect in effects])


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
                       f"estilo kinético el 30/11/2026 («Quiero sacar el efecto visual de transición») y el 03/12/2026, "
                       f"al volver las transiciones, eligió solo el zoom con desenfoque y el pixelado. CÓMO: en el "
                       f"reel_plan.py dejá light_leaks=[] (o sacá el argumento); para marcar el corte, usá "
                       f"pixelates=[Pixelate(segundo)]; {PLAN_FIX}.")


def check_interface_effects(record):
    loud = [effect for effect in record.get(SOUND_EFFECTS_KEY, [])
            if effect.get(SOUND_EFFECT_FAMILY_KEY) == SOUND_FAMILY_INTERFACE
            and float(effect[SOUND_EFFECT_ABOVE_VOICE_KEY]) > INTERFACE_MAX_ABOVE_VOICE_DB]
    if not loud:
        return CheckResult(INTERFACE_CHECK_NAME, OK, f"todos a {-INTERFACE_MAX_ABOVE_VOICE_DB:g} dB o más por debajo de "
                                                     f"la voz")
    return CheckResult(INTERFACE_CHECK_NAME, ERROR,
                       f"ERROR: {len(loud)} efectos de interfaz suenan a menos de {-INTERFACE_MAX_ABOVE_VOICE_DB:g} dB "
                       f"por debajo de la voz: {_described(loud)}. POR QUÉ: Guido quiere muchos efectos pero «sin tapar "
                       f"la voz» (03/12/2026); con «La cocina» v2 los pop estaban «más altos que el volumen de mi voz». "
                       f"CÓMO: el motor los pone bien con level=\"subtle\" (−12 dB) o \"medium\" (−6 dB) "
                       f"({ENGINE_LEVELS}); si sale esto, el motor los está mezclando mal: arreglalo ahí y {PLAN_FIX}.")


def check_booms(record):
    booms = sorted((effect for effect in record.get(SOUND_EFFECTS_KEY, [])
                    if effect.get(SOUND_EFFECT_FAMILY_KEY) == SOUND_FAMILY_ACCENT),
                   key=lambda effect: float(effect[SOUND_EFFECT_TIME_KEY]))
    above = [effect for effect in booms if float(effect[SOUND_EFFECT_ABOVE_VOICE_KEY]) > EFFECT_MAX_ABOVE_VOICE_DB]
    times = [float(effect[SOUND_EFFECT_TIME_KEY]) for effect in booms]
    stepping = [f"{first:.2f} y {second:.2f} s" for first, second in zip(times, times[1:])
                if second - first < BOOM_MIN_GAP_SECONDS]
    problems = []
    if above:
        problems.append(f"{len(above)} suenan más fuerte que la voz: {_described(above)}")
    if stepping:
        problems.append(f"se pisan (a menos de {BOOM_MIN_GAP_SECONDS:g} s) en {_listed(stepping)}")
    if not problems:
        return CheckResult(BOOMS_CHECK_NAME, OK, f"{len(booms)}, ninguno más fuerte que la voz ni pisado con otro")
    return CheckResult(BOOMS_CHECK_NAME, ERROR,
                       f"ERROR: de los «boom» (golpes y whoosh), {'; '.join(problems)}. POR QUÉ: la voz debe quedar "
                       f"adelante y dos golpes pegados se ensucian. CÓMO: en el reel_plan.py, un «boom» "
                       f"va como mucho \"strong\" (0 dB, tan fuerte como la voz; {ENGINE_LEVELS}) y a "
                       f"{BOOM_MIN_GAP_SECONDS:g} s o más del anterior (si dos caen juntos, dejá el que pide la "
                       f"palabra); {PLAN_FIX}.")


def check_music(record):
    tracks = record.get(SOUND_MUSIC_KEY) or []
    if not tracks:
        return CheckResult(MUSIC_CHECK_NAME, INFO, "sin música de fondo")
    problems, described = [], []
    for track in tracks:
        name = track[SOUND_MUSIC_FILE_KEY]
        start = float(track.get(SOUND_MUSIC_START_KEY, 0.0))
        while_talking = float(track[SOUND_MUSIC_ABOVE_VOICE_KEY])
        in_pauses = track.get(SOUND_MUSIC_PAUSE_ABOVE_VOICE_KEY)
        pauses_text = f", {float(in_pauses):+.1f} en las pausas" if in_pauses is not None else ""
        described.append(f"«{name}» desde {start:.1f} s a {while_talking:+.1f} dB de la voz{pauses_text}")
        if while_talking > MUSIC_MAX_ABOVE_VOICE_DB:
            problems.append(f"«{name}» (desde {start:.1f} s) suena a {while_talking:+.1f} dB de la voz mientras hablás "
                            f"(el límite es {MUSIC_MAX_ABOVE_VOICE_DB:g})")
        if in_pauses is not None and float(in_pauses) > MUSIC_MAX_PAUSE_ABOVE_VOICE_DB:
            problems.append(f"«{name}» (desde {start:.1f} s) sube a {float(in_pauses):+.1f} dB de la voz en las pausas "
                            f"(el límite es {MUSIC_MAX_PAUSE_ABOVE_VOICE_DB:g})")
    if not problems:
        return CheckResult(MUSIC_CHECK_NAME, OK, f"música de fondo bajita: {_listed(described)}")
    return CheckResult(MUSIC_CHECK_NAME, ERROR,
                       f"ERROR: la música de fondo está muy alta: {_listed(problems)}. POR QUÉ: va debajo de la voz, "
                       f"muy bajita, para que lo que decís se entienda siempre (Guido, 03/12/2026). CÓMO: en el "
                       f"reel_plan.py bajá music_level_db (por defecto −20; {MUSIC_MAX_ABOVE_VOICE_DB:g} como mucho) o "
                       f"sacalo para usar el de siempre; {PLAN_FIX}.")


def has_music(reel_path):
    """Whether the engine mixed background music into this reel."""
    return bool((load_sound_record(reel_path)[0] or {}).get(SOUND_MUSIC_KEY))


def check_sound(reel_path, duration_seconds):
    """Los chequeos de destellos, efectos de sonido y música del reel (lista de CheckResult). duration_seconds queda
    por compatibilidad: desde el 03/12/2026 los «boom» no tienen tope por duración."""
    record, path = load_sound_record(reel_path)
    if record is None:
        return [CheckResult(SOUND_CHECK_NAME, INFO,
                            f"sin {os.path.basename(path)}: el reel se renderizó antes del 30/11/2026 o no es del "
                            f"motor kinético, así que no se controlaron destellos, efectos de sonido ni música")]
    return [check_light_leaks(record), check_interface_effects(record), check_booms(record), check_music(record)]
