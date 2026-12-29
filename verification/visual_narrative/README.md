# Cómo comprobar una historia visual en Slate

Rige para los Reels y TikToks de todas las personas y proyectos. La [guía de creación](../../skill-rules/narrativa-visual.md) describe el criterio editorial. La [guía del revisor](../../skill-rules/revisor-reels.md) asigna las siete pruebas al equipo que ya revisa los reels. La nota evalúa el trabajo interno. La comprensión de una audiencia real se mide aparte.

## Antes de grabar o renderizar

Partí del [ejemplo de las facturas y el café](../../plantillas/relato.json). En preproducción va en `visualStory` del registro de revisión con una entrada de `hooks` por apertura, en el mismo orden. Para editar, elegí una apertura y guardá el plan actualizado junto al destino, por ejemplo `v3/reel_v3.story.json`. Usá la transcripción de esa versión. El guion, el corte, las pruebas aisladas y una entrega revisada son etapas distintas.

1. Anotá `creator` y completá `idea`. El campo `message` sintetiza la propuesta en una oración. Describí qué debería entender, sentir y recordar una persona y qué cambio cotidiano y beneficio verá.
2. Diseñá el primer cuadro, la acción en los primeros dos segundos y su recompensa. Prepará las acciones de todas las tomas sin usar las explicaciones para completar la historia. Aplicá las siete preguntas de `self_check`. Corregí los huecos. El creador puede verificar este paso con `check_story(plan, visual_only=True)` de [plan.py](plan.py).
3. Conservá los catorce campos de cada toma de la plantilla. `at` y `until` son segundos de inicio incluido y fin excluido. Los intervalos se tocan sin huecos ni solapamientos. `id` es único. Marcá el carácter `essential`. Hacé que `action`, `focus`, `framing` y `continuity` permitan producir la toma sin consultar la locución.
4. Recién entonces completá `spoken`, `narration`, `sound` y `text`. El inicio hablado coincide con la apertura real. En una pieza sin voz, usá `silent_reason` y justificá las capas que se omiten. Para proteger una intervención hasta la última palabra declarala en su escena, por ejemplo `"hold_until": {"phrase": "arma el guion", "occurrence": 2}`. Numerá desde 1 si la frase se repite.
5. Clasificá `dependency` en cada escena como `independiente`, `baja`, `media`, `alta` o `critica`. Para las dos últimas registrá el motivo en `justification` y la alternativa visual ensayada en `alternative`. El revisor debe hacer su propia evaluación. En una escena esencial de nivel medio, el revisor explica qué dato necesita la voz en `support`.

El control de guiones se ejecuta al guardar con revisión. En un montaje existente, `--draft` permite ajustar tiempos sin renderizar. En el director, `finish` valida el relato antes de resolver recursos. En Kinetic, la llamada directa a `render` vuelve a comprobarlo. Un análisis de texto o un storyboard siempre es provisional.

### Consultas y campos

[exchange.py](exchange.py) revisa las consultas que se muestran en pantalla. En cada escena con un mensaje completá `exchange`, como en el [ejemplo del Audi](../../skill-rules/estudios/concrete-example.story.json).

| Campo | Qué va |
|---|---|
| `case`, `sender`, `receiver` | Qué consulta es, quién escribe y quién la recibe. |
| `channel` | `comentario`, `directo`, `historia`, `whatsapp`, `llamada`, `correo` o `presencial`. Si cambia dentro del caso, `handoff` cuenta cómo se ve el paso. |
| `origin` | `ejemplo` con `identified`, que dice cómo se reconoce, o `documentado` con `source`. |
| `under` | En un comentario, la publicación donde está. |
| `gives`, `asks` | Los datos que quedan a la vista con su valor y los que se piden. |
| `when` | Opcional. El horario que se lee, por ejemplo `2026-03-05 15:30`. |

Si de la consulta sale otra publicación, la escena que la muestra lleva `publishes` con `publication`, `case` y `title`. Por ejemplo `{"publication": "Reel del primer auto", "case": "Consulta por el Audi", "title": "¿Es tu primer auto?"}`. Se devuelve si el comentario está en la misma publicación que inspiró, si la publicación aparece antes que la consulta o si el título solo repite palabras del mensaje. Un título que repite la idea con otras palabras lo juzga quien revisa.

