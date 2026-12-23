"""Pruebas de hooks/reloop_live_edit_guard.py: el guardián frena lo que escribe en lo que sirve Reloop (reloop/dist) y
deja pasar las fuentes (reloop/web), el build y la sandbox.

Corren contra un kit falso en una carpeta temporal (RELOOP_GUARD_KIT_DIR) y un TEMP falso para la sandbox. Solo
RealReloopContractTest mira el Reloop real (~/ekia), sin escribir ni prender nada: avisa si cambió cómo se compila o se
prende y el guardián quedó viejo. Correr con el Python del kit:

    ~/ekia/python/Scripts/python.exe -m unittest discover -s hooks/tests -v
"""
import importlib.util
import json
import os
import shlex
import subprocess
import sys
import tempfile
import unittest

HOOK_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "reloop_live_edit_guard.py")
_SPEC = importlib.util.spec_from_file_location("reloop_live_edit_guard", HOOK_PATH)
guard = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(guard)

SANDBOX_PORT = 8811
SERVER_FILE = os.path.join("reloop", "index.js")   # the compiled server, inside reloop/dist
EXPLANATION = ("POR QUÉ: si el guardián deja pasar esto, una edición a mano puede colgar el Reloop que está andando; si "
               "frena lo que no debe, traba el trabajo normal. CÓMO: revisá LIVE_FOLDER_NAME, findings_of y "
               "block_message en hooks/reloop_live_edit_guard.py.")


class GuardTestCase(unittest.TestCase):
    """Un kit falso (con reloop/web y reloop/dist) y un TEMP vacío por prueba."""

    def setUp(self):
        self._folder = tempfile.TemporaryDirectory()
        root = self._folder.name
        self.kit = os.path.join(root, "ekia")
        self.reloop = os.path.join(self.kit, "reloop")
        self.dist = os.path.join(self.reloop, "dist")
        self.web = os.path.join(self.reloop, "web")
        self.temp = os.path.join(root, "temp")
        for folder in (self.dist, os.path.join(self.web, "public"), os.path.join(self.web, "src"), self.temp):
            os.makedirs(folder)
        self.environment = {guard.KIT_DIR_VARIABLE: self.kit, "TEMP": self.temp, "TMP": self.temp, "TMPDIR": self.temp}

    def tearDown(self):
        self._folder.cleanup()

    def run_guard(self, tool_name, tool_input, cwd=None, environment=None):
        payload = {"tool_name": tool_name, "tool_input": tool_input, "cwd": cwd or self.kit}
        return guard.run(payload, self.environment if environment is None else environment)

    def assert_blocked(self, tool_name, tool_input, cwd=None):
        exit_code, message = self.run_guard(tool_name, tool_input, cwd)
        self.assertEqual(exit_code, guard.EXIT_BLOCK,
                         f"ERROR: {tool_name} {tool_input} escribe en reloop/dist y el guardián lo dejó pasar. "
                         + EXPLANATION)
        return message

    def assert_allowed(self, tool_name, tool_input, cwd=None):
        exit_code, message = self.run_guard(tool_name, tool_input, cwd)
        self.assertEqual(exit_code, guard.EXIT_ALLOW,
                         f"ERROR: {tool_name} {tool_input} no toca reloop/dist y el guardián lo frenó:\n{message}\n"
                         + EXPLANATION)

    def start_sandbox(self, with_sources=True):
        copy = os.path.join(self.temp, guard.SANDBOX_FOLDER_NAME, "20261129-120000")
        os.makedirs(os.path.join(copy, "web") if with_sources else copy)
        with open(os.path.join(self.temp, guard.SANDBOX_FOLDER_NAME, guard.STATE_FILE_NAME), "w",
                  encoding="utf-8") as state_file:
            json.dump({"dir": copy, "port": SANDBOX_PORT}, state_file)
        return copy


