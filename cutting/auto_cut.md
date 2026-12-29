# Montaje autónomo desde un crudo con voz

El director de EKIA llama a `cutting.auto_cut.prepare_cut(model, source, folder, profile=None, progress=None, continues=False)` desde Python, con la raíz de Slate en la ruta de módulos. Usá el Python del kit. El resultado incluye las rutas absolutas `video`, `words` y `cuts`, y una lista `decisions` con los tiempos de las retomas en el crudo, el intervalo elegido y el motivo. Los avisos del glosario o de la limpieza también quedan ahí.

1. Elegí una carpeta nueva por grabación, separada de los originales. Puede contener `project.txt` y las marcas de pausa. Si ya hay una transcripción o un corte de ese nombre, el montaje se detiene para conservarlos.
2. `transcription/transcribe.py` mide la voz y aplica el glosario de `profile` o de la persona del proyecto. La selección usa las palabras originales con sus tiempos y confianza. Si la pista no contiene palabras reconocibles, el director recibe `NoSpeechError` para editar sin diálogo. Una falla del transcriptor se comunica como error.
3. `take_selection.py` propone alternativas separadas por al menos 1,5 segundos entre palabras. Compara las frases, identifica comienzos truncados y agrupa los intentos que se interrumpen y vuelven a empezar. Las señales de retoma y los rótulos de gancho separados por al menos 0,45 segundos solo se descuentan cuando hay otra toma que los respalda. El modelo local recibe únicamente las alternativas y devuelve un índice de la lista o la indicación de conservarlas todas. Si se rotulan varios ganchos, elige uno. El resto de la grabación conserva su orden. La protección de nombres, cantidades y negaciones es conservadora y está orientada al español.
4. Si se conserva todo el diálogo, `tools/director/music_detection.py` del kit busca acompañamiento en la grabación. Cuando lo detecta, se mantiene un solo tramo desde cero hasta el final, incluidos los silencios de la voz. Se conservan los tiempos de cada palabra y se evita aplicar reducción de ruido, atenuación del fondo, recorte de pausas y fundidos sobre la mezcla. El video y el audio se vuelven a codificar en el formato del corte. Si hay otras tomas en el proyecto, esta decisión se aplica solo a la que trae música.
5. Si el montaje descarta un intento o si no se detectó acompañamiento, se agrupan las palabras consecutivas que se conservaron. Un descarte siempre separa los pedidos de corte. Una pausa sola llega a `cutting/cut.py` para que la mida sobre el crudo. El motor ubica los bordes en silencio, clasifica las pausas, controla los cortes antes de codificar y copia los tiempos recalculados al archivo de palabras. Si no hay lugar para un corte seguro, se informa el problema. Para encadenar clips usá `continues=True` en todos menos el último y uní las salidas con `cutting/join_clips.py`.
6. En el último clip se controla también que se escuche completa la última palabra. Usá la transcripción del corte para el resto de la edición.

La detección de música es acústica y puede confundirse con un fondo tonal. Solo evita cortes en una toma que conserva todo su contenido. Si hay que quitar repeticiones de un crudo musical, el montaje mantiene el control de voz y la selección de tomas, pero la música ya mezclada podría perder continuidad en esas uniones.

## Acciones y preparaciones entre frases

Un silencio de tres segundos puede mostrar cómo se llena un vaso o ser la espera antes de otra frase. El primer análisis mide voz, respiración, entonación y movimiento. Las pausas sin acción se acortan según esa medición. Las marcas de la persona tienen prioridad.

En el montaje autónomo, `cutting/action_review.py` revisa los intervalos largos con movimiento que siguen siendo ambiguos. Se preservan las palabras y los intervalos con voz fuerte acumulada de al menos la duración mínima de una palabra del transcriptor. Un chasquido breve por sí solo puede activar una ventana de voz.

1. El modelo observa los cuadros del crudo en orden, sin transcripción, para distinguir una demostración, un gesto, una mirada fuera de cámara con retorno y los casos dudosos. Se toman cuatro cuadros por pausa vertical o seis en horizontal.
2. Solo para una persona que mira fuera de cámara y vuelve se analiza el texto, pausa por pausa. Se comprueba si la frase anterior anuncia una acción o la siguiente describe su resultado.
3. Si el movimiento y las frases indican una preparación, el motor intenta acortar ese tiempo con el mismo aire y los mismos controles de voz de los demás cortes. Si se ve una acción, hay dudas o faltan datos para distinguir qué ocurrió, se conserva. La señal visual y el resultado quedan en `.pauses.json` y el motivo en `decisions`.

El muestreo puede pasar por alto un movimiento muy breve. Los originales y la lista de decisiones permiten revisar cada elección sin perder material.

## Verificación

