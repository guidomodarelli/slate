"""Run each suite in a fresh interpreter so that the two checkouts cannot share Python modules."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

DIRECTORY = Path(__file__).resolve().parent
# A missing test must not turn a required CI check into an empty successful run.
REQUIRED_CASES = {'__main__': 4, 'template_journey': 1, 'cross_project': 2, 'completion_graph': 4}


def execute(script, module):
    """Preserve only the selected checkouts and the test interpreter's tools."""
    with tempfile.TemporaryDirectory() as temporary:
        environment = {
            'PATH': os.pathsep.join((str(Path(sys.executable).parent), os.environ['PATH'])),
            'HOME': temporary, 'TMPDIR': temporary, 'LANG': 'C.UTF-8',
            'EKIA_CHECKOUT': os.environ.get('EKIA_CHECKOUT', str(Path.home() / 'ekia')),
            'QUALITY_SURFACE': os.environ.get('QUALITY_SURFACE', 'slate'),
        }
        return subprocess.run([sys.executable, '-IB', script, module], env=environment,
                              cwd=temporary, capture_output=True, text=True, timeout=360)


class DeliveryIntegration(unittest.TestCase):
    def assert_complete(self, script, module):
        result = execute(script, module)
        self.assertEqual(result.returncode, 0, result.stderr)
        # An import can terminate the interpreter with code 0 before unittest runs.
        self.assertEqual(result.stdout, f'{module} {REQUIRED_CASES[module]}\n',
                         f'Falta confirmar la ejecución completa de {module}.')

    def test_templates_and_checklist_recovery(self):
        self.assert_complete(__file__, 'template_journey')

    def test_requirements_and_shared_dependencies(self):
        self.assert_complete(__file__, 'completion_graph')

    def test_reader_integration_and_recovery(self):
        self.assert_complete(__file__, 'cross_project')

    def test_an_empty_partial_or_skipped_run_cannot_accredit_the_readers(self):
        first = 'import unittest\nclass Sample(unittest.TestCase):\n    def test_first(self): pass\n'
        second = '    def test_second(self): pass\n'
        with tempfile.TemporaryDirectory() as temporary:
            script = shutil.copy(__file__, temporary)
            sample = Path(temporary) / 'cross_project.py'
            for name, suite in (
                ('empty', ''),
                ('premature exit', 'import sys\nsys.exit(0)\n'),
                ('partial', first),
                ('skipped', first + '    @unittest.skip("sin acceso")\n' + second),
                ('expected failure', first + '    @unittest.expectedFailure\n    def test_second(self): self.fail()\n'),
            ):
                with self.subTest(case=name):
                    sample.write_text(suite, encoding='utf-8')
                    message = 'Falta confirmar' if name == 'premature exit' else 'cross_project incompleto'
                    with self.assertRaisesRegex(AssertionError, message):
                        self.assert_complete(script, 'cross_project')
                    sample.write_text(first + second, encoding='utf-8')
                    self.assert_complete(script, 'cross_project')


if __name__ == '__main__':
    sys.path.insert(0, str(DIRECTORY))
    module = sys.argv[1] if len(sys.argv) == 2 else '__main__'
    required = REQUIRED_CASES[module]
    result = unittest.main(module=module, argv=[__file__], verbosity=2, exit=False).result
    if not result.wasSuccessful():
        sys.exit(1)
    if result.testsRun != required or result.skipped or result.expectedFailures:
        sys.exit(f'{module} incompleto. Se requieren {required} pruebas sin omisiones.')
    if module != '__main__':
        print(module, result.testsRun)
