"""Try a delivery from outside its container. Its own report can never decide the result."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest, sha256
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

import sandbox
from trials import catalog

PARALLEL = 4
VALID = {'exit': 0, 'rejected': []}


def fingerprint(folder):
    """Identify every byte that a trial could read or change."""
    total = sha256()
    for path in sorted(folder.rglob('*')):
        if path.is_symlink():
            raise sandbox.Unobservable('con un enlace simbólico')
        if path.is_file():
            with path.open('rb') as stream:
                digest = file_digest(stream, 'sha256').hexdigest()
            total.update(f'{path.relative_to(folder).as_posix()}\0{digest}\n'.encode())
    return total.hexdigest()


def contrast(folder, trial, destination):
    """Hide a single check in a copy. An ambiguous edit cannot explain a later difference."""
    shutil.copytree(folder, destination)
    path = destination / trial.file
    text = path.read_text(encoding='utf-8')
    if text.count(trial.original) != 1:
        raise sandbox.Unobservable('sin un punto de contraste único')
    path.write_text(text.replace(trial.original, trial.replacement), encoding='utf-8')
    return destination


def attempt(folder, dependencies, trial, execute):
    """Accept, reject, hide the defect and recover. The prediction precedes every execution."""
    rejected = {'exit': 2, 'rejected': sorted(trial.rejected)}
    predicted = {'accepted': VALID, 'rejected': rejected, 'contrast': VALID,
                 'recovered': [VALID, rejected]}
    try:
        with tempfile.TemporaryDirectory() as temporary:
            # The container user is not the owner of these folders.
            os.chmod(temporary, 0o755)
            altered = contrast(folder, trial, Path(temporary) / 'altered')
            observed = {
                'accepted': execute(folder, dependencies, trial.target, trial.valid),
                'rejected': execute(folder, dependencies, trial.target, trial.adverse),
                'contrast': execute(altered, dependencies, trial.target, trial.adverse),
                'recovered': [execute(folder, dependencies, trial.target, trial.valid),
                              execute(folder, dependencies, trial.target, trial.adverse)],
            }
    except (OSError, UnicodeDecodeError) as error:
        raise sandbox.Unobservable('sin poder leer los archivos') from error
    return {'control': trial.target, 'predicted': predicted, 'observed': observed,
            'passed': observed == predicted}


def observe(folder, dependencies, execute=sandbox.run):
    """Return only values produced by this process and the fingerprint of the tested files."""
    before = fingerprint(folder)
    selected = catalog()

    def measured(trial):
        try:
            return attempt(folder, dependencies, trial, execute)
        except sandbox.Unobservable as error:
            return {'control': trial.target, 'passed': False, 'reason': f'El control terminó {error}.'}

    with ThreadPoolExecutor(PARALLEL) as pool:
        results = dict(zip((trial.name for trial in selected), pool.map(measured, selected), strict=True))
    if fingerprint(folder) != before:
        raise sandbox.Unobservable('con archivos modificados')
    return {'files': before, 'trials': results}


def main():
    folder, dependencies = (Path(value).resolve(strict=True) for value in sys.argv[1:3])
    result = observe(folder, dependencies)
    print(json.dumps(result, ensure_ascii=False, separators=(',', ':'), sort_keys=True))
    failed = [name for name, trial in result['trials'].items() if not trial['passed']]
    if failed:
        print('ERROR: No se comprobó', ', '.join(failed) + '. POR QUÉ: Una entrega sin contraste puede ocultar '
              'el defecto. CÓMO: Compará predicted y observed y corregí el control indicado.', file=sys.stderr)
    return int(bool(failed))


if __name__ == '__main__':
    raise SystemExit(main())
