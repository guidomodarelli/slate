"""Local JSON boundary for the kit. Never load code or read files named by a script."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from script_lint import check, check_caption  # noqa: E402


def _experiences(packet):
    """Use one private workspace register. Never follow paths supplied in the packet."""
    review = packet.get("review") if isinstance(packet, dict) else None
    if not isinstance(review, dict) or not review.get("voice"):
        return None
    root = Path(__file__).resolve().parents[1]
    path = root / "review" / "experiencias.json"
    try:
        if path.resolve() == path:
            return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RuntimeError):
        pass
    return None


def main():
    """Use a nonzero process exit only for broken input. Editorial findings stay in the report."""
    try:
        packet = json.load(sys.stdin.buffer)
        if isinstance(packet, dict) and set(packet) == {"caption", "profile", "documentId"}:
            report = check_caption(packet)
        else:
            report = check(packet, experiences=_experiences(packet))
        print(json.dumps(report, allow_nan=False))
    except (TypeError, KeyError, ValueError) as error:
        print(f"No se pudo leer la revisión editorial ({type(error).__name__}). Revisá el formato JSON.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
