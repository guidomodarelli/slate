"""Claude Code PreToolUse hook: the files the running Reloop serves are never written by hand.

The running Reloop serves ``~/ekia/reloop/dist``, the build output of the sources in ``~/ekia/reloop/web``. Writing ``dist``
directly is risky: saving ``reloop/index.js`` (the compiled server) there makes the running Reloop reload and a bad edit
hangs it, and the next build overwrites whatever was written by hand anyway. Changes go to the sources (``reloop/web``)
and reach ``dist`` only through ``reloop.py build`` (it compiles apart and copies what changed, the server last) or
``reloop.py sandbox deploy`` (tested first in a copy on another port). Editing ``reloop/web`` is always allowed: it does not touch the running Reloop.

Blocked (exit code 2, with a message that says exactly what to do instead):
  * Edit, Write, MultiEdit and NotebookEdit on a file inside the live ``dist`` folder, in any spelling of the path.
  * Bash and PowerShell commands that write there (redirections, cp, mv, rm, Set-Content, Copy-Item, nested shells,
    best-effort python/node one-liners...). The folder is followed through cd, pushd, Set-Location and variables.
  * Starting a second ``wrangler dev`` (or ``wrangler pages dev``, or ``npm run dev``) from inside ``~/ekia/reloop``:
    it shares ``.wrangler/`` with the live Reloop and hangs it.

Always allowed: reads, anything in ``reloop/web``, ``reloop.py build`` and ``reloop.py sandbox ...`` (the sanctioned ways
to write ``dist``), ``reloop.py open/start/stop``, and anything inside the sandbox folder.

Escape hatch, for Guido only: start Claude Code with ``RELOOP_ALLOW_LIVE_EDIT=1`` in its environment. Writing the
variable inside a command does not work on purpose: the hook reads its own environment, which Claude cannot change.

Not covered (best effort): scripts saved to a file and then run (``python fix.py``), globs and paths built at run time.
"""
import json
import os
import re
import sys
import tempfile
from dataclasses import dataclass, field

HOOKS_FOLDER = os.path.dirname(os.path.abspath(__file__))
REPO_FOLDER = os.path.dirname(HOOKS_FOLDER)
sys.path.insert(0, os.path.join(REPO_FOLDER, "verification"))

from pre_upload_hook import basename_of, expand_variables, scan_commands, to_native_path  # noqa: E402

# ---------------------------------------------------------------- configuration
ESCAPE_VARIABLE = "RELOOP_ALLOW_LIVE_EDIT"
ESCAPE_VALUES = {"1", "true", "yes", "si", "sí"}
KIT_DIR_VARIABLE = "RELOOP_GUARD_KIT_DIR"   # tests point the guard to a fake kit
DEFAULT_KIT_DIR = os.path.join("~", "ekia")
RELOOP_FOLDER_NAME = "reloop"
LIVE_FOLDER_NAME = "dist"  # what the running Reloop serves (reloop.py start)
SOURCES_FOLDER_NAME = "web"  # Reloop's sources, in the kit and in the sandbox copy (tools/reloop_sandbox.py)
# What Vite writes in dist (reloop/vite.config.ts) and the sources it comes from, relative to web/
SERVER_OUTPUT_FOLDER = "reloop"             # dist/reloop: the compiled server
SERVER_SOURCES = os.path.join("src", "server")
CLIENT_OUTPUT_FOLDER = "client"             # dist/client: pages, the app's bundle and the static files
APP_OUTPUT_FOLDER = "reloop-app"            # dist/client/reloop-app: the React app's scripts and styles
APP_SOURCES = os.path.join("src", "app")
STATIC_SOURCES = "public"
# dist/client files built from one TypeScript file
GENERATED_SOURCES = {"comun.js": os.path.join("src", "comun.ts")}
SANDBOX_FOLDER_NAME = "reloop-sandbox"      # same layout as tools/reloop_sandbox.py (SANDBOX_ROOT, STATE_FILE)
STATE_FILE_NAME = "state.json"
TEMP_VARIABLES = ("TMPDIR", "TEMP", "TMP")  # the order tempfile.gettempdir() follows
EXIT_ALLOW = 0
EXIT_BLOCK = 2

FILE_TOOL_PATH_KEYS = {"Edit": "file_path", "Write": "file_path", "MultiEdit": "file_path",
                       "NotebookEdit": "notebook_path"}
SHELL_TOOLS = {"Bash": False, "PowerShell": True}   # tool name -> uses the PowerShell lexer

