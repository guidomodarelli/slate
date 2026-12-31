"""Cross-check the kit's recording order and the editorial evidence supporting each opening."""
import hashlib
import json
import math
import re

from closing_question import SHORT_TEXT_FORMAT, review_script
from visual_narrative.plan import check_story
from .constants import GUIDO_PROFILE, INTRIGUE_MODE, MULTITAS_PROJECT
from .critique import check_critique
from .evidence import explained, meaningful, resolve
from .exploration import check_exploration
from .intrigue import check_curiosity, opening_signals
from .patterns import check_catalog, check_support, selection
from .promise import check_announcement, check_commercial_guarantees, check_status
from .purpose import check_change, check_purpose, commercial_close, delegated_publication
from .rubric import PENDING
from .spoken import check_cards, check_spoken
from .timeline import OPENING, Timeline, clean
from .variety import compare_openings, compare_previous
from .voice import check_channel, check_voice

EXPLANATIONS = {"demo", "comparacion", "pasos", "lista", "tip", "antes_despues", "mito", "error"}
MODES = {INTRIGUE_MODE, "direct", "story"}
FULL_OPENING_COUNT = 3
FOCUSED = "focused"
REACH = "reach"
SHARED_AUDIENCE = ("scope", "subniche", "viewer", "need", "topic", "profile")
MULTITAS_AD_RANGE = (20, 40)
VIDEO_CHECKS = (8, 9, 10, 11, 12)
# The kit's words are a cue to review, while the workspace checks the purpose and evidence of each opening.
LEXICAL_HINTS = (
    "[story.audience] ", "[story.late-audience] ", "[story.product-first] ", "[story.cta-first] ",
    "[story.benefit] ", "[story.proof] ", "[story.cta-repeat] ", "[story.action] ",
)
SAME_FIRST_WORDS = re.compile(r"^los ganchos [0-9]+ y [0-9]+ arrancan igual \(«")


def _fingerprint(packet):
    """Bind the local review to the actual words, directions, cards, audience and pace. The status is not content."""
    reviewed = {key: packet[key] for key in ("script", "openings", "pace", "notices")}
    reviewed["script"] = {key: value for key, value in packet["script"].items() if key != "estado"}
    return hashlib.sha256(json.dumps(reviewed, sort_keys=True, allow_nan=False).encode()).hexdigest()


def _decision(review, report, code, message):
    decisions = review.get("decisions")
    if isinstance(decisions, dict) and explained(decisions.get(code)):
        report["warnings"].append(f"[{code}] Justificado para esta versión. {message}")
    else:
        report["errors"].append(f"[{code}] {message} Corregilo o explicá la decisión en «decisions».")


def _audience(review, report):
    """Check a single intended audience for the entire script, including discovery pieces."""
    errors = report["errors"]
    if not explained(review.get("viewer")):
        errors.append("[audience.missing] Identificá a quién le pasa y en qué situación.")
    scope = review.get("scope")
    if scope == FOCUSED:
        if not explained(review.get("subniche")):
            errors.append("[audience.subniche] Precisá la especialidad o el caso concreto que une a esas personas.")
    elif scope == REACH:
        if "subniche" in review:
            errors.append("[audience.subniche] En alcance omití subniche. Describí la situación compartida en viewer.")
    else:
        errors.append("[audience.scope] Elegí focused para un caso específico o reach para atraer público nuevo.")
    if not explained(review.get("need")):
        errors.append("[audience.need] Contá qué necesita resolver esa persona.")
    if not meaningful(review.get("topic")):
        errors.append("[audience.topic] Nombrá el tema de esta pieza para poder comparar sus resultados.")


