"""Build release-shaped inputs with fictional tasks, deliveries, accounts and review URLs."""
from copy import deepcopy

from delivery_graph import EPIC, Roadmap, package, subject

# In delivery order. A component can be both a direct child and a shared prerequisite.
BLOCKERS = {101: (), 103: (101,), 102: (101,), 104: (101,), 105: (104,),
            106: (103, 104, 105), 107: (103, 105), 108: (102, 106, 107)}
DAYS = {number: day for day, number in enumerate((*BLOCKERS, EPIC), 1)}
EXTRA_CHECKS = {
    'I02': 'Contrastar la lista de palabras con la transcripción guardada.',
    'I03': 'Volver a leer las dos marcas de tiempo.',
    'I04': 'Contrastar las marcas con la revisión independiente.',
}


def contract(number, template):
    """Extend the examples only at their published subtask and implementation sections."""
    if number == EPIC:
        extra = [f'- [x] #{child} · Comprobar la etapa {child} de la transcripción.'
                 for child in sorted(BLOCKERS)[2:]]
        heading = '## Preparación'
    else:
        extra = [f'- [x] **{key}** {text}' for key, text in EXTRA_CHECKS.items()
                 if key != 'I04' or number in (105, 108)]
        heading = '## Criterios de aceptación'
        if number in (106, 107, 108):
            template = template.replace('**Prioridad** · P0', '**Prioridad** · P1')
    before, marker, rest = template.partition(heading)
    if not marker:
        raise ValueError('Falta una sección obligatoria en el ejemplo de preparación.')
    return before.rstrip() + '\n' + '\n'.join(extra) + '\n\n' + marker + rest


def release():
    """Bind every dependency to its own observed close before attesting the parent."""
    archive = Roadmap()
    for number, day in DAYS.items():
        children = tuple(sorted(BLOCKERS)) if number == EPIC else ()
        archive.add(number, day, children=children, blockers=BLOCKERS.get(number, ()))
        issue = archive.items[subject(number)]
        issue['body'] = contract(number, issue['body'])
        inputs = archive.documents[number]['current']['inputs']
        document = package(number, issue['body'], day, inputs)
        audit, evidence = document['audit'], document['evidence']
        for point in EXTRA_CHECKS:
            if point in audit['contract']:
                evidence['review']['verdicts'][point] = 'approved'
                evidence['requirements'][point] = deepcopy(evidence['requirements']['I01'])
                audit['decisions'][point] = {'decision': 'approved', 'observation': EXTRA_CHECKS[point]}
                for group in (document['current']['runs'], audit['replays']):
                    group['inspection']['covers'].append(point)
        archive.documents[number] = document
        archive.sign(number, day)
    return archive