En `gives` anotá por separado cada dato que se puede pedir en una respuesta. En el ejemplo, además de identificar el auto como «Audi A3», registrá la marca «Audi», el modelo «A3» y el año «2020». Usá los mismos nombres de campo en `asks`. El control compara los campos declarados. Quien revisa comprueba que coincidan con el mensaje visible.

Vuelve a corrección si se salta de canal sin mostrarlo, si se pide un dato que ya está a la vista, si cambia el auto o si la respuesta queda antes que la pregunta. Con voz, un mensaje sin `exchange` también se devuelve, tanto al guardar el guion como antes de renderizar. En una pieza sin voz se controla lo que esté declarado.

Dos o más nombres de campo en los rótulos de una escena, sin un valor, piden un caso concreto. Si se enseñan esos nombres, anotá el motivo en `teaches` y conservá los rótulos en la entrega. Los subtítulos quedan afuera. El control reconoce una lista corta de campos habituales y no sabe si el ejemplo es bueno. Eso lo decide quien revisa.

## Separar las capas según lo que aportan

Una palabra que pasa de detrás del cuerpo a delante conserva su posición y sus cuadros de lectura. Registrala una sola vez. Cada entrada de `text` identifica un bloque completo o las letras de un objeto en el layout. En Kinetic usá el identificador del bloque, por ejemplo `text-0001`, o el identificador del objeto con sus letras. En EKIA, el título es `hook`. Usá lista vacía si no hay texto. La transcripción accesible se controla aparte palabra por palabra.

- Registrá `id`, contenido visible en `value`, procedencia en `source` y función en `role`. Los orígenes son `objeto`, `rotulo`, `mensaje`, `interfaz`, `subtitulo` y `transcripcion`.
- Guardá el aporte en `purpose`, qué pasaría al quitarlo en `without` y cómo simplificarlo en `simplify`. Los booleanos `glance`, `competes` y `substitutes` indican si se reconoce de un vistazo, si disputa el foco o si reemplaza la acción. Si existe conflicto, explicá la solución en `resolution`.
- En autonomía conservá lo `identificativo` y lo `informativo` de lectura inmediata. Retirá lo `explicativo`, los subtítulos y las transcripciones. Para lo `redundante` decidí `keep` en la entrega según accesibilidad, claridad o énfasis. Eliminá del montaje lo descartado. La sugerencia de una a tres palabras admite excepciones. Una etiqueta flotante puede ayudar y un párrafo grabado en una malla puede distraer.

En el chat, incluí solo las pruebas autorizadas. En `draft.json` usá `"visual_reviews": ["autonomy", "independence"]` si se aprobaron ambas. Con una dirección de Kinetic propia usá `render(plan, proofs=("autonomy", "independence"), replacements=variantes)`. El mapa opcional de variantes se organiza por modo y por identificador de escena. Si hay letras inseparables, entregá la misma toma generada desde las capas originales, con la misma duración. Evitá tapar texto con manchas o deformar el objeto. Si no se puede obtener la prueba principal, la aprobación sigue pendiente.

## Primera mirada y comparación

1. Entregá al revisor editorial solo una copia anónima de `review/avances/autonomia.mp4`. Aislá el primer fotograma y los primeros dos segundos. Después mirá la secuencia. Reservá el guion, el nombre del proyecto, las explicaciones y el audio hasta registrar la lectura. Si el aislamiento fue imposible, dejá constancia.
2. Usá `capture_reading(video, lectura, duracion)` de [review.py](review.py). Escribe una sola vez `review/primera-mirada.json` con la huella de la copia y su duración medida en `source_duration`. Si el revisor entregó el registro sellado por separado, guardá también la copia exacta en la carpeta de controles de esa pasada. Las dudas iniciales conservan el tiempo de la primera copia aunque un recorte posterior elimine esos segundos. El registro incluye `reviewer`, `context`, `hook`, `story`, `protagonist`, `problem`, `action`, `result`, `benefit` y `uncertainties`, una lista de dudas con `at` y `detail`. Conservá esta primera lectura al corregir. Una segunda mirada con contexto no reproduce la sorpresa inicial.
3. Cuando se pueda, contrastá con `review/avances/visual.mp4`, sin palabras. Registrá qué cuesta más entender y qué etiquetas ayudan. Una prueba ausente o defectuosa genera una observación informativa. Nunca baja la nota.
4. Compará con la intención. Revisá el MP4 completo con voz, música, efectos y subtítulos. Oí también la mezcla en mono a volumen bajo. Comprobá acciones, utilidad, causalidad, lectura, empalmes, jerarquía y ritmo en cada toma. Anotá los límites de observación, incluidos los dispositivos reales que no pudiste probar.

