"""Keep both production readers and the selected checkout's delivery controls on one sample."""
from copy import deepcopy
import json
import os
from pathlib import Path
import tempfile
import unittest

from checkouts import CHECKOUT
from editorial.plan import build_plan
from visual_narrative.accessibility import subtitles, verify_subtitles
from revisions import TEXT, TIMINGS, apply_files, plan, published, retain, store, versions
from test_changes import CHANGES, PLAN, run
from test_completion import attest
from test_journey import GATES
from test_publication import expand, prepare_receipt
from test_templates import ROOT

MARKS = [{'word': 'Inicio', 'start': 0.1, 'end': 0.4}, {'word': 'Fin', 'start': 0.6, 'end': 0.9}]
ORIGINAL = 'Revisá dos marcas'
CORRECTION = 'Revisá ambas marcas'


class CrossProject(unittest.TestCase):
    def read_words(self, words):
        """Read timed text, without invoking image, video or audio production."""
        expected = ' '.join(entry['word'] for entry in words)
        events = [row for row in build_plan(words, 1.0, {}) if row['layer'] == 'text']
        self.assertEqual([row['word_index'] for row in events], list(range(len(words))))
        self.assertEqual([row['start'] for row in events], [entry['start'] for entry in words])
        captions = subtitles(words, 1.0)
        verify_subtitles(captions, words, 1.0)
        self.assertEqual(captions.splitlines()[1], '00:00:00,100 --> 00:00:01,000')
        text = ' '.join(captions.strip().splitlines()[2:])
        self.assertEqual(text, expected)
        return text

    def test_bad_timings_are_rejected_by_both_readers_and_the_initial_sample_can_be_read_again(self):
        self.assertEqual(ROOT.resolve(), (CHECKOUT / '.github/quality').resolve())
        words = deepcopy(MARKS)
        self.assertEqual(self.read_words(words), 'Inicio Fin')
        for start in (-1, 0.5, float('nan')):
            with self.subTest(start=start):
                invalid = [dict(words[0], start=start), words[1].copy()]
                with self.assertRaisesRegex(ValueError, r'words\[0\]'):
                    build_plan(invalid, 1.0, {})
                with self.assertRaisesRegex(ValueError, 'palabra 1'):
                    subtitles(invalid, 1.0)
                self.assertEqual(self.read_words(words), 'Inicio Fin')
                self.assertEqual(words, MARKS)

    def version(self, document, phrase):
        intervals = ((0.1, 0.3), (0.35, 0.55), (0.6, 0.9))
        words = [dict(word=word, start=start, end=end)
                 for word, (start, end) in zip(phrase.split(), intervals, strict=True)]
        files = {TIMINGS: json.dumps(MARKS, ensure_ascii=False), TEXT: self.read_words(words)}
        apply_files(document, files)
        for section in (document['current']['runs'], document['audit']['replays']):
            section['repeat'].update(expected=phrase, observed=files[TEXT])
        document['audit']['controls']['repeat']['expected'] = phrase
        attest(document)
        return files

    def test_recover_the_original_proof_after_access_loss_without_exposing_its_contents(self):
        previous, candidate, _ = versions()
        self.version(previous, ORIGINAL)
        files = self.version(candidate, CORRECTION)
        for key in ('read', 'reject', 'preserve'):
            retain(previous, candidate, key)
        attest(candidate)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store(root, previous, files)
            timing = root / 'files' / TIMINGS
            phrase = root / 'files' / TEXT
            saved = root / 'previous.json'
            original = saved.read_bytes()
            self.assertEqual(self.read_words(json.loads(timing.read_text())), 'Inicio Fin')
            draft = plan(candidate)
            status, change = run(PLAN, draft, root)
            self.assertEqual(status, 0, change)
            self.assertEqual(change['preserved'], [1, 2, 3])
            self.assertEqual(change['affected'], [4, 5, 6])
            self.assertFalse(change['verified'])
            approved = run(CHANGES, candidate, root)
            self.assertEqual(approved[0], 0)
            self.assertEqual(set(approved[1]['verified']), candidate['audit']['decisions'].keys())

            for item in (saved, timing, phrase, root / 'files'):
                with self.subTest(resource=item.name):
                    permissions = item.stat().st_mode & 0o777
                    try:
                        item.chmod(0)
                        self.assertFalse(os.access(item, os.R_OK), 'Usá una cuenta sin acceso de administrador.')
                        for gate in (PLAN, *GATES, CHANGES):
                            code, report = run(gate, draft if gate == PLAN else candidate, root)
                            self.assertEqual(code, 2)
                            self.assertIn('Acceso', {row['id'] for row in report['errors']})
                            self.assertFalse(report['verified'])
                            for private in (ORIGINAL, CORRECTION, 'Inicio Fin', TIMINGS, TEXT, directory):
                                self.assertNotIn(private, json.dumps(report, ensure_ascii=False))
                    finally:
                        item.chmod(permissions)
                    self.assertEqual(run(CHANGES, candidate, root), approved)

            phrase.write_text(ORIGINAL, encoding='utf-8')
            code, report = run(CHANGES, candidate, root)
            self.assertEqual(code, 2)
            self.assertIn('Archivos', {row['id'] for row in report['errors']})
            phrase.write_text(CORRECTION, encoding='utf-8')
            self.assertEqual(run(CHANGES, candidate, root), approved)
            self.assertEqual(saved.read_bytes(), original)
            self.assertEqual(timing.read_text(encoding='utf-8'), files[TIMINGS])
            status, result = prepare_receipt(candidate, root=root)
            self.assertEqual(status, 0, result.get('errors'))
            self.assertEqual(expand(result['receipt']), candidate)
            archive = published(previous, candidate)
            next(item for item in archive.comments if item['id'] == 302)['body'] = result['receipt']
            self.assertEqual(archive.run()['outcome'], 'verified')
            self.assertFalse(archive.writes)
