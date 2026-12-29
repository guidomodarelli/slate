"""Exercise signing and consumption, isolating only the container, GitHub and Sigstore."""
import copy
import dataclasses
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from test_closure import ACCOUNT, CLOSED, Archive
from test_completion import content_delivery, delivery
from test_evidence import REPOSITORY, REVISION
from test_templates import ROOT

sys.path.insert(0, str(ROOT))
import observer
import sandbox
import signatures
import signer
from closure import handle_closure
from github_api import GitHubError
from trials import EXAMPLES, catalog

POLICY, SOURCE = 'c' * 40, 'd' * 40
CALLER = '.github/workflows/review-delivery.yml'
WORKFLOW = REPOSITORY + '/.github/workflows/independent-review.yml'
RUN = {'id': 700, 'attempt': 2, 'source': SOURCE}
RUN_PATH = f'repos/{REPOSITORY}/actions/runs/700'
REPAIR = ('ERROR: La revisión firmada no respondió como se esperaba. '
          'POR QUÉ: Podría aceptar un cierre sin los ensayos o bloquear una entrega válida. '
          'CÓMO: Revisá signatures.py y signer.py y repetí test_signed_review.py.')


def setUpModule():
    """Observe a private copy. Other modules may refresh Python caches next to the real files."""
    global CONTROLS
    folder = tempfile.TemporaryDirectory()
    unittest.addModuleCleanup(folder.cleanup)
    CONTROLS = Path(folder.name) / 'quality'
    shutil.copytree(ROOT, CONTROLS, ignore=shutil.ignore_patterns('__pycache__', 'tests'))


def reviewer(since='2026-01-01T00:00:00Z'):
    return signatures.Signer(REPOSITORY, 55, CALLER, WORKFLOW, frozenset({POLICY}),
                             datetime.fromisoformat(since), 'main')


def simulated(folder, _dependencies, target, data):
    """Stand in for the container only. Mimic a control whose checks can be hidden by one edit."""
    for trial in catalog():
        if trial.target == target and trial.adverse == data:
            hidden = trial.original not in (Path(folder) / trial.file).read_text(encoding='utf-8')
            if not hidden:
                return {'exit': 2, 'rejected': sorted(trial.rejected)}
    return {'exit': 0, 'rejected': []}