## Cierre y correcciones

Completá `narrative` dentro del [registro de dirección de esa versión](../director_review.md). Generá las huellas con `reel_contracts.video_digest`. El archivo superior conserva `video_sha256` y los responsables en `reviewer.editorial` y `reviewer.realization`. La persona o agente que creó la historia no certifica su propia pieza.

| Campo en `narrative` | Evidencia |
|---|---|
| `plan_sha256`, `reading_sha256`, `autonomy_sha256` | Huellas del plan, la primera lectura y la copia de autonomía vigente. |
| `prior_knowledge`, `limitation`, `recheck` | Declaración booleana, límite si se conocía el relato, y nueva comprobación si cambió la prueba. |
| `comparison`, `casual`, `hook`, `reading`, `interest`, `layers`, `regression` | Contraste entre historias, esfuerzo del público, gancho, textos, interés, experiencia completa y efectos secundarios de cambios. |
| `retained` | Identificadores ordenados de los apoyos visibles en autonomía. |
| `diagnostic` | Si se hizo, `sha256` y `observation` de la copia sin palabras. |
| `scenes` | Un registro por toma en orden con `id`, segundo observado `at`, acción comprendida `observed`, ayuda útil `aid`, textos leídos `shown`, decisión `decision`, `utility`, `load`, `continuity`, `dependency` y justificación si corresponde. |
| `ratings` | Una entrada con `at`, `score` de 1 a 10 y `evidence` propia por cada clave de [la rúbrica](rubric.py). El gancho se justifica dentro de los dos primeros segundos. |
| `round`, `findings` | Ronda entre 1 y 3 y hallazgos acumulados de la revisión. |

Anotá en `aid` qué facilitó entender la acción o qué se entendió sin ayuda. En `decision` indicá la corrección y su efecto o el motivo para conservar el plano. Si queda una corrección pendiente, vinculala en `findings` a esa toma. Distinguí el segundo previsto en el plan del segundo que viste en el MP4.

En `shown` transcribí lo que llegaste a leer en la entrega completa. Usá el identificador y el valor exacto de cada texto, por ejemplo `{"turno": "jueves 15:30"}`, o `{}` si no hubo texto. Compará con el plan después de mirar. Un valor ausente, cambiado o agregado devuelve la toma a revisión. Los bloques y objetos medidos requieren también su layout. Para textos integrados sin medición, el contraste depende de la lectura independiente. La pista accesible se verifica aparte en el MP4 con voz. Un SRT en `review/` sirve de referencia y por sí solo deja la entrega pendiente.

Cada hallazgo tiene `scene`, `at`, `problem`, `impact`, `cause`, `fix`, `owner`, `severity` y `status`. Usá `critica`, `correccion` o `sugerencia`. Solo una sugerencia puede quedar en `conservar` con `reason`. Para marcar `corregido` registrá el cambio observado en `result` y la comprobación de regresión en `regression`. Un fallo crítico pendiente bloquea siempre.

Volvé a ejecutar `verification/verify_reel.py` sobre el archivo real. La verificación comprueba duración, formato, coincidencia entre montaje y prueba, pistas, sincronía, correspondencia del texto, cobertura de tomas, notas justificadas y huellas. El muestreo de píxeles comprueba diferencias observables en las zonas medidas. El significado, la comprensión y el gusto requieren a los revisores. La puntuación visual mínima es 8,5 sin redondeo, con al menos 8 en autonomía, baja carga y gancho. El diagnóstico opcional queda fuera del cálculo.

El director puede corregir problemas técnicos medibles. Una nota insuficiente deriva el criterio a la escena y al responsable. El editor corrige la fuente, repite la verificación y revisa los empalmes y las pruebas obligatorias. Tras tres rondas, informá los impedimentos y los segundos pendientes. No emitas una aprobación ni un render fuera del alcance confirmado.