class FileToolsTest(GuardTestCase):
    def test_edits_inside_dist_are_blocked(self):
        for name in (SERVER_FILE, os.path.join("client", "reloop-app.html"), os.path.join("client", "comun.js"),
                     os.path.join("client", "fuentes", "shrikhand.woff2")):
            for tool_name in ("Edit", "Write", "MultiEdit"):
                with self.subTest(tool=tool_name, file=name):
                    self.assert_blocked(tool_name, {"file_path": os.path.join(self.dist, name)})

    def test_any_spelling_of_the_dist_path_is_blocked(self):
        spellings = [os.path.join(self.dist, "app.js"), self.dist.replace("\\", "/") + "/app.js"]
        if os.name == "nt":
            spellings.append(os.path.join(self.dist, "APP.js").upper())
        for spelling in spellings:
            with self.subTest(path=spelling):
                self.assert_blocked("Edit", {"file_path": spelling})

    def test_a_relative_path_from_the_reloop_folder_is_blocked(self):
        self.assert_blocked("Write", {"file_path": os.path.join("dist", "app.js")}, cwd=self.reloop)

    def test_sources_in_web_are_allowed(self):
        for relative in ("reloop-app.html", os.path.join("src", "server", "app.ts"), os.path.join("src", "comun.ts")):
            with self.subTest(file=relative):
                self.assert_allowed("Edit", {"file_path": os.path.join(self.web, relative)})

    def test_files_outside_reloop_are_allowed(self):
        self.assert_allowed("Write", {"file_path": os.path.join(self.kit, "tools", "reloop.py")})
        self.assert_allowed("Write", {"file_path": os.path.join(self.temp, "dist", "app.js")})

    def test_reading_dist_is_allowed(self):
        self.assert_allowed("Read", {"file_path": os.path.join(self.dist, SERVER_FILE)})


class ShellCommandsTest(GuardTestCase):
    def test_bash_commands_that_write_in_dist_are_blocked(self):
        dist = self.dist.replace("\\", "/")
        for command in (f"cp x.js {dist}/app.js", f"echo hola > {dist}/app.js", f"rm -rf {dist}",
                        f"sed -i s/a/b/ {dist}/app.js", "cd dist && touch app.js"):
            with self.subTest(command=command):
                self.assert_blocked("Bash", {"command": command}, cwd=self.reloop)

    def test_powershell_commands_that_write_in_dist_are_blocked(self):
        for command in (f"Set-Content -Path '{self.dist}\\app.js' -Value hola",
                        f"Copy-Item x.js -Destination '{self.dist}'", "Remove-Item dist -Recurse"):
            with self.subTest(command=command):
                self.assert_blocked("PowerShell", {"command": command}, cwd=self.reloop)

    def test_powershell_resolves_mixed_separators_after_variables_and_directory_changes(self):
        for command in (r"$target = 'web\..\dist/client/app.js'; Set-Content -Path $target hola",
                        r"Set-Location '.\dist\client'; Set-Content app.js hola",
                        r"Copy-Item x.js -Destination '.\dist\client\app.js'",
                        r"copy x.js 'dist\client\app.js'",
                        r"move x.js 'dist\client\app.js'",
                        r"erase 'dist\client\app.js'",
                        r"echo hola > 'dist\client\app.js'"):
            with self.subTest(command=command):
                message = self.assert_blocked("PowerShell", {"command": command}, cwd=self.reloop)
                source = os.path.join(self.web, "public", "app.js")
                self.assertIn(guard.TARGET_LINE.format(path=source), message.splitlines(),
                              "ERROR: el aviso no identifica el archivo de origen tras resolver la ruta. "
                              + EXPLANATION)
        self.assert_allowed("PowerShell", {"command": r"Set-Content 'dist/..\web\app.js' hola"}, cwd=self.reloop)

    def test_quoted_backslash_remains_literal_for_posix_commands(self):
        if os.name == "posix":
            self.assert_allowed("Bash", {"command": r"echo hola > 'dist\app.js'"}, cwd=self.reloop)
            self.assert_allowed("PowerShell", {"command": r"touch 'dist\app.js'"}, cwd=self.reloop)
            self.assert_allowed("Write", {"file_path": r"dist\app.js"}, cwd=self.reloop)

    def test_commands_that_only_read_or_write_the_sources_are_allowed(self):
        web = self.web.replace("\\", "/")
        dist = self.dist.replace("\\", "/")
        for command in (f"cat {dist}/reloop/index.js", f"grep -n dist {dist}/client/reloop-app.html",
                        f"cp x.js {web}/public/app.js", f"echo hola > {web}/reloop-app.html"):
            with self.subTest(command=command):
                self.assert_allowed("Bash", {"command": command}, cwd=self.reloop)

    def test_build_and_sandbox_commands_are_allowed(self):
        for command in ("python tools/reloop.py build", "python tools/reloop.py sandbox build",
                        "python tools/reloop.py sandbox deploy --yes", "python tools/reloop.py start",
                        "python tools/reloop.py stop"):
            with self.subTest(command=command):
                self.assert_allowed("Bash", {"command": command})
                self.assert_allowed("PowerShell", {"command": command})

    def test_a_second_wrangler_inside_reloop_is_blocked(self):
        for command in ("npx wrangler dev -c dist/reloop/wrangler.json --port 9000", "bunx wrangler@4 dev",
                        "wrangler --config wrangler.toml dev", "node node_modules/wrangler/bin/wrangler.js dev",
                        "npx wrangler pages dev dist --port 9000",
                        'npx wrangler --config "my config.toml" pages dev dist',
                        'npx wrangler --config "my config.toml" dev', "bunx wrangler -c 'a b/c d.json' --local dev",
                        'npx wrangler --config="my config.toml" dev', "npx wrangler --env dev dev",
                        "npx wrangler --env dev pages dev dist",
                        """python -c "import subprocess; subprocess.run(['npx', 'wrangler', 'dev'])\""""):
            with self.subTest(command=command):
                message = self.assert_blocked("Bash", {"command": command}, cwd=self.reloop)
                self.assertIn("No se prende otro wrangler", message)
                self.assertIn("sandbox start", message)

    def test_naming_wrangler_without_starting_it_is_allowed(self):
        for command in ("npx wrangler --version 2>/dev/null", "npx wrangler deploy --dry-run --env dev",
                        "npx wrangler --env dev deploy --dry-run", "npx wrangler -e dev r2 bucket list",
                        "grep -rn 'wrangler dev' web/src", "git log --grep 'wrangler dev'", "bun run dev"):
            with self.subTest(command=command):
                self.assert_allowed("Bash", {"command": command}, cwd=self.reloop)

    def test_wrangler_in_the_sandbox_copy_is_allowed(self):
        copy = self.start_sandbox()
        self.assert_allowed("Bash", {"command": "npx wrangler dev -c dist/reloop/wrangler.json"}, cwd=copy)