class SignedArchive(Archive):
    """Publish a receipt, run the real signer and copy its comment as the transmitter would."""

    def __init__(self, document=None, author=ACCOUNT, controls=REVISION):
        super().__init__()
        self.accounts = {ACCOUNT, author}
        self.controls = controls
        self.receipt = self.attest(document, author=author)
        self.policy = reviewer()
        self.certificate = {
            'issuer': signatures.ISSUER, 'runnerEnvironment': 'github-hosted', 'buildTrigger': 'workflow_dispatch',
            'buildSignerURI': f'https://github.com/{WORKFLOW}@{POLICY}', 'buildSignerDigest': POLICY,
            'sourceRepositoryURI': 'https://github.com/' + REPOSITORY, 'sourceRepositoryIdentifier': '55',
            'sourceRepositoryRef': 'refs/heads/main', 'sourceRepositoryDigest': SOURCE,
            'buildConfigURI': f'https://github.com/{REPOSITORY}/{CALLER}@refs/heads/main',
            'runInvocationURI': f'https://github.com/{REPOSITORY}/actions/runs/700/attempts/2'}
        self.times = ['2026-01-03T06:50:00-03:00']
        attempt = {'id': 700, 'run_attempt': 2, 'repository': {'id': 55}, 'status': 'completed',
                   'conclusion': 'success', 'event': 'workflow_dispatch', 'head_sha': SOURCE, 'head_branch': 'main',
                   'path': CALLER, 'run_started_at': '2026-01-03T09:45:00Z', 'updated_at': '2026-01-03T09:52:00Z',
                   'referenced_workflows': [{'path': f'{WORKFLOW}@{POLICY}', 'sha': POLICY}]}
        self.attempt = self.links[RUN_PATH + '/attempts/2'] = attempt
        self.latest = self.links[RUN_PATH] = dict(attempt)
        self.jobs = [{'name': 'Revisar / ' + name, 'conclusion': 'success', 'run_attempt': 2}
                     for name in (signatures.OBSERVE, signatures.SIGN)]
        self.links[RUN_PATH + '/attempts/2/jobs?per_page=100'] = {'total_count': 2, 'jobs': self.jobs}
        self.signed = []
        self.subject = None

    def environment(self):
        return {'GITHUB_REPOSITORY': REPOSITORY, 'GITHUB_REPOSITORY_OWNER_ID': str(ACCOUNT),
                'QUALITY_ATTESTORS': ', '.join(map(str, self.accounts - {ACCOUNT})), 'GITHUB_RUN_ID': '700', 'GITHUB_RUN_ATTEMPT': '2', 'GITHUB_SHA': SOURCE, 'REVIEW_POLICY': POLICY,
                'REVIEW_ISSUE': '23', 'REVIEW_RECEIPT': str(self.receipt['id']),
                'REVIEW_OBSERVATION': json.dumps(self.observation())}

    def observation(self):
        selected = signer.select({'GITHUB_REPOSITORY': REPOSITORY, 'GITHUB_REPOSITORY_OWNER_ID': str(ACCOUNT),
                                  'QUALITY_ATTESTORS': ', '.join(map(str, self.accounts - {ACCOUNT})),
                                  'REVIEW_ISSUE': '23', 'REVIEW_RECEIPT': str(self.receipt['id'])}, self.read)
        return {**observer.observe(CONTROLS, None, simulated), 'attempt': 2, 'version': self.controls,
                'document': signatures.snapshot(selected.data)}

    def publish(self, report=None, *, created='2026-01-03T09:55:00Z', author=ACCOUNT):
        self.report = report or signer.prepare(self.environment(), self.read)
        self.signed.append(sha256(signatures.canonical(self.report).encode()).hexdigest())
        value = self.comment(signatures.comment(self.report), author=author)
        value.update(created_at=created, updated_at=created)
        return value

    def attested(self, text, policy, report, read):
        digest = sha256(text.encode()).hexdigest()
        if digest not in self.signed:
            return []
        return [{'verificationResult': {
            'signature': {'certificate': self.certificate},
            'verifiedTimestamps': [{'timestamp': value} for value in self.times],
            'statement': {'predicateType': signatures.PROVENANCE, 'subject': [{'digest': {'sha256': self.subject or digest}}]}}}]

    def review(self):
        original = signatures.verify.__defaults__
        signatures.verify.__defaults__ = (self.attested,)
        try:
            return handle_closure(self.event, REPOSITORY, 'main', self.accounts, read=self.read, signer=self.policy)
        finally:
            signatures.verify.__defaults__ = original