# ---------------------------------------------------------------- command vocabulary
EXECUTABLE_SUFFIXES = (".exe", ".cmd", ".bat", ".ps1", ".js")
COMMAND_WRAPPERS = {"sudo", "command", "builtin", "exec", "nohup", "time", "env", "xargs", "nice"}
# PowerShell's filesystem provider accepts both separators even on POSIX. Native executables keep literal paths.
POWERSHELL_DESTINATIONS = {"copy", "copy-item", "cpi", "expand-archive"}
POWERSHELL_REMOVALS = {"move", "move-item", "mi", "rename-item", "ren", "rni", "del", "erase", "rd", "remove-item", "ri"}
POWERSHELL_WRITES = {"new-item", "ni", "tee-object", "set-content", "sc", "add-content", "ac", "out-file",
                     "clear-content", "clc"}
DESTINATION_COMMANDS = POWERSHELL_DESTINATIONS | {"cp", "install", "rsync", "scp", "ln", "xcopy", "robocopy"}
REMOVING_COMMANDS = POWERSHELL_REMOVALS | {"mv", "rename", "rm", "rmdir", "unlink", "shred"}
WRITING_COMMANDS = POWERSHELL_WRITES | {"touch", "truncate", "mkdir", "md", "tee", "chmod", "chown", "patch", "dd"}
IN_PLACE_COMMANDS = {"sed", "perl", "ruby"}
IN_PLACE_FLAG = re.compile(r"^(-[A-Za-z]*i.*|--in-place.*)$")
DESTINATION_PARAMETERS = ("-destination", "-destinationpath")
TARGET_DIRECTORY_OPTIONS = ("-t", "--target-directory")
WINDOWS_SWITCH = re.compile(r"^/[A-Za-z0-9]+(:\S*)?$")   # /E, /MIR, /R:3 (robocopy, xcopy); not /c/Users/...
DD_OUTPUT_PREFIX = "of="
FIND_ACTIONS = {"-delete", "-exec", "-execdir", "-ok", "-okdir"}
GIT_WRITE_SUBCOMMANDS = {"checkout", "restore", "reset", "stash", "clean", "rm", "mv"}
GIT_OPTIONS_WITH_VALUE = {"-c", "--git-dir", "--work-tree", "--namespace"}
GIT_FOLDER_OPTION = "-C"
SHELL_INTERPRETERS = {"bash", "sh", "zsh", "dash"}
POWERSHELL_INTERPRETERS = {"pwsh", "powershell"}
POWERSHELL_COMMAND_FLAGS = {"-c", "-command"}
CMD_INTERPRETER = "cmd"
CMD_COMMAND_FLAGS = {"/c", "/k"}
CODE_INTERPRETERS = {"python", "python3", "py", "pythonw", "node", "deno", "bun", "perl", "ruby"}
INLINE_CODE_FLAGS = {"-c", "-e", "--eval", "-p", "--print", "-"}
HEREDOC_MARK = "<<"
PACKAGE_MANAGERS = {"npm", "pnpm", "yarn"}
PACKAGE_DEV_SCRIPTS = {"dev", "start"}
PACKAGE_FOLDER_OPTIONS = {"--prefix", "-C", "--dir", "--cwd"}
WORKING_DIRECTORY_PARAMETERS = ("-workingdirectory",)
# «wrangler pages dev» anywhere in the command, also inside inline code
WRANGLER_PAGES_DEV_TEXT = re.compile(r"wrangler(\.js|\.cmd)?\b.*\bpages\b.*\bdev\b", re.IGNORECASE | re.DOTALL)
# What separates the arguments written inside a single word (Start-Process -ArgumentList "wrangler dev", inline code)
TEXT_SEPARATORS = re.compile(r"""[\s"',;()\[\]]+""")
WRANGLER_PROGRAM = re.compile(r"wrangler(\.js|\.cmd)?(@.+)?", re.IGNORECASE)
WRANGLER_DEV_SUBCOMMAND = "dev"
WRANGLER_PAGES_SUBCOMMAND = "pages"
WRANGLER_OPTIONS_WITH_VALUE = {"-c", "--config", "-e", "--env", "--env-file", "--cwd"}   # the ones that go before dev
# They only name wrangler in a text (a search, a commit message): they never start it
TEXT_COMMANDS = {"grep", "rg", "ag", "echo", "printf", "git", "gh", "cat", "head", "tail", "sed", "awk", "select-string",
                 "write-output", "write-host"}
