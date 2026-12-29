"""The hook run as Claude Code runs it: the event through stdin, the answer in the exit code and stderr."""
import json
import os
import subprocess
import sys
import unittest

HOOK = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "plain_commands_guard.py")


def answer(command, tool="Bash"):
    event = json.dumps({"tool_name": tool, "tool_input": {"command": command}})
    return subprocess.run([sys.executable, HOOK], input=event, capture_output=True, text=True, timeout=30)


class PlainCommandsGuard(unittest.TestCase):
    def test_rejects_what_would_ask_the_person(self):
        for command in (
            "for d in copias-*; do f=$(find $d -name x); for x in ${(f)f}; do sha256sum \"$x\"; done; done",
            "ls ${=carpetas}",
            "rm -rf \"$carpeta\"",
            "cd /tmp && rm -f *.log",
            "rm /tmp/{a,b}.txt",
            "for f in a b; do rm $f; done",
            "find . -name '*.tmp' -delete",
            "find . -name x -exec rm {} +",
            "ls | xargs rm",
            "rm -f \"$(find /tmp/review -name result.txt)\"",
            "rm `cat lista.txt`",
            "echo $(rm -f *.log)",
            "rm -f /tmp/review[1].txt",
        ):
            with self.subTest(command=command):
                result = answer(command)
                self.assertEqual(result.returncode, 2, command)
                self.assertIn("Comando frenado", result.stderr)

    def test_lets_the_rest_through(self):
        for command in (
            "git status --short",
            "for f in a b; do echo \"${f}\"; done",
            "echo ${nombre:-sin nombre} ${lista[1]} $(date)",
            "rm /tmp/prueba/salida.txt",
            "grep -rn 'rm -rf $x' docs",
            "python3 - <<'PY'\nprint('${(f)x}')\nrm = '*'\nPY",
            "find . -name '*.py' | head",
            "npm run format",
            "rm -f \"/tmp/review[1].txt\"",
            "rm -f \"/tmp/a*b.txt\" /tmp/review\\[1\\].txt",
            "rm -f \"/tmp/cinco \\$ de prueba.txt\"",
            "echo \"$(date) $(git rev-parse HEAD)\"",
        ):
            with self.subTest(command=command):
                self.assertEqual(answer(command).returncode, 0, command)

    def test_other_tools_and_unreadable_events_go_on(self):
        self.assertEqual(answer("rm $x", tool="PowerShell").returncode, 0)
        broken = subprocess.run([sys.executable, HOOK], input="{", capture_output=True, text=True, timeout=30)
        self.assertEqual(broken.returncode, 0)
        self.assertIn("no pude leer", broken.stderr)


if __name__ == "__main__":
    unittest.main()