class SignedReviewTests(unittest.TestCase):
    def assert_missing(self, archive):
        report = archive.review()
        self.assertEqual((report['outcome'], [row['id'] for row in report['errors']]), ('reported', ['V04']), REPAIR)

    def test_a_signed_report_completes_a_closure_and_its_absence_blocks_it(self):
        archive = SignedArchive()
        self.assert_missing(archive)
        item = archive.publish()
        self.assertEqual(archive.review()['outcome'], 'verified', REPAIR)
        archive.comments.remove(item)
        archive.item['comments'] -= 1
        self.assert_missing(archive)
        archive.comments.append(item)
        archive.item['comments'] += 1
        self.assertEqual(archive.review()['outcome'], 'verified', REPAIR)

    def test_a_fresh_signature_is_bound_to_the_reassessment_and_its_deadline(self):
        archive = SignedArchive()
        closed = '2026-01-01T08:00:00Z'
        archive.item['closed_at'] = archive.history[-1]['created_at'] = closed
        archive.event['issue']['closed_at'] = closed
        receipt = archive.receipt
        receipt['body'] = receipt['body'].replace('quality:delivery', 'quality:reassessment:20')
        archive.publish()
        selected = signer.select(archive.environment(), archive.read)
        self.assertEqual(archive.review()['outcome'], 'reported')
        def errors(limit):
            return signatures.verify(archive.policy, selected, archive.comments, archive.accounts,
                                     limit, selected.data['audit']['decisions'], archive.read, archive.attested)
        self.assertTrue(errors('2026-01-03T09:54:59Z'))
        self.assertEqual(errors('2026-01-03T09:56:00Z'), [])
        archive.attempt['updated_at'] = '2026-01-03T09:58:00Z'
        self.assertTrue(errors('2026-01-03T09:56:00Z'))
        archive.history[-1]['id'] += 1
        with self.assertRaises(signer.Rejected):
            signer.select(archive.environment(), archive.read)

    def test_the_dispatch_uses_an_authorized_immutable_policy(self):
        policy = signatures.configured("guidomodarelli/slate", "main")
        workflow = (ROOT.parents[1] / policy.caller).read_text()
        calls = [line.strip().split("@") for line in workflow.splitlines()
                 if line.strip().startswith("uses: " + policy.workflow + "@")]
        self.assertEqual(len(calls), 1, REPAIR)
        self.assertIn(calls[0][1], policy.policies, REPAIR)
        configured = json.loads((ROOT / "signers.json").read_text())
        self.assertEqual(calls[0][1], configured["guidomodarelli/slate"]["policies"][0], REPAIR)

    def test_a_repository_without_a_reviewer_keeps_its_current_rule(self):
        archive = SignedArchive()
        archive.policy = None
        self.assertEqual(archive.review()['outcome'], 'verified', REPAIR)

    def test_every_certificate_field_belongs_to_the_same_authorized_run(self):
        archive = SignedArchive()
        archive.publish()
        for field, value in archive.certificate.copy().items():
            with self.subTest(field=field):
                archive.certificate[field] = value + '1'
                self.assert_missing(archive)
                del archive.certificate[field]
                self.assert_missing(archive)
                archive.certificate[field] = value
        self.assertEqual(archive.review()['outcome'], 'verified', REPAIR)

    def test_a_failed_replaced_or_partial_attempt_cannot_approve(self):
        changes = (('attempt', 'conclusion', 'failure'), ('attempt', 'status', 'in_progress'),
                   ('attempt', 'event', 'push'), ('attempt', 'head_sha', 'e' * 40),
                   ('attempt', 'head_branch', 'feature'), ('attempt', 'path', '.github/workflows/other.yml'),
                   ('attempt', 'referenced_workflows', []), ('attempt', 'repository', {'id': 56}),
                   ('latest', 'run_attempt', 3))
        archive = SignedArchive()
        archive.publish()
        for group, field, value in changes:
            with self.subTest(group=group, field=field):
                record = getattr(archive, group)
                original = record[field]
                record[field] = value
                self.assert_missing(archive)
                record[field] = original
        for change in ({'conclusion': 'skipped'}, {'name': 'Otro trabajo'}, {'run_attempt': 1}):
            with self.subTest(job=change):
                original = archive.jobs[0].copy()
                archive.jobs[0].update(change)
                self.assert_missing(archive)
                archive.jobs[0].update(original)
        self.assertEqual(archive.review()['outcome'], 'verified', REPAIR)

    def test_an_edited_report_or_another_delivery_is_not_the_signed_one(self):
        base = SignedArchive()
        base.publish()
        for field, value in (('version', 'a' * 40), ('subject', REPOSITORY + '#24'), ('policy', 'e' * 40),
                             ('requirements', {}), ('review', {'by': 'Otro', 'link': 'x'}), ('schema', 2)):
            for signed in (False, True):
                with self.subTest(field=field, signed=signed):
                    archive = SignedArchive()
                    archive.publish({**copy.deepcopy(base.report), field: value})
                    if not signed:
                        archive.signed.clear()
                    self.assert_missing(archive)
        archive = SignedArchive()
        report = copy.deepcopy(base.report)
        report['observed']['trials']['ineffective-test']['passed'] = False
        archive.publish(report)
        self.assert_missing(archive)
        archive = SignedArchive()
        item = archive.publish()
        item['body'] = item['body'].replace('"schema":1', '"schema": 1')
        self.assert_missing(archive)

    def test_only_an_authorized_account_transmits_the_report(self):
        archive = SignedArchive()
        archive.publish(author=99)
        self.assert_missing(archive)
        archive.publish()
        self.assertEqual(archive.review()['outcome'], 'verified', REPAIR)

    def test_an_additional_account_can_register_the_receipt_as_in_the_closure(self):
        archive = SignedArchive(author=70)
        archive.publish(author=70)
        self.assertEqual(archive.review()['outcome'], 'verified', REPAIR)
        environment = archive.environment() | {'QUALITY_ATTESTORS': ''}
        self.assertRaises(signer.Rejected, signer.prepare, environment, archive.read)

    def test_a_content_delivery_is_reviewed_with_the_controls_of_the_run(self):
        def content(controls):
            archive = SignedArchive(content_delivery(), controls=controls)
            piece = archive.comment('<!-- quality:content:v3 -->\nConservá las dos marcas de tiempo.', identifier=205)
            piece.update(created_at='2026-01-01T10:00:00Z', updated_at='2026-01-01T10:00:00Z')
            return archive

        archive = content(SOURCE)
        archive.publish()
        self.assertEqual((archive.report['version'], archive.report['observed']['version']), ('v3', SOURCE), REPAIR)
        self.assertEqual(archive.review()['outcome'], 'verified', REPAIR)
        self.assertRaises(signer.Rejected, content(REVISION).publish)
        report = copy.deepcopy(archive.report)
        report['observed']['version'] = REVISION
        archive = content(SOURCE)
        archive.publish(report)
        self.assert_missing(archive)

    def test_a_late_review_only_supplements_closures_before_the_adoption(self):
        for since, expected in (('2026-01-01T00:00:00Z', 'reported'), ('2026-01-04T00:00:00Z', 'verified')):
            with self.subTest(since=since):
                archive = SignedArchive()
                archive.policy = reviewer(since)
                archive.times = ['2026-01-05T10:00:00Z']
                archive.attempt.update(run_started_at='2026-01-05T09:50:00Z', updated_at='2026-01-05T10:02:00Z')
                archive.publish(created='2026-01-05T10:05:00Z')
                self.assertEqual(archive.review()['outcome'], expected, REPAIR)
        self.assertLess(datetime.fromisoformat(CLOSED), datetime(2026, 1, 4, tzinfo=timezone.utc))

    def test_a_signature_before_the_receipt_or_outside_its_attempt_is_stale(self):
        for time in ('2026-01-03T09:39:00Z', '2026-01-03T09:44:00Z', '2026-01-03T09:53:00Z', '2026-01-03T09:50:00'):
            with self.subTest(time=time):
                archive = SignedArchive()
                archive.publish()
                archive.times = [time]
                self.assert_missing(archive)

    def test_a_run_started_before_the_receipt_cannot_review_it(self):
        archive = SignedArchive()
        archive.publish()
        archive.attempt['run_started_at'] = '2026-01-03T09:30:00Z'
        self.assertEqual(archive.review()['outcome'], 'verified', REPAIR)
        archive.times = ['2026-01-03T09:35:00Z']
        self.assert_missing(archive)

    def test_a_valid_signature_over_other_bytes_or_from_a_retired_policy_is_rejected(self):
        archive = SignedArchive()
        archive.publish()
        archive.subject = '1' * 64
        self.assert_missing(archive)
        archive.subject = None
        self.assertEqual(archive.review()['outcome'], 'verified', REPAIR)
        archive.policy = dataclasses.replace(archive.policy, policies=frozenset({'e' * 40}))
        self.assert_missing(archive)

    def test_an_unavailable_service_blocks_without_approving_or_reopening(self):
        archive = SignedArchive()
        archive.publish()

        def unavailable(*_):
            raise GitHubError('client')

        archive.attested = unavailable
        self.assertEqual(archive.review()['outcome'], 'blocked', REPAIR)
        archive = SignedArchive()
        archive.publish()
        archive.denied.add(RUN_PATH + '/attempts/2')
        self.assertEqual(archive.review()['outcome'], 'blocked', REPAIR)
        archive.denied.clear()
        self.assertEqual(archive.review()['outcome'], 'verified', REPAIR)

    def test_the_signer_rejects_incomplete_observations_and_other_attempts(self):
        archive = SignedArchive()
        environment = archive.environment()
        observation = json.loads(environment['REVIEW_OBSERVATION'])
        self.assertEqual(signer.prepare(environment, archive.read)['version'], REVISION)
        for change in ({'attempt': 1}, {'version': 'a' * 40}, {'document': '1' * 64}, {'trials': {}}, {'extra': 1}):
            with self.subTest(change=change):
                broken = {**environment, 'REVIEW_OBSERVATION': json.dumps({**observation, **change})}
                self.assertRaises(signer.Rejected, signer.prepare, broken, archive.read)
        lied = copy.deepcopy(observation)
        lied['trials']['ineffective-test']['observed']['contrast'] = {'exit': 2, 'rejected': ['CA02']}
        self.assertRaises(signer.Rejected, signer.prepare,
                          {**environment, 'REVIEW_OBSERVATION': json.dumps(lied)}, archive.read)
        for field, value in (('REVIEW_RECEIPT', '99'), ('REVIEW_ISSUE', '23; id'), ('REVIEW_POLICY', 'main')):
            with self.subTest(field=field):
                self.assertRaises(signer.Rejected, signer.prepare, {**environment, field: value}, archive.read)

    def test_a_delivery_with_a_pending_requirement_is_never_signed(self):
        archive = SignedArchive()
        request = delivery()
        request['issue'] = request['issue'].replace('[x] **D05', '[ ] **D05')
        archive.comments.clear()
        archive.receipt = archive.attest(request)
        with self.assertRaisesRegex(signer.Rejected, 'D05'):
            signer.prepare(archive.environment(), archive.read)

    def test_the_report_separates_behavior_from_inspection(self):
        archive = SignedArchive()
        requirements = signer.prepare(archive.environment(), archive.read)['requirements']
        self.assertEqual(requirements['CA02']['basis'], 'behavior')
        self.assertEqual(requirements['D04'], {'basis': 'inspection', 'runs': ['inspection']})


