"""A style preference never attests to the facts or grants permission to publish them."""
from .constants import GUIDO_PROFILE, MULTITAS_PROJECT
from .evidence import explained, meaningful, valid_reference
from .timeline import clean


def _preference(context, owner, document, source):
    """Only confirmed Reloop preferences applicable to this exact document can participate."""
    if not isinstance(context, dict) or context.get("owner") != owner:
        return None
    allowed = {"document": f"scripts/{document}", "profile": GUIDO_PROFILE}
    if "/" in owner:
        allowed["project"] = owner
    rules = context.get("preferences")
    if not isinstance(rules, list):
        return None
    matching = [rule for rule in rules if isinstance(rule, dict) and rule.get("id") == source["preferenceId"]]
    if len(matching) != 1:
        return None
    rule = matching[0]
    scope = rule.get("scope")
    if (not isinstance(scope, str) or scope not in allowed or rule.get("target") != allowed[scope]
            or not meaningful(rule.get("text")) or rule["text"] != source.get("preferenceText")):
        return None
    return rule


def _authorization(request, location, value, sources, packet, report, personal):
    if not isinstance(request, dict) or not explained(request.get("benefit")):
        return "Explicá qué puede repetir quien escucha la experiencia."
    alternative = request.get("alternative")
    if not explained(alternative) or clean(alternative) == clean(value) or personal(alternative):
        return "Compará la frase con una alternativa en la voz habitual."
    owner = packet["script"].get("profile")
    document = packet.get("documentId")
    if (not isinstance(owner, str) or owner.split("/")[0] != GUIDO_PROFILE or owner == MULTITAS_PROJECT
            or not isinstance(document, str) or not document.strip()):
        return "Identificá la pieza y el proyecto que admiten esta experiencia."
    key = request.get("sourceId")
    source = sources.get(key) if isinstance(sources, dict) and isinstance(key, str) and key.strip() else None
    if (not isinstance(source, dict) or not valid_reference(source.get("source"))
            or source.get("verified") is not True):
        return "Falta la fuente privada de la experiencia comprobada del autor."
    fields = source.get("fields")
    if (source.get("authorized") is not True or source.get("documentId") != document
            or source.get("owner") != owner or source.get("fingerprint") != report["fingerprint"]
            or not isinstance(fields, dict) or not clean(value) or fields.get(location) != value):
        return "Revisá el permiso para esta pieza, versión, ubicación y frase exacta."
    rule_id = request.get("preferenceId")
    if not isinstance(rule_id, str) or not rule_id.strip() or rule_id != source.get("preferenceId"):
        return "Falta la preferencia vinculada al permiso."
    rule = _preference(packet.get("preferences"), owner, document, source)
    if rule is None:
        return "La preferencia ya no se aplica. Revisá también los textos derivados antes de leer o exportar."
    report["warnings"].append(
        f"[{location} profile.voice] Excepción a la voz habitual en segunda o tercera persona. "
        f"Preferencia «{rule['text']}» en {rule['target']}. {request['benefit']} "
        "Para revertirla, quitá la preferencia en Reloop o revocá el permiso de esta pieza y repetí el control.")
    return None


def check_permissions(packet, review, fields, sources, report, personal):
    """Recheck each requested use, including derivatives with no first-person markers."""
    requests = review.get("voice", {})
    if not isinstance(requests, dict):
        report["errors"].append("[profile.voice] Revisá las autorizaciones por ubicación.")
        return set()
    for location, request in requests.items():
        error = _authorization(request, location, fields.get(location), sources, packet, report, personal)
        if error:
            report["errors"].append(f"[{location} profile.voice] {error}")
    return set(requests)
