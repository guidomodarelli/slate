"""Creative rubric for a script. The decision comes from the exact weighted score, before rounding."""
from decimal import Decimal, InvalidOperation
from hashlib import sha256

WEIGHTS = {"hook": 20, "idea": 15, "promise": 15, "curiosity": 15, "progression": 15,
           "relevance": 10, "credibility": 5, "interaction": 5}
TOP_SCORE = 10
REWRITE_FROM, CANDIDATE_FROM, PRIORITY_FROM = Decimal(7), Decimal(8), Decimal(9)
# Below «correct but easy to ignore», a hook or its credibility cannot be rescued by the average.
MINIMUMS = {"hook": Decimal(5), "credibility": Decimal(5)}
PENDING, BLOCKED, REPLAN, REWRITE, CANDIDATE, PRIORITY = (
    "pending", "blocked", "replan", "rewrite", "candidate", "priority")
APPROVED = {CANDIDATE, PRIORITY}
RUBRIC_ID_LENGTH = 16


def valid_weights():
    """Each criterion contributes a percentage, and the entire rubric contributes exactly 100%."""
    return all(type(weight) is int and 0 <= weight <= 100 for weight in WEIGHTS.values()) and sum(WEIGHTS.values()) == 100


def rubric_id():
    """These weights and limits. Two scores are only comparable when it is the same."""
    rules = (sorted(WEIGHTS.items()), TOP_SCORE, sorted((key, str(limit)) for key, limit in MINIMUMS.items()),
             *map(str, (REWRITE_FROM, CANDIDATE_FROM, PRIORITY_FROM)))
    return sha256(repr(rules).encode()).hexdigest()[:RUBRIC_ID_LENGTH]


def grade(value):
    """Return an exact score from 0 to 10, or None if the value is not one."""
    if type(value) not in (int, float):
        return None
    try:
        score = Decimal(str(value))
    except InvalidOperation:
        return None
    return score if score.is_finite() and 0 <= score <= TOP_SCORE else None


def total(scores):
    """Weighted average with no rounding. Every criterion must be present."""
    return sum(scores[key] * weight for key, weight in WEIGHTS.items()) / 100


def decide(scores, blocked=False):
    """Missing evidence leaves the decision pending, unless no score could save it. A blocking problem always prevails."""
    if blocked or any(scores.get(key) is not None and scores[key] < minimum for key, minimum in MINIMUMS.items()):
        return BLOCKED
    if any(scores.get(key) is None for key in WEIGHTS):
        best = {key: TOP_SCORE if scores.get(key) is None else scores[key] for key in WEIGHTS}
        return REPLAN if total(best) < REWRITE_FROM else PENDING
    score = total(scores)
    if score < REWRITE_FROM:
        return REPLAN
    if score < CANDIDATE_FROM:
        return REWRITE
    return CANDIDATE if score < PRIORITY_FROM else PRIORITY