SANDBOX_SCRIPTS = {"reloop.py", "reloop_sandbox.py"}
SANDBOX_ACTION = "sandbox"
CMD_VARIABLE = re.compile(r"%(?P<name>[A-Za-z_][A-Za-z0-9_]*)%")
REDIRECTION_WORD = re.compile(r"^(?:\d*|\*|&)(?:>>?\|?)(?P<target>.*)$")
QUOTES = "\"'"
WORD_BREAKS = set(" \t\r\n;&|()<>")
# Code that writes, deletes or moves a file (python, node, perl, .NET from PowerShell).
CODE_WRITE_PATTERN = re.compile(
    r"\bopen\s*\([^,()]*,\s*(?:mode\s*=\s*)?['\"][rbt]*[wax]"
    r"|\.open\s*\(\s*(?:mode\s*=\s*)?['\"][rbt]*[wax]"
    r"|\.write_(?:text|bytes)\s*\("
    r"|\bshutil\.(?:copy\w*|move|rmtree)\b"
    r"|\bos\.(?:remove|unlink|rename|replace|rmdir|removedirs|makedirs|mkdir)\b"
    r"|\.(?:unlink|rmdir|touch|mkdir)\s*\("
    r"|\b(?:writeFile|appendFile|copyFile|createWriteStream|rename|unlink|rm|mkdir|cp)(?:Sync)?\s*\("
    r"|::(?:Write\w*|Append\w*|Copy|Move|Delete|Create\w*|Replace)\s*\(",
    re.IGNORECASE)

# ---------------------------------------------------------------- messages (Spanish: Guido and Claude read them)
BLOCK_HEADER = ("Reloop real protegido (hooks/reloop_live_edit_guard.py): reloop/dist es lo que está sirviendo y se arma "
                "solo desde las fuentes. No se escribe a mano: un error lo cuelga y el próximo build lo pisa.")
RUNNING_SANDBOX_ADVICE = ("Hay una copia de prueba en {link}. Hacé el cambio en sus fuentes:\n{targets}\n"
                          "Compilala con «sandbox build», probala y, cuando ande, pasala a Reloop real con:\n  {deploy}")
NO_SANDBOX_ADVICE = ("Hacé el cambio en las fuentes de Reloop:\n{targets}\n"
                     "Y aplicalo a Reloop real con:\n  {build}\n"
                     "Si es un cambio riesgoso del servidor, probalo antes en una copia: {start} (y {deploy} cuando ande).")
WRANGLER_ADVICE = ("No se prende otro wrangler en {reloop}: comparte .wrangler/ con Reloop real y lo cuelga.\n"
                   "Para probar un cambio, usá la copia de prueba: {start}\n"
                   "Para Reloop real están «reloop.py open», «start» y «stop».")
TARGET_LINE = "  {path}"
UNKNOWN_SANDBOX_LINK = "otro puerto"


@dataclass
class ReloopPaths:
    """Where the live Reloop and the sandbox live, plus the environment the hook was started with."""
    kit: str
    reloop: str
    live: str
    environment: dict = field(default_factory=dict)


@dataclass
class Finding:
    """Something the command or tool call would do to the live Reloop: write a path, or start a second wrangler."""
    kind: str            # WRITE or WRANGLER
    origin: str
    path: str = None


WRITE = "write"
WRANGLER = "wrangler"


# ---------------------------------------------------------------- paths
def reloop_paths(environment):
    """The live Reloop folders for this environment (``RELOOP_GUARD_KIT_DIR`` moves them, for tests)."""
    kit = os.path.abspath(os.path.expanduser(environment.get(KIT_DIR_VARIABLE) or DEFAULT_KIT_DIR))
    reloop = os.path.join(kit, RELOOP_FOLDER_NAME)
    return ReloopPaths(kit=kit, reloop=reloop, live=os.path.join(reloop, LIVE_FOLDER_NAME), environment=dict(environment))


def comparable(path):
    """The path in a form that compares equal for every spelling (case and slashes folded on Windows)."""
    return os.path.normcase(os.path.normpath(os.path.abspath(path)))


def is_inside(path, root):
    """True when path is root or lies under it."""
    path, root = comparable(path), comparable(root)
    return path == root or path.startswith(root.rstrip(os.sep) + os.sep)


def is_related(path, root):
    """True when path is inside root or contains it (deleting ~/ekia also deletes Reloop's public folder)."""
    return is_inside(path, root) or is_inside(root, path)


