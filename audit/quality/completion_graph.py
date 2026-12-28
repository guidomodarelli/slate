"""Exercise every requirement of a nine-node release without reading or writing real issues."""
from copy import deepcopy
import json
import unittest

from checkouts import CHECKOUT
from release import BLOCKERS, DAYS, release
from delivery_graph import EPIC, HOME, endpoint
from completion import verify
from test_completion import DONE
from test_epics import evaluate
from test_evidence import REPOSITORY, execute
from test_templates import ROOT

# Independent oracle: remaining approvals after losing the root or each individual prerequisite.
REMAINING = {100: 8, 101: 0, 102: 6, 103: 4, 104: 3, 105: 4, 106: 6, 107: 6, 108: 7}


class CompletionGraph(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive = release()
        cls.approved = evaluate(cls.archive)
        cls.reads = tuple(cls.archive.calls)

    def test_shared_deliveries_are_credited_once_in_the_requested_checkout(self):
        self.assertEqual(ROOT.resolve(), (CHECKOUT / '.github/quality').resolve())
        self.assertTrue(self.approved['ready'])
        self.assertEqual(self.approved['errors'], [])
        progress = self.approved['progress']
        self.assertEqual((progress['completed'], progress['total']), (9, 9))
        self.assertEqual(progress['terminals'], {'total': 8, 'completed': 8})
        self.assertEqual([level['total'] for level in progress['levels']], [1, 8])
        for number in REMAINING:
            self.assertEqual(self.reads.count(endpoint(number) + '/comments?per_page=100&page=1'), 1)
        self.assertEqual(sum(len(row) for row in BLOCKERS.values()), 12)
        self.assertEqual(set(self.archive.documents), REMAINING.keys())
        self.assertEqual(sum(len(row['audit']['decisions']) for row in self.archive.documents.values()), 170)

    def assert_affected(self, report, number):
        self.assertFalse(report['ready'])
        self.assertEqual(report['progress']['completed'], REMAINING[number])
        self.assertEqual(report['progress']['terminals']['completed'], REMAINING[number])
        self.assertNotIn(REPOSITORY, json.dumps(report))

    def assert_rejected(self, archive, number, point):
        archive.sign(number, DAYS[number])
        errors, verified = verify(archive.documents[number])
        self.assertFalse(verified)
        self.assertIn(point, {error['id'] for error in errors})
        for origin, commit in (('manual', None), ('reference', 'd' * 40)):
            archive.events(number)[-1]['commit_id'] = commit
            closure = archive.closure(number)
            self.assertEqual((closure['outcome'], closure['origin']), ('reported', origin))
            self.assertIn(point, {row['id'] for row in closure['errors']})
        report = evaluate(archive)
        self.assert_affected(report, number)
        self.assertIn(point, {row['id'].split('/')[-1] for row in report['errors']})

    def test_no_omission_or_unfavorable_decision_can_be_promoted_by_either_closure(self):
        for number, day in DAYS.items():
            archive = deepcopy(self.archive)
            document = archive.documents[number]
            evidence, audit = document['evidence'], document['audit']
            status, result = execute(DONE, document)
            self.assertEqual(status, 0, result)
            self.assertEqual(set(result['verified']), evidence['requirements'].keys())
            for point in sorted(evidence['requirements']):
                with self.subTest(task=number, requirement=point):
                    record = evidence['requirements'].pop(point)
                    self.assert_rejected(archive, number, point)
                    evidence['requirements'][point] = record
                    for target, key in ((evidence['review']['verdicts'], point), (audit['decisions'][point], 'decision')):
                        target[key] = 'changes_requested'
                        self.assert_rejected(archive, number, point)
                        target[key] = 'approved'
                    archive.sign(number, day)
                    self.assertEqual(archive.closure(number)['outcome'], 'verified')
                    self.assertEqual(evaluate(archive), self.approved)

    def test_reopen_access_loss_and_a_changed_commit_invalidate_only_dependent_deliveries(self):
        for number in REMAINING:
            with self.subTest(task=number):
                unavailable = deepcopy(self.archive)
                unavailable.denied.add(endpoint(number) + '/comments?per_page=100&page=1')
                self.assert_affected(evaluate(unavailable), number)
                self.assertEqual(unavailable.closure(number)['outcome'], 'blocked')
                unavailable.denied.clear()
                self.assertEqual(evaluate(unavailable), self.approved)

                reopened = deepcopy(self.archive)
                reopened.reopen(number, 15)
                self.assert_affected(evaluate(reopened), number)
                changed = deepcopy(self.archive)
                changed.links[f'{HOME}/pulls/{number + 400}']['merge_commit_sha'] = 'e' * 40
                report = evaluate(changed)
                self.assert_affected(report, number)
                self.assertTrue(any(error['id'].endswith('D04') for error in report['errors']))
                self.assertEqual(changed.closure(number)['outcome'], 'reported')

    def test_only_a_complete_sequence_can_accredit_the_root(self):
        for count in range(len(DAYS) + 1):
            with self.subTest(closed=count):
                partial = deepcopy(self.archive)
                for number in list(DAYS)[count:]:
                    partial.reopen(number, 15)
                report = evaluate(partial)
                self.assertEqual(report['progress']['completed'], count)
                self.assertEqual(report['ready'], count == len(DAYS))
        self.assertEqual(self.archive.closure(EPIC)['outcome'], 'verified')
