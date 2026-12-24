# Revisión por apertura

La prueba de una buena apertura empieza antes de ofrecerla. Leé la [guía de guion](../../skill-rules/preproduccion.md) y preguntate qué espera averiguar quien mira y dónde lo aprende. Si solo tenés la idea, identificá qué se puede mostrar de verdad. Si una pregunta requiere una causa y los papeles solo permiten comparar dos horarios, cambiá la pregunta.

## Cómo se usa

La sesión que prepara el guion también prepara la revisión. Dejá ambas en `.kit/`, que es privada. Ejemplo para crear sin reemplazar nada, desde la carpeta del proyecto y con Reloop disponible.

```bash
~/ekia/python/bin/python ~/ekia/tools/preproduction.py save ".kit/guion.json" --check
~/ekia/python/bin/python ~/ekia/tools/preproduction.py save ".kit/guion.json" --check --review ".kit/guion.review.json"
~/ekia/python/bin/python ~/ekia/tools/preproduction.py save ".kit/guion.json" --review ".kit/guion.review.json"
```

1. La primera consulta devuelve la huella de la versión, avisos y `review.missing` con código 1. Es lo esperado sin revisión. Al reemplazar a pedido, incluí `--id <id>` desde esta consulta. Al agregar un gancho, usá `hook <id> --says "…" --angle "…"` en lugar de `save <archivo>` en las tres órdenes. Conservá la placa y las demás opciones entre una y otra.
2. Revisá el material de cada alternativa. Anotá la huella en el archivo privado junto con las pruebas. Con `--check --review`, una lista `errors` vacía y código 0 indican que pasó el control. Para un pedido exclusivamente local, terminá acá.
3. Recién al guardar, quitá `--check`. El kit repite el análisis sobre el contenido que leyó, antes de subir adjuntos o modificar el guion. Confirmá en `show <id>` el texto y la duración de cada alternativa.
4. Si cambia la pieza, el ritmo o los avisos, volvé a leer la versión. Actualizá las pruebas y **solo entonces** su huella. Nunca copies a ciegas una huella nueva sobre una revisión vieja. La huella detecta cambios accidentales. No autentica al autor ni lee las fuentes.

