"""What a reading leaves on each passage, apart from its decision. A page can place these next to the words."""
from .contrast import INSUFFICIENT, SUPPORTS
from .progress import HYPOTHESIS, NOTHING, STUCK

# Something checked against a source, what a reader thinks, and a prediction nobody has measured.
ERROR, EDITORIAL, ESTIMATE = "error", "editorial", "estimate"
BLOCKING, ADVICE = "blocking", "advice"
FIRST_IMPRESSION = ("understood", "expects", "leave")


def _observation(point, kind, observed, fix, *, severity=ADVICE, effect=None):
    reason = f"{observed} {effect}" if effect else observed
    return {"at": point["at"], "field": point.get("field", "text"), "quote": point["quote"], "kind": kind,
            "severity": severity, "reason": reason, "fix": fix}


def observations(critique, objection, timelines, locate):
    """Share what was observed, its consequence and what to change. Private evidence stays in the review."""
    found = [_observation(entry, ERROR if "fact" in entry else EDITORIAL, entry["why"], entry["fix"],
                          severity=BLOCKING, effect=entry["effect"]) for entry in critique["blockers"]]
    task = critique["utility"]
    if task["verdict"] != "useful":
        found.append(_observation(task, EDITORIAL, task["why"], task["fix"], severity=BLOCKING, effect=task["effect"]))
    found += [_observation(entry, EDITORIAL, f"Quien leyó concluyó «{entry['concludes']}».", entry["missing"],
                           severity=BLOCKING if entry["verdict"] == INSUFFICIENT else ADVICE,
                           effect=entry["effect"])
              for entry in critique["contrast"] if entry["verdict"] != SUPPORTS]
    found += [_observation(view, EDITORIAL, view["finding"], view["fix"], effect=view["effect"])
              for view in critique["perspectives"].values() if view["verdict"] == objection]
    found += [_observation(entry, EDITORIAL, entry["why"], entry["fix"],
                           severity=BLOCKING, effect=entry["effect"])
              for entry in critique["map"] if entry["change"] == NOTHING]
    transfer = critique["transfer"]
    if transfer.get("verdict") == STUCK:
        found.append(_observation(transfer, EDITORIAL, transfer["answer"], transfer["fix"],
                                  severity=BLOCKING, effect="El criterio no alcanza para resolver otro caso."))
    risk = critique["risk"]
    if not risk.get("none"):
        found.append(_observation(risk, ESTIMATE if risk["basis"] == HYPOTHESIS else EDITORIAL, risk["why"], risk["fix"],
                                  effect=risk["effect"]))
    unique = {}
    for entry in found:
        key = (entry["at"], entry["field"], entry["quote"], entry["reason"], entry["fix"], entry["kind"] == ESTIMATE)
        previous = unique.get(key)
        more_severe = entry["severity"] == BLOCKING and (previous is None or previous["severity"] == ADVICE)
        if previous is None or more_severe or entry["kind"] == ERROR:
            unique[key] = entry
    return [{**entry, "intervals": _intervals(entry, timelines, locate)} for entry in unique.values()]


def _intervals(entry, timelines, locate):
    """Time shared text after each opening. Only report clocks that the script provides."""
    at = entry["at"]
    if entry["field"] != "text" or at in timelines[0].alternate_closings:
        return {}
    intervals = {}
    for opening, timeline in enumerate(timelines, 1):
        label = f"G{opening}"
        if timeline.silent or (at.startswith("G") and at != label):
            continue
        point = locate(timelines if at == label else [timeline], entry)
        if point:
            intervals[label] = {"source": "estimated", "start": round(point.start, 2), "end": round(point.end, 2)}
    return intervals


def first_impressions(critique):
    """What each opening said before anyone explained it, as it was written that first time."""
    return {at: {key: reaction[key] for key in FIRST_IMPRESSION}
            for at, reaction in critique["first"]["reactions"].items()}
