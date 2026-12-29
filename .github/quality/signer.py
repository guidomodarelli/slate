"""Prepare the only bytes that the reviewer workflow signs. Never run the delivery here."""
from datetime import datetime, timezone
import os
from pathlib import Path
import re
import sys

from artifacts import DIGEST, snapshot
from completion import verify as verify_done
from deliveries import live_issue, read_closure
from github_api import GitHubError, get
from policy import trusted_accounts
from receipt_files import MAX_COMMENT_CHARACTERS
from receipts import DELIVERY, comments, reassessment, record
from references import REPOSITORY, valid_commit
from runner import decode_document
from signatures import SCHEMA, canonical, comment, tested_version
from trials import catalog

NUMBER = re.compile(r'[1-9][0-9]{0,18}')


class Rejected(Exception):
    """Explain the failed condition with owned text. Never quote the delivery."""


def positive(value, name):
    if not isinstance(value, str) or not NUMBER.fullmatch(value):
        raise Rejected(f'{name} tiene que ser un número positivo.')
    return int(value)


def select(environment, read=get):
    """Resolve the current authorized receipt from GitHub. The caller only points to it."""
    repository = environment.get('GITHUB_REPOSITORY', '').lower()
    if not REPOSITORY.fullmatch(repository):
        raise Rejected('Falta el repositorio de origen.')
    number = positive(environment.get('REVIEW_ISSUE'), 'La tarea')
    identifier = positive(environment.get('REVIEW_RECEIPT'), 'El comprobante')
    trusted = trusted_accounts(environment.get('GITHUB_REPOSITORY_OWNER_ID', ''),
                               environment.get('QUALITY_ATTESTORS', ''))
    endpoint = f'repos/{repository}/issues/{number}'
    issue = live_issue(read, endpoint, f'{repository}#{number}')
    closure = read_closure(read, endpoint, issue.get('closed_at'))
    cutoff = issue.get('closed_at') or datetime.now(timezone.utc).isoformat()
    items = comments(read, endpoint, issue)
    receipt = record(items, DELIVERY, trusted, cutoff, closure.reopened)
    if not receipt and closure.identifier and issue.get('state_reason') == 'completed':
        receipt = reassessment(items, trusted, closure.identifier, cutoff, datetime.now(timezone.utc).isoformat())
    if receipt is None or receipt.invalid_files or receipt.identifier != identifier:
        raise Rejected('El comentario indicado no es el comprobante vigente de la tarea.')
    current = receipt.data.get('current')
    if (not isinstance(current, dict) or current.get('subject') != f'{repository}#{number}'
            or not (current.get('kind') == 'content' or valid_commit(current.get('version')))):
        raise Rejected('El comprobante no identifica el commit o la pieza de esta tarea.')
    return receipt


def requirements(document):
    """State what supports each approval, separating behavior from a person's inspection."""
    errors, identifiers = verify_done(document)
    if errors:
        points = ', '.join(sorted({error['id'] for error in errors}))
        raise Rejected(f'El comprobante no cumple {points}.')
    runs = document['current']['runs']
    result = {}
    for identifier in identifiers:
        names = sorted(name for name, run in runs.items() if identifier in run['covers'])
        behavior = any(runs[name]['case'] != 'inspection' for name in names)
        result[identifier] = {'runs': names, 'basis': 'behavior' if behavior else 'inspection'}
    return result


def trusted_observation(text):
    """Accept exactly the trials of this policy, in the same attempt and with every prediction met."""
    observation = decode_document(text)
    expected = {trial.name for trial in catalog()}
    if (not isinstance(observation, dict)
            or observation.keys() != {'files', 'trials', 'version', 'document', 'attempt'}
            or not isinstance(observation['files'], str) or not DIGEST.fullmatch(observation['files'])
            or not isinstance(observation['trials'], dict) or observation['trials'].keys() != expected):
        raise Rejected('Faltan ensayos en la observación.')
    pending = sorted(name for name, trial in observation['trials'].items()
                     if trial.get('passed') is not True or trial.get('observed') != trial.get('predicted'))
    if pending:
        raise Rejected('No se cumplió la predicción de ' + ', '.join(pending) + '.')
    return observation


def prepare(environment, read=get):
    """Rebuild the decision from GitHub and the observations of this same attempt."""
    receipt = select(environment, read)
    observation = trusted_observation(environment.get('REVIEW_OBSERVATION', ''))
    current, audit = receipt.data['current'], receipt.data['audit']
    run = {'id': positive(environment.get('GITHUB_RUN_ID'), 'La ejecución'),
           'attempt': positive(environment.get('GITHUB_RUN_ATTEMPT'), 'El intento'),
           'source': environment.get('GITHUB_SHA', '')}
    policy = environment.get('REVIEW_POLICY', '')
    if not valid_commit(run['source']) or not valid_commit(policy):
        raise Rejected('Falta la versión del origen o de la política.')
    document = snapshot(receipt.data)
    if (observation['version'], observation['document'], observation['attempt']) != (
            tested_version(current, run['source']), document, run['attempt']):
        raise Rejected('Los ensayos pertenecen a otra entrega o a otro intento.')
    report = {
        'schema': SCHEMA, 'subject': current['subject'], 'version': current['version'],
        'receipt': {'id': receipt.identifier, 'date': receipt.date, 'document': document},
        'review': {'by': audit['by'], 'link': audit['link']}, 'policy': policy, 'run': run,
        'observed': {'files': observation['files'], 'trials': observation['trials'],
                     'version': observation['version']},
        'requirements': requirements(receipt.data),
    }
    if len(comment(report)) > MAX_COMMENT_CHARACTERS:
        raise Rejected('El informe excede la capacidad de un comentario.')
    return report


def main():
    command, *folder = sys.argv[1:]
    if command == 'select':
        receipt = select(os.environ)
        with Path(os.environ['GITHUB_OUTPUT']).open('a', encoding='utf-8') as stream:
            print('version=' + tested_version(receipt.data['current'], os.environ['GITHUB_SHA']), file=stream)
            print('document=' + snapshot(receipt.data), file=stream)
        return
    report = prepare(os.environ)
    destination = Path(folder[0])
    destination.mkdir(parents=True)
    (destination / 'review.json').write_bytes(canonical(report).encode('utf-8'))
    (destination / 'comment.md').write_bytes(comment(report).encode('utf-8'))


if __name__ == '__main__':
    try:
        main()
    except (Rejected, GitHubError) as problem:
        reason = str(problem) if isinstance(problem, Rejected) else f'GitHub respondió {problem.code}.'
        print(f'ERROR: {reason} POR QUÉ: Una firma solo puede acreditar la entrega completa y vigente. '
              'CÓMO: Corregí el comprobante o el acceso y ejecutá de nuevo todo el flujo de revisión.', file=sys.stderr)
        raise SystemExit(1) from None
