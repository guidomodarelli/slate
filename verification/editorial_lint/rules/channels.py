"""Check the change from a contact channel to connected accounts against speech time."""
from collections import defaultdict
from pathlib import Path
import re

from layout_checks import visibility_runs
from reel_contracts import KIND_GRAPHIC, KIND_TEXT

from ..concepts import WORD_PUNCTUATION
from ..constants import MAX_CHANNEL_HANDOFF_SECONDS
from ..model import WARNING, Finding, rule

RULE_ID = "story.channel-overlap"
MESSAGING = {"whatsapp": "WhatsApp", "telegram": "Telegram", "messenger": "Messenger"}
ACCOUNT_DETERMINERS = {"las", "tus", "sus", "mis", "nuestras", "vuestras"}
LINKED_ACCOUNTS = re.compile(
    r"(?:cuentas|redes(?: sociales)?) (?:ya )?(?:conectadas|vinculadas)\b"
    r"(?: (?:a|al|con|de|en) (?:(?:tu|su|mi|la|el) )?(?P<destination>\w+))?"
)


def _changes(words):
    """Require a named delivery route and a nearby change of subject, not just the word 'cuentas'."""
    tokens = [word.text.casefold().strip(WORD_PUNCTUATION) for word in words]
    for index, token in enumerate(tokens):
        if token not in MESSAGING or not index or tokens[index - 1] not in {"por", "vía"}:
            continue
        for position in range(index + 1, len(words)):
            if words[position].start - words[index].end > MAX_CHANNEL_HANDOFF_SECONDS:
                break
            if tokens[position] in MESSAGING:
                break
            if tokens[position] not in {"cuentas", "redes"}:
                continue
            # A message service can itself be the explicitly named destination.
            match = LINKED_ACCOUNTS.match(" ".join(tokens[position:]))
            if match and match["destination"] != token:
                # The new condition begins at “Con” in “Con tus cuentas conectadas”.
                start = position
                if tokens[start - 1] in ACCOUNT_DETERMINERS:
                    start -= 1
                if tokens[start - 1] == "con":
                    start -= 1
                yield token, words[start:position + 1]
            break


def channel_overlaps(transcript, labels, fps):
    """Use planned spans or exact ink. A logo and caption pointing to the same app count once."""
    if not transcript or not Path(transcript).is_file():
        return []
    visible = defaultdict(set)
    for label, frames in labels:
        for token in re.findall(r"\w+", label.casefold()):
            if token in MESSAGING:
                visible[token].update(frames)
    if not visible:
        return []
    from checks import load_words  # checks imports the linter
    try:
        words = load_words(transcript)
    except (OSError, ValueError, OverflowError) as error:
        return [Finding(RULE_ID, WARNING, f"No pude comparar los canales con la voz ({type(error).__name__}).",
                        "Revisá las palabras y sus tiempos en la transcripción elegida.")]
    findings = []
    for channel, phrase in _changes(words):
        for first, last in visibility_runs(visible.get(channel, ())):
            end = (last + 1) / fps
            overlap = next((index for index, word in enumerate(phrase) if first / fps <= word.start < end), None)
            if overlap is not None:
                start = phrase[overlap].start
                spoken = " ".join(word.text.strip(WORD_PUNCTUATION) for word in phrase[overlap:])
                findings.append(Finding(
                    RULE_ID, WARNING,
                    f"Al decir «{spoken}» en {start:.2f} s todavía se ve "
                    f"{MESSAGING[channel]} hasta {end:.2f} s.",
                    "Revisá a qué cuentas parece referirse la voz. Si cambia el canal, retirá el logo y "
                    "el texto antes de esa frase y conservá tiempo para leer.",
                    ((start, end),)))
    return findings


@rule(RULE_ID, "canal de contacto visible al hablar de cuentas conectadas", needs_layout=True)
def check_channels(context):
    labels = ((item.label, item.boxes) for item in context.elements if item.kind in (KIND_GRAPHIC, KIND_TEXT))
    return channel_overlaps(context.transcript_path, labels, context.fps)
