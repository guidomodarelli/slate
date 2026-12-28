"""Run one public control of a delivery without network, credentials or write access."""
import re
import subprocess
import tempfile

from runner import decode_document

IMAGE = 'docker.io/library/python@sha256:1881c05f01b230414fa4b1fc23f0ac4890a34d1ebdfddbf8e06324dc0bf02ff3'
SECONDS = 30
OUTPUT_LIMIT = 1_000_000
IDENTIFIER = re.compile(r'[A-Za-zÁÉÍÓÚÑáéíóúñ0-9/ ]{1,60}')
ISOLATION = ('--rm', '--interactive', '--pull=never', '--network=none', '--read-only', '--cap-drop=ALL',
             '--security-opt=no-new-privileges', '--user=65534:65534', '--pids-limit=64', '--memory=512m',
             '--env=PYTHONDONTWRITEBYTECODE=1', '--env=PYTHONPATH=/dependencies', '--env=PYTHONHASHSEED=0')


class Unobservable(Exception):
    """The control gave no usable answer. This is never evidence of the expected defect."""


def response(status, output):
    """Reduce untrusted output to an exit code and known identifiers. Never return its text."""
    try:
        report = decode_document(output.decode('utf-8'))
    except UnicodeDecodeError:
        report = None
    if not isinstance(report, dict) or not isinstance(report.get('errors'), list):
        raise Unobservable('sin un informe JSON válido')
    identifiers = set()
    for error in report['errors']:
        name = error.get('id') if isinstance(error, dict) else None
        if not isinstance(name, str) or not IDENTIFIER.fullmatch(name):
            raise Unobservable('con un identificador desconocido')
        identifiers.add(name)
    if report.get('ok') is not (not identifiers) or (status == 0) is not (not identifiers):
        raise Unobservable('con un estado contradictorio')
    return {'exit': status, 'rejected': sorted(identifiers)}


def run(folder, dependencies, target, data):
    """Call the same Make interface that a person uses. The container only sees two read-only folders."""
    command = ['podman', 'run', *ISOLATION, f'--timeout={SECONDS}',
               f'--volume={folder}:/delivery:ro', f'--volume={dependencies}:/dependencies:ro',
               IMAGE, 'make', '-s', '-C', '/delivery', target]
    with tempfile.TemporaryFile() as output:
        try:
            process = subprocess.run(command, input=data.encode('utf-8'), stdout=output,
                                     stderr=subprocess.DEVNULL, timeout=SECONDS + 15)
        except (OSError, subprocess.TimeoutExpired) as error:
            raise Unobservable('sin terminar a tiempo') from error
        if output.tell() > OUTPUT_LIMIT:
            raise Unobservable('con una salida excesiva')
        output.seek(0)
        return response(process.returncode, output.read())


if __name__ == '__main__':
    print(IMAGE)
