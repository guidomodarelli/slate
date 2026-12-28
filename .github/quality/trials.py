"""Trials owned by the reviewer. A delivery never chooses its inputs, predictions or contrasts."""
import copy
from dataclasses import dataclass
import json
from pathlib import Path

EXAMPLES = Path(__file__).resolve().parent / 'examples'
READINESS = 'verify-issue-readiness'
REVIEW = 'verify-independent-review'
COMPLETION = 'verify-definition-of-done'
INVISIBLE = '\u200b'


@dataclass(frozen=True)
class Trial:
    """One valid input, one adverse input and the only edit that must hide the defect."""
    name: str
    target: str
    valid: str
    adverse: str
    rejected: tuple[str, ...]
    file: str
    original: str
    replacement: str


def catalog():
    """Build every input as text, so repeated JSON keys survive until the candidate reads them."""
    issue = (EXAMPLES / 'issue.md').read_text(encoding='utf-8')
    source = (EXAMPLES / 'delivery.json').read_text(encoding='utf-8')
    delivery = json.loads(source)

    def edited(change):
        document = copy.deepcopy(delivery)
        change(document)
        return json.dumps(document, ensure_ascii=False)

    def ineffective(document):
        control = document['audit']['controls']['reject']
        control.update(observed=control['expected'], result='passed')

    def invisible(document):
        control = document['audit']['controls']['reject']
        observed = control['expected'] + INVISIBLE
        control.update(observed=observed, expected_failure=observed)

    def unfinished(document):
        document['audit']['decisions']['CA02']['observation'] = '> TODO'

    def unchecked(document):
        document['issue'] = document['issue'].replace('[x] **D05', '[ ] **D05')

    implementer = next(line for line in issue.splitlines() if line.startswith('**Implementa** · '))
    reviewer = next(line for line in issue.splitlines() if line.startswith('**Revisa** · '))
    same_role = issue.replace(reviewer, implementer.replace('Implementa', 'Revisa', 1))
    return (
        Trial('unprepared-task', READINESS, issue, issue.replace('[x] **R02', '[ ] **R02'), ('R02',),
              'checks.py', "if identifier.startswith('R') and not checked:", 'if False:'),
        Trial('same-reviewer', READINESS, issue, same_role, ('Revisa',),
              'checks.py', "if roles['Revisa'] == roles['Implementa']:", 'if False:'),
        Trial('ineffective-test', REVIEW, source, edited(ineffective), ('CA02', 'V02'),
              'review.py', 'elif key in required and not distinguishes_failure(',
              'elif False and not distinguishes_failure('),
        Trial('invisible-contrast', REVIEW, source, edited(invisible), ('CA02', 'V02'),
              'review.py', "and literal(visible) and visible != visible_literal(replay['expected'])",
              'and literal(visible)'),
        Trial('unfinished-decision', REVIEW, source, edited(unfinished), ('CA02',),
              'review.py', "or not complete(decision.get('observation'))", "or not decision.get('observation')"),
        Trial('unchecked-requirement', COMPLETION, source, edited(unchecked), ('D05',),
              'checks.py', "if not checked and not identifier.startswith('R'):", 'if False:'),
        Trial('repeated-key', REVIEW, source, source.replace('{', '{"current": {},', 1), ('Informe',),
              'runner.py', 'if key in result:', 'if False:'),
    )
