# Repetir el recorrido de entrega de Slate y Ekia

Este ensayo privado usa los dos lectores de producción y prueba por separado los controles de entrega de cada repositorio. Todos los ejemplos son sintéticos. Los ensayos de cierre sustituyen únicamente el transporte de GitHub. Ninguna prueba publica información, abre proyectos de edición ni genera imágenes, audio o video.

## Ejecutar las dos comprobaciones

Usá copias de confianza, en Linux x86-64, con una cuenta sin privilegios. La matriz del [workflow](../../.github/workflows/quality-integration.yml) fija el commit del kit que se contrasta. Antes de actualizar esa referencia, revisá el cambio y repetí la matriz con el commit nuevo. Para verificar una integración, repetí también sobre los dos commits efectivamente integrados. Registrá las versiones y los resultados en la tarea privada.

Desde la raíz de Slate, con Python 3.11 a 3.14, indicá la ruta de la copia del kit que vas a comprobar. Debe contener sus controles de entrega y el plan de texto. Si la copia instalada todavía no tiene los controles, usá una copia separada del commit indicado en el workflow y reemplazá la ruta del primer comando.

```sh
export EKIA_CHECKOUT="$HOME/ekia"
git rev-parse HEAD
git -C "$EKIA_CHECKOUT" rev-parse HEAD
python3 -m venv "$HOME/.venvs/quality-integration"
. "$HOME/.venvs/quality-integration/bin/activate"
python3 -m pip install --only-binary=:all: --require-hashes -r .github/quality/requirements.txt -r audit/quality/requirements.txt
python3 -m pip check
QUALITY_SURFACE=slate python3 -IB audit/quality/test_delivery_integration.py
QUALITY_SURFACE=ekia python3 -IB audit/quality/test_delivery_integration.py
```

Cada ejecución debe terminar con **cuatro pruebas aprobadas**. Una recorre los tres tipos de plantilla. Otra comprueba que el ejecutor rechace las omisiones. La tercera ejecuta dos casos sobre datos técnicos y editoriales. La última ejecuta cuatro casos sobre el conjunto de entregas. El comando exige la confirmación del módulo y el número de casos al final de cada ejecución. Rechaza una salida anticipada con código cero, los casos omitidos y los fallos aceptados como esperados. Al sumar un caso, actualizá también el conteo correspondiente en `REQUIRED_CASES`. Cada una arranca un intérprete aislado para evitar que las importaciones de un repositorio oculten problemas del otro. En una ejecución local sin variables se usan los controles de Slate y el plan de texto del kit instalado. Eso cubre solo la primera mitad de la matriz.

## Qué debe ocurrir

- [Plantillas y casillas](template_journey.py). Para cada épica, tarea y subtarea, los dos verificadores deben reconocer el mismo contrato al completar las dos plantillas con el mismo ejemplo. La plantilla vacía y la falta de R01 impiden empezar. Al recuperar el ejemplo, la preparación vuelve a aprobarse y las casillas de entrega siguen pendientes. Solo la muestra en memoria marca las casillas restantes para comprobar que la lista se completa sin cambiar los requisitos. El ensayo usa los archivos de ambos commits. La disponibilidad de las opciones en GitHub se comprueba aparte.

- [Lectores y acceso](cross_project.py). El archivo de palabras y el plan de texto conservan «Inicio» a 0,1 s y «Fin» a 0,6 s. El subtítulo agrupa ambas palabras en un bloque de 0,1 a 1 s. Los dos lectores rechazan tiempos negativos, invertidos o no finitos. El cambio de «Revisá dos marcas» a «Revisá ambas marcas» conserva las tres comprobaciones de tiempos. Requiere repetir texto, integración e inspección. Al quitar el permiso de lectura a cada entrada temporal, los seis controles deben devolver `Acceso` sin publicar el contenido. La recuperación debe conservar los originales y producir el mismo resultado. Comprobá que el comentario preparado se pueda reconstruir y validar.
- [Dependencias y cierre](completion_graph.py). El [caso de nueve tareas](release.py) tiene ocho hijas, doce relaciones de bloqueo y 170 requisitos. Retirar una prueba, rechazar la revisión o registrar un dictamen de auditoría contrario debe devolver el ID en el cierre manual, en el cierre por referencia y en la comprobación de la épica. La recuperación vuelve a acreditar el conjunto de ejemplo. Si se reabre una entrega, se pierde acceso o cambia el commit, quedan acreditadas solo las ramas independientes. Una entrega compartida se cuenta una vez.
- **Diagnóstico.** Revisá el nombre, la tarea y el ID del subcaso fallido. Si falta acceso, recuperá la copia de confianza y los permisos antes de repetir. Conservá la evidencia de cada fallo y de su resolución. No cambies la expectativa para aceptar una regresión.

Estos resultados demuestran el comportamiento de los controles. El cierre real requiere [comprobar cada entrega vigente](../../.github/quality/completion.md), [verificar la épica](../../.github/quality/epics.md) y acreditar la integración con una nueva revisión independiente.