def _variant(timeline, item, proofs, script, label, review, report):
    def reject(code, reason):
        report["errors"].append(f"[{label} {code}] {reason}")

    def flag(code, reason):
        # Timing estimates omit pauses and gestures. They inform pacing without blocking a save.
        if code in {"intrigue.late", "intrigue.gap"}:
            report["warnings"].append(f"[{label} {code}] {reason}")
            return
        _decision(review, report, f"{label} {code}", reason)

    if not isinstance(item, dict):
        reject("review.missing", "Falta revisar esta apertura con el cuerpo común.")
        return
    check_purpose(timeline, item, script, review, reject)
    choice = selection(item, label, report)
    if any(key in item for key in SHARED_AUDIENCE):
        reject("audience.conflict", "Definí marca, público, necesidad y tema una sola vez en la raíz de la revisión.")
    if not meaningful(item.get("emotion")):
        reject("audience.emotion", "Indicá qué emoción esperás despertar con esta apertura.")
    cue = timeline.locate(item.get("recognition"))
    if not cue or cue.section != OPENING or not any(character.isalnum() for character in cue.quote):
        reject("audience.recognition", "Citá en G la frase, placa o toma donde el espectador se reconoce.")
    mode = item.get("mode")
    if not isinstance(mode, str) or mode not in MODES or not meaningful(item.get("promise")):
        reject("promise.missing", "Elegí el enfoque y expresá qué espera descubrir quien mira.")
    if not meaningful(item.get("reason")):
        reject("promise.reason", "Explicá por qué la prueba responde exactamente a esta apertura.")
    trigger = timeline.locate({"at": OPENING, "quote": item.get("trigger")})
    if not trigger:
        reject("promise.trigger", "Citá las palabras que despiertan el interés en este gancho.")
    teaching = script["intencion"] == "educar" or (
        script["intencion"] == "vender" and script["forma"] in EXPLANATIONS)
    if teaching and not timeline.locate_result(review.get("use")):
        reject("lesson.use", "Señalá qué se lleva la persona sin comprar ni contratar.")
    if script["intencion"] == "vender" and not timeline.locate_result(review.get("benefit")):
        reject("sale.benefit", "Citá el cambio concreto para quien mira antes de pedirle algo.")
    answer = resolve(timeline, proofs, item, script, reject)
    if not answer:
        return
    check_support(timeline, item, choice, proofs[item["answer"]], reject)
    check_announcement(timeline, item, script, review, reject, flag)
    check_status(timeline, proofs[item["answer"]], script, flag)
    row = {"label": label, "answerAt": answer.section,
           "answerSeconds": None if timeline.silent else round(answer.start, 2),
           "durationSeconds": None if timeline.silent else round(timeline.duration, 2)}
    if script.get("profile", review.get("profile")) == MULTITAS_PROJECT and script["intencion"] == "vender":
        low, high = MULTITAS_AD_RANGE
        if not timeline.silent and not low <= timeline.duration <= high:
            flag("profile.duration", f"Se estiman {timeline.duration:.1f} s. La ficha del anuncio pide {low} a {high} s.")
    check_curiosity(timeline, item, review, script, answer, trigger, row, reject, flag)
    report["variants"].append(row)


