"""Thresholds of the kinetic reel editorial linter. Change them here, not in the rules.

Each threshold says where it comes from. The measurements are from the reels in "3 Edited" (2026-12-14):
  - POOR (rejected by Guido: "be more creative, more dynamism, more life"): Multitas-descargo/hook-1 reel_v6 (22.8 s:
    only 4 emphasis strokes as graphics, no pixelate, every sound effect subtle) and reel_v8 (10 icons of 130 to 237 px,
    no big scene, no strong sound).
  - RICH (the style Guido approved, the one from #4): IMG_5167 reel_v2 (41.5 s: pixel objects of 260 to 370 px, two
    pixel scenes of 14 % of the frame, 3 strong sounds, 29 colored words).
  - IN BETWEEN: Edición autónoma/Entrega/auto-2d (icons of 150 to 210 px, one scene of 18 %, every sound subtle).
"""

from reel_contracts import REEL_HEIGHT, REEL_WIDTH

# ── Format ──
FRAME_AREA_PX = REEL_WIDTH * REEL_HEIGHT
MIN_LINT_SECONDS = 8.0          # a reel shorter than this has no rhythm to measure (the verifier's test reels)
# A short phrase such as "con tus" can bridge contact and publication. Avoid joining unrelated sentences.
MAX_CHANNEL_HANDOFF_SECONDS = 1.5

# ── Rhythm: stretches without any illustration, scene or pixelate ──
# v6 went 22.8 s straight without any; IMG_5167 (rich) has its longest bare stretch at 4.0 s (the opening); auto-2d has
# one of 10.3 s. From 5 s the face with subtitles already feels static; from 8 s, abandoned.
BARE_STRETCH_WARN_SECONDS = 5.0
BARE_STRETCH_ERROR_SECONDS = 8.0

# ── Graphics ──
# Longest side of an illustration at its best frame. In IMG_5167 the illustrations measure 264 to 370 px (the smallest
# is the 264 px clock); in v8, 130 to 237 px (at phone size, a third: 43 to 79 px: "tiny").
MIN_ILLUSTRATION_SIDE_PX = 250
# If at least this share of the illustrations is small, it is an error; if fewer, a warning.
SMALL_ILLUSTRATION_ERROR_SHARE = 0.5
# A big scene covers at least this share of the frame at its best frame: IMG_5167 14 % and auto-2d 18 %; the biggest
# graphic in v8, 2.5 %.
BIG_SCENE_MIN_AREA_SHARE = 0.10
# From this duration the lack of a big scene is an error; between the two, a warning.
BIG_SCENE_ERROR_MIN_SECONDS = 15.0
BIG_SCENE_WARN_MIN_SECONDS = 10.0
# An "...-actor-N" element is part of a pixel scene (pixel_stage.py): they are merged into a single illustration
ACTOR_SUFFIX_PATTERN = r"^(?P<scene>.+)-actor-\d+$"

# ── Camera ──
# A jump in the face width of at least this fraction between two consecutive frames is an angle change (in v6 the cuts
# give 1.43 to 1.55; the smooth camera drift, under 1 % per frame).
ANGLE_CUT_MIN_CHANGE = 0.12
# How many distinct zoom levels there must be (grouped with the same tolerance). v6, v8 and auto-2d use 2 (wide and
# tight); IMG_5167 uses 3 or more (370, 430 and 550 px of face).
MIN_ZOOM_LEVELS = 3

# ── Text ──
# Colored (accent) words per 10 s: IMG_5167 7.0; v6 3.5; auto-2d 2.7.
MIN_ACCENT_WORDS_PER_10_SECONDS = 4.0
# A big title: the ink of the tallest word in the first seconds measures at least this (the v6 title, 81 px)
HOOK_TITLE_MIN_HEIGHT_PX = 60
HOOK_TITLE_SECONDS = 1.0

# ── Opening ──
# In the first seconds something visible or audible has to happen (an illustration, a pixelate, an angle change or a
# medium or strong sound). v6: nothing until 2.9 s; v8: the hammer enters at 1.7 s.
# An angle jump in the first 0.3 s is the engine's blurred start, not a shot change
HOOK_INTRO_IGNORED_SECONDS = 0.3