class BlockMessageTest(GuardTestCase):
    def blocked_message_for(self, name):
        return self.assert_blocked("Edit", {"file_path": os.path.join(self.dist, name)})

    def test_message_points_each_dist_file_to_its_source(self):
        sources = {
            SERVER_FILE: os.path.join(self.web, "src", "server"),
            os.path.join("reloop", "wrangler.json"): os.path.join(self.web, "src", "server"),
            os.path.join("client", "mp4fix.js"): os.path.join(self.web, "public", "mp4fix.js"),
            os.path.join("client", "fuentes", "shrikhand.woff2"):
                os.path.join(self.web, "public", "fuentes", "shrikhand.woff2"),
            os.path.join("client", "reloop-app.html"): os.path.join(self.web, "reloop-app.html"),
            os.path.join("client", "reloop-app", "reloop-app.js"): os.path.join(self.web, "src", "app"),
            os.path.join("client", "comun.js"): os.path.join(self.web, "src", "comun.ts"),
            "client": self.web,
        }
        for name, source in sources.items():
            with self.subTest(file=name):
                message = self.blocked_message_for(name)
                self.assertIn(guard.TARGET_LINE.format(path=source), message.splitlines(),
                              f"ERROR: el aviso por dist/{name} no dice que se edite {source}.\n{message}\n"
                              "POR QUÉ: quien lo lee necesita saber qué fuente arma ese archivo. CÓMO: revisá "
                              "_source_of y las constantes de reloop/dist en hooks/reloop_live_edit_guard.py.")

    def test_message_without_sandbox_says_how_to_apply_the_change(self):
        message = self.blocked_message_for(SERVER_FILE)
        self.assertIn("reloop.py build", message)
        self.assertIn("sandbox start", message)
        self.assertNotIn(f"127.0.0.1:{SANDBOX_PORT}", message)

    def test_message_with_a_running_sandbox_points_to_its_sources(self):
        copy = self.start_sandbox()
        message = self.blocked_message_for(SERVER_FILE)
        self.assertIn(f"http://127.0.0.1:{SANDBOX_PORT}", message)
        self.assertIn(guard.TARGET_LINE.format(path=os.path.join(copy, "web", "src", "server")),
                      message.splitlines())
        self.assertIn("sandbox deploy --yes", message)

    def test_a_sandbox_without_its_sources_counts_as_not_running(self):
        self.start_sandbox(with_sources=False)
        message = self.blocked_message_for(SERVER_FILE)
        self.assertNotIn(f"127.0.0.1:{SANDBOX_PORT}", message)
        self.assertIn("reloop.py build", message)


class EscapeHatchTest(GuardTestCase):
    def test_the_escape_variable_in_the_hook_environment_allows_everything(self):
        environment = dict(self.environment, **{guard.ESCAPE_VARIABLE: "1"})
        exit_code, _ = self.run_guard("Edit", {"file_path": os.path.join(self.dist, SERVER_FILE)},
                                      environment=environment)
        self.assertEqual(exit_code, guard.EXIT_ALLOW)

    def test_the_escape_variable_written_in_the_command_does_not(self):
        self.assert_blocked("Bash", {"command": f"RELOOP_ALLOW_LIVE_EDIT=1 cp x.js '{self.dist}/app.js'"})


