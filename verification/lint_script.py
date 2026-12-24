"""Local JSON boundary for the kit. Never load code or read files named by a script."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from script_lint import check  # noqa: E402


def main():
    """Use a nonzero process exit only for broken input. Editorial findings stay in the report."""
    try:
        packet = json.load(sys.stdin.buffer)
        print(json.dumps(check(packet), allow_nan=False))
    except (TypeError, KeyError, ValueError) as error:
        print(f"No se pudo leer la revisión editorial ({type(error).__name__}). Revisá el formato JSON.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