class SignatureClientTests(unittest.TestCase):
    """Run a stand-in for GitHub CLI. Its exit code is always 1 on failure, like the real one."""
    PROGRAM = """#!/bin/sh
printf '%s\\n' "$2" >> "$CALLS"
[ "$2" = "$BROKEN" ] && exit 1
case "$2" in
  trusted-root) printf '{}\\n' ;;
  download) printf '{}\\n' > "sha256:$(sha256sum "$3" | cut -d' ' -f1).jsonl" ;;
  verify) [ -s bundle.jsonl ] && [ -s roots.jsonl ] && printf '[{"valid": true}]' ;;
esac
"""

    def attest(self, broken='', page=None):
        def read(path):
            self.assertRegex(path, rf'^repos/{REPOSITORY}/attestations/sha256:[0-9a-f]{{64}}\?per_page=1$')
            if isinstance(page, Exception):
                raise page
            return {'attestations': [{}]} if page is None else page

        with tempfile.TemporaryDirectory() as folder:
            program, calls = Path(folder) / 'gh', Path(folder) / 'calls'
            program.write_text(self.PROGRAM, encoding='utf-8')
            program.chmod(0o755)
            calls.touch()
            settings = {'PATH': folder + os.pathsep + os.environ['PATH'], 'BROKEN': broken, 'CALLS': str(calls)}
            previous = {key: os.environ.get(key) for key in settings}
            os.environ.update(settings)
            try:
                return signatures.attested('{}', reviewer(), {'policy': POLICY, 'run': RUN}, read)
            finally:
                self.calls = calls.read_text(encoding='utf-8').split()
                for key, value in previous.items():
                    if value is None:
                        del os.environ[key]
                    else:
                        os.environ[key] = value

    def test_an_outage_is_blocked_and_only_a_checked_signature_is_rejected(self):
        self.assertEqual(self.attest(), [{'valid': True}], REPAIR)
        self.assertEqual(self.calls, ['trusted-root', 'download', 'verify'], REPAIR)
        for command in ('trusted-root', 'download'):
            with self.subTest(command=command):
                with self.assertRaises(GitHubError, msg=REPAIR) as failure:
                    self.attest(broken=command)
                self.assertEqual(failure.exception.code, 'unavailable')
                self.assertNotIn('verify', self.calls)
        self.assertEqual(self.attest(broken='verify'), [], REPAIR)

    def test_only_a_missing_record_proves_that_nobody_signed(self):
        for page in (GitHubError('access', 404), {'attestations': []}):
            with self.subTest(page=page):
                self.assertEqual(self.attest(page=page), [], REPAIR)
                self.assertEqual(self.calls, [])
        for page in (GitHubError('access', 401), GitHubError('access', 403), GitHubError('limit', 429),
                     GitHubError('unavailable'), {}, {'attestations': None}):
            with self.subTest(page=page):
                self.assertRaises(GitHubError, self.attest, page=page)


