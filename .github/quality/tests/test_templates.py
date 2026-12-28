"""Exercise the same Markdown boundary used by GitHub and local checks."""
import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KINDS = ('epic', 'issue', 'subissue')


def evaluate(body):
    completed = subprocess.run(['make', '-s', '-C', ROOT, 'verify-issue-readiness'], input=body, text=True,
                               capture_output=True, timeout=10)
    return completed.returncode, json.loads(completed.stdout)


def example(kind='issue'):
    return (ROOT / 'examples' / f'{kind}.md').read_text(encoding='utf-8')


class TemplateTests(unittest.TestCase):
    def test_github_offers_three_independent_choices(self):
        templates = list((ROOT.parent / 'ISSUE_TEMPLATE').glob('*.md'))
        self.assertEqual({file.stem for file in templates}, set(KINDS))

    def test_valid_issue_is_ready_without_granting_approval(self):
        code, report = evaluate(example())
        self.assertEqual((code, report), (0, {'check': 'verify-issue-readiness',
                                             'ok': True, 'errors': []}))

    def test_empty_or_partial_issue_is_not_ready(self):
        for body, field in [('', 'Objetivo'), (example().replace('0,1 y 0,6', '<completar>'), 'Entradas'),
                            (example().replace('[x]', '[ ]', 1), 'R01')]:
            with self.subTest(field=field):
                code, report = evaluate(body)
                self.assertNotEqual(code, 0)
                self.assertFalse(report['ok'])
                self.assertIn(field, [error['id'] for error in report['errors']])

    def test_complete_rejected_recovered_for_every_template(self):
        for kind in KINDS:
            with self.subTest(kind=kind):
                complete = example(kind)
                blank = (ROOT.parent / 'ISSUE_TEMPLATE' / f'{kind}.md').read_text(encoding='utf-8')
                before = evaluate(complete)
                self.assertEqual(before[0], 0)
                for invalid in (blank, blank.replace('[ ]', '[x]'), complete.replace(
                        '**I01** ', '**I01** <cambio concreto> ')):
                    code, report = evaluate(invalid)
                    self.assertNotEqual(code, 0)
                    self.assertIn('I01', {item['id'] for item in report['errors']})
                    self.assertTrue(all(error['correction'] for error in report['errors']))
                self.assertEqual(evaluate(complete), before)
                self.assertEqual(example(kind), complete)

    def test_every_clause_can_be_traced_and_has_a_verification(self):
        body = example()
        for original, replacement, target in [
                ('**CA02 · Caso límite.**', '**CA01 · Caso límite.**', 'CA01'),
                ('**V02 → CA02.**', '**V02 → CA01.**', 'CA02'),
                ('**V02 → CA02.**', '**V02 → CA99.**', 'V02'),
                ('**V04 · Independiente.**', '**V05 · Test.**', 'V04'),
                ('**D05**', 'D05', 'D05'), ('**R03**', '**R04**', 'R03'),
                ('## Implementación', '## Desarrollo', 'I01'),
                ('**R01** Confirmamos', '**R01** TBD', 'R01'),
                ('**Prioridad** · P0', '**Prioridad** · P4', 'Prioridad'),
                ('Equipo de control editorial', '  EQUIPO DE TRANSCRIPCIÓN', 'Revisa'),
                ('**Tipo** · Tarea', '**Tipo** · Entrega', 'Tipo'),
                ('**Dependencias** · Ninguna', '**Dependencias** · casi lista', 'Dependencias'),
                ('**Superior** · #100', '**Superior** · #0', 'Superior'),
                ('**Evidencia** · Adjuntar', '**Evidencia** · Ejemplo de cómo adjuntar', 'Evidencia')]:
            with self.subTest(original=original, replacement=replacement):
                code, report = evaluate(body.replace(original, replacement))
                self.assertNotEqual(code, 0)
                self.assertIn(target, {error['id'] for error in report['errors']})

    def test_hidden_or_ambiguous_readiness_is_not_accepted(self):
        body = example()
        for change in ['<!--' + body + '-->', '```markdown\n' + body + '\n```',
                       body + '\n**Entradas** · Más datos', body + '\n- [ ] **R01** Contradicción.',
                       body.replace('**Objetivo** · Conservar', '**Objetivo** · [completar] Conservar'),
                       body.replace('**Revisa** · Equipo de control editorial', '**Revisa** ·  ')]:
            with self.subTest(start=change[:15]):
                self.assertFalse(evaluate(change)[1]['ok'])

    def test_parent_and_child_constraints(self):
        for body, target in [(example('epic').replace('## Tareas de la épica', '## Referencias'), 'Hijas'),
                             (example('subissue').replace('#101', 'Ninguna'), 'Superior')]:
            with self.subTest(target=target):
                self.assertIn(target, {item['id'] for item in evaluate(body)[1]['errors']})

    def test_meaningful_sentences_are_not_placeholders(self):
        for phrase in ('Los datos sin completar bloquean el guardado.',
                       'Todo el conjunto conserva los tiempos.', 'Completar el formulario abre el editor.'):
            with self.subTest(phrase=phrase):
                self.assertTrue(evaluate(example().replace('Se excluye el reconocimiento de voz.', phrase)
                                         .replace('Conservar las marcas de tiempo al guardar una transcripción.', phrase))[1]['ok'])

    def test_standalone_and_bracketed_prompts_block_readiness(self):
        for phrase in ('TODO', 'completar', '[completar]', '(completar)', '...', 'N/A', 'Ejemplo: cargar'):
            with self.subTest(phrase=phrase):
                self.assertFalse(evaluate(example().replace('Equipo de transcripción', phrase))[1]['ok'])

    def test_placeholder_in_clause_title_or_responsible_is_not_data(self):
        for original, change, field in (
                ('CA02 · Caso límite.', 'CA02 · <criterio>.', 'CA02'),
                ('Equipo de control editorial', '[nombre del revisor]', 'Revisa'),
                ('Equipo de control editorial', 'Equipo   de transcripción', 'Revisa'),
                ('Equipo de control editorial', '@equipo de transcripción', 'Revisa'),
                ('**I01** ', '**I01** [escribir aquí] ', 'I01')):
            with self.subTest(change=change):
                self.assertIn(field, [error['id'] for error in evaluate(
                    example().replace(original, change))[1]['errors']])

    def test_bracketed_examples_do_not_substitute_for_actual_data(self):
        for prompt in ('[Ejemplo: cargar]', '[Completar aquí]', '[pendiente]', '[TODO]'):
            with self.subTest(prompt=prompt):
                self.assertIn('Entradas', [error['id'] for error in evaluate(example().replace(
                    'Dos palabras de prueba a 0,1 y 0,6 segundos y un archivo temporal.', prompt))[1]['errors']])

    def test_notation_and_quoted_ui_text_are_meaningful(self):
        for phrase in ('Rechazar tiempos < 0 o > 60 segundos.', 'Mostrar «Cargando…» al abrir.',
                       'Mostrar «Cargando...» al abrir.'):
            with self.subTest(phrase=phrase):
                self.assertTrue(evaluate(example().replace('**I01** ', '**I01** ' + phrase))[1]['ok'])

    def test_extra_boxes_and_malformed_ids_cannot_disappear(self):
        for original, change, field in [
                ('## Implementación', '## Implementación\n  - [ ] **I02** <cambio concreto>', 'I02'),
                ('## Implementación', '## Implementación\n* [ ] **R04** Comprobar permisos.', 'R04'),
                ('**R03**', '**R03ABC**', 'R03'),
                ('**R03**', '**R03 · Texto**', 'R03'),
                ('**CA01 · Recorrido principal.**', '**CA01ABC**', 'CA01')]:
            with self.subTest(change=change):
                self.assertIn(field, [error['id'] for error in evaluate(
                    example().replace(original, change))[1]['errors']])

    def test_filling_github_templates_produces_a_ready_body(self):
        for kind in KINDS:
            with self.subTest(kind=kind):
                template = (ROOT.parent / 'ISSUE_TEMPLATE' / f'{kind}.md').read_text(encoding='utf-8')
                body = template.split('---\n', 2)[2]
                filled = example(kind).splitlines()
                rows = []
                for line in body.splitlines():
                    if line.startswith('**') and ' · <' in line:
                        name = line.split(' · ')[0]
                        line = next(row for row in filled if row.startswith(name))
                    if line.startswith('- [ ] **R'):
                        line = line.replace('[ ]', '[x]')
                    if line.startswith('- [ ] **') and '<' in line:
                        label = line.split('**')[1]
                        line = next(row for row in filled if row.startswith(f'- [ ] **{label}**'))
                    if line.startswith('- [ ] <referencia>'):
                        line = '- [ ] #101 · Marcas de tiempo conservadas.'
                    rows.append(line)
                submitted = '\n'.join(rows)
                self.assertEqual(evaluate(submitted)[0], 0)
                self.assertNotEqual(evaluate(submitted.replace('[x]', '[ ]', 1))[0], 0)

    def test_examples_cannot_be_used_as_responsible_people(self):
        for prompt in ('[ejemplo]', 'Ejemplo sin completar', 'Ninguna', 'Por decidir', 'Nombre del revisor'):
            with self.subTest(prompt=prompt):
                self.assertIn('Revisa', [error['id'] for error in evaluate(
                    example().replace('Equipo de control editorial', prompt))[1]['errors']])

    def test_partial_markers_mixed_with_a_real_sentence(self):
        for prompt in ('(completar)', '[TODO]', '[ejemplo]', '< responsable independiente >',
                       '<responsable independiente', '[Completar aquí]', '[TBD]'):
            with self.subTest(prompt=prompt):
                self.assertIn('I01', {item['id'] for item in evaluate(example().replace(
                    '**I01** ', f'**I01** {prompt} '))[1]['errors']})

    def test_quoted_values_and_mathematical_comparisons_are_preserved(self):
        for phrase in ('Rechazar tiempos si t<0 o t>60.', 'Rechazar el valor «por definir».',
                       'Mostrar "TBD" en la primera columna.'):
            with self.subTest(phrase=phrase):
                self.assertTrue(evaluate(example().replace('**I01** ', '**I01** ' + phrase))[1]['ok'])

    def test_published_examples_and_links_are_not_prompts(self):
        for value in ('Conservar el `<title>` de la página.', 'Ver <https://example.com/a>.',
                      'Pendiente de pago se muestra en rojo.', 'Aceptar valores < 5 y > 1.'):
            with self.subTest(value=value):
                self.assertTrue(evaluate(example().replace(
                    'Conservar las marcas de tiempo al guardar una transcripción.', value))[1]['ok'])

    def test_comments_preserve_location_and_never_supply_data(self):
        body = '<!--\nnota\n-->\n' + example() + '\n- [ ] Texto sin identificar'
        line = len(body.splitlines())
        self.assertIn(f'L{line}', {item['id'] for item in evaluate(body)[1]['errors']})

    def test_all_github_checklist_styles_are_reviewed(self):
        for marker in ('* ', '+ ', '-  ', '  - ', '1. ', '2) '):
            with self.subTest(marker=marker):
                body = example().replace('## Criterios de aceptación',
                    f'## Criterios de aceptación\n{marker}[ ] **CA04 · Extra.** No se altera el texto.')
                self.assertIn('CA04', {item['id'] for item in evaluate(body)[1]['errors']})

    def test_markdown_links_are_not_bracketed_prompts(self):
        for text in ('Consultar [ejemplo de entrada](https://example.com/entrada).',
                     'Consultar [pendiente](./pagos.md) y comprobar el total.'):
            with self.subTest(text=text):
                self.assertTrue(evaluate(example().replace(
                    'Validar los tiempos antes de escribir y conservar la precisión original.', text))[1]['ok'])

    def test_comparisons_do_not_hide_partial_instructions(self):
        for text, valid in [('Verificar que inicio < fin.', True),
                            ('Comprobar inicio < fin y duración > cero.', True),
                            ('Verificar que inicio < fin. [TODO]', False),
                            ('Verificar que inicio < fin. <cambio concreto>', False),
                            ('< responsable independiente >', False)]:
            with self.subTest(text=text):
                self.assertEqual(evaluate(example().replace(
                    'Validar los tiempos antes de escribir y conservar la precisión original.', text))[1]['ok'], valid)
