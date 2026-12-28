"""Validate references to observed artifacts without dereferencing user-provided URLs."""
import hashlib
import json
import re
from datetime import datetime, timezone
from html import unescape
from urllib.parse import unquote

from prompts import PENDING, PROMPT_START, incomplete, normalized_text
from references import REPOSITORY, VERSION, canonical_version, resolve, valid_commit

DIGEST = re.compile(r'[a-f0-9]{64}')
FLOATING = {'main', 'master', 'latest', 'head', 'current', 'tip', 'develop', 'stable', 'trunk', 'next'}
# Extract the action, without interpreting shell code or expanding any arguments.
REDIRECTION = re.compile(r"""(?:[0-9]*|&)(?:<{1,3}|>>?|<>)\s*(?:"[^"]*"|'[^']*'|(?:\\.|[^\s<>'"\\])+)\s*""")
# Only the leading action is instructional. The same words may be data later on.
# A redirection such as <input cat >output is not an angle-bracket prompt.
STEP_PROMPT = re.compile(r'(?:<[^<>]+>|\{\{[^{}]+\}\})(?=\s*(?:(?:[0-9]*|&)[<>]|[|;&#]|\Z))')
LIST_PREFIX = re.compile(r'(?:(?:[-+*]|[0-9]{1,9}[.)])\s+)?(?:\[[ xX]\](?:\s+|$))?')
ACTION_END = re.compile(r'(?<![0-9])[0-9]*[<>]|[|;#]|&&')
ACTION_MARKER = re.compile(r'(?:TODO|pendiente)(?:\b|_)', re.I)
BAD_ESCAPE = re.compile(r'%(?![a-fA-F0-9]{2})')
URL = re.compile(rf'https://github\.com/({REPOSITORY.pattern})/([^?\s]+)')
COMMENT = re.compile(r'issues/([1-9][0-9]*)#issuecomment-[1-9][0-9]*')
REVIEW = re.compile(r'pull/[1-9][0-9]*#(?:pullrequestreview-|discussion_r|issuecomment-)[1-9][0-9]*')
WORKFLOW = re.compile(r'actions/runs/[1-9][0-9]*')
BLOB = re.compile(r'blob/([0-9a-fA-F]{40})/([^#]+)')


def snapshot(current):
    """A reproducible identifier of the independently observed task, files and test inventory."""
    serialized = json.dumps(current, ensure_ascii=False, separators=(',', ':'), sort_keys=True, allow_nan=False)
    return hashlib.sha256(serialized.encode()).hexdigest()


def complete(value):
    return isinstance(value, str) and not incomplete(value)


def literal(value):
    """Keep shell operators and literal output separate from Markdown instructions."""
    return (isinstance(value, str)
            and any(character.isprintable() and not character.isspace() for character in value)
            and value.strip().casefold() not in {'...', '…', '<completar>', '<pendiente>', '<reemplazar>'})


def has_action(action):
    """Reject instructions and punctuation before a comment or shell operator."""
    if action.startswith(('[', '![')) and incomplete(action):
        return False
    if action.startswith(('//', '/*', '<!--')):
        return False
    # Inspect the leading instruction only. Never parse or run shell arguments.
    prefix = ACTION_END.split(action, maxsplit=1)[0]
    label = normalized_text(prefix.strip(" \t[]()'@+-_*:,"))
    return (any(character.isalnum() for character in label)
            and label.casefold() not in {'completar', 'reemplazar'}
            and not (ACTION_MARKER.match(label) or PROMPT_START.match(label) or PENDING.match(label)))


def steps(value):
    """Check the action, leaving quoted paths, manual steps and search arguments intact."""
    if not literal(value):
        return False
    # Look at the first action only. A comment can describe the example, but never replace it.
    for line in unescape(value).splitlines():
        line = normalized_text(line)
        if not line or line.startswith('#'):
            continue
        position = LIST_PREFIX.match(line).end()
        while not STEP_PROMPT.match(line, position):
            redirect = REDIRECTION.match(line, position)
            if not redirect:
                return has_action(line[position:])
            position = LIST_PREFIX.match(line, redirect.end()).end()
        return False
    return False


def same_version(current, version):
    """Content labels are case sensitive, even when they look like hexadecimal IDs."""
    expected = current.get('version')
    if not isinstance(expected, str) or not isinstance(version, str):
        return False
    if current.get('kind') == 'commit':
        return canonical_version(expected) == canonical_version(version)
    return expected == version


def relative_path(value):
    """Allow normal repository paths including spaces, but no parent components."""
    return (isinstance(value, str) and value.isprintable() and bool(value.strip())
            and not any(character in value for character in '\\:?#')
            and all(part not in ('', '.', '..') for part in value.split('/')))


def files_match(files, delivered):
    return (isinstance(files, dict) and bool(files) and isinstance(delivered, dict)
            and all(relative_path(name) and isinstance(digest, str) and DIGEST.fullmatch(digest)
                    and digest != '0' * 64 and delivered.get(name) == digest for name, digest in files.items()))


def recorded(date):
    if not isinstance(date, str) or not date.endswith('Z') or 'T' not in date:
        return False
    try:
        return datetime.fromisoformat(date) <= datetime.now(timezone.utc)
    except (ValueError, TypeError):
        return False


def valid_delivery(current, submitted):
    subject, version = current.get('subject'), current.get('version')
    if (not isinstance(subject, str) or not resolve(subject, '') or not complete(version)
            or submitted.get('subject') != subject or not same_version(current, submitted.get('version'))):
        return False
    if current.get('kind') == 'commit':
        return valid_commit(version)
    return (current.get('kind') == 'content' and bool(VERSION.fullmatch(version))
            and version.lower() not in FLOATING)


def artifact(link, current, *, review=False):
    """Evidence may point to an observed run, a pinned file or a specific discussion."""
    match = URL.fullmatch(link) if isinstance(link, str) else None
    if not match:
        return False
    repository, path = match.groups()
    owner, number = resolve(current['subject'], '').split('#')
    if repository.lower() != owner:
        return False
    if comment := COMMENT.fullmatch(path):
        return comment[1] == number
    if review:
        return bool(REVIEW.fullmatch(path))
    if blob := BLOB.fullmatch(path):
        if BAD_ESCAPE.search(blob[2]):
            return False
        try:
            filename = unquote(blob[2], errors='strict')
        except UnicodeDecodeError:
            return False
        return (current['kind'] == 'commit' and blob[1].lower() == current['version'].lower()
                and relative_path(filename))
    return bool(WORKFLOW.fullmatch(path))
