"""El resultado de cada chequeo del verificador y sus estados (compartido por checks.py y layout_checks.py)."""
from dataclasses import dataclass

OK = "ok"
WARNING = "aviso"
ERROR = "error"
INFO = "info"        # lo que no se pudo controlar y no es un problema (por ejemplo, un reel sin layout)


@dataclass
class CheckResult:
    name: str
    status: str
    detail: str


def explained(problem, reason, remedy):
    """What failed, why it matters and how to fix it, in the wording every new message of the repo uses."""
    return f"ERROR: {problem}. POR QUÉ: {reason}. CÓMO: {remedy}."