def check(packet, *, experiences=None):
    """Return editorial findings. The report never predicts engagement or certifies a fact."""
    script, openings, pace = packet["script"], packet["openings"], packet["pace"]
    if (not isinstance(script, dict) or not isinstance(openings, list) or not openings
            or not all(isinstance(item, dict) and clean(item.get("dice")) for item in openings)
            or type(pace) not in (int, float) or not math.isfinite(pace) or pace <= 0):
        raise ValueError("Revisá el guion, las aperturas y el ritmo.")
    report = {"fingerprint": _fingerprint(packet), "errors": [], "warnings": [], "variants": [],
              "patterns": [], "comparedPairs": [],
              "pendingVideoChecks": list(VIDEO_CHECKS)}
    for number, ending in enumerate([script.get("cierre"), *(script.get("cierres_extra") or [])], 1):
        report["errors"].extend(f"[C{number} closing.request] {problem}"
                                for problem in review_script({**script, "cierre": ending}))
    invalid_closing = bool(report["errors"])
    commercial_close(script, report)
    check_commercial_guarantees(script, openings, report)
    review = packet.get("review")
    current_review = review if isinstance(review, dict) and review.get("fingerprint") == report["fingerprint"] else {}
    delegated_publication(script, openings, current_review, report)
    prior_errors = len(report["errors"])
    check_voice(packet, current_review, experiences, report,
                lambda code, reason: _decision(current_review, report, code, reason))
    check_cards(script, openings, lambda code, reason: _decision(current_review, report, code, reason))
    invalid_delivery = len(report["errors"]) > prior_errors
    check_channel(script, openings, lambda code, reason: _decision(current_review, report, code, reason))
    check_spoken(script, openings, lambda code, reason: _decision(current_review, report, code, reason))
    for index, notice in enumerate(packet["notices"], 1):
        code = f"kit.{index}"
        if notice.startswith(LEXICAL_HINTS) or SAME_FIRST_WORDS.match(notice):
            report["warnings"].append(f"[{code}] {notice}")
        else:
            _decision(current_review, report, code, notice)
    if not isinstance(review, dict) or review.get("fingerprint") != report["fingerprint"]:
        compare_openings(openings, [], report, lambda code, detail: report["warnings"].append(f"[{code}] {detail}"))
        for index, opening in enumerate(openings, 1):
            report["warnings"].extend(f"[G{index} {code}] {detail}" for code, detail in opening_signals(opening))
    if not isinstance(review, dict) or not review.get("fingerprint"):
        report["errors"].append("[review.missing] Falta la revisión local por apertura. Seguí skill-rules/preproduccion.md.")
        return report
    if review["fingerprint"] != report["fingerprint"]:
        report["errors"].append("[review.stale] Cambió la versión. Volvé a contrastar cada apertura con el guion actual.")
        return report
    if invalid_closing:
        return report
    try:
        check_story(review.get("visualStory"), openings=[item["dice"] for item in openings],
                    silent=script.get("forma") == SHORT_TEXT_FORMAT)
    except ValueError as error:
        report["errors"].append(f"[story.visual] Revisá visualStory antes de cerrar la voz. {error}")
    _audience(review, report)
    check_change(review, script, report)
    if "profile" in script and "profile" in review and script["profile"] != review["profile"]:
        report["errors"].append("[audience.profile] Usá la misma marca en el guion y en su revisión privada.")
    items = review.get("openings")
    if not isinstance(items, list):
        items = []
    if len(items) > len(openings):
        report["errors"].append("[review.extra] Hay revisiones que no corresponden a este guion.")
    proofs = review.get("proofs")
    timelines = [Timeline(script, opening, pace) for opening in openings]
    profile = script.get("profile", review.get("profile"))
    previous_pieces = review.get("previousPieces")
    if clean(profile) and isinstance(previous_pieces, dict):
        report["previousComparison"] = compare_previous(script, openings, previous_pieces, profile)
    for index, timeline in enumerate(timelines):
        _variant(timeline, items[index] if index < len(items) else None,
                 proofs if isinstance(proofs, dict) else {}, script, f"G{index + 1}", review, report)
    check_catalog(review, report)
    compare_openings(openings, items, report, lambda code, detail: _decision(review, report, code, detail))
    if script.get("profile", review.get("profile")) == GUIDO_PROFILE and len(openings) == FULL_OPENING_COUNT:
        check_exploration(review, openings, report)
    check_critique(script, openings, timelines, review, report)
    if invalid_delivery and report["reading"]["approved"]:
        report["reading"].update(approved=False, decision=PENDING)
    # A shared structure is a cue to reconsider, not evidence of identical emotions.
    if (script.get("profile", review.get("profile")) == GUIDO_PROFILE
            and len(items) == len(openings) == FULL_OPENING_COUNT
            and all(isinstance(item, dict) and item.get("mode") == INTRIGUE_MODE for item in items)):
        report["warnings"].append(
            "[profile.intrigue] Las tres aperturas usan intriga. Probá mostrar el beneficio de entrada en una "
            "y compará qué emoción despierta cada versión.")
    return report


def check_caption(packet):
    """Review a standalone recording description. Never infer a personal exception from an earlier version."""
    if not isinstance(packet["caption"], str) or not isinstance(packet["profile"], (str, type(None))):
        raise ValueError("Descripción o perfil inválido")
    candidate = {"script": {"profile": packet["profile"], "descripcion": packet["caption"]},
                 "openings": [], "pace": None, "notices": []}
    report = {"fingerprint": _fingerprint(candidate), "errors": [], "warnings": []}
    check_voice(candidate, {}, None, report, lambda code, message: _decision({}, report, code, message))
    check_commercial_guarantees(candidate["script"], candidate["openings"], report)
    return report