class ObserverTests(unittest.TestCase):
    def test_a_control_that_ignores_the_defect_or_an_ambiguous_contrast_fails(self):
        self.assertTrue(all(trial['passed'] for trial in observer.observe(CONTROLS, None, simulated)['trials'].values()))
        always_green = observer.observe(CONTROLS, None, lambda *_: {'exit': 0, 'rejected': []})
        always_red = observer.observe(CONTROLS, None, lambda *_: {'exit': 2, 'rejected': ['CA02', 'V02']})
        for result in (always_green, always_red):
            self.assertFalse(any(trial['passed'] for trial in result['trials'].values()), REPAIR)
        with tempfile.TemporaryDirectory() as folder:
            for trial in catalog():
                (Path(folder) / trial.file).write_text('sin el control', encoding='utf-8')
            missing = observer.observe(Path(folder), None, simulated)
        with tempfile.TemporaryDirectory() as folder:
            repeated = Path(folder) / 'quality'
            shutil.copytree(CONTROLS, repeated)
            trial = catalog()[0]
            with (repeated / trial.file).open('a', encoding='utf-8') as stream:
                stream.write('\n# ' + trial.original + '\n')
            ambiguous = observer.observe(repeated, None, simulated)
        self.assertFalse(ambiguous['trials'][trial.name]['passed'], REPAIR)
        self.assertFalse(any(trial['passed'] for trial in missing['trials'].values()), REPAIR)

    def test_files_that_change_during_a_trial_invalidate_the_observation(self):
        with tempfile.TemporaryDirectory() as folder:
            changing = Path(folder) / 'quality'
            shutil.copytree(CONTROLS, changing)

            def altered(*arguments):
                (changing / 'later.txt').write_text('cambio', encoding='utf-8')
                return simulated(*arguments)

            self.assertRaises(sandbox.Unobservable, observer.observe, changing, None, altered)

    def test_an_infrastructure_failure_is_never_the_expected_rejection(self):
        def broken(*_):
            raise sandbox.Unobservable('sin terminar a tiempo')

        result = observer.observe(CONTROLS, None, broken)
        self.assertFalse(any(trial['passed'] for trial in result['trials'].values()), REPAIR)

    def test_untrusted_output_is_reduced_to_known_identifiers(self):
        valid = json.dumps({'ok': False, 'errors': [{'id': 'CA02'}, {'id': 'CA02'}]}).encode()
        self.assertEqual(sandbox.response(2, valid), {'exit': 2, 'rejected': ['CA02']})
        for status, output in ((2, b''), (0, valid), (2, b'\xff'), (2, b'{"ok":false,"errors":[],"errors":[]}'),
                               (0, b'{"ok":true,"errors":null}'), (0, b'{"ok":false,"errors":[]}'),
                               (2, b'{"ok":false,"errors":[{"id":"::error::x"}]}')):
            with self.subTest(output=output):
                self.assertRaises(sandbox.Unobservable, sandbox.response, status, output)

    def test_the_published_example_matches_the_tested_delivery(self):
        self.assertEqual(json.loads((EXAMPLES / 'delivery.json').read_text(encoding='utf-8')), delivery())
        for trial in catalog():
            self.assertNotEqual(trial.valid, trial.adverse, trial.name)


class ConfigurationTests(unittest.TestCase):
    ENTRY = {'id': 55, 'caller': CALLER, 'workflow': WORKFLOW, 'policies': [POLICY], 'since': '2026-01-01T00:00:00Z'}

    def load(self, content):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'signers.json'
            path.write_text(content, encoding='utf-8')
            return signatures.configured(REPOSITORY, 'main', path)

    def test_a_damaged_policy_blocks_and_an_unlisted_repository_has_none(self):
        self.assertEqual(self.load(json.dumps({REPOSITORY: self.ENTRY})), reviewer())
        self.assertIsNone(self.load('{}'))
        for field, value in (('policies', []), ('policies', ['main']), ('id', '55'), ('workflow', '../x.yml'),
                             ('since', 'ayer'), ('extra', 1)):
            with self.subTest(field=field):
                self.assertRaises(GitHubError, self.load, json.dumps({REPOSITORY: {**self.ENTRY, field: value}}))
        self.assertRaises(GitHubError, self.load, '{"a":1,"a":2}')


if __name__ == '__main__':
    unittest.main()