def resolve(text, folder, variables=None, *, powershell=False):
    """Absolute native path of a word as the shell would see it: variables ($HOME, $env:X, %X%), ~ and /c/...; None
    when it cannot be known (an unknown variable, or a relative path with an unknown folder)."""
    if not text:
        return None
    text = CMD_VARIABLE.sub(lambda match: os.environ.get(match["name"], match.group(0)), text)
    expanded, unresolved = expand_variables(text, variables or {})
    if unresolved:
        return None
    return to_native_path(expanded, folder, powershell=powershell)


def file_path_of(text, folder):
    """Path given to a file tool (Edit, Write…), resolved against the session folder."""
    return resolve(text, folder or os.getcwd())


# ---------------------------------------------------------------- sandbox state
def _temp_roots(environment):
    roots = []
    for name in TEMP_VARIABLES:
        value = environment.get(name)
        if value:
            roots.append(to_native_path(value, None) or value)
    if not roots:
        roots.append(tempfile.gettempdir())
    unique = []
    for root in roots:
        if root and comparable(root) not in {comparable(seen) for seen in unique}:
            unique.append(root)
    return unique


def sandbox_root(environment):
    """The folder reloop_sandbox.py keeps its copies in (``<temp>/reloop-sandbox``)."""
    return os.path.join(_temp_roots(environment)[0], SANDBOX_FOLDER_NAME)


def running_sandbox(environment):
    """The state of the sandbox copy (reloop_sandbox.py's state.json) when its web folder still exists, else None."""
    for root in _temp_roots(environment):
        state_path = os.path.join(root, SANDBOX_FOLDER_NAME, STATE_FILE_NAME)
        try:
            with open(state_path, encoding="utf-8") as state_file:
                state = json.load(state_file)
        except (OSError, ValueError):
            continue
        if isinstance(state, dict) and isinstance(state.get("dir"), str) and \
                os.path.isdir(os.path.join(state["dir"], SOURCES_FOLDER_NAME)):
            return state
    return None


# ---------------------------------------------------------------- shell commands
def command_name(word):
    """Lowercase command name without folder or executable suffix (``C:/x/python.exe`` -> ``python``)."""
    name = basename_of(word).lower()
    for suffix in EXECUTABLE_SUFFIXES:
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return name


def _read_word(command, index, escape):
    """The word that starts at index (quotes removed) and the index right after it."""
    characters, quote = [], None
    while index < len(command):
        character = command[index]
        if quote:
            if character == escape and quote == '"' and index + 1 < len(command):
                characters.append(command[index + 1])
                index += 2
                continue
            if character == quote:
                quote = None
            else:
                characters.append(character)
            index += 1
            continue
        if character in WORD_BREAKS:
            break
        if character in QUOTES:
            quote = character
        elif character == escape and index + 1 < len(command):
            characters.append(command[index + 1])
            index += 1
        else:
            characters.append(character)
        index += 1
    return "".join(characters), index


def unquoted_redirection_targets(command, powershell):
    """Targets of the ``>`` / ``>>`` redirections written outside quotes (``grep ">" file`` has none)."""
    escape = "`" if powershell else "\\"
    targets, index, quote = set(), 0, None
    while index < len(command):
        character = command[index]
        if quote:
            if character == escape and quote == '"':
                index += 2
                continue
            if character == quote:
                quote = None
            index += 1
            continue
        if character == escape:
            index += 2
            continue
        if character in QUOTES:
            quote = character
            index += 1
            continue
        if character == ">":
            index += 1
            while index < len(command) and command[index] in ">|":
                index += 1
            while index < len(command) and command[index] in " \t":
                index += 1
            if index < len(command) and command[index] == "&":   # 2>&1: a stream, not a file
                continue
            target, index = _read_word(command, index, escape)
            if target:
                targets.add(target)
            continue
        index += 1
    return targets


def _split_redirections(words, redirection_targets):
    """(arguments without redirections, redirection targets that really are unquoted redirections)."""
    arguments, targets, index = [], [], 0
    while index < len(words):
        word = words[index]
        match = REDIRECTION_WORD.match(word) if word[:1].isdigit() or word[:1] in ">*&" else None
        if match and ">" in word:
            target = match["target"]
            if not target and index + 1 < len(words):
                index += 1
                target = words[index]
            if target and not target.startswith("&") and target in redirection_targets:
                targets.append(target)
            index += 1
            continue
        arguments.append(word)
        index += 1
    return arguments, targets