El control corre en [los comandos de EKIA](https://github.com/guidomodarelli/ekia/pull/105) cuando la carpeta registrada tiene `verification/lint_script.py`. En Claude Code sigue existiendo el control previo de `script_hook.py` para el cierre. La edición manual en la página, otros clientes de la API y el texto que se escribe directamente en el chat quedan fuera del control técnico. Aplicá la guía igualmente y volvé a comprobar la versión final antes de grabar. Nunca envíes el archivo de revisión a Reloop.

## Qué anotar

Leé juntos el [guion de las dos fotos](../../skill-rules/estudios/hook-example.json) y [su revisión completa](../../skill-rules/estudios/hook-example.review.json). Su huella corresponde a esa prueba con un ritmo de 2,58 palabras por segundo. No se comparte entre versiones. Cada cita tiene `at` y `quote`. Usá texto literal, sin marcas de énfasis. Conservá tildes, números y negaciones.

| Dónde | Qué se cita |
| --- | --- |
| `G` | Solo el gancho de esa versión. `field` vale `text` para la voz o el texto sin voz, `card` para la placa y `shot` para la acción de una toma. El valor por defecto es `text`. |
| `B1`, `B2`… | Las líneas comunes en orden. Se puede citar el texto, una acción o el campo `pantalla` con `card`. |
| `C` | El cierre elegido. Si no hay pedido ni cierres alternativos, puede mostrar el resultado, la toma que lo demuestra, sus condiciones y lo que se lleva la persona. |
| `D` | La descripción del formato `texto_corto`. No se le asignan tiempos de voz. |

En la raíz guardá `fingerprint`, `viewer` con la situación concreta, `proofs` con pruebas identificadas y `openings` en orden de grabación. Para una venta, `benefit` cita el cambio para la persona antes del pedido. Para educación y explicaciones de venta, `use` cita qué puede hacer sin comprar. Si el guion ya guardado perdió su campo privado `profile`, recuperá la ficha original y registrala en la revisión cuando corresponda. El intervalo de 20 a 40 segundos pertenece a los anuncios de Multitas.

Completá cada elemento de `openings` en el orden de las variantes.

- `mode` vale `intrigue` si queda algo por averiguar, `story` para un relato o `direct` para una respuesta inmediata. `promise` expresa en una frase lo que espera recibir quien mira. `trigger` es la cita exacta del gancho, `answer` identifica su prueba en `proofs` y `reason` explica por qué alcanza. Que coincidan palabras sueltas no garantiza que se responda la pregunta.
- `expects` debe coincidir con el `kind` que la prueba demuestra. Usá `cause` para explicar una causa, `comparison` para una comparación, `method` para un procedimiento, `outcome` para un resultado, `story` para el desenlace de un relato y `opinion` para una opinión. Revisá el significado de ambos sin acomodar las etiquetas.
- Con intriga, `clue` ubica la pista en `G`. Si se parte de una creencia, `belief` ubica la frase y la revisión editorial comprueba si el público realmente la comparte. Si hay otra duda, cada elemento de `next` lleva `trigger` como cita ubicada del desarrollo, `promise`, `expects` y `answer`. La respuesta tiene que llegar después de su pista. No inventes preguntas para achicar un intervalo.

Cada prueba lleva la cita ubicada de la respuesta, `kind`, `scope` con la conclusión y su límite, y `origin`. Podés agregar `reveal` con el fragmento de esa cita que el guion reserva para la respuesta. Si se omite se compara la cita completa. En el ejemplo del taller sirve reservar «las once», aunque la frase continúe.

| `origin` | Evidencia que corresponde |
| --- | --- |
| `documented` | `source` con una URL concreta o `material:` y una ubicación precisa en material autorizado. Abrí y contrastá la fuente. Una dirección válida no comprueba un hecho. Sin datos personales. |
| `example` | `condition` cita dónde se identifica la simulación o el ejemplo en esa pieza. Una recreación nunca acredita un testimonio ni un resultado propio. |
| `demo` | `show` cita la acción de una toma con `field` igual a `shot`. Comprobá la captura real al grabar y al editar. |
| `opinion` | Solo para una opinión. No valida un resultado medido. |

Para cada cifra real citá su condición en `condition`, en la misma línea o antes. Para una afirmación adicional, usá `claims` en la raíz si es compartida o en la apertura si es propia. Cada elemento se documenta como una prueba con cita, origen y alcance. El control señala algunas unidades y montos fuera de las pruebas. Revisá también los que no reconozca, los números escritos con palabras, el conteo de una lista, los testimonios, los precios y las promesas.

## Cómo leer el resultado

- Una prueba ausente, una cita que no existe, una pregunta sin respuesta, un origen sin respaldo declarado, un pedido inválido o una revisión vencida impiden guardar. No se levantan con `decisions`.
- Los avisos de criterio llevan una clave como `kit.1` o `G2 intrigue.gap`. Corregí la pieza o, si hay un motivo comprobable, escribilo en `decisions` bajo esa clave exacta. Por ejemplo, `{"G2 intrigue.gap": "Los últimos once segundos dejan leer y repetir los dos pasos con la pantalla quieta."}`. El aviso sigue visible en `warnings`. «OK» no explica nada.
- `variants` muestra dónde empieza la cita de la respuesta, la lectura completa y, si se sostiene una duda, el mayor intervalo sin preguntas abiertas. Las tomas y placas se ubican al comienzo de su línea. El cálculo usa la velocidad de habla, sin silencios ni movimientos. El desarrollo y un solo cierre se cuentan por versión. Si se elige otro cierre, revisá esa lectura.
- En el [estudio de intriga, secciones 7 y 8](../../skill-rules/estudios/teaching-with-intrigue/report.md), abrir antes de 7 s y revisar intervalos de más de 10 s son orientaciones. En los 39 videos la mediana del intervalo fue 8 s en el grupo alto y 23,5 s en el bajo. Superaron 10 s **6 de 19** y **18 de 20**, respectivamente. Hay excepciones en ambos grupos. Estos datos no demuestran una causa ni garantizan retención.
- `pendingVideoChecks` deja las preguntas 8–12 para [la edición](../../skill-rules/editar-reels.md#reglas). Con el video real verificá la pista inicial, el segundo de la explicación, la sincronía con la voz, el aporte de los cortes y los efectos prescindibles. Para saber si alguien sintió curiosidad, aplicá la prueba con personas del estudio. Ningún campo del JSON lo certifica.

## Cómo probar un cambio

El hook de Git prueba sobre lo preparado para el commit los casos editoriales, los datos del estudio y las decisiones de Python. Corre sin red, Reloop ni Java. Para ejecutar las pruebas completas desde la raíz, usá el Python del kit y, opcionalmente, estas dos variables.

```bash
EKIA_TEST_KIT="$HOME/ekia" TLA2TOOLS_JAR="/ruta/a/tla2tools.jar" \
  ~/ekia/python/bin/python -m unittest discover -s verification/tests -p 'test_script*.py'
```

- `EKIA_TEST_KIT` apunta al código del kit. El test ejecuta los comandos reales contra un servidor HTTP temporal y una carpeta de trabajo aislada. Controla el ejemplo, un cambio de placa, el rechazo antes de escribir y la privacidad. Al sumar un gancho también comprueba las aperturas que ya estaban guardadas. Sin la variable se omite esa integración.
- `TLA2TOOLS_JAR` apunta a [TLC de TLA+](https://github.com/tlaplus/tlaplus/releases/tag/v1.8.0) y requiere `java` en el PATH. Sin esa variable se omiten los dos ensayos de TLC. El guardado diario no depende de Java.

[El modelo](model/review_gate.tla) contempla crear, reemplazar y agregar un gancho, hasta tres aperturas, revisiones vigentes o vencidas y cuatro estados de evidencia por apertura. TLC explora 992 estados. Las 496 decisiones terminales se cotejan con el verificador de Python. Se prueban además tres fallos intencionales, omitir el control al agregar un gancho, ignorar una edición y revisar solo la primera alternativa. Los tres deben producir contraejemplos.

La comprobación formal cubre ese modelo finito. El verificador de Python recibe el mismo contrato de datos para las tres operaciones. La integración de cada comando con el servidor se comprueba aparte en las pruebas del kit. El modelo no evalúa la verdad de las frases, las reacciones del público, la concurrencia ni la persistencia de Reloop.