Desde la raíz de Slate, corré `~/ekia/python/bin/python cutting/tests/test_auto_cut.py`. En Windows usá `~/ekia/python/Scripts/python.exe`. Las pruebas comprueban que se conserva un objeto en movimiento entre frases, se acorta una espera quieta y se excluyen los intentos descartados. También incluyen grabaciones temporales con silencio, la muestra española que trae Parakeet y una mezcla de esa voz con dos notas continuas. En la mezcla se comparan todos los tiempos de palabras y el nivel de cada intervalo de 10 ms antes y después de codificar. Para comprobar el recorrido completo en el kit, se transcribió un crudo de 277,55 segundos, se eligieron seis grupos de tomas y se verificaron 22 tramos y el final de un corte de 41,5 segundos. El corte autónomo coincidió byte a byte con el corte previo hecho con IA. No se le pasó el plan anterior. Es una comparación sobre un caso concreto.

## Comparar el fraseo sin cambiar el perfil

Para el ensayo de Guido hacé dos versiones desde los mismos crudos, transcripción, orden y marcas. Guardá el montaje y el `project.txt` originales. En la versión de comparación escribí `pausas: natural` en `project.txt` antes de cortar. Vale la elección más cercana a la pieza, luego la del proyecto. Ningún perfil lo activa solo. Para recuperar el corte habitual, usá `pausas: original` y volvé a cortar desde las fuentes. Para recuperar la entrega exacta, conservá la versión anterior. No recortes un MP4 ya cortado.

En automático y en el corte manual, conservá la protección de las tomas con música original. Respetá los márgenes expresos y el modo suelto. Dentro de una toma mandan `--keep-pauses`, la marca de la persona, la del agente y el par de palabras protegido, en ese orden. Con señales insuficientes, escuchá el pasaje marcado antes de acortar. Para una espera deliberada conservá también la respiración que la sostiene.

Medí de voz a voz en el corte sin mezclar, después de redondear a cuadros. Compará los dos márgenes con el crudo, descartá clics de boca y escuchá consonantes y finales suaves. El objetivo se reparte una vez entre los bordes. La referencia de escucha es 120–200 ms en una enumeración, 200–350 al terminar la oración, 350–600 antes de revelar algo con puntos suspensivos y 400–600 al cierre. Conservá enlaces fluidos aunque sean más breves. Nunca estires una palabra ni agregues silencio para alcanzar una cifra. Contrastá la puntuación con la intención, el gesto y la continuidad de la frase.

Revisá las señales de cada pausa y los milisegundos de cada lado en las listas de pausas y cortes. Después de cambiar una decisión, regenerá corte, unión, palabras y plan. Verificá en el MP4 el orden de las tomas, la última sílaba, los labios, cada subtítulo y el gesto que confirma el resultado. Si algo se pierde, recuperá ese borde del original antes de volver a mezclar.

### Ensayo local del 29/12/2026

A 25 cuadros por segundo, con el mismo material por frase de corrido y en archivos separados, se cortó con `cut.py --quitar-ruido ninguno --bajar-fondo 0 --dejar-respiraciones` y `--continues` salvo en el último clip. Se unió con `clip_join.join_clips` y se midieron ambas orillas de cada corte sin música. Cada etiqueta de la transcripción abarcaba una frase. Las muestras sintéticas sirven para comparar tiempos.

| Variante | Uniones en clips (ms) | En toma continua (ms) | Total en clips |
| --- | --- | --- | --- |
| RN original | 180 | 320 | 5,60 s |
| RK natural | 300 | 320 | 5,96 s |
| MN original | 170 / 190 / 180 | 310 / 300 / 310 | 5,92 s |
| MK natural | 300 / 290 / 500 | 310 / 300 / 510 | 6,68 s |

En la escucha a ciegas RK, RN, MN, MK se entendieron ambas partes de R. RK dio margen para registrar el cambio de sujeto. En M, después de la pregunta y la lista de marca, modelo y año, MK dejó anticipar la ficha al confirmar. Conservar esas dos variantes para contraste. Las otras dos uniones de M quedan sin preferencia. La diferencia medida de 760 ms en el total incluye 550 ms entre frases y el resto en los bordes y el ajuste a cuadros.

Con el mismo audio de MK, verificado sobre el audio decodificado, se comparó T (cortes directos) con J (imagen 240 ms antes de la voz nueva, luego 240 ms después y final directo). En cuadros de ambos se reconocieron los tres datos, la confirmación y la ficha guardada. J mostró los datos antes y T sostuvo más la pregunta. Queda pendiente elegir en teléfono a velocidad normal con y sin sonido, comprobar el recuerdo y el interés, y contrastar respiración, labios y naturalidad en una toma humana autorizada con y sin música. Se conserva el perfil habitual.