def _unwrap(words):
    """Drops sudo, env VAR=value, xargs and similar wrappers in front of the real command."""
    while words and command_name(words[0]) in COMMAND_WRAPPERS:
        words = words[1:]
        while words and (words[0].startswith("-") or ("=" in words[0] and not words[0].startswith(("/", "~")))):
            words = words[1:]
    return words


def _path_arguments(arguments):
    """Arguments that may name a file: positionals and the values of ``--option=value``."""
    paths = []
    for argument in arguments:
        if argument.startswith("--") and "=" in argument:
            paths.append(argument.split("=", 1)[1])
        elif not argument.startswith("-"):
            paths.append(argument)
    return paths


def _parameter_value(arguments, names):
    """Value of a PowerShell parameter (abbreviations allowed) or of a short/long option, else None."""
    for index, argument in enumerate(arguments):
        lowered = argument.lower()
        if "=" in lowered and lowered.split("=", 1)[0] in names:
            return argument.split("=", 1)[1]
        if lowered.startswith("-") and len(lowered) > 2 and any(name.startswith(lowered) for name in names) \
                and index + 1 < len(arguments):
            return arguments[index + 1]
        if lowered in names and index + 1 < len(arguments):
            return arguments[index + 1]
    return None


def _destination_of(name, arguments):
    """Where a copy-like command writes."""
    if name in ("xcopy", "robocopy"):
        positionals = [argument for argument in arguments if not WINDOWS_SWITCH.match(argument)]
        if name == "robocopy":
            return positionals[1] if len(positionals) > 1 else None
        return positionals[-1] if positionals else None
    explicit = _parameter_value(arguments, DESTINATION_PARAMETERS + TARGET_DIRECTORY_OPTIONS)
    if explicit:
        return explicit
    positionals = _path_arguments(arguments)
    return positionals[-1] if positionals else None


def _mentions_public(text, paths, folder):
    """Does a piece of code name the live public folder (any spelling, or relative from the Reloop folder)?"""
    tail = re.escape(os.path.basename(paths.kit)) + r"[\\/]+" + RELOOP_FOLDER_NAME + r"[\\/]+" + LIVE_FOLDER_NAME
    if re.search(tail, text, re.IGNORECASE):
        return True
    if folder and is_inside(folder, paths.live):
        return True
    return bool(folder and is_inside(folder, paths.reloop) and re.search(r"\bdist\b", text, re.IGNORECASE))


def _public_path_in_code(text, paths, folder):
    """The first path into the live public folder written in a piece of code (or the folder itself)."""
    tail = re.escape(os.path.basename(paths.kit)) + r"[\\/]+" + RELOOP_FOLDER_NAME + r"[\\/]+" + LIVE_FOLDER_NAME
    match = re.search(r"[^\s'\"()]*" + tail + r"[^\s'\"(),;]*", text, re.IGNORECASE)
    if match:
        candidate = resolve(match.group(0), folder)
        if candidate and is_inside(candidate, paths.live):
            return candidate
    return paths.live


def _starts_wrangler_dev(words):
    """True for «wrangler [options] [pages] [options] dev», one shell word at a time: an option's value can have spaces."""
    programs = [index for index, word in enumerate(words) if WRANGLER_PROGRAM.fullmatch(basename_of(word))]
    if not programs:
        return False
    previous_option = None
    for word in words[programs[0] + 1:]:
        lowered = word.lower()
        if previous_option in WRANGLER_OPTIONS_WITH_VALUE:   # its value, even when it is «dev» (--env dev)
            previous_option = None
        elif lowered == WRANGLER_DEV_SUBCOMMAND:
            return True
        elif word.startswith("-"):
            previous_option = lowered if "=" not in word else None
        elif lowered == WRANGLER_PAGES_SUBCOMMAND or previous_option:   # an unknown option may take a value too
            previous_option = None
        else:
            return False   # another subcommand (deploy, r2...)
    return False


