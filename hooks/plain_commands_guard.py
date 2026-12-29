"""Claude Code PreToolUse hook: a command Claude Code cannot read is written again, instead of asking the person.

Claude Code asks for permission when it cannot tell what a command does, for example with the expansion flags of zsh
(``${(f)files}``, ``${=words}``) or a removal whose target comes from a variable or a glob. With several agents working,
each question stops the person. This hook rejects those commands first (exit code 2) and says how to write them, so the
agent changes the command and nobody is interrupted.

It only rejects: it never approves a command nor changes a permission. What is left still goes through the usual checks.
Quoted text and heredocs with a quoted delimiter are not commands, and are not looked at.
"""
import json
import re
import sys

EXIT_ALLOW = 0
EXIT_BLOCK = 2

HEREDOC = re.compile(r"<<-?\s*(['\"])(\w+)\1[^\n]*\n.*?^\s*\2\s*$", re.DOTALL | re.MULTILINE)
SINGLE_QUOTED = re.compile(r"'[^']*'")
ZSH_EXPANSION = re.compile(r"\$\{(?:\([^)}\s]+\)|[=~^])")
SEPARATOR = re.compile(r"[;\n|&]+|\$\(|\bdo\b|\bthen\b")
REMOVAL = re.compile(r"^\s*(?:sudo\s+|command\s+)*(?:rm|rmdir|unlink|shred)\s+(?P<targets>.*)$")
UNKNOWN_TARGET = re.compile(r"[$*?{`\[]")
FIND_REMOVAL = re.compile(r"^\s*find\b.*(?:\s-delete\b|-exec(?:dir)?\s+rm\b)")
XARGS_REMOVAL = re.compile(r"^\s*xargs\b.*\brm\b")

ZSH_ADVICE = (
    "usa una expansión propia de zsh que Claude Code no puede leer. Escribilo con sintaxis común, de a un paso, o "
    "recorré los archivos con un Python corto que solo lea."
)
REMOVAL_ADVICE = (
    "borra algo que sale de una variable, un comodín o una búsqueda. Nombrá cada archivo con su ruta completa, y solo si "
    "lo creaste vos. Si no, dejalo y anotalo en el informe. No lo escondas en un script."
)


def problem_of(command):
    """What makes ``command`` unreadable, as advice for whoever wrote it, or None."""
    code = SINGLE_QUOTED.sub("''", HEREDOC.sub("", command))
    if ZSH_EXPANSION.search(code):
        return ZSH_ADVICE
    for part in SEPARATOR.split(code):
        removal = REMOVAL.match(part)
        if removal and UNKNOWN_TARGET.search(removal["targets"]):
            return REMOVAL_ADVICE
        if FIND_REMOVAL.match(part) or XARGS_REMOVAL.match(part):
            return REMOVAL_ADVICE
    return None


def main():
    try:
        event = json.load(sys.stdin)
        command = event["tool_input"]["command"] if event.get("tool_name") == "Bash" else ""
    except (ValueError, KeyError, TypeError) as error:
        print(f"plain_commands_guard: no pude leer el pedido del hook ({error!r}), el comando sigue sin este control",
              file=sys.stderr)
        return EXIT_ALLOW
    problem = problem_of(command)
    if problem is None:
        return EXIT_ALLOW
    print(f"Comando frenado para no interrumpir a la persona: {problem}", file=sys.stderr)
    return EXIT_BLOCK


if __name__ == "__main__":
    sys.exit(main())
