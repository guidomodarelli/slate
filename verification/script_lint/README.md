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

## Antes de cerrar la narración

Completá `visualStory` en la revisión con [el plan por escenas](../../plantillas/relato.json) y un gancho visual por apertura. El [ejemplo de tres aperturas](../../skill-rules/estudios/hook-example.review.json) muestra cómo asociarlos en orden. Verificá primero las acciones y su efecto, después sumá el aporte hablado, el sonido y la función de cada texto. La regla `story.visual` comprueba el plan y el inicio hablado. El control del [montaje terminado](../visual_narrative/README.md) se realiza de forma independiente.

## Qué anotar

Leé juntos el [guion de las dos fotos](../../skill-rules/estudios/hook-example.json) y [su revisión completa](../../skill-rules/estudios/hook-example.review.json). Su huella corresponde a esa prueba con un ritmo de 2,58 palabras por segundo. No se comparte entre versiones. Cada cita tiene `at` y `quote`. Usá texto literal, sin marcas de énfasis. Conservá tildes, números y negaciones.

| Dónde | Qué se cita |
| --- | --- |
| `G` | Solo el gancho de esa versión. `field` vale `text` para la voz o el texto sin voz, `card` para la placa y `shot` para la acción de una toma. El valor por defecto es `text`. |
| `B1`, `B2`… | Las líneas comunes en orden. Se puede citar el texto, una acción o el campo `pantalla` con `card`. |
| `C` | El cierre elegido. Si no hay pedido ni cierres alternativos, puede mostrar el resultado, la toma que lo demuestra, sus condiciones y lo que se lleva la persona. |
| `D` | La descripción del formato `texto_corto`. Si hay pedido, ponelo en la última frase o línea, antes de las etiquetas. Esa parte queda fuera de la prueba del resultado. Sin pedido, se puede citar hasta el final. No se le asignan tiempos de voz. |

### Un propósito para todas las aperturas

En la raíz de la revisión privada, `purpose.change` explica el cambio concreto para quien mira. En el mismo objeto, `at`, `quote` y, si hace falta, `field` señalan la escena que lo cumple. El tema, el público, la categoría y la invitación final por sí solos no explican el propósito. Para vender, `deliverable` cita además qué producto o servicio se entrega. Precio y promociones son opcionales.

```json
{
  "purpose": {
    "change": "Quien fotografía objetos en casa puede elegir desde dónde se ve mejor la sombra sin tocar el brillo.",
    "at": "B3",
    "quote": "Compará cómo se ve la sombra del asa y elegí el ángulo donde más se distingue."
  }
}
```

Cada cita debe funcionar al leer cualquiera de las aperturas con su desarrollo. Una indicación de voz o un cierre que pide algo no sirven como prueba. El control verifica que exista una cita literal y descarta etiquetas repetidas. Juzgá vos si la escena realmente produce el cambio. Leé cada versión sin la ficha ni la llamada a la acción y compará la conclusión con `change`. Si difieren, corregí el guion.

### Punto de partida, utilidad y voz