class CommandScanner:
    """Finds what each simple command would do to the live Reloop; scan_commands calls it once per simple command."""

    def __init__(self, paths, raw_command, powershell):
        self.paths = paths
        self.raw_command = raw_command
        self.powershell = powershell
        self.redirection_targets = unquoted_redirection_targets(raw_command, powershell)

    def __call__(self, words, folder, variables):
        findings = []
        words, redirections = _split_redirections(words, self.redirection_targets)
        for target in redirections:
            self._add_write(findings, target, folder, variables, "redirección >", provider_path=True)
        words = _unwrap(words)
        if not words:
            return findings
        name, arguments = command_name(words[0]), words[1:]
        if self._is_sandbox_command(words):
            return findings
        findings += self._wrangler(words, name, arguments, folder, variables)
        if name in DESTINATION_COMMANDS:
            self._add_write(findings, _destination_of(name, arguments), folder, variables, words[0],
                            provider_path=name in POWERSHELL_DESTINATIONS)
        elif name in REMOVING_COMMANDS:
            for argument in _path_arguments(arguments):
                self._add_write(findings, argument, folder, variables, words[0], related=True,
                                provider_path=name in POWERSHELL_REMOVALS)
        elif name in WRITING_COMMANDS:
            for argument in _path_arguments(arguments):
                if name == "dd":
                    if not argument.startswith(DD_OUTPUT_PREFIX):
                        continue
                    argument = argument[len(DD_OUTPUT_PREFIX):]
                self._add_write(findings, argument, folder, variables, words[0], provider_path=name in POWERSHELL_WRITES)
        elif name in IN_PLACE_COMMANDS and any(IN_PLACE_FLAG.match(argument) for argument in arguments):
            for argument in _path_arguments(arguments):
                self._add_write(findings, argument, folder, variables, f"{words[0]} -i")
        elif name == "find" and FIND_ACTIONS & {argument.lower() for argument in arguments}:
            for argument in arguments:
                if argument.startswith(("-", "(", ")", "!", "{")) or argument in (";", "\\;", "+"):
                    break
                self._add_write(findings, argument, folder, variables, "find", related=True)
        elif name == "git":
            findings += self._git(arguments, folder, variables)
        elif name in SHELL_INTERPRETERS:
            findings += self._nested(arguments, folder, powershell=False, flags=None)
        elif name in POWERSHELL_INTERPRETERS:
            findings += self._nested(arguments, folder, powershell=True, flags=POWERSHELL_COMMAND_FLAGS)
        elif name == CMD_INTERPRETER:
            findings += self._nested(arguments, folder, powershell=True, flags=CMD_COMMAND_FLAGS)
        elif name in CODE_INTERPRETERS:
            findings += self._inline_code(words, arguments, folder)
        elif words[0].startswith("[") and CODE_WRITE_PATTERN.search(" ".join(words)):   # [IO.File]::WriteAllText(...)
            code = " ".join(words)
            if _mentions_public(code, self.paths, folder):
                findings.append(Finding(WRITE, ".NET", _public_path_in_code(code, self.paths, folder)))
        return findings

    # -- helpers
    def _add_write(self, findings, text, folder, variables, origin, *, related=False, provider_path=False):
        path = resolve(text, folder, variables, powershell=self.powershell and provider_path)
        if path is None:
            return
        touches = is_related(path, self.paths.live) if related else is_inside(path, self.paths.live)
        if touches:
            findings.append(Finding(WRITE, origin, path if is_inside(path, self.paths.live) else self.paths.live))

    @staticmethod
    def _is_sandbox_command(words):
        for index, word in enumerate(words[:-1]):
            if basename_of(word).lower() in SANDBOX_SCRIPTS and words[index + 1].lower() == SANDBOX_ACTION:
                return True
        return any(basename_of(word).lower() == "reloop_sandbox.py" for word in words)

    def _wrangler(self, words, name, arguments, folder, variables):
        """A second ``wrangler dev`` (or ``npm run dev``) started inside the Reloop folder."""
        if name in TEXT_COMMANDS:
            return []
        text = " ".join(words)
        starts_dev = (_starts_wrangler_dev(words) or _starts_wrangler_dev(TEXT_SEPARATORS.split(text))
                      or bool(WRANGLER_PAGES_DEV_TEXT.search(text)))
        run_folder = folder
        if name in PACKAGE_MANAGERS:
            lowered = [argument.lower() for argument in arguments]
            script = lowered[1] if lowered[:1] == ["run"] and len(lowered) > 1 else (lowered[0] if lowered else "")
            starts_dev = starts_dev or script in PACKAGE_DEV_SCRIPTS or any(word in PACKAGE_DEV_SCRIPTS for word in lowered[:2])
            prefix = _parameter_value(arguments, tuple(PACKAGE_FOLDER_OPTIONS))
            if prefix:
                run_folder = resolve(prefix, folder, variables)
        if not starts_dev:
            return []
        working_directory = _parameter_value(arguments, WORKING_DIRECTORY_PARAMETERS)
        if working_directory:
            run_folder = resolve(working_directory, folder, variables)
        if run_folder and is_inside(run_folder, self.paths.reloop):
            return [Finding(WRANGLER, " ".join(words[:4]))]
        return []

    def _git(self, arguments, folder, variables):
        git_folder, index = folder, 0
        while index < len(arguments) and arguments[index].startswith("-"):
            option = arguments[index]
            if option == GIT_FOLDER_OPTION and index + 1 < len(arguments):
                git_folder = resolve(arguments[index + 1], folder, variables)
                index += 2
            elif option in GIT_OPTIONS_WITH_VALUE and index + 1 < len(arguments):
                index += 2
            else:
                index += 1
        if index >= len(arguments) or arguments[index].lower() not in GIT_WRITE_SUBCOMMANDS:
            return []
        findings = []
        for argument in _path_arguments(arguments[index + 1:]):
            self._add_write(findings, argument, git_folder, variables, f"git {arguments[index]}", related=True)
        return findings

    def _nested(self, arguments, folder, powershell, flags):
        """``bash -c "..."``, ``powershell -Command "..."`` and ``cmd /c ...``: the inner command is checked too."""
        for index, argument in enumerate(arguments):
            lowered = argument.lower()
            is_flag = (lowered in flags) if flags else (lowered.startswith("-") and not lowered.startswith("--")
                                                         and "c" in lowered)
            if is_flag and index + 1 < len(arguments):
                inner = " ".join(arguments[index + 1:]) if powershell else arguments[index + 1]
                return scan(inner, folder, powershell, self.paths)
        return []

    def _inline_code(self, words, arguments, folder):
        """python -c / node -e / heredocs: best effort, the code must name the public folder and write a file."""
        lowered = {argument.lower() for argument in arguments}
        inline = bool(lowered & INLINE_CODE_FLAGS) or HEREDOC_MARK in self.raw_command
        if not inline:
            return []
        code = self.raw_command
        if CODE_WRITE_PATTERN.search(code) and _mentions_public(code, self.paths, folder):
            return [Finding(WRITE, f"{words[0]} (código)", _public_path_in_code(code, self.paths, folder))]
        return []