# ── Sound ──
# A long reel without a single strong sound (IMG_5167 has 3; v6 and v8, none)
STRONG_SOUND_MIN_REEL_SECONDS = 15.0

# ── Transitions: pixelate measured in the video ──
# A pixelate empties the fine detail for ~5 frames: the horizontal edge energy of a frame (scaled to 270x480) drops to
# 0.31-0.49 of the median of the neighboring frames (v8, 7.24 s and 9.40 s). The blurred zoom of a cut gives 0.59-0.65
# (v6, 13.68 s) and does not count. A pixelate returns to normal after 3 frames.
PIXELATE_ANALYSIS_SIZE = (270, 480)
# At the analysis size, a stretched exit changes by 64+ gray levels along the edge,
# with at most 10 levels of variation across its first six pixels (24 at Full HD).
EDGE_BAND_WIDTH = 6
EDGE_MIN_CHANGE = 64
EDGE_MAX_SPREAD = 10
EDGE_MAX_MEAN_DEPTH_RANGE = 2  # Repeated pixels stay flat even under codec noise, unlike a defocused light.
EDGE_MAX_GRADIENT = 12
EDGE_MIN_SECONDS = .16
PIXELATE_MAX_RATIO = 0.55
PIXELATE_RECOVERED_MIN_RATIO = 0.8
PIXELATE_RECOVERY_FRAMES = 3
PIXELATE_NEIGHBOR_FRAMES = 8
PIXELATE_IGNORED_START_SECONDS = 0.2     # the engine's blurred start
PIXELATE_MIN_REEL_SECONDS = 15.0

# ── Per-piece exceptions: "excepcion: <rule id> | <reason>" in project.txt (values are in Spanish: they are the file's contract) ──
EXCEPTION_KEY = "excepcion"
EXCEPTION_SEPARATOR = "|"
STYLE_KEY = "estilo"
KINETIC_STYLE = "kinetic"
# Styles without a person on camera. A layout without a face says the same of any other style.
MOTION_GRAPHICS_STYLES = ("voxel-night",)
# The 3D engine leaves no .sound.json: its sounds are in the project next to the reel.
STUDIO_MOVIE = ("studio", "movie.json")
STUDIO_DURATION_TOLERANCE_SECONDS = 0.5   # beyond this, the project is from another version of the reel

# ── Sound: breaths kept at full volume ──
# cut.py lowers the breaths of the pauses between words, but not one the transcript took for part of a word or that
# opens a segment before the voice: those stay at full volume. In IMG_5304 v1 (15/12/2026, Guido: «siento como que hay
# mucha respiración») three inhalations were kept like that: 0.51 s before «Arma», 0.50 s under «Y» and 0.18 s under
# «le», 37 to 42 dB under the voice and 20 to 25 dB over the room (silence measures under 10 dB over the room). The
# voice tails a word leaves (a soft «s» glued to it) are voice for anchored_speech and do not count.
KEPT_SOUND_ABOVE_ROOM_DB = 15.0
# anchored_speech glues an inhalation to the word that follows when no silence separates them (IMG_5304, «Y cada»:
# 0.50 s marked as voice). By level they part: the inhalations sit 29 to 38 dB under the strong voice (the 90th
# percentile of the voiced windows), the softest real word measured there («Y», 29.15 s) 17 dB under. Glued sound more
# than this under the strong voice counts as a breath.
KEPT_BREATH_UNDER_VOICE_DB = 25.0
STRONG_VOICE_LEVEL_PERCENTILE = 90
KEPT_BREATH_WARN_SECONDS = 0.15
KEPT_BREATH_ERROR_SECONDS = 0.30

# IMG_5304 v9 had four hits between 18.10 and 18.90 seconds.
BURST_SECONDS = 1.0

