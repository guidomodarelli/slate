"""Chequeos del sonido y las transiciones de un reel del motor kinético, con lo que el motor guardó en <reel>.sound.json.

The engine measures every effect and the background music against the voice when it mixes them (the real mix, before
taking the reel to -14 LUFS, which moves everything by the same gain) and leaves it in the record (contract in
reel_contracts.py). Guido, 03/12/2026: "siento como que le falta algo. Incluso pensaba poner alguna música de fondo",
and he chose "Muchos, sin tapar la voz": many effects again, none of them louder than the voice. Checked here:
  · Destellos (error): any reported light leak blocks delivery.
  · Efectos de interfaz (error): pop, tick, click, soft_whoosh and chime stay at least -INTERFACE_MAX_ABOVE_VOICE_DB
    under the voice.
  · Booms (error): an impact or whoosh is never louder than the voice (EFFECT_MAX_ABOVE_VOICE_DB) and two of them never
    step on each other (closer than BOOM_MIN_GAP_SECONDS). There is no cap on how many since 03/12/2026.
  · Música (error): the background music stays MUSIC_MAX_ABOVE_VOICE_DB under the voice while it sounds and
    MUSIC_MAX_PAUSE_ABOVE_VOICE_DB in the pauses. A reel without music says so (info).
Each kinetic export includes a mix record even if its list of effects is empty.
"""
import json
import os
from sys import float_info

from reel_contracts import (SOUND_EFFECT_ABOVE_VOICE_KEY, SOUND_EFFECT_FAMILY_KEY, SOUND_EFFECT_KIND_KEY,
                            SOUND_EFFECT_TIME_KEY, SOUND_EFFECTS_KEY, SOUND_FAMILY_ACCENT, SOUND_FAMILY_INTERFACE,
                            SOUND_LIGHT_LEAKS_KEY, SOUND_MUSIC_ABOVE_VOICE_KEY, SOUND_MUSIC_FILE_KEY, SOUND_MUSIC_KEY,
                            SOUND_MUSIC_PAUSE_ABOVE_VOICE_KEY, SOUND_MUSIC_START_KEY, SOUND_OVERLAP_DB_KEY,
                            SOUND_OVERLAP_END_KEY, SOUND_OVERLAP_START_KEY, SOUND_OVERLAP_WINDOWS_KEY,
                            SOUND_LEVEL_HOP_SECONDS, SOUND_LEVEL_WINDOW_SECONDS,
                            SOUND_SCHEMA, SOUND_SPEECH_OVERLAPS_KEY, SOUND_SUFFIX, VIDEO_DIGEST, companion_path,
                            video_digest)
from results import ERROR, INFO, OK, WARNING, CheckResult
from loudness_normalization import LoudnessError, input_measurer
from reel_contracts import LOUDNORM_MEASURE_FILTER, LOUDNORM_TRUE_PEAK_DBTP
from studio_lock import verify_narration
from studio_match import verify_mix
from voice_origin import GENERATED, JOINED_AUDIO, VOICE_RECORD, narration_record, voice_sources
from reel_contracts import EDITORIAL_SUFFIX, JOINED_PIECES_KEY, find_cuts_manifest, version_destination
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
MAX_MONO_LOSS_LU = 3
MONO_FILTER = "aformat=channel_layouts=stereo,pan=mono|c0=0.5*c0+0.5*c1," + LOUDNORM_MEASURE_FILTER + ":dual_mono=true"


def _listed(items):
    shown = ", ".join(items[:MAX_LISTED_PROBLEMS])
    return shown + (f" y {len(items) - MAX_LISTED_PROBLEMS} más" if len(items) > MAX_LISTED_PROBLEMS else "")


def _described(effects):
    """«pop en 2.0 s (+8.9 dB)», for each effect, listed."""
    return _listed([f"{effect[SOUND_EFFECT_KIND_KEY]} en {float(effect[SOUND_EFFECT_TIME_KEY]):.1f} s "
                    f"({float(effect[SOUND_EFFECT_ABOVE_VOICE_KEY]):+.1f} dB)" for effect in effects])


def _valid_overlap(peak):
    """A collision has an extent, its worst position and a signed balance against speech, all measured on this piece."""
    if not isinstance(peak, dict):
        return False
    for key in (SOUND_EFFECT_TIME_KEY, SOUND_OVERLAP_DB_KEY, SOUND_OVERLAP_START_KEY, SOUND_OVERLAP_END_KEY):
        value = peak.get(key)
        if type(value) not in (int, float) or not -float_info.max <= value <= float_info.max:
            return False
    levels = peak.get(SOUND_OVERLAP_WINDOWS_KEY)
    if not isinstance(levels, list) or not levels or any(
            type(db) not in (int, float) or not -float_info.max <= db <= float_info.max for db in levels):
        return False
    start = peak[SOUND_OVERLAP_START_KEY]
    end = start + SOUND_LEVEL_WINDOW_SECONDS + (len(levels) - 1) * SOUND_LEVEL_HOP_SECONDS
    return (0 <= start <= peak[SOUND_EFFECT_TIME_KEY] <= peak[SOUND_OVERLAP_END_KEY]
            and abs(end - peak[SOUND_OVERLAP_END_KEY]) < .001 and max(levels) == peak[SOUND_OVERLAP_DB_KEY])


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
    if record.get(VIDEO_DIGEST) != video_digest(reel_path):
        raise ValueError(f"sound_checks.load_sound_record: «{path}» no corresponde al MP4 actual. "
                         "Exportá el video y su informe de mezcla juntos.")
    peaks = record.get(SOUND_SPEECH_OVERLAPS_KEY)
    if not isinstance(peaks, list) or not all(_valid_overlap(peak) for peak in peaks):
        raise ValueError(f"sound_checks.load_sound_record: «{path}» tiene {SOUND_SPEECH_OVERLAPS_KEY} inválido. "
                         "Regenerá el informe de mezcla con tiempos no negativos y niveles finitos.")
    return record, path