En cada variante de Guido que enseña o vende una aplicación de inteligencia artificial, marcá cómo empieza alguien que no tiene el proceso armado. Este fragmento corresponde a la simulación del [servicio de comparación de pólizas](../../skill-rules/estudios/sales-structure.md#producto-o-servicio-profesional).

```json
{
  "purpose": {
    "change": "El productor puede identificar en la planilla qué renovación necesita una revisión antes de comparar importes.",
    "at": "B3",
    "quote": "Si difieren, deja la diferencia en blanco y marca las dos páginas.",
    "start": {"at": "B2", "quote": "Con el servicio instalado, dejás los dos PDF en la carpeta de esa renovación."},
    "manualWork": "En cada renovación, la IA extrae el dato y su unidad. El productor evita buscar y copiar a mano. La regla impide calcular una diferencia entre pesos y porcentajes.",
    "humanDecision": {"at": "B4", "quote": "Abrís los originales y decidís si corresponde comparar esos valores."}
  },
  "deliverable": {"at": "B3", "quote": "La planilla se completa sola, sin copiar importes a mano."}
}
```

- En `start` citá la primera acción o el servicio que habría que instalar. En `manualWork` explicá la tarea que se evita y qué aporta la IA frente a una opción más simple. En `humanDecision` citá dónde el profesional verifica o decide. Las citas de inicio, resultado y decisión deben distinguirse aunque estén en una misma frase.
- El control exige esos datos para el perfil `guido` con `educar` o `vender` cuando la versión presenta «IA», «inteligencia artificial» o «ChatGPT» en la voz, en un cierre alternativo o en una placa. Evaluá también los ejemplos visuales. Una cita válida no demuestra por sí sola la utilidad de una propuesta. Al enseñar, puede bastar una distinción sencilla que la persona pueda probar y verificar. Cuando se ofrece una implementación, explicá en `manualWork` qué queda resuelto la próxima vez y qué decisión de diseño se ve en la pieza. Contrastá ese trabajo con lo que podría resolver la persona copiando una instrucción. La evaluación de [este criterio](../../profiles/guido.md#rol-y-voz) es editorial.
- `profile.voice` avisa sobre formas frecuentes de primera persona en título, voz, placas, todos los cierres y descripción de Guido y Multitas. Identificá al personaje antes de su intervención entre «», por ejemplo «El cliente pregunta» seguido de la cita. Después de «luego» o «después» también identificá a quien habla. En “Después el cliente pregunta «¿Me pasás el precio?»” la pregunta pertenece al cliente. En “Después pregunta” falta el emisor explícito. Para plantear una situación hipotética podés usar “Si una clienta te escribe” o “Mirá, si un cliente te pregunta” antes de la cita. La respuesta del narrador se revisa por separado. Si todas las aperturas dicen que dos personas te escribieron, el cuerpo puede empezar con «La primera dice» y seguir en la línea siguiente con «La segunda,» antes de cada cita. Si otra apertura pierde ese contexto, identificá a cada persona en el cuerpo. Una frase sin atribución se revisa como narración. Para una experiencia personal usá el control de abajo. `profile.dialect` señala el tuteo y palabras de España, como «tienes», «escríbeme» o «coche», también dentro de una cita. Si la cita es exacta, conservala y justificala en `decisions`. Una palabra como «mira» o «cuentas» depende del contexto y se revisa al leer. `profile.role` señala fórmulas de consejos de ventas en Guido. `profile.niche` detecta referencias habituales a flotas y vehículos de empresa en los textos y en el público de sus guiones. Para seguros, mantené el foco en autos particulares en todas las tandas. Revisá el texto completo en contexto. No son analizadores gramaticales exhaustivos. Justificá en `decisions` solo un falso positivo de esa versión. Una justificación genérica no habilita `profile.voice`. Las indicaciones internas de cámara y las notas privadas no son voz del narrador.
- `spoken.direction` vale para todos los perfiles. Avisa si una indicación de cámara o de edición quedó dentro de lo que se lee, como «Placa: Ejemplo», «En pantalla: aparece el recibo» o «(pausa)». Pasá la indicación a la toma. Si también hay un texto para mostrar, escribí solo ese texto en `pantalla`.
- `card.direction` señala indicaciones internas reconocibles en la placa de una apertura o en `pantalla` del desarrollo. Por ejemplo, detecta «Desde el primer cuadro de cada apertura» como indicación aislada. Esa instrucción va en la acción de la toma. «Ejemplo · Original y borrador» sí es texto de apoyo. Revisá también las indicaciones redactadas de otras formas. Si una frase marcada es parte de una cita o de una explicación para el público, conservala y justificá el caso en `decisions`.
- `task.busywork` avisa si se le pide a quien mira que invente mensajes o les ponga letras para seguir el ejemplo. Los mensajes que ya tiene están bien. Si el ejercicio le sirve por sí mismo, explicalo en `decisions`. También reconoce pedidos de simular mensajes recibidos o de armar conversaciones para clientes imaginarios. Quien lee evalúa las demás paráfrasis.
- `channel.narrow` vale para todos los perfiles. Avisa si una frase limita la pregunta del cliente a un encuentro en persona. Ampliala o justificá por qué el consejo depende de estar cara a cara.
- Antes de guardar, preguntate si la tarea existiría con un cliente claro y un profesional ordenado. «La IA sugiere la próxima pregunta» sigue dejando a la persona el trabajo de comparar la información. Una demostración útil deja el resultado y las fuentes a la vista. Aplicá [la regla de correcciones](../../AGENTS.md#correcciones-para-próximas-piezas) ante cada devolución.

### Experiencias propias

Guido le habla de vos al profesional o describe un caso en tercera persona. Multitas conserva la voz de su ficha. Las demás cuentas siguen su propia voz. La revisión distingue el pedido de edición, el ejemplo atribuido a un cliente y lo que el autor afirma haber hecho. `profile.notes` señala giros de dictado, apuntes técnicos y situaciones de estudio trasladadas a texto publicable. Revisá el contexto, incluso en una cita. Un literal autorizado se mantiene con su motivo. Las coincidencias son indicios, nunca una prueba de quién habló.

Para una experiencia propia deben coincidir tres decisiones. Verificá la fuente del hecho, el permiso para usar exactamente ese fragmento en esta pieza y lo que aporta frente a la alternativa habitual. Si falta una, volvé a la alternativa. Si el hecho es imprescindible, pedí solo el dato que falta. No conviertas un ensayo del sistema en experiencia del autor.

1. Consultá las preferencias del documento en Reloop. Para una pieza nueva, conservá la voz habitual hasta que tenga ID. Una preferencia de estilo puede tener alcance de documento, proyecto o perfil. Jamás prueba el hecho. Guardá en Reloop solo la indicación de estilo correspondiente. No dupliques una que ya está vigente.
2. Conservá la fuente y el permiso en el registro privado `review/experiencias.json` de la raíz de Slate, fuera de Git. Solo quien contrastó el material y la autorización puede asentarlos. No elijas rutas desde el guion. Usá la huella de la versión obtenida con `--check`. Este ejemplo es ficticio y la huella ilustrativa se reemplaza por la real.

```json
{
  "prueba-1": {
    "owner": "guido/taller",
    "documentId": "doc1",
    "source": "material:ensayo ficticio de lectura",
    "verified": true,
    "authorized": true,
    "preferenceId": "p1",
    "preferenceText": "Podés contar pruebas propias con permiso para esta pieza.",
    "fingerprint": "huella de la versión comprobada",
    "fields": {"D": "Probé las preguntas en voz alta."}
  }
}
```

3. En la revisión privada, junto a `fingerprint`, agregá una entrada de `voice` por cada uso, incluidos los derivados que dependan de él. El siguiente ejemplo corresponde a una descripción.

```json
{
  "voice": {
    "D": {
      "sourceId": "prueba-1",
      "preferenceId": "p1",
      "alternative": "Leé las dos preguntas.",
      "benefit": "Distingue escuchar el ejemplo de adivinar qué diría el cliente."
    }
  }
}
```

4. Al usar `save --id <id> --check --review` o agregar un gancho, EKIA pasa `documentId` y la consulta vigente `preferences` en el paquete privado. Solo cuenta una regla confirmada en `preferences.preferences` que coincida en identificador, texto y destino. Los destinos de `document`, `project` y `profile` son respectivamente `scripts/doc1`, `guido/taller` y `guido` en este ejemplo. Las sugerencias y las instrucciones generales se excluyen. La comprobación lee la declaración local, sin autenticar personas ni abrir las fuentes.
5. Al retirar el permiso, conservá la fuente y cambiá `authorized` a `false`. Al retirar la preferencia, usá «Quitar la preferencia» en Reloop. En ambos casos repetí el control al reabrir y antes de leer, grabar o exportar. Volvé a contrastar cada `G1`, `G1.placa`, `B1`, `B1.pantalla`, `C1`, `titulo` y `D` afectado. Los subtítulos derivados se revisan con la voz y la transcripción final. Si el paquete trae `subtitulos` como texto o lista, la ubicación es `subtitulos` o `subtitulos.1`, etc. Conservá el original y la primera lectura. Reemplazá la frase en una nueva versión y repetí la revisión. La voz del cliente y las demás piezas mantienen sus permisos. Un informe anterior describe su momento. El control no vigila archivos ya exportados ni ediciones fuera del flujo.

### Otras evidencias

En la raíz guardá `fingerprint`, `proofs` con pruebas identificadas y `openings` en orden de grabación. Para una venta, `benefit` cita el cambio para la persona antes del pedido. Para educación y explicaciones de venta, `use` cita qué puede hacer sin comprar. Si el guion guardado carece de la ficha privada `profile`, recuperá la original y registrala en la revisión cuando corresponda. El intervalo de 20 a 40 segundos pertenece a los anuncios de Multitas.

Elegí un solo destinatario para las tres aperturas. Los datos de marca, público, necesidad y tema van una sola vez en la raíz de la revisión. Si indicás una marca, debe coincidir con la del guion. En la raíz describí en `viewer` a quién le pasa, en `need` qué necesita resolver y en `topic` el tema que vas a reconocer al mirar los resultados. Elegí el alcance con `scope`.

- Con `focused`, agregá `subniche` con la especialidad o el caso. «Abogados que preparan descargos de fotomultas» permite elegir una escena concreta. «Abogados» todavía abarca situaciones muy distintas.
- Con `reach`, omití `subniche`. Describí en `viewer` una situación compartida, por ejemplo, recibir datos de un cliente en varios audios. La solución tiene que servirle a ese mismo público hasta el cierre. Reservá los casos de especialidad para otros reels que se entiendan por separado.

La emoción de la apertura puede ser curiosidad y el beneficio final, alivio. En ventas, cada elemento de `openings` requiere `desire`. Por ejemplo, `{"at":"G","field":"shot","quote":"Mostrá el recibo","why":"Quien recibió la multa quiere comprobar el horario con algo que ya tiene."}`. Usá `text` para la voz, `card` para la placa o `shot` para una acción. El control `sale.desire` verifica la cita en esa apertura y exige una explicación propia. Contrastala con la escena de `benefit` y el cambio de `purpose.change` según [el beneficio vivido](../../skill-rules/estudios/sales-structure.md#el-beneficio-vivido). La interpretación emocional requiere criterio editorial. Un tutorial claro no necesita convertir el resultado en una promesa emocional.

En cada apertura agregá `emotion` como hipótesis y `recognition` como cita exacta de esa apertura, por ejemplo `{"at":"G","field":"card","quote":"Cinco audios del mismo cliente"}`. También sirven la voz o una acción visible. Puede coincidir con lo que despierta curiosidad. El verificador comprueba la cita. Revisá vos si permite reconocerse y si el resultado cumple la promesa para esa misma persona.

Completá cada elemento de `openings` en el orden de las variantes.

- `mode` vale `intrigue` si queda algo por averiguar, `story` para un relato o `direct` para una respuesta inmediata. `promise` expresa en una frase lo que espera recibir quien mira. `trigger` es la cita exacta del gancho, `answer` identifica su prueba en `proofs` y `reason` explica por qué alcanza. Que coincidan palabras sueltas no garantiza que se responda la pregunta.
- `expects` debe coincidir con el `kind` que la prueba demuestra. Usá `cause` para explicar una causa, `comparison` para una comparación, `method` para un procedimiento, `outcome` para un resultado, `story` para el desenlace de un relato y `opinion` para una opinión. Revisá el significado de ambos sin acomodar las etiquetas.
- Con intriga, `clue` ubica la pista en `G`. Si se parte de una creencia, `belief` ubica la frase y la revisión editorial comprueba si el público realmente la comparte. Si hay otra duda, cada elemento de `next` lleva `trigger` como cita ubicada del desarrollo, `promise`, `expects` y `answer`. La respuesta tiene que llegar después de su pista. No inventes preguntas para achicar un intervalo.

Cada prueba lleva la cita ubicada de la respuesta, `kind`, `scope` con la conclusión y su límite, y `origin`. Podés agregar `reveal` con el fragmento de esa cita que el guion reserva para la respuesta. Si se omite se compara la cita completa. En el ejemplo del taller sirve reservar «las once», aunque la frase continúe.

Cuando se ve el resultado y queda por descubrir el método, formulá esa pregunta en `promise`, usá `expects: method` y apuntá `answer` a la prueba del procedimiento. Así podés mostrar el sándwich listo y reservar el paso que lo deja crocante. `intrigue.spoiler` revisa si adelantaste la respuesta que elegiste reservar. Si la respuesta completa se demuestra de entrada, usá `direct`. Acreditá también los datos y condiciones del resultado visible.

| `origin` | Evidencia que corresponde |
| --- | --- |
| `documented` | `source` con una URL concreta o `material:` y una ubicación precisa en material autorizado. Abrí y contrastá la fuente. Una dirección válida no comprueba un hecho. Sin datos personales. |
| `example` | `condition` cita dónde se identifica la simulación o el ejemplo en esa pieza. Una recreación nunca acredita un testimonio ni un resultado propio. |
| `demo` | `show` cita la acción de una toma con `field` igual a `shot`. Comprobá la captura real al grabar y al editar. |
| `opinion` | Solo para una opinión. No valida un resultado medido. |

Para cada cifra real citá su condición en `condition`, en la misma línea o antes. Para una afirmación adicional, usá `claims` en la raíz si es compartida o en la apertura si es propia. Cada elemento se documenta como una prueba con cita, origen y alcance. [quantities.py](quantities.py) lee igual «30 minutos», «treinta minutos» y «media hora», con su unidad y su rango, y el aviso conserva el texto del guion. Deja afuera «un auto», «A3», las horas del día y giros como «un día te llega». Sin unidad cuenta un monto con «mil», «millón» o separador de miles, o cualquiera que se ahorre, cobre o pague. Un año, un modelo, una dirección y «mil gracias» quedan afuera. Revisá también las unidades que no reconozca, los testimonios y los precios.

`proof.hours` avisa si la prueba nombra una hora que queda fuera del horario que cuenta el guion, por ejemplo una foto de las 23 para una estadía de nueve a cinco. Si la diferencia es a propósito, explicala en `decisions`.

## Lectura de otra persona o agente

`critique` guarda la [lectura independiente](../../skill-rules/revisor-guion.md) y el informe devuelve en `reading` la decisión, el promedio exacto y si está aprobado. Sin lectura, o con una de otra versión, el guion se puede guardar «en revisión» con un aviso. En cualquier otro estado es un error. Incluí `estado` siempre, porque Reloop toma como «por grabar» un guion nuevo que no lo trae. Cambiar solo el estado conserva la lectura. `reading` trae además `observations` (cada una con la frase, el tipo (`error`, `editorial` o `estimate`), la gravedad (`blocking` o `advice`), la observación y su consecuencia en `reason`, el cambio propuesto en `fix` y el intervalo estimado por apertura en `intervals`), `firstImpressions` y `pendingScores`, los criterios que quedaron sin nota. El control exige que nadie se apruebe solo, las seis miradas con una cita literal, los desacuerdos resueltos y las ocho notas justificadas o pendientes. Compara nombres y textos. No acredita quién escribió el archivo ni si la opinión es acertada. Los intervalos se calculan con el ritmo del guion y se informan por apertura. Los textos cortos y las descripciones se ubican por frase, sin segundos de locución.

En `critique.perspectives.skeptic.test` anotá la contraprueba y su resultado en una frase distinta de la cita y de `finding`, incluso si se conserva el guion. El control verifica la estructura. La calidad de la prueba la juzga quien lee. Si la primera lectura conocía el desarrollo o un dictamen previo (`exposed`), una aprobación queda pendiente hasta repetirla a ciegas. Los motivos de rechazo se mantienen.

El [contraste](../../skill-rules/revisor-guion.md#el-contraste-de-las-pruebas) (`contrast`) guarda qué concluye quien lee de cada cita usada como prueba. Una prueba insuficiente impide aprobar aunque la cita sea exacta. Una duda deja la decisión pendiente. El control comprueba que estén todas y que no repitan la explicación del autor. No juzga si la conclusión es acertada.

El [mapa](../../skill-rules/revisor-guion.md#el-mapa) (`map`, `risk`, `action`, `transfer` y `order`) completa la lectura. La [lectura progresiva](../../skill-rules/revisor-guion.md#primero-la-reacción) fija `first`, `transfer` y `utility` antes de ver las pruebas. Se controla la huella de los tramos y el orden de las respuestas sobre el texto visible. Si falta un tramo o se intercambia la versión, el dictamen queda pendiente. `utility.verdict` puede exigir reescritura (`remove`) o volver a Ideas (`replan`). Un tramo marcado sin avance (`change: "none"`) también requiere corrección. Una pausa para leer se marca `reading`. El control comprueba la integridad del registro. La autenticidad de la reacción y la utilidad real las evalúa quien lee.

En `transfer` el control rechaza un caso copiado del guion y baja a `rewrite` una aprobación si quien leyó no pudo resolverlo. `progress.wait` avisa si pasan más de 10 s estimados sin un cambio marcado. A diferencia de `intrigue.gap`, también mira dentro de una pregunta abierta. Es un aviso y no impide guardar.

## Cantidades, frecuencia y estado de la idea

- `promise.enough` aparece si el título, la apertura o la descripción anuncian una cantidad de ideas, pasos, videos u otras piezas, o una frecuencia semanal, diaria o mensual, y el desarrollo entrega menos. Una pregunta sobre lo que ya vive quien mira no cuenta como oferta. Citá cada pieza en `delivers` (`[{"at": "B2", "quote": "…"}]`), con dos palabras o más, o explicá el ajuste en `decisions`.
  - Para una frecuencia diaria se cuentan siete días por defecto y treinta si la misma oración ofrece todo el mes. «Dos ideas por día para toda la semana» pide catorce citas. «Dos ideas diarias para todo el mes» pide sesenta. «Un video diario» pide siete. «Dos ideas por semana» y «dos ideas para la semana» ofrecen dos en total. «¿Publicás dos reels por semana?» pregunta por la rutina, mientras que «¿Querés dos reels por semana?» ofrece dos.
  - En el cuerpo o en cualquiera de los cierres, una oferta expresa como «Te doy dos ideas por día» o «En este video te dejo dos ideas por día» también exige las entregas. Una mención de contexto como «En el taller publican dos ideas por día» no las exige.
  - La cantidad y la frecuencia tienen que ir juntas. Comprobá a mano otros plazos, las frecuencias repartidas entre frases y si cada cita realmente aporta una pieza distinta.
- `promise.count` avisa si se anuncian dos cantidades distintas de lo mismo. Compara totales, por eso «catorce ideas» coincide con «dos ideas por día para toda la semana».
- `promise.status` rechaza contar como automático algo cuya prueba es un ejemplo o una opinión. Mostralo funcionando, documentalo o identificalo como idea en la misma frase o en la imagen de ese tramo. «Imaginá una app que recibe consultas y responde sola» presenta una hipótesis. En «Imaginá que llega una consulta y la app hoy responde sola», la afirmación sobre la app necesita su propia prueba. Lo mismo vale para «y la app ya funciona automáticamente». Rotular solo el mensaje como ejemplo tampoco demuestra el proceso. Si la frase no promete eso, explicalo en `decisions`.
- También se revisan contradicciones y afirmaciones de automatización en los cierres alternativos (`C2`, `C3`…). Solo el cierre elegido suma tiempo. Los alternativos nunca cuentan como evidencia de entrega.
- `exploration` guarda los motivos que se probaron antes de elegir. Para Guido, con tres aperturas, su ausencia es un aviso. Si está, requiere al menos cinco entradas con `motive`, `says`, `question` y `owes`, sin sinónimos, y `kept` (`"G1"`) o `discarded` con la razón.

## Cómo comparar los ganchos

Antes de redactar, recorré el [catálogo de ganchos](../../skill-rules/estudios/hook-patterns.md) con la prueba a la vista. Podés descartar varias estructuras de una vez por el mismo motivo. Prepará solo las alternativas que tienen sentido para la pieza y la cantidad pedida.

1. En cada elemento de `openings`, agregá un objeto `pattern`. Usá en `id` el número de la guía, del 1 al 11, o `"propio"` cuando te sirva más otra estructura. En `fit` explicá qué hace la frase citada en `trigger` y cómo se sostiene con la prueba. Para una propuesta propia explicá también qué gana frente a las del catálogo.
2. En `pattern.motive` indicá qué mueve a quien mira. Elegí entre `accion`, `contraste`, `decision`, `identificacion`, `misterio`, `objecion`, `resultado`, `reto`, `riesgo`, `relato` y `sorpresa`. Tres aperturas pueden usar `mode: intrigue`, compartir una respuesta y dar tres razones distintas para quedarse. Por ejemplo, aprender a usar un comprobante, evitar pasar por alto una hora o resolver un enigma.
3. Si usaste una de las cinco variantes, agregá `pattern.variant` con el código de la tabla. La variante cuenta dentro de su familia. Para 5 y 7, la experiencia propia requiere respaldo documentado. La escena actuada de `no-salio` admite un ejemplo identificado. Para 6, documentá la prueba o mostrá la demostración.
4. Para una lista (9), citá en `trigger` el tramo con la cantidad prometida, por ejemplo «dos diferencias». Si hay varias cifras, acotá la cita a una sola. El control reconoce dígitos y cantidades escritas del uno al veinte. En `pattern.items` ubicá cada elemento con una cita propia. El control busca pasajes separados. Si una frase se repite, incluí suficientes palabras para identificarla. Revisá que cada elemento aporte algo distinto.
5. En la raíz de la revisión, agrupá en `discardedPatterns` las familias que quedaron afuera. Cada grupo lleva `ids` y `reason`. Entre elecciones y descartes se cubren los once números una vez cada uno. Una propuesta propia deja disponibles los once. Al sumar una apertura, volvé a comparar el conjunto y quitá de los descartes la familia que acabás de elegir.

| Variante de la guía | `pattern.variant` | `pattern.id` |
| --- | --- | --- |
| Sacarle la culpa | `sin-culpa` | 8 |
| El costo del que nadie habla | `costo` | 2 |
| Quise y no salió | `no-salio` | 5 |
| Mis preguntas de siempre | `preguntas` | 9 |
| Día N | `dia` | 7 |

En [la revisión de las dos fotos](../../skill-rules/estudios/hook-example.review.json) se eligen 11, 3 y 8. El primer gancho invita a comparar, el segundo deja una incógnita y el tercero propone una acción. Los otros ocho patrones quedan en dos grupos con razones específicas para esa toma.

El informe devuelve los identificadores en `patterns` y los pares revisados en `comparedPairs`. Una familia numerada repetida, el mismo motivo, la misma justificación, una promesa idéntica o una frase copiada impiden guardar. La comparación ignora mayúsculas, énfasis y puntuación. Una alerta como `G1/G3 variety.similar` pide revisar ese par, incluso si se declararon patrones distintos. Puede aparecer por la última pregunta, por reformular la búsqueda de diferencias o por compartir gran parte de las palabras en el mismo orden. El umbral de similitud de 0,8 sirve para localizar posibles repeticiones y carece de valor predictivo sobre las vistas.

Leé cada par sin mirar los nombres elegidos. Si ambas aperturas piden lo mismo, reescribí una. Si el parecido es intencional, explicá qué cambia para quien mira en la decisión de ese par. El programa comprueba las declaraciones y las citas. El criterio sobre el sentido de la frase y la credibilidad del ejemplo sigue en manos de quien prepara el guion. Medí la recepción de la [versión publicada](../../skill-rules/estudios/audience.md#después-de-publicar).

## Coincidencias con piezas anteriores

Después de fijar la primera lectura, copiá en el archivo privado de `--review` las frases disponibles de otras versiones de esa marca. Identificá la versión exacta y copiá el tramo tal como se lee. Una muestra mínima:

```json
{
  "previousPieces": {
    "ejemplo-20261228/V2": {
      "profile": "taller",
      "passages": {"B4": "La foto es de las once.", "C": "Compará los horarios."}
    }
  }
}
```

`passages` admite `G1`, `G2` y el resto de las aperturas, `B1` y las demás líneas, `C` para el cierre y `D` para la descripción de un texto corto. En `save --check --review`, `previousComparison.checked` indica las versiones de la misma marca que se pudieron contrastar. `matches` ubica la cita en cada pieza y en el guion que estás comprobando. La comparación local ignora mayúsculas, énfasis y espacios. Una lista vacía en `checked` indica que faltó material para comparar.

El resultado queda en el informe privado. Una coincidencia permite conservar una frase intencionalmente o revisar si se volvió a prometer lo mismo. El efecto narrativo de una reformulación se compara en la lectura humana. Conservá tu motivo de reutilización en esa lectura. Revisá el antecedente antes de copiarlo y mantené privada su referencia.

## Cómo leer el resultado

- Una prueba ausente, una cita que no existe, una pregunta sin respuesta, un origen sin respaldo declarado, un pedido inválido o una revisión vencida impiden guardar. No se levantan con `decisions`.
- Los avisos de ritmo `intrigue.late` e `intrigue.gap` van a `warnings`. Revisalos al leer en voz alta. Para [Guido](../../profiles/guido.md#su-idea-central), `profile.intrigue` invita a comparar las emociones cuando las tres aperturas declaran `mode: intrigue`. Solo detecta el enfoque declarado. Estos avisos permiten guardar sin justificación. También quedan como sugerencias los avisos que buscan expresiones en castellano para reconocer al público, el beneficio, la demostración y las invitaciones, junto con el aviso sobre las primeras palabras repetidas. Slate comprueba el público, el aporte, la evidencia y el pedido con el guion y su revisión. El orden y la repetición de invitaciones se evalúan en contexto en la lectura independiente. Una coincidencia léxica sola no obliga a justificar el tramo. Para los demás avisos de criterio, corregí la pieza o explicá la decisión concreta en `decisions`, por ejemplo `{"kit.1": "La orden de trabajo aparece junto a la foto en la segunda toma."}`. «OK» no explica nada.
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

[El modelo](model/review_gate.tla) contempla crear, reemplazar y agregar un gancho, hasta tres aperturas, revisiones vigentes o vencidas y cuatro estados de evidencia por apertura. Distingue una selección completa de una sin explorar y, cuando hay varias aperturas, una familia o un motivo repetidos. TLC explora 3.904 estados. Las 1.952 decisiones terminales se cotejan con el verificador de Python. Se ensayan cinco fallos intencionales al omitir la revisión de un gancho agregado, ignorar una edición, revisar solo la primera alternativa, omitir el catálogo o permitir repeticiones. Cada fallo debe producir un contraejemplo.

La comprobación formal cubre ese modelo finito. El verificador de Python recibe el mismo contrato de datos para las tres operaciones. La integración de cada comando con el servidor se comprueba aparte en las pruebas del kit. El modelo no evalúa la verdad de las frases, las reacciones del público, la concurrencia ni la persistencia de Reloop.

## Calibración privada

Si hay una duda, seguí la [prueba de comprensión](../../skill-rules/revisor-guion.md#calibrar-la-lectura-cuando-hay-una-duda). Guardá en la carpeta privada de la cuenta y versión un archivo opcional `v1.calibration.json` junto a `v1.review.json` y `v1.check.json`. Ejecutá `python verification/script_report.py .kit/v1.review.json`. El informe también es privado. No se envía al kit. No cambia la nota, la decisión ni la versión que prevalece.

Ejemplo sintético antes de observar. Copiá las dos huellas del control indicado, con la fecha de la predicción. Guardá esta primera copia antes de exponer la pieza y preservala al incorporar observaciones en otra carpeta.

```json
{
  "case": {"account":"taller","opening":"G2","fingerprint":"valor de fingerprint","cut":null,"synthetic":true},
  "critique":"valor de reading.critique",
  "predictedAt":"2026-11-01",
  "conditions":"Guion sin grabar. En B1 podría faltar tiempo para leer el sello.",
  "participants":[],
  "window":null,
  "platform":null,
  "experiment":"Dar un segundo más al sello y pedir que expliquen qué demuestra."
}
```

- Usá un código de cuenta y el identificador exacto del corte en `cut` cuando exista. Un registro por cuenta, apertura, corte y ventana. En cada respuesta y medición copiá el objeto `case` completo del material realmente observado. Separá siempre ejemplos (`synthetic: true`) y datos reales (`false`). Las fechas son días locales AAAA-MM-DD. El informe rechaza una primera exposición fechada después de una lectura informada o comparación de esa persona, sin importar el orden de las filas. Documentá el orden dentro del día y la zona horaria en las condiciones. Conservá los originales privados. Las coincidencias detectan errores de carga, sin autenticar permisos, autoría ni fechas.
- En `participants`, cada respuesta lleva `case`, `source: "participant"`, `authorized: true`, código anónimo `code`, `date`, `conditions`, `group` (target u outside) y `mode`. Una primera exposición por persona (free, interrupted o forced) y por separado las posteriores (informed con pausas o comparison). Registrá lo disponible en `stop`, `pace`, `understood`, `expects` o `transfer`. Solo en free se admiten los booleanos `continued` y `replay`. Usá texto de una línea sin identificadores y omití lo desconocido.
- Si se publicó, `window` identifica `network`, `publishedAt`, `start` y `end`. En `platform` copiá `case` y `window` de la fuente con `capturedAt` y `source` (capture, export o manual). Agregá solo las métricas recibidas de Ekia para esa ventana, por ejemplo `"views":100,"averageSeconds":17`. Para `initialRetention` usá únicamente el porcentaje a los tres segundos (0 a 100). Cero es una medición. Si falta, omitilo o usá null. Si falta toda medición, dejá platform en null.
- Con observaciones, agregá `contrast` al nivel de `experiment`. Preservá sorpresas, posibles errores del lector y explicaciones alternativas. Ejemplo sintético con 100 vistas y 17 segundos de promedio, sin retención a los tres segundos. Una persona del público quiso seguir pero recordó solo el sello. Otra de fuera se iría y pudo aplicar la comparación. Podría haber relectura. Dejá pendiente el dato inicial y probá una sola variable. Los [casos ejecutables](../tests/test_script_calibration.py) incluyen también cuándo conservar el original.

### Intención del cierre

`purpose.sale` señala algunas invitaciones directas a contratar o comprar en cierres, variantes y descripción de piezas con otra intención. Es un aviso para leer el contexto. No detecta todas las ventas ni determina por sí solo si una pieza debe cambiar. La [lectura independiente](../../skill-rules/revisor-guion.md#variedad-e-intención-real) comprueba el sentido y la [revisión de la tanda](../../skill-rules/preproduccion.md#variedad-entre-piezas) compara qué recibe la audiencia en cada pieza.

`sale.guarantee` avisa sobre frases concretas que pueden prometer consultas, ventas o continuidad laboral. Localiza el título, la apertura, el cuerpo, la descripción o el cierre donde aparece, incluidas las placas. Una alerta prepara la lectura editorial. Si el lector comprueba que la prueba no sostiene el resultado, registra un bloqueo con el pasaje, el efecto y la corrección. Al cambiar la pieza, el dictamen anterior pierde vigencia y se revisa la versión corregida.
