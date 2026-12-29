# Linter editorial de reels

Un reel puede pasar todos los controles técnicos (`verify_reel.py`: formato, volumen, cortes, zonas de Instagram) y estar
pobre: cara con subtítulos todo el tiempo, objetos chiquitos, sonidos que no se distinguen. Este linter falla cuando eso
pasa, para que ninguna versión se dé por terminada hasta que pase. En los motion graphics (nadie a cámara) cuida lo
contrario: que no saturen.

```bash
~/ekia/python/bin/python verification/lint_reel.py "<reel.mp4>"          # salida para personas (color o texto plano)
~/ekia/python/bin/python verification/lint_reel.py "<reel.mp4>" --json   # para otra IA: regla, severidad, mensaje, arreglo
```

Código de salida 1 si hay errores. Los avisos no frenan, pero se resuelven o se justifican. También corre solo adentro de
`verify_reel.py` (paso «Linter editorial») y, por lo tanto, del hook que bloquea la subida a Reloop.

La consulta `story.exchange` aparece en el plan de Kinetic antes del render. Para la entrega, la [revisión de dirección](../director_review.md#relato-visual) usa la transcripción seleccionada y pide una decisión por intercambio. La presencia de un verbo orienta la revisión. Quien ve la pieza decide si la acción falta o si conviene narrarla.

El control de cámara revisa los recortes laterales sostenidos en los planos principales y secundarios. Compará los segundos señalados con el crudo. En el audio, comprobá si los golpes regulares vuelven predecible el relato. Para acentos de una enumeración usá el mismo `gesture` en dos o tres toques sutiles consecutivos. Revisá separadamente cualquier sonido que compita con el grupo.

La verificación de entrega cruza los planos de Blender con la [biblioteca del perfil](../../assets/README.md), los cuadros del montaje y la [revisión editorial y de realización](../director_review.md). La mirada humana confirma que el plano coincide con el modelo elegido y que se percibe su volumen en el teléfono.

La mezcla debe identificar el MP4 exacto. El formato `slate.reel_sound/3` incluye `video_sha256` y `speech_overlaps`. Cada choque guarda en `window_db` el balance de ventanas de 50 ms cada 10 ms desde el inicio del tramo. Para evaluar una palabra se usan las ventanas centradas en ella. Una lista vacía de choques indica que no se detectaron choques. Si falta la medición o pertenece a otra versión, volvé a exportar antes de evaluar.

El control lee `<reel>.layout.json` (cajas de cada texto, gráfico y la cara), `<reel>.sound.json` (efectos y niveles),
los crudos de `<reel>.cuts.json` (la voz, para las respiraciones) y el propio video (los pixelados no los anota el motor: se miden en la imagen). Sin layout, un reel del motor kinético da
error (`lint.cannot-measure`). En reels de menos de 8 s se revisan la dirección y el cambio de canal. Se omiten los controles de ritmo.

**Motion graphics:** es una pieza con `estilo: voxel-night` en su `project.txt`, o cuyo layout no tiene ninguna cara. Ahí no
se piden los mínimos pensados para una persona a cámara (`camera.few-zoom-levels`, `transitions.no-pixelate` y
`text.few-highlights`) y se suman tres avisos: `rhythm.no-rest`, `text.two-at-once` y `sound.too-many`. El motor 3D no
escribe layout: de esas piezas se miden la quietud en el video y los sonidos en el `studio/movie.json` de al lado, si dura
lo mismo que el MP4. Las reglas que necesitan el layout no corren.

**Excepciones de una pieza:** una regla que no corresponde a este video se justifica por escrito en su `project.txt`
(en la carpeta del reel o hasta dos más arriba), con el motivo:

```
excepcion: transitions.no-pixelate | el cliente pidió cortes secos
```

La regla pasa a informativa y el motivo queda en la salida. Sin motivo no vale.

## Reglas

Todos los umbrales están en `constants.py`, cada uno con las mediciones de las que sale: `reel_v6` y `reel_v8` de
Multitas-descargo (los que rechazó Guido), `IMG_5167` `reel_v2` (el estilo de #4 que aprobó) y `auto-2d` (intermedio).

| Id | Severidad | Falla cuando | Cómo se arregla con el motor |
|---|---|---|---|
| `story.channel-overlap` | aviso | La voz pasa de «por WhatsApp» a «cuentas conectadas» mientras se sigue viendo WhatsApp. También se revisan Telegram y Messenger. | Comprobá si el servicio recibe una consulta o si es la cuenta que se conecta. Ajustá la salida del logo y del texto al comienzo de la palabra que cambia el sentido. |
| `story.audience` | aviso | se menciona jerga antes de explicarla, la persona tarda en reconocerse o falta revisar la prueba, el beneficio o la invitación en una venta | Revisá el segundo indicado y el público de `audience.json` o la ficha de `para`. Ajustá la placa o el guion y conservá la voz original. Ver [guía de público](../../skill-rules/estudios/audience.md). |
| `rhythm.bare-stretch` | aviso desde 5 s, error desde 8 s | hay un tramo seguido sin ilustración, escena ni pixelado (solo cara y subtítulos) | `PixelProp`, `PixelPropSequence`, íconos de `auto_inserts.py`, `PixelStageScene` o `Pixelate` en cada idea nueva |
| `rhythm.phrase-continuity` | aviso de espera o apuro | Con `pausas: natural`, ambos controles de unión usan las [referencias del corte](../../cutting/auto_cut.md#comparar-el-fraseo-sin-cambiar-el-perfil). En el modo original se avisa al superar el máximo. Objetivos de 20–40 ms en una frase, 50–80 ms tras coma, dos puntos o punto y coma, 80–120 ms al final de oración. Sin palabras se usan 120 ms | Revisá el corte. Se respetan las pausas intencionales salvo marca explícita de acortar. En piezas unidas se comprueban las listas originales y se trasladan las marcas de cada unión interna al tiempo del reel. Se mide el corte sin mezcla con lista coincidente o los tramos del crudo. Sin evidencia o con --no-video se informa que falta la medición. |
| `camera.presenter` | aviso | Con `reels.presenter=recurring`, exige apertura a cámara y señala ausencias de 7 s. En regresos cuenta la cara secundaria registrada y señala si su caja sale de un borde lateral durante 0,30 s o más. Compará con la toma original. Para voz en off definir `presentador: auto`. |
| `graphics.stretched-edge` | aviso | En un mismo plano de Blender busca al menos 0,16 s de movimiento copiado hasta un borde. A 270 × 480 compara las primeras seis filas o columnas. Exige un cambio de al menos 64 niveles de gris a lo largo del borde, variación transversal del cambio de hasta 10, rango transversal medio de hasta 2 y saltos entre vecinos de hasta 12. Antes del montaje controla las imágenes opacas. En el MP4 usa los cuadros de Blender registrados, también con transparencias. Comparar con la toma original para distinguir un desenfoque intencional. |
| `graphics.drift` | aviso | Señala un gráfico que invierte tres veces el sentido en posición o escala y vuelve cerca del origen, fuera de la entrada y salida. Revisá si cada vuelta comunica algo y si el movimiento debería detenerse. La caja exterior puede ocultar gestos internos. |
| `graphics.hold` | aviso desde 0,64 s y error desde 1 s | En ritmo dinámico se comparan los píxeles del recurso con el último cambio visible en el MP4. Se excluyen subtítulos y se incluye la tipografía que forma parte del plano de Blender. Se reinicia al cortar. A 270 × 480 cuentan cambios de más de 14 niveles en al menos el 2,5 % de la zona y 8 píxeles. En el plan las placas idénticas y las posiciones sin video generan solo avisos. | Continuá la acción o pasá al siguiente foco sin recortar el texto. Revisá también el movimiento entre objetos y las pausas cortas repetidas. |
| `text.reading` | aviso | En reels a cámara, grupos con menos de 0,44 s útiles o más de 18 caracteres/s y focos separados durante 1 s. Los tiempos orientan la revisión. Se compara la primera y última caja con la mayor racha continua del grupo completo, descontando animación registrada, ocultamiento y cruces con caras o gráficos de escena. Revisar aparte los textos integrados en dibujos. |
| `graphics.repeated-background` | aviso | En Kinetic protegido, al menos tres escenas gráficas y la mitad de las muestras repiten el fondo con tamaños de ilustración similares (10 % de tolerancia en ancho y alto). Se compara el color de los márgenes del MP4, sin contar la cámara ni objetos simultáneos por separado. El revisor evalúa también encuadre, tipografía, movimiento y función narrativa. |
| `graphics.too-small` | error si la mitad o más mide menos de 250 px de lado mayor, si no aviso | ilustraciones chicas para el celu (a 360 px de ancho, 250 px son 83) | `PixelProp(…, pixel_size=…)` más grande o `PixelStageScene`; los íconos de `auto_inserts.py` ya miden ese mínimo (`ICON_SIDE`), salvo que no entren entre el título y la cara |
| `graphics.no-full-screen-scene` | error desde 15 s de reel, aviso desde 10 s | falta una demostración grande o una acción legible junto al presentador | Puede haber una demostración del 10 % del cuadro o un objeto en movimiento que se distinga junto al rostro principal por tiempo de lectura. Comprobá tamaño, contacto, gesto y resultado. El título, una miniatura de la cara o un ícono estático no acreditan por sí solos la interacción. |
| `text.kinetic-emphasis` | error | En Kinetic protegido desde 8 s, buscá énfasis en el cuerpo, fuera de los primeros y últimos 2 s. Una palabra en mayúsculas de peso heavy debe superar en un 20 % la altura habitual. En cada aparición de «marca, modelo y año», cada dato debe tener color, mayúsculas, peso heavy y entrada propia. El plan comprueba los títulos antes de renderizar. El control del video también lee los gráficos rotulados como letras, admite «Y AÑO» en una misma pieza y señala el intervalo de cada fallo. Los conceptos reconocidos deben compartir al menos 0,12 s en pantalla. Se rechazan trazos separados del texto más de un 2,5 % del alto durante 0,12 s. Revisá el resto a tamaño celular. |
| `kinetic.direction` | error | en reels kinéticos con voz de al menos 8 s, la apertura dinámica requiere una transición en el primer segundo. Si hay música enérgica, se exige el primer ataque en ese segundo y al menos 1,5 ataques/s durante los primeros 16 s o hasta el final si dura menos. En perfiles protegidos, falta evidencia de texto animado con HyperFrames. Desde 8 s, más de la mitad del tiempo con imágenes fijas. Desde 15 s, intervalos de 15 s sin transición o sonido, o falta de acercamiento o alejamiento con al menos 8 s de rostro | recuperar las entradas, animar la acción y revisar los cambios de idea. Se miden los extremos y el interior. Una excepción genérica no anula este control |
| `camera.few-zoom-levels` | aviso | la cara usa menos de 3 planos de zoom distintos (ancho y cerrado solos) | un tercer encuadre en `FramingTimeline` (`framing.py`): muy cerrado en el énfasis o un acercamiento lento |
| `text.no-highlight-word` | error | ninguna palabra va en color | color (amarillo o rojo) a la palabra clave de cada idea; título con líneas `heavy` (`build_title`) |
| `text.few-highlights` | aviso | menos de 4 palabras de color cada 10 s | pintar la cifra, el verbo de acción o la palabra que cambia el sentido |
| `text.covers-eyes` | error | un texto de adelante cubre la franja de los ojos (`reel_contracts.eye_band_box`) 0,3 s o más, aunque sea una línea fina | achicar la letra, partir la frase, correr el bloque al costado de la cara o mandarlo detrás de la persona (la misma medida que el chequeo «Cara» del verificador) |
| `sound.no-strong-accent` | aviso (reels de 15 s o más) | ningún efecto es `medium` ni `strong` | `peak_sound(segundo, "impact", "medium")` en la palabra o el corte más importante |
| `sound.burst` | aviso | tres efectos en un segundo fuera de una lista breve identificada | conservá solo el gesto principal |
| `sound.speech-overlap` | aviso | con voz presente, la suma de efectos queda a 3 dB o menos por debajo de la voz local o la supera en dos o más ventanas seguidas de 50 ms, cada 10 ms | compará con y sin el efecto en los segundos indicados. Desplazá, bajá o eliminá el que compite |
| `sound.masked-meaning` | error si los efectos superan a la voz durante media palabra o más, si no aviso | uno de esos tramos toca «no», «sin», «hasta», «nunca» u otra palabra que cambia el sentido | corré o bajá el efecto. Si se entiende en mono y bajo, dejá la excepción con el segundo escuchado |
| `rhythm.no-rest` | aviso, solo motion graphics | más de 15 s sin bajar la intensidad durante 0,4 s en ritmo dinámico o 1 s en tranquilo (cambia menos del 1 % del cuadro) | dejá leer sin sumar otro foco, con movimiento suave |
| `text.two-at-once` | aviso, solo motion graphics | dos textos separados, uno debajo del otro o a los costados, en pantalla durante 1 s o más (las líneas de un mismo título no cuentan). En 3D informa que no se midió | dejá uno: mientras está el texto grande, no van subtítulos |
| `sound.too-many` | aviso, solo motion graphics | más de un efecto cada 2 s en promedio | dejá los que marcan un cambio que se ve y sacá los que acompañan cada pieza que cae |
| `sound.breath-kept` | aviso desde 0,15 s, error desde 0,30 s | una respiración quedó a todo volumen: abre un tramo antes de la voz, la transcripción la tomó como parte de una palabra o va pegada a la palabra que sigue (más de 25 dB debajo de la voz fuerte). Se mide en los crudos de la lista de cortes, porque el audio del reel trae música y efectos | corregir en el `.words.json` del crudo el inicio de esa palabra donde arranca su voz y volver a cortar con `cutting/cut.py`; si el corte igual arranca en la respiración, fijar ese borde con `--tiempos` |
| `transitions.no-pixelate` | aviso (reels de 15 s o más) | no hay ningún pixelado en la imagen | `ReelPlan(…, pixelates=[Pixelate(segundo_del_corte)])` en uniones o cambios de idea |
| `hook.weak-first-seconds` | aviso | revisar el foco del primer segundo y la acción de los primeros dos. Una entrada, una reacción visible o una transformación pueden funcionar sin título | comprobar en la pasada de autonomía qué despierta interés y cómo se relaciona con la primera frase. Un golpe de sonido o un filtro aislado son insuficientes |

En Kinetic el registro de mezcla incluye `speech_overlaps`. La comparación usa la voz y todos los efectos ya atenuados, separados de la música. Descarta colas más de 20 dB por debajo de la referencia de voz y ventanas sin habla detectable. En cada tramo señala el instante de mayor riesgo, incluso para una serie intencional de toques. Un aviso pide escuchar la palabra.

Antes de mezclar y en el control de final de `verify_reel.py`, se compara el nivel durante las palabras en los últimos 1,5 s hablados con los 2 s previos. El percentil 75 evita tomar como referencia un pico breve. Con al menos 0,6 s de palabras por lado, una caída de 5 dB activa la revisión del cierre. Una pausa o una cola musical posterior a la última palabra queda afuera.

Kinetic anticipa ese cruce antes de los cuadros y del video. Usa la transcripción elegida, los tiempos de las palabras en pantalla y las etiquetas de los planos. Después compara las palabras con los cuadros visibles del texto y del gráfico. El cambio empieza en «Con» si se dice «Con tus cuentas conectadas». Busca «por» o «vía» y un servicio de mensajería hasta 1,5 s antes de «cuentas conectadas» o «redes vinculadas», incluidas «redes sociales» y «ya». Si la frase dice «conectadas a WhatsApp», puede seguir el logo de WhatsApp. La comprobación depende de que esté identificado en el texto o en la etiqueta del recurso. La revisión visual cubre los demás canales y giros del relato.

Antes de dibujar, `graphics.short-shot` avisa cuando el tiempo reservado para un plano de Blender queda por debajo del mínimo de «Escenas» del verificador. Cuando el cambio de canal exige adelantar la salida, buscá tiempo antes del corte. Confirmá la lectura sobre los cuadros visibles al terminar.

## Qué no se mide

- Si hay dos textos a la vez en una pieza 3D: el motor no anota dónde está cada uno. Hay que mirarlo en la hoja a tamaño celu.
- Si una pieza va a tener vistas: los límites de saturación cuidan que se entienda. Probados con 15 videos de 11 cuentas
  ([la investigación](../../skill-rules/estudios/motion-graphics-clarity/index.html)), no anticiparon las vistas. Los 15 s sin descanso son criterio propio, no salen de un estudio.
- Si la persona está de perfil o mirando a otro lado en los primeros segundos (el layout solo trae la caja de la cara).
- Si lo que muestra una ilustración es cierto o suena a lo que se dice (eso es de la revisión como director).
- El pixelado se mide por la caída de detalle fino del cuadro (cae a 0,31–0,49 de lo normal; el zoom con desenfoque de un
  corte da 0,59–0,65, y no cuenta). Un cambio brusco de imagen que vuelve a los 3 cuadros se contaría como pixelado.

## Cómo se combina con el control de entrega kinética

Un solo punto de entrada: `verify_reel.py` (y por eso el hook de subida de Slate y el `reloop.py upload` del kit, que lo corre).
Cada cosa se controla en un solo lugar:

- **Control de entrega (`kinetic_delivery.py`, «Dirección kinética» y «Capas»):** recursos pedidos con `recurso:` en
  `project.txt`, que el layout identifique el MP4, transiciones registradas, espaciado de efectos y que haya al
  menos una ilustración (el trazo de énfasis y el comentario en pantalla no cuentan). El linter reusa su definición de ilustración (`is_illustration`) y no
  repite esos controles.
- **Linter (este paquete):** lo que mide cuánto y cómo, no solo si existe: ritmo, tamaño de las ilustraciones, escena grande,
  variedad de zoom, palabras de color, sonidos fuertes, pixelado y arranque. Reemplaza al aviso «Dinámica» (todos los efectos
  sutiles), que era el caso más flojo de `sound.no-strong-accent`.
- Si falta el layout de un reel kinético, el error lo da «Dirección kinética»; el linter solo corre con un layout legible
  (`lint_reel.py` solo, en cambio, da `lint.cannot-measure`). Una pieza 3D no lo necesita.
- «Capas» pide las cuatro (texto animado, cámara, gráficos y sonido). Para dejar una afuera a propósito, se anota en el
  `project.txt`: `excepcion: layers.missing | <motivo>`. «Dirección kinética» respeta la misma línea, y también las
  reglas de este linter que piden esa capa (`layer=` en su `@rule`); las de una capa que sí está siguen igual. No vale para las
  piezas del estilo `ekia`: ahí las cuatro las exige el motor del kit.

## Agregar una regla

Un archivo en `rules/` (o una función en el de su familia) con `@rule("familia.nombre", "resumen")` que recibe un
`LintContext` y devuelve `Finding`s (id, severidad, mensaje con segundos, cómo arreglarlo). El umbral va en `constants.py` con la
medición de la que sale. Con `scope=ON_CAMERA` o `scope=MOTION_GRAPHICS` la regla juzga solo ese tipo de pieza, y con
`needs_layout=True` no corre en 3D. `layer=` dice qué capa pide. La prueba va en `verification/tests/test_editorial_lint.py`.