class RealReloopContractTest(unittest.TestCase):
    """El guardián contra el Reloop de esta compu: lo que compila Vite y el comando con que lo prende reloop.py."""

    WITHOUT_SOURCE = {".assetsignore"}   # lo escribe @cloudflare/vite-plugin: no sale de ninguna fuente

    def setUp(self):
        self.paths = guard.reloop_paths({})
        self.sources = os.path.join(self.paths.reloop, guard.SOURCES_FOLDER_NAME)

    def test_every_compiled_file_points_to_a_source_that_exists(self):
        if not os.path.isdir(self.paths.live):
            self.skipTest("Reloop no está compilado en esta compu")
        for folder, _, names in os.walk(self.paths.live):
            for name in set(names) - self.WITHOUT_SOURCE:
                relative = os.path.relpath(os.path.join(folder, name), self.paths.live)
                source = guard._source_of(relative)
                with self.subTest(file=relative):
                    self.assertTrue(source != os.curdir and os.path.exists(os.path.join(self.sources, source)),
                                    f"ERROR: el guardián dice que dist/{relative} sale de web/{source}. POR QUÉ: cambió "
                                    "lo que compila Reloop y el aviso manda a un archivo equivocado. CÓMO: compará "
                                    "reloop/vite.config.ts del kit con _source_of en hooks/reloop_live_edit_guard.py.")

    def test_the_command_that_starts_reloop_is_blocked_inside_it(self):
        tools = os.path.join(self.paths.kit, "tools")
        if not os.path.isfile(os.path.join(tools, "reloop_build.py")):
            self.skipTest("el kit no está instalado en esta compu")
        code = "import json, reloop_build; print(json.dumps(reloop_build.server_command(9000, 'data')))"
        result = subprocess.run([sys.executable, "-B", "-c", code], cwd=tools, capture_output=True, text=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        command = shlex.join(json.loads(result.stdout))
        exit_code, _ = guard.run({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": self.paths.reloop}, {})
        self.assertEqual(exit_code, guard.EXIT_BLOCK,
                         f"ERROR: el guardián deja prender otro Reloop con «{command}». POR QUÉ: comparte .wrangler/ con "
                         "el que está andando y lo cuelga. CÓMO: compará server_command en tools/reloop_build.py del kit "
                         "con _starts_wrangler_dev en hooks/reloop_live_edit_guard.py.")


class HookProcessTest(GuardTestCase):
    """El hook como lo corre Claude Code: JSON por stdin, exit code y aviso en stderr."""

    def run_process(self, payload):
        environment = {key: value for key, value in os.environ.items() if key != guard.ESCAPE_VARIABLE}
        environment.update(self.environment)
        return subprocess.run([sys.executable, HOOK_PATH], input=json.dumps(payload).encode("utf-8"),
                              capture_output=True, env=environment, timeout=30)

    def test_a_blocked_call_exits_2_with_the_message_in_utf8(self):
        result = self.run_process({"tool_name": "Edit", "cwd": self.kit,
                                   "tool_input": {"file_path": os.path.join(self.dist, SERVER_FILE)}})
        self.assertEqual(result.returncode, guard.EXIT_BLOCK, result.stderr)
        self.assertIn("está sirviendo", result.stderr.decode("utf-8"),
                      "ERROR: el aviso no sale en UTF-8. POR QUÉ: Claude Code lo lee así y las tildes se rompen. "
                      "CÓMO: main() tiene que escribir stderr.buffer con encode('utf-8').")

    def test_an_allowed_call_exits_0_silently(self):
        result = self.run_process({"tool_name": "Edit", "cwd": self.kit,
                                   "tool_input": {"file_path": os.path.join(self.web, "review.html")}})
        self.assertEqual(result.returncode, guard.EXIT_ALLOW, result.stderr)
        self.assertEqual(result.stderr, b"")

    def test_a_malformed_call_that_names_dist_fails_closed(self):
        result = self.run_process({"tool_name": "Bash", "cwd": self.reloop,
                                   "tool_input": {"command": ["cp", "x", "reloop/dist/app.js"]}})
        self.assertEqual(result.returncode, guard.EXIT_BLOCK, result.stderr)

    def test_an_empty_stdin_is_allowed(self):
        result = subprocess.run([sys.executable, HOOK_PATH], input=b"", capture_output=True, timeout=30)
        self.assertEqual(result.returncode, guard.EXIT_ALLOW, result.stderr)


if __name__ == "__main__":
    unittest.main()