def check_light_leaks(record):
    leaks = [float(time) for time in record.get(SOUND_LIGHT_LEAKS_KEY, [])]
    if not leaks:
        return CheckResult(LIGHT_LEAKS_CHECK_NAME, OK, "sin destellos en los cortes")
    times = _listed([f"{time:.1f} s" for time in leaks])
    return CheckResult(LIGHT_LEAKS_CHECK_NAME, ERROR,
                       f"ERROR: «{SOUND_LIGHT_LEAKS_KEY}» registra {len(leaks)} destellos en {times}. POR QUÉ: el "
                       f"estilo kinético excluye los destellos. CÓMO: quitá ese efecto de las piezas afectadas, "
                       f"usá un pixelado si querés marcar el corte y {PLAN_FIX}.")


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


def joined_audio(reel_path):
    """An assembly of public renders has no single kinetic mix or single editorial report."""
    path = find_cuts_manifest(reel_path)
    if not path:
        return None
    with open(path, encoding="utf-8-sig") as stream:
        cuts = json.load(stream)
    if not cuts.get(JOINED_PIECES_KEY) or JOINED_AUDIO not in cuts:
        return None
    audio = cuts[JOINED_AUDIO]
    if not isinstance(audio, dict) or audio.get(VIDEO_DIGEST) != video_digest(reel_path):
        raise ValueError("El informe de voz de las piezas no corresponde al video unido.")
    return audio


def voice_record(reel_path, *, editorial=False):
    """Only accept evidence from the engine that exported these exact bytes."""
    if editorial:
        path = companion_path(reel_path, EDITORIAL_SUFFIX)
        with open(path, encoding="utf-8-sig") as report:
            record = json.load(report).get("audio")
        if not isinstance(record, dict) or record.get(VIDEO_DIGEST) != video_digest(reel_path):
            raise ValueError("El informe de voz de EKIA no corresponde al video actual. Revisá la exportación.")
    else:
        record, _ = load_sound_record(reel_path)
        if record is None:
            record = joined_audio(reel_path)
    if not record:
        # An external piece with fully synthetic speech has no studio treatment to verify.
        sources = voice_sources(reel_path, version_destination(reel_path))
        if all(source.origin == GENERATED for source in sources):
            return {VOICE_RECORD: narration_record(sources, False)}
        raise ValueError("Falta el informe de voz del montaje.")
    return record


def check_listening(reel_path, *, studio_enabled=None, editorial=False):
    """Compare equal-power playback on stereo speakers and on a single small speaker."""
    try:
        windows = 0
        if studio_enabled is not None:
            record = voice_record(reel_path, editorial=editorial)
            reference = verify_narration(reel_path, record, studio_enabled)
            if reference:
                windows = verify_mix(reel_path, reference)
        measure = input_measurer(["-i", str(reel_path)], "el audio de la versión")
        stereo = measure(LOUDNORM_MEASURE_FILTER)
        mono = measure(MONO_FILTER)
        if not stereo.is_finite or not mono.is_finite:
            raise ValueError("No se distingue la mezcla al sumar los canales. Revisá polaridad y nivel.")
        loss = stereo.input_i - mono.input_i
        detail = (f"{stereo.input_i:.2f} LUFS en estéreo · {mono.input_i:.2f} LUFS en mono · "
                  f"{stereo.input_tp:.2f} dBTP")
        if windows:
            detail += f" · {windows} ventanas de voz contrastadas con la voz de estudio"
        if stereo.input_tp >= 0:
            raise ValueError(f"{detail}. Reducí los picos de la mezcla antes de codificar.")
        if loss > MAX_MONO_LOSS_LU or stereo.input_tp > LOUDNORM_TRUE_PEAK_DBTP:
            return CheckResult("Escucha", WARNING, f"{detail}. Revisá el pico y la inteligibilidad en mono a bajo volumen.")
        return CheckResult("Escucha", OK, detail)
    except (AttributeError, KeyError, ValueError, TypeError, OSError, RuntimeError, LoudnessError) as error:
        return CheckResult("Escucha", ERROR, str(error))


def check_sound(reel_path, *, required=False):
    """Check the recorded mix. Only the kinetic engine produces this report."""
    try:
        record, path = load_sound_record(reel_path)
    except (OSError, ValueError) as error:
        return [CheckResult(SOUND_CHECK_NAME, ERROR, str(error))]
    if record is None:
        if required:
            return [CheckResult(SOUND_CHECK_NAME, ERROR,
                                f"Falta «{os.path.basename(path)}». Volvé a exportar el reel kinético con su mezcla.")]
        return [CheckResult(SOUND_CHECK_NAME, INFO,
                            f"Sin «{os.path.basename(path)}» no se controlaron destellos, efectos de sonido ni música.")]
    return [check_light_leaks(record), check_interface_effects(record), check_booms(record), check_music(record)]