def scan(command, folder, powershell, paths):
    """Every finding of a Bash or PowerShell command, following cd, pushd, Set-Location and variables."""
    return scan_commands(command, folder, powershell, CommandScanner(paths, command, powershell),
                         skipped_commands=frozenset())


def worth_scanning(text, folder, paths):
    """Fast filter: only commands that name Reloop, its public folder or wrangler, or run inside the kit, are parsed."""
    lowered = text.lower()
    if any(word in lowered for word in (LIVE_FOLDER_NAME, RELOOP_FOLDER_NAME, "wrangler")):
        return True
    return bool(folder and is_related(folder, paths.live))


# ---------------------------------------------------------------- messages
def _command_line(paths, *arguments):
    """A command line that works the same in Bash and PowerShell (absolute paths with forward slashes)."""
    windows = os.name == "nt"
    python = os.path.join(paths.kit, "python", "Scripts", "python.exe") if windows else \
        os.path.join(paths.kit, "python", "bin", "python")
    reloop_script = os.path.join(paths.kit, "tools", "reloop.py")
    parts = [part.replace("\\", "/") for part in (python, reloop_script)]
    parts = [f'"{part}"' if " " in part else part for part in parts]
    return " ".join(parts + list(arguments))


def _source_of(relative):
    """What to edit in web/ instead of a dist file: the server and the app are bundles of a whole folder, pages stay at
    web/<name>, comun.js comes from its TypeScript and the rest is copied from web/public/."""
    output_folder, *inner = relative.replace("\\", "/").split("/")
    if output_folder == SERVER_OUTPUT_FOLDER:
        return SERVER_SOURCES
    if output_folder != CLIENT_OUTPUT_FOLDER or not inner:
        return os.curdir
    name = "/".join(inner)
    if name in GENERATED_SOURCES:
        return GENERATED_SOURCES[name]
    if inner[0] == APP_OUTPUT_FOLDER:
        return APP_SOURCES
    if len(inner) == 1 and name.lower().endswith(".html"):
        return name
    return os.path.join(STATIC_SOURCES, *inner)


