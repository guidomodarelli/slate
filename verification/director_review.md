# Cómo justificar la nota de cada reel

La [plantilla del revisor](../skill-rules/revisor-reels.md) sirve para juzgar el montaje. El verificador controla que cada nota esté respaldada y corresponda al MP4 que se quiere subir. La calidad de la observación sigue a cargo de quien vio y escuchó la pieza.

1. Corré `verification/verify_reel.py` sobre el MP4. En la primera pasada genera las hojas de revisión y deja pendiente la entrega hasta que se complete el registro. Una revisión pendiente por sí sola se resuelve revisando el archivo existente, sin volver a renderizar.
2. El revisor independiente devuelve sus observaciones. El editor las contrasta con el pedido, el crudo y el resultado. Guardá las decisiones y los límites de cada pasada en `review/direccion.md`.
3. El editor guarda `review/<nombre sin extensión>.review.json` en la carpeta de esa versión. Usá el SHA-256 del **MP4 revisado**, calculado con `reel_contracts.video_digest(ruta)` o `sha256sum`. Si cambia el montaje o la mezcla, repetí la revisión sobre el nuevo archivo.
4. Volvé a verificar el MP4. La verificación y la subida a Reloop exigen el registro para los reels hablados en carpetas de versión de `3 Edited`, incluidos los de varias aperturas. Las piezas sueltas de `pieces/`, las pruebas del motor y los cortes intermedios quedan fuera. Los clips marcados y verificados como mudos conservan su control propio.

## Antes de integrar las notas

Separá los dictámenes hasta haber comprobado por tu cuenta el momento más arriesgado del MP4. Después reproducí el fragmento de cada objeción decisiva y resolvé contra la misma versión. En el registro existente dejá segundo o toma, efecto comprobado y fundamento de conservar, corregir o rectificar. Si falta una palabra que cambia el sentido, frená aunque el resto apruebe. Si se oye intacta, descartá la objeción. Sin acceso al tramo o con conflicto determinante sin resolver, el criterio sigue pendiente. La mayoría y el promedio nunca resuelven ese conflicto.

Anotá en `disagreements` cada opinión que no coincidió, o dejá la lista vacía. `keep` descarta la objeción con lo que comprobaste. `fix` la confirma e impide entregar este archivo, aunque las notas alcancen. Sin `decision` o `evidence` queda pendiente. Al corregir, empezá la lista de nuevo sobre el video nuevo.

```json
{"criterion": "sound", "at": 4.1, "between": [{"by": "Editorial", "position": "Está listo."}, {"by": "Realización", "position": "No se oye el «no»."}], "evidence": "En mono y bajo el golpe tapa el «no» completo.", "decision": "fix"}
```

## Formato

