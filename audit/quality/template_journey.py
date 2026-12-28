"""Exercise both public task checkers with the same data entered into each native form."""
import json
import subprocess
import unittest

from checkouts import CHECKOUT, EKIA, SLATE

KINDS = ('epic', 'issue', 'subissue')
EDITABLE = ('I01', 'CA01', 'CA02', 'CA03', 'V01', 'V02', 'V03')
DELIVERY = (*EDITABLE, 'V04', 'D01', 'D02', 'D03', 'D04', 'D05')
FIELDS = ('Tipo', 'Superior', 'Prioridad', 'Objetivo', 'Alcance', 'Entradas',
          'Dependencias', 'Implementa', 'Revisa', 'Evidencia')
SLOTS = tuple(f'**{field}** · <' for field in FIELDS if field != 'Tipo')
ROWS = tuple(f'- [ ] **{key}' for key in EDITABLE)
READINESS = 'verify-issue-readiness'
CHECKLIST = 'verify-issue-checklist'
CONTRACT = 'issue-contract'


def complete_form(body, example):
    """Fill the editable slots only. Keep fixed obligations from the selected template."""
    answers = example.splitlines()
    rows = []
    for line in body.splitlines():
        if line.startswith('- [ ] <referencia>'):
            rows.extend(answer for answer in answers if answer.startswith('- [ ] #'))
        elif line.startswith(SLOTS + ROWS) and '<' in line and line.endswith('>'):
            prefix = line.partition('<')[0]
            answer, = [answer for answer in answers if answer.startswith(prefix)]
            rows.append(answer)
        elif line.startswith('- [ ] **R'):
            rows.append(line.replace('[ ]', '[x]', 1))
        else:
            rows.append(line)
    return '\n'.join(rows)


class TemplateJourney(unittest.TestCase):
    def check(self, target, body, expected_code=0, *, checkout=CHECKOUT):
        result = subprocess.run(['make', '-s', '-C', checkout / '.github/quality', target],
                                input=body, text=True, capture_output=True, timeout=15)
        self.assertTrue(result.stdout, f'{target} terminó sin informe, salida {result.returncode}')
        report = json.loads(result.stdout)
        identifiers = [error['id'] for error in report['errors']]
        self.assertEqual(result.returncode, expected_code,
                         f'{target} devolvió {result.returncode} con estos controles afectados: {identifiers}')
        self.assertEqual(report['check'], target)
        self.assertIs(report['ok'], expected_code == 0)
        if expected_code:
            self.assertTrue(report['errors'])
            self.assertTrue(all(error['correction'] for error in report['errors']))
        else:
            self.assertEqual(report['errors'], [])
        return report

    def assert_same_contract(self, first, second):
        changed = sorted(key for key in first.keys() | second.keys() if first.get(key) != second.get(key))
        self.assertFalse(changed, f'Revisá los requisitos que cambiaron entre las dos lecturas: {changed}')

    def exercise(self, body, example, kind):
        ready = complete_form(body, example)
        baseline = self.check(READINESS, ready)
        contract = self.check(CONTRACT, ready)['contract']
        peer = EKIA if CHECKOUT == SLATE else SLATE
        self.assert_same_contract(self.check(CONTRACT, ready, checkout=peer)['contract'], contract)
        pending = self.check(CHECKLIST, ready, 2)
        children = ('H01', 'H02') if kind == 'epic' else ()
        self.assertCountEqual([error['id'] for error in pending['errors']], (*DELIVERY, *children))
        self.assertCountEqual(contract, (*FIELDS, 'R01', 'R02', 'R03', *DELIVERY, *children))

        empty = self.check(READINESS, body, 2)
        required = {'Objetivo', 'I01', 'R01', 'R02', 'R03'}
        self.assertEqual(required - {error['id'] for error in empty['errors']}, set())
        missing = self.check(READINESS, ready.replace('[x] **R01', '[ ] **R01', 1), 2)
        self.assertEqual([error['id'] for error in missing['errors']], ['R01'])
        self.assertEqual(self.check(READINESS, ready), baseline)
        self.assertEqual(self.check(CHECKLIST, ready, 2), pending)

        # Mark only the synthetic in-memory sample to isolate the checklist from approval.
        completed = ready.replace('- [ ] ', '- [x] ')
        self.check(CHECKLIST, completed)
        self.assert_same_contract(self.check(CONTRACT, completed)['contract'], contract)
        return contract

    def test_same_submission_preserves_the_contract_across_both_forms(self):
        sources = (SLATE, EKIA)
        self.assertEqual(len({source.resolve() for source in sources}), 2)
        for kind in KINDS:
            example = (CHECKOUT / f'.github/quality/examples/{kind}.md').read_text(encoding='utf-8')
            contracts = []
            for source in sources:
                with self.subTest(kind=kind, source=source.name):
                    template = (source / f'.github/ISSUE_TEMPLATE/{kind}.md').read_text(encoding='utf-8')
                    prefix, header, body = template.split('---\n', 2)
                    self.assertEqual(prefix, '')
                    self.assertTrue(header.strip(), f'Falta la cabecera de {kind}')
                    contracts.append(self.exercise(body, example, kind))
            # A failed source subtest already reports the missing obligation.
            if len(contracts) == len(sources):
                with self.subTest(kind=kind):
                    self.assert_same_contract(*contracts)
