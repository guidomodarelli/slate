"""Run unittest discovery groups in parallel without splitting module or class fixtures."""
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool
from io import StringIO
import multiprocessing
import os
from pathlib import Path
import sys
import unittest

WORKERS = 2
PROCESSES = multiprocessing.get_context('spawn')
DIRECTORY = Path(__file__).resolve().parent / 'tests'
REPAIR = ('ERROR: Quedaron pruebas pendientes o fallidas. '
          'POR QUÉ: La entrega requiere una ejecución completa. '
          'CÓMO: Revisá el informe y repetí python3 -m unittest discover -s .github/quality/tests -v.')


def run_group(group):
    """Keep each module's diagnostics together, including failures and omitted cases."""
    output = StringIO()
    result = unittest.TextTestRunner(stream=output, verbosity=2).run(group)
    passed = result.wasSuccessful() and not result.skipped and not result.expectedFailures
    return result.testsRun, passed, output.getvalue()


def partition(suite, index, total):
    """Assign whole modules to the least populated shard. Ties keep discovery order."""
    groups = [group for group in suite if group.countTestCases()]
    if not 0 <= index < total <= len(groups):
        raise ValueError('Cada grupo necesita un índice válido y al menos un módulo con pruebas.')
    shards = [unittest.TestSuite() for _ in range(total)]
    for group in sorted(groups, key=lambda item: item.countTestCases(), reverse=True):
        min(shards, key=lambda shard: shard.countTestCases()).addTest(group)
    return shards[index]


def main():
    loader = unittest.TestLoader()
    suite = loader.discover(str(DIRECTORY))
    if loader.errors or not suite.countTestCases():
        print(*loader.errors, REPAIR, sep='\n', file=sys.stderr)
        return 1
    try:
        index = int(os.environ['QUALITY_SHARD_INDEX'])
        shards = int(os.environ['QUALITY_SHARD_TOTAL'])
        groups = partition(suite, index, shards)
    except (KeyError, ValueError) as error:
        raise ValueError('ERROR: Reparto de pruebas inválido. POR QUÉ: Podrían quedar grupos sin ejecutar. '
                         'CÓMO: Revisá QUALITY_SHARD_INDEX y QUALITY_SHARD_TOTAL en .github/workflows/quality.yml.') from error

    expected = groups.countTestCases()
    print(f'Grupo {index + 1}/{shards} · {expected} de {suite.countTestCases()} pruebas.', file=sys.stderr)
    total = 0
    complete = True
    with ProcessPoolExecutor(max_workers=WORKERS, mp_context=PROCESSES) as pool:
        for group, (count, passed, details) in zip(groups, pool.map(run_group, groups), strict=True):
            print(details, end='', file=sys.stderr, flush=True)
            total += count
            if not passed or count != group.countTestCases():
                complete = False

    print(f'Pruebas de calidad · {expected} descubiertas, {total} ejecutadas.', file=sys.stderr)
    if not complete or total != expected:
        print(REPAIR, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    # Even an abrupt exit with code zero at import time must leave CI without a passing result.
    try:
        with ProcessPoolExecutor(max_workers=1, mp_context=PROCESSES) as supervisor:
            status = supervisor.submit(main).result()
    except (SystemExit, BrokenProcessPool) as error:
        raise RuntimeError(REPAIR) from error
    sys.exit(status)
