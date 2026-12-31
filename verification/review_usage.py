"""Account for logical tokens from executor counters, independently of the artistic verdict."""
from collections import Counter
from dataclasses import dataclass
from hashlib import file_digest, sha256
from pathlib import Path

REVIEW_ROLES = {"editorial", "realization", "script"}
STAGES = {"idea", "script", "draft", "correction", "final"}
PROVIDERS = {"openai", "claude"}
ATTEMPT_RESULTS = {"complete", "retry", "budget_exhausted", "pending"}


def _count(usage, key):
    value = usage.get(key)
    if type(value) is not int or value < 0:
        raise ValueError(f"revisá el contador {key} del intento o indicá usage nulo si falta el dato")
    return value


def _logical_tokens(provider, usage):
    if not isinstance(usage, dict):
        raise ValueError("indicá los contadores del ejecutor o usage nulo")
    total = _count(usage, "input_tokens") + _count(usage, "output_tokens")
    if provider == "claude":
        total += _count(usage, "cache_read_input_tokens") + _count(usage, "cache_creation_input_tokens")
    return total


@dataclass(frozen=True)
class Consumption:
    calls: int
    measured: int
    by_role: dict
    by_stage: dict
    pending: bool

    @property
    def total(self):
        return sum(self.by_role.values())

    @property
    def review(self):
        return self.total - self.by_role.get("author", 0)

    @property
    def complete(self):
        return self.calls > 0 and self.measured == self.calls

    def describe(self):
        if not self.measured:
            return f"Consumo desconocido (0/{self.calls} intentos medidos)."
        qualifier = "completa" if self.complete else "parcial"
        breakdown = ", ".join(f"{key} {value}" for counts in (self.by_stage, self.by_role)
                              for key, value in sorted(counts.items()))
        review = f"{self.review} tokens lógicos" if self.by_role.keys() - {"author"} else "desconocida"
        return (f"Medición {qualifier} ({self.measured}/{self.calls} intentos). "
                f"Revisión {review}, total observado {self.total}. {breakdown}.")


def consumption(attempts):
    """Count every call once, including abandoned drafts and attempts without metrics."""
    if not isinstance(attempts, list):
        raise ValueError("registrá los intentos en una lista")
    identifiers = set()
    pending = set()
    by_role, by_stage = Counter(), Counter()
    measured = 0
    for index, attempt in enumerate(attempts, 1):
        fields = ("id", "version", "stage", "role", "provider", "model", "result")
        if not isinstance(attempt, dict) or not all(isinstance(attempt.get(key), str) and attempt[key].strip()
                                                   for key in fields):
            raise ValueError(f"completá los datos del intento {index}")
        identifier = attempt["id"].strip()
        if identifier in identifiers:
            raise ValueError(f"el intento {index} repite un identificador")
        identifiers.add(identifier)
        if (attempt["role"] not in REVIEW_ROLES | {"author", "synthesis"} or attempt["stage"] not in STAGES
                or attempt["provider"] not in PROVIDERS):
            raise ValueError(f"revisá rol, etapa y proveedor del intento {index}")
        scope = (attempt["version"], attempt["stage"], attempt["role"])
        result = attempt["result"].strip()
        if result not in ATTEMPT_RESULTS:
            raise ValueError(f"revisá el resultado del intento {index}: indicá {', '.join(sorted(ATTEMPT_RESULTS))}")
        if result in {"budget_exhausted", "pending"}:
            pending.add(scope)
        elif result == "complete":
            pending.discard(scope)
        if attempt.get("usage") is None:
            continue
        tokens = _logical_tokens(attempt["provider"], attempt["usage"])
        by_role[attempt["role"]] += tokens
        by_stage[attempt["stage"]] += tokens
        measured += 1
    return Consumption(len(attempts), measured, dict(by_role), dict(by_stage), bool(pending))


def cohort(records):
    """Include failures in the numerator. Only independently accepted deliveries count in the denominator."""
    summaries = []
    complete = True
    approved = set()
    seen = set()
    for record in records:
        summary = consumption(record["attempts"])
        summaries.append(summary)
        if (type(record.get("approved")) is not bool or not summary.complete
                or (record["approved"] and not REVIEW_ROLES.intersection(summary.by_role))):
            complete = False
        for call in record["attempts"]:
            identity = record["piece"], call["id"].strip()
            if identity in seen:
                raise ValueError("hay un intento repetido en la misma pieza")
            seen.add(identity)
        if summary.pending or record.get("pending"):
            complete = False
        elif record.get("approved") is True:
            approved.add(record["piece"])
    measured = [summary.review for summary in summaries if summary.by_role.keys() - {"author"}]
    observed = sum(measured) if measured else None
    complete = complete and bool(summaries)
    return {"observed": observed, "total": sum(summary.total for summary in summaries),
            "approved": len(approved), "complete": complete,
            "per_approved": observed / len(approved) if approved and complete else None}


def evidence_key(variant, *, inputs, rules, configuration, dependencies):
    """Bind deterministic checks to their actual inputs. Missing evidence cannot be reused."""
    if not variant or not inputs or not rules or not configuration:
        return None
    digest = sha256(sha256(variant.encode()).digest())
    for group in (inputs, rules, configuration, dependencies):
        digest.update(len(group).to_bytes(8))
        for path in group:
            source = Path(path)
            if not source.is_file():
                return None
            with source.open("rb") as stream:
                digest.update(file_digest(stream, "sha256").digest())
    return digest.hexdigest()


def improves(reference, candidate):
    """Only compare matched trials with independent quality checks and identical models."""
    def signature(record):
        return (record["piece"], record["approved"], record["cold"], tuple(sorted(record["expected"])),
                frozenset((call["version"], call["stage"], call["role"], call["provider"], call["model"]) for call in record["attempts"]))

    for record in [*reference, *candidate]:
        if (record.get("quality") is not True or record.get("independent") is not True
                or type(record.get("approved")) is not bool or type(record.get("cold")) is not bool or not record.get("piece")
                or not isinstance(record.get("attempts"), list)
                or (record["approved"] and not any(call.get("role") in REVIEW_ROLES for call in record["attempts"]))
                or not isinstance(record.get("expected"), list) or not isinstance(record.get("detected"), list)
                or Counter(record["expected"]) != Counter(record["detected"])):
            return False
    if Counter(map(signature, reference)) != Counter(map(signature, candidate)):
        return False
    groups = {(row["cold"], frozenset((call["provider"], call["model"]) for call in row["attempts"]))
              for row in reference}
    if len(groups) != 1:
        return False
    before, after = cohort(reference), cohort(candidate)
    return (before["complete"] and after["complete"] and before["approved"] > 0
            and before["approved"] == after["approved"] and after["total"] < before["total"]
            and after["per_approved"] < before["per_approved"])