def _source_target_lines(findings, paths, sources_root):
    """The source files to change instead of the dist files that were going to be written."""
    lines = []
    for finding in findings:
        relative = os.path.relpath(finding.path, paths.live) if finding.path else os.curdir
        target = sources_root if relative == os.curdir else \
            os.path.normpath(os.path.join(sources_root, _source_of(relative)))
        line = TARGET_LINE.format(path=target)
        if line not in lines:
            lines.append(line)
    return "\n".join(lines)


def block_message(findings, paths):
    """What Claude reads when the hook blocks: what was stopped and the exact steps to do it through the sandbox."""
    start = _command_line(paths, "sandbox", "start")
    deploy = _command_line(paths, "sandbox", "deploy", "--yes")
    build = _command_line(paths, "build")
    sections = [BLOCK_HEADER]
    writes = [finding for finding in findings if finding.kind == WRITE]
    if writes:
        origins = ", ".join(dict.fromkeys(f"«{finding.origin}»" for finding in writes))
        sections.append(f"Lo frené: {origins} escribe en {paths.live}.")
        state = running_sandbox(paths.environment)
        if state:
            port = state.get("port")
            link = f"http://127.0.0.1:{port}" if port else UNKNOWN_SANDBOX_LINK
            sandbox_sources = os.path.join(state["dir"], SOURCES_FOLDER_NAME)
            sections.append(RUNNING_SANDBOX_ADVICE.format(link=link, deploy=deploy,
                                                          targets=_source_target_lines(writes, paths, sandbox_sources)))
        else:
            kit_sources = os.path.join(paths.reloop, SOURCES_FOLDER_NAME)
            sections.append(NO_SANDBOX_ADVICE.format(start=start, deploy=deploy, build=build,
                                                     targets=_source_target_lines(writes, paths, kit_sources)))
    if any(finding.kind == WRANGLER for finding in findings):
        sections.append(WRANGLER_ADVICE.format(reloop=paths.reloop, start=start))
    return "\n\n".join(sections) + "\n"


# ---------------------------------------------------------------- hook entry points
def _escape_hatch_open(environment):
    return str(environment.get(ESCAPE_VARIABLE, "")).strip().lower() in ESCAPE_VALUES


def findings_of(payload, paths):
    """What the tool call would do to the live Reloop (empty when it leaves it alone)."""
    tool_name = payload.get("tool_name") or ""
    tool_input = payload.get("tool_input") or {}
    if not isinstance(tool_input, dict):
        raise ValueError(f"reloop_live_edit_guard: «tool_input» no es un objeto ({str(tool_input)[:80]})")
    folder = payload.get("cwd") or os.getcwd()
    if tool_name in FILE_TOOL_PATH_KEYS:
        target = tool_input.get(FILE_TOOL_PATH_KEYS[tool_name]) or tool_input.get("file_path")
        path = file_path_of(target, folder) if isinstance(target, str) else None
        return [Finding(WRITE, tool_name, path)] if path and is_inside(path, paths.live) else []
    if tool_name in SHELL_TOOLS:
        command = tool_input.get("command", "")
        if not isinstance(command, str):
            raise ValueError(f"reloop_live_edit_guard: «command» no es texto ({str(command)[:80]})")
        if not worth_scanning(command, folder, paths):
            return []
        return scan(command, folder, SHELL_TOOLS[tool_name], paths)
    return []


def run(payload, environment=None):
    """(exit code, message for Claude) for one PreToolUse payload."""
    environment = os.environ if environment is None else environment
    if _escape_hatch_open(environment):
        return EXIT_ALLOW, ""
    paths = reloop_paths(environment)
    findings = findings_of(payload, paths)
    if not findings:
        return EXIT_ALLOW, ""
    return EXIT_BLOCK, block_message(findings, paths)


def main():
    raw = sys.stdin.buffer.read().decode("utf-8", errors="replace")
    try:
        exit_code, message = run(json.loads(raw) if raw.strip() else {})
    except Exception as error:   # fail closed only when the call names Reloop's files; never jam everything else
        lowered = raw.lower()
        if _escape_hatch_open(os.environ) or not (RELOOP_FOLDER_NAME in lowered and LIVE_FOLDER_NAME in lowered):
            return EXIT_ALLOW
        exit_code = EXIT_BLOCK
        message = (f"{BLOCK_HEADER}\n\nEl guardián no pudo revisar este paso ({type(error).__name__}: {error}). "
                   f"Hacé el cambio en la copia de prueba: "
                   f"{_command_line(reloop_paths(os.environ), 'sandbox', 'start')}\n")
    if message:
        sys.stderr.buffer.write(message.encode("utf-8", errors="replace"))
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