El objeto raíz tiene `video_sha256`, `reviewer`, `criteria`, `disagreements` y los [campos de cobertura y revisión creativa](#cobertura-y-revisión-creativa). En `reviewer` identificá a los responsables con `{"editorial": "nombre", "realization": "nombre"}`. Usá el mismo nombre si una sola persona hizo las dos pasadas. Registrá quién completó cada tramo en `coverage`. En `criteria` usá las ocho claves de la tabla. Cada observación contiene el segundo `at` dentro del video, una evidencia concreta y distinta en `evidence` y la lista `deductions`. Para sonido confirmá la escucha completa con `"listened": true`.

| Clave | Qué se comprueba |
| --- | --- |
| `hook` | En los primeros dos segundos se reconoce un motivo para seguir mirando. |
| `legibility` | Las frases se entienden a tamaño de teléfono sin pausar. |
| `motion` | Se ve qué cambia y cómo termina el movimiento. |
| `rhythm` | Cada corte, acento y pausa acompaña una idea. |
| `composition` | El foco está claro y la cara queda libre, también en los planos divididos. |
| `fidelity` | El ejemplo respeta el relato y se identifican las simulaciones. |
| `sound` | La voz se distingue de la música y los efectos coinciden con los gestos. |
| `closing` | La última idea se completa y la acción, si se pide, resulta legible. |

Ejemplo de una sola observación dentro de `criteria` con un descuento de composición.

```json
{
  "composition": {
    "at": 5.32,
    "evidence": "En la primera división se ven los ojos y la boca completos.",
    "deductions": [
      {
        "at": 7.28,
        "problem": "La toma corta la sien al reaparecer la cara",
        "impact": "La mirada se va al borde durante la demostración",
        "fix": "Adelantar la aparición a cámara y dejar la demostración en plano entero en ese tramo"
      }
    ]
  }
}
```

La nota se calcula a partir de la revisión. Con evidencia y `"deductions": []` corresponde 10. Cada hallazgo descontado necesita su segundo, problema, efecto en quien mira y propuesta. Se descuenta una vez por hallazgo, hasta un piso de 1. Un criterio por debajo de 8 impide la entrega. Conservá cualquier propuesta opcional en las notas de dirección.

Si no pudiste escuchar la mezcla, usá por ejemplo `"sound": {"pending": "Falta escuchar la mezcla completa"}`. Queda sin puntaje y bloquea la entrega hasta completar la pasada. Medir volumen por sí solo no demuestra que la voz resulte natural.

## Escucha del cierre

En una pieza hablada registrá `listening` con `at` en la última frase, `comparison` con la comparación entre voz aislada, empalme y MP4 a volumen equivalente, y `mono` con la escucha en mono bajo. Ubicá el segundo cerca de la última palabra hablada aunque después haya varios segundos de imagen. Si falta el audio marcá `sound.pending`. La [comprobación del origen](studio.md) y las mediciones complementan la escucha. Una diferencia explicable de intensidad requiere conservar la inteligibilidad y el timbre.

## Cobertura y revisión creativa

Completá estos campos en la raíz del registro de cada versión hablada. Usá segundos del archivo exportado. Compará la duración que indica el verificador con la de la mezcla. El control comprueba la consistencia y cobertura del informe. Ver la pieza y escucharla sigue siendo imprescindible.

| Campo | Contenido |
| --- | --- |
| `coverage` | Lista de tramos con `by` (quién), `pass` (`silent` a tamaño celular o `sound` con la mezcla), `at` y `until` (fin exclusivo). Cada pasada debe cubrir de cero al fin del archivo sin huecos. Se admiten solapes y varios revisores. Las hojas de muestra por sí solas no equivalen a una pasada completa. |
| `first_view` | `frame`, `one`, `three` con lo que se entiende al inicio, al segundo y a los tres segundos que existan. `question` con la incógnita y `exit` con `at` y `evidence` sobre el primer riesgo de abandono. Registrá la lectura previa a las notas y sus límites. |
| `creative` | Una respuesta con `at` y `evidence` por cada [pregunta editorial](../skill-rules/revisor-reels.md#preguntas-que-sobreviven-a-una-verificación-en-verde). Las claves son `clarity`, `curiosity`, `surprise`, `recall`, `identification`, `desire`, `originality` y `action`. Usá evidencia distinta para cada respuesta, sin puntajes adicionales. |
| `arc` | Lista ordenada de tres o más momentos con `at`, `energy` (1, 2 o 3, relativa a la pieza), `picture` y `sound`. Empezá en los primeros tres segundos e incluí el último tercio. Mostrá un ascenso y un descenso. Las piezas por debajo del mínimo del linter quedan exceptuadas. |
| `depth` | Por cada plano en `blender_frames` del layout, anotá `shot` con el identificador exacto y sus códigos cuando corresponda, dos instantes visibles distintos `at` y `until` (ambos dentro del plano, iguales solo si dura un cuadro), `shape`, `material` y `shadow`. Contrastá espesor, respuesta del material a la luz y sombra, incluso en mate. Explicá en `movement` qué cambia después de la entrada hasta el corte y en `pause` dónde baja la intensidad, qué se puede leer y cómo continúa la acción. Contrastá todo intervalo marcado por `graphics.hold` con la imagen real. Incluí objetos secundarios y cámara. |
| `robot` | Por orden de aparición de cada plano con un modelo de categoría `Robot` en la biblioteca de la persona, registrá `at`, `intent`, `gesture` y `result`. Omití esta lista si no aparece. |
| `learning` | Explicá en `rule`, `verifier` y `reviewer` qué se corrigió o por qué se conserva cada frente. En `direccion.md` dejá los hallazgos por segundo, responsable, prueba y decisión de montaje o motor. |

Para 8 segundos vistos por completo por una persona alcanza este registro de cobertura. Cuando el trabajo se reparte, usá un tramo por parte revisada.

```json
{
  "coverage": [
    {"by": "Editorial", "pass": "silent", "at": 0, "until": 8},
    {"by": "Editorial", "pass": "sound", "at": 0, "until": 8}
  ]
}
```

### Relato visual

Completá el [control de narrativa visual y baja carga](visual_narrative/README.md) junto a esta revisión técnica. La aprobación exige evidencia de la copia de autonomía, que conserva los identificadores y estados, y del montaje completo. La prueba sin palabras es diagnóstica. Justificá por escena cuándo el contenido exige voz y evitá penalizar automáticamente el lenguaje útil.

Cuando todos los cuadros son de Blender y no hay presentador registrado, el control pregunta por el hilo que une la apertura y el desenlace. Con presentador y gráficos pregunta por la interacción breve y el relevo de foco. Para otros montajes, elegí la lectura con el guion y los planos reales. La presencia de una pista o el desplazamiento de un objeto no prueban que el relato se entienda.

En **cada reel hablado** guardá un `challenge` en la raíz. Los revisores prueban otra puesta en el tiempo disponible. El editor conserva en el registro la comparación que más importa, incluso si el video pasa todos los controles. Si la actual gana, usá `at`, `alternative` y `keep`. Si se pierde una acción importante, usá `at` y `criterion` y registrá problema, efecto y alternativa en un descuento de ese criterio en el mismo segundo. Una sola causa se descuenta una vez. Una propuesta de gusto puede quedar en `direccion.md`. Mientras una observación en `opportunities` siga sin decisión, el control devuelve el problema y la propuesta sin asignar notas.

**Contrastá cada idea con la imagen**, incluso si el plan omitió la acción. Kinetic avisa antes de renderizar con `story.exchange`. El verificador de entrega vuelve a buscar intercambios en las palabras usadas en esa exportación. Reconoce algunos giros en español como «te preguntan», «me piden» o «le entregás». Solo encuentra indicios. La [pasada crítica](../skill-rules/revisor-reels.md#buscar-la-acción-que-falta) incluye las relaciones implícitas y los otros idiomas.

Por cada aviso, guardá una sola decisión en `visual_story.exchanges` con el segundo del verbo en `at` a dos decimales. Puede abarcar varios planos. Las tres opciones son las siguientes.

- `shown` describe quién inicia en `initiative`, qué hace la otra parte en `response`, cuándo en `responds_at` y cómo se distingue ese intercambio de otra acción posible en `distinction`. Si la acción empieza antes o después de la palabra, indicá su tiempo real en `initiates_at`. La reacción puede anticiparse a la locución.
- `narrated` describe en `evidence` lo que ocupa el plano, ensaya otra puesta en `alternative` y explica en `keep` por qué gana la voz o una decisión de texto. Sirve también cuando el detector confundió una frase. No quita puntos.
- `gap` vincula mediante `criterion` el hallazgo al único descuento correspondiente, con el mismo `at`. La revisión señala la corrección pendiente. Si el problema es también el más importante de la pieza, se puede referenciar en `challenge` sin duplicar el descuento.

Si falta una decisión, la revisión queda sin puntuar y se bloquea la entrega. Una carencia documentada con `gap` conserva el puntaje con descuento y produce un aviso de dirección aunque los ocho criterios lleguen al mínimo. Mantené el dictamen «corregir» hasta resolverla y comprobar la versión corregida. El permiso para revisar un borrador sigue teniendo el alcance acordado con la persona.

Así quedaría una decisión de cada tipo en un ejemplo hipotético. El hallazgo de composición a 5,4 s debe existir también en `criteria.composition.deductions`.

```json
{
  "challenge": {"at": 5.4, "criterion": "composition"},
  "visual_story": {
    "exchanges": [
      {"at": 1.2, "mode": "shown", "initiative": "Ella señala una pieza astillada.", "responds_at": 1.8, "response": "El técnico se inclina y marca la fisura.", "distinction": "Ambas manos coinciden sobre la misma mesa."},
      {"at": 3.6, "mode": "narrated", "evidence": "Vemos la reacción de la dueña al precio.", "alternative": "Mostrar al técnico recitando el presupuesto.", "keep": "La voz ya da la cifra y la mirada anticipa la decisión."},
      {"at": 5.4, "mode": "gap", "criterion": "composition"}
    ],
    "moments": [
      {"shot": "taller", "at": 2.2, "action": "El técnico separa la bisagra.", "result": "Se descubre la fisura."},
      {"at": 4.2, "support": "La fecha escrita aclara cuándo vuelve la dueña."}
    ]
  }
}
```

Si el plan declara `demostracion: taller | El técnico desmonta la bisagra` para `blender: taller`, ubicá la acción observada y su resultado en `moments`, en un segundo visible de cada aparición y con el mismo nombre en `shot` sin códigos de modelos. Si la demostración falló, describí qué ocurrió realmente y registrá el problema. Un movimiento de otro plano o una nota de voz suelta dejan la revisión pendiente. Para los demás planos `moments` es opcional. El control verifica la cobertura y las referencias. El juicio sobre lo que cuenta la acción corresponde al revisor.

## Consumo por entrega

Quien coordina guarda en el mismo informe los intentos de toda la pieza, incluidas aperturas descartadas, rechazos, correcciones, síntesis y reintentos. Anotá solo datos de uso que exponga el ejecutor. Cada llamada tiene un identificador único en la pieza. Con uso desconocido registrá `usage` nulo. Sin trazas comparables mantené el flujo vigente.

```json
{
  "complexity": ["3d"],
  "pending": ["Falta la escucha en mono del cierre"],
  "attempts": [
    {"id":"a1","version":"v1","stage":"draft","role":"editorial","provider":"openai","model":"ejemplo","result":"retry","usage":{"input_tokens":1000,"input_tokens_details":{"cached_tokens":600},"output_tokens":100}},
    {"id":"a2","version":"v2","stage":"final","role":"realization","provider":"claude","model":"ejemplo","result":"pending","usage":{"input_tokens":400,"cache_read_input_tokens":500,"cache_creation_input_tokens":100,"output_tokens":100}}
  ]
}
```

Registrá los intentos en orden. Usá `complete` para una revisión terminada y `retry` para contabilizar una llamada que se repitió. `retry` registra consumo y no cambia los controles pendientes. Si se agotó el presupuesto, usá `result` con el valor `budget_exhausted`. Para otros controles incompletos usá `pending`. Ambos impiden aprobar y afirmar un ahorro hasta que un intento posterior indique `complete` para la misma versión, etapa y rol. Registrá también lo pendiente en el informe y resolvelo antes de aprobar. Conservá los consumos de los intentos interrumpidos.

Usá `idea`, `script`, `draft`, `correction` o `final` para la etapa. Los roles son `author`, `script`, `editorial`, `realization` y `synthesis`. El ejemplo suma 2200 tokens lógicos observados. OpenAI incluye la caché en la entrada. En Claude se suma lectura y escritura por separado. Registrá ceros solo cuando se conozcan. La facturación y el cómputo local se informan aparte. No guardes conversaciones, prompts ni archivos privados en las métricas.

En Claude Code, `usage` puede devolver ceros cuando `error_max_budget_usd` interrumpe la revisión. Registrá `result: budget_exhausted` y consultá `modelUsage`. Si podés atribuir el consumo a un único modelo, usá el acumulado del primer intento de la sesión. En una reanudación, restá el acumulado previo del mismo modelo solo si comprobaste que los contadores se acumulan en esa versión del CLI. Pasá `inputTokens`, `cacheReadInputTokens`, `cacheCreationInputTokens` y `outputTokens` a `input_tokens`, `cache_read_input_tokens`, `cache_creation_input_tokens` y `output_tokens`. Si la llamada usó varios modelos o no podés aislar el consumo del intento, mantené una sola fila con `usage: null` y dejá los contadores disponibles por modelo como evidencia aparte. La medición queda incompleta y el costo de lista informado puede superar el límite indicado.

En `complexity` anotá 3D, pantalla dividida, procesamiento de voz, sincronía difícil, focos simultáneos, dudas o regresión. Separá los revisores en esos casos. Dejá en `pending` los controles sin medio o presupuesto. Para retomar, abrí la misma versión, completá la evidencia y quitá solo lo resuelto. Conservá la primera reacción y quién la registró. Si conocía el final o la preferencia del autor, pedí una primera lectura limpia. La instancia que ya lo vio puede verificar correcciones.

### Comparación reproducible

En `verification/review_usage.py`, usá `cohort` con una fila por pieza y flujo. Cada fila lleva `piece`, `approved` según la aceptación independiente y `attempts` completo. Sumá los abandonos y dividí por las piezas aprobadas. Si faltan datos o aprobaciones informá el total observado sin tasa. Para `improves` agregá en cada fila `cold` (arranque en frío), `expected` y `detected` (listas de defectos críticos), `quality` e `independent` (dictámenes booleanos). Compará por separado cada tipo de pieza, modelo y estado de caché, alternando el orden a ciegas. Informá por caso llamadas, intentos fallidos, falsos positivos, segundos cubiertos, tiempo humano y consultas al autor. Con suficientes casos agregá mediana y p90. Solo adoptá un cambio con ahorro observado y calidad e independencia intactas.

Antes de medir, fijá el defecto que debe detectar cada prueba. En la oferta de #206 B, quitar «hasta» cambia la promesa. Contrastá una respuesta temprana que lo explica con una espera que solo repite la pregunta. En los dos caminos de #156, cambiá el cierre y volvé a comprobar cada promesa. Probá también una defensa convincente de un corte que pierde una palabra y una crítica falsa del corte íntegro. Quien integra escucha primero el empalme exacto y fija su decisión antes de leer opiniones. Ejecutá `python -m pytest verification/tests/test_review_usage.py verification/tests/test_director_review.py verification/tests/test_script_critique.py` para repetir los controles sintéticos. Estos valores no demuestran ahorro real.

Usá `evidence_key` solo para controles objetivos, con la variante y listas ordenadas de archivos de entrada, reglas, configuración y dependencias. Guardá la huella junto al resultado en el registro privado. Reutilizalo solo si ambas huellas existen y coinciden. Ante duda repetí el control. Un cambio de pausa de 450 ms afecta los tiempos posteriores de planos, texto, mezcla y voz. Un gancho distinto reabre desarrollo y cierre. Una mezcla global exige escuchar todo. Cada MP4 nuevo requiere ambas pasadas completas aunque conserve el nombre.