# ── Saturation, only for motion graphics (23/12/2026, approved by Guido) ──
# How still a frame is: share of the pixels of a 54x96 gray copy, 10 times per second, that change more than 14 levels.
# Agenda-llena measured like this: v3 rests 28 % of the time (longest rest 1.4 s) and v5 draft 5, the one where «no se
# llega a entender la escena», 6 % (0.3 s). In 15 vertical motion graphics from 11 accounts this did not predict views:
# it is about understanding, not reach.
REST_ANALYSIS_SIZE = (54, 96)
REST_ANALYSIS_FPS = 10
REST_PIXEL_CHANGE = 14
REST_MAX_MOVING_SHARE = 0.01
REST_MIN_SECONDS = 1.0
DYNAMIC_REST_MIN_SECONDS = .40
# One rest per key idea. Our own criterion, no study sets it: a 45 s piece holds about three ideas.
MAX_SECONDS_WITHOUT_REST = 15.0
# Two different texts on screen together for this long compete to be read
TWO_TEXTS_MIN_SECONDS = 1.0
# The cap the kinetic style already uses for its automatic plan (20/12/2026): one sound every 2 s on average. Agenda-llena
# v5 draft 5 has 72 in 46.2 s.
SECONDS_PER_SOUND = 2.0

# Its "excepcion:" line in project.txt lets a piece go without one of the four layers: the «Capas» and «Dirección
# kinética» checks and the rules that ask for that layer accept it.
MISSING_LAYER_RULE = "layers.missing"

# The rejected draft used stills for 36.28/48.56 s with 35.11 s between transitions.
# Keep them supplemental. Use the existing long-reel window, not a quota per reference reel.
MAX_STILL_SHARE = .5
DIRECTION_GAP_SECONDS = 15.0
OPENING_BEAT_SECONDS = 1.0
# A readable action within a continuous shot can also open the story.
OPENING_MOTION_SAMPLE_COUNT = 7
OPENING_MOTION_MIN_POSITIONS = 3
OPENING_MOTION_MIN_TRAVEL = REEL_WIDTH * .05
PULSE_SAMPLE_SECONDS = 16
MIN_ATTACKS_PER_SECOND = 1.5

# Body emphasis is measured against the ordinary caption height of the same edit.
BODY_MARGIN_SECONDS = 2
EMPHASIS_HEIGHT_RATIO = 1.2
CONCEPT_OVERLAP_SECONDS = .12
CONCEPT_BREAK_SECONDS = .45
MAX_UNDERLINE_GAP_RATIO = .025
ENUMERATED_CONCEPTS = ("marca modelo y año",)
CAPTION_CONCEPTS = (*ENUMERATED_CONCEPTS, "inteligencia artificial", "boca en boca", "redes sociales", "marca personal",
                    "mercado libre", "video animado", "dos redes", "a la misma hora")

# Compare the edges of full-frame cutaways. The central prop can change independently.
BACKGROUND_FPS = 3
BACKGROUND_SAMPLE_SIZE = (36, 64)
BACKGROUND_CHANNEL_TOLERANCE = 8
BACKGROUND_MIN_OCCURRENCES = 3
BACKGROUND_MIN_SHARE = .5
BACKGROUND_SIZE_TOLERANCE = .1

# Advisory thresholds for the phone pass. A still reading beat can be intentional.
MAX_PRESENTER_GAP_SECONDS = 7.0
MIN_GRAPHIC_CHANGE_SHARE = .12
MAX_GRAPHIC_HOLD_SECONDS = .64
GRAPHIC_HOLD_ERROR_SECONDS = 1.0
GRAPHIC_PIXEL_CHANGE = 14
GRAPHIC_MOTION_MIN_SHARE = .025
GRAPHIC_MOTION_MIN_PIXELS = 8
# The middle of a shot may contain real actions. Report repeated direction changes for review only.
DRIFT_ENTRY_SECONDS = .30
DRIFT_EXIT_SECONDS = .16
DRIFT_MIN_TRAVEL_SHARE = .025
DRIFT_MIN_REVERSALS = 3
MIN_WORD_HOLD_SECONDS = .44
READING_CHARACTERS_PER_SECOND = 18

# Losing one of these words reverses the sentence or removes its limit. The rest of the phrase still sounds complete.
MEANING_WORDS = frozenset(("no", "ni", "sin", "nunca", "jamás", "tampoco", "nada", "nadie", "hasta", "desde", "solo", "sólo",
                           "salvo", "excepto", "menos", "casi"))
COVERED_WORD_SHARE = .5
