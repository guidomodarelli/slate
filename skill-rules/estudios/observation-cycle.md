# Que un video mejore el siguiente

Sirve para dos cosas: trabajar la próxima pieza de una marca y contar en un video cómo participa Claude, sin prometer de más. Las dos piezas y los números de esta página son **un ejemplo inventado**. No hay un video publicado ni un resultado real detrás.

## El ciclo y quién hace cada cosa

| Paso | Qué hace Claude hoy | Qué necesita | Qué decide la persona |
| --- | --- | --- | --- |
| **Investigar** | Lee las referencias que le pasás y los resultados guardados con `preproduction.py learnings` | El enlace o el archivo, y los números de la cuenta | A quién le habla y qué referencia vale la pena |
| **Crear** | Escribe la idea, tres aperturas y el desarrollo. [Otro agente lo lee](../revisor-guion.md) sin saber cómo termina | La ficha de la marca y la prueba que se puede mostrar | Qué se graba y con qué palabras |
| **Publicar** | Nada. Prepara el archivo y el texto | La aprobación | Cuándo y dónde sale. Publica siempre una persona |
| **Medir** | Lee los números de las capturas que subís a **Resultados** en Reloop | Capturas de las estadísticas de ese video | Qué apertura salió en realidad |
| **Ajustar** | Propone una hipótesis y un solo cambio para la próxima pieza | Una observación con su frase y su segundo | Si vale la pena probarlo |

**Esto no es un agente que trabaja solo.** Grabar, publicar y pasar las capturas queda en manos de una persona, y cada vuelta empieza cuando alguien la pide. En un video se cuenta como «le pasás las fotos y te arma la lista». «Mi agente investiga, publica y aprende solo» hoy sería falso. El control `promise.status` rechaza frases como «funciona solo» si la prueba es un ejemplo.

## Una observación que cambia el video siguiente

El público son productores de seguros. La primera pieza responde qué hacer con un vencimiento que llegó en una foto.

**Pieza 1.** «¿Cuántos vencimientos tenés en fotos de WhatsApp? Acá hay tres. La IA arma una lista con el cliente, la patente y la fecha. Y al costado, la foto de donde salió cada una. Revisás las tres y recién ahí las cargás.»

**Lo que se observó (inventado).** La mitad de quienes seguían en el segundo 6 se fue entre el 6 y el 9, mientras aparecía la lista ya armada. En los comentarios, tres personas preguntaron lo mismo: qué pasa si la foto salió movida.

**Qué se puede decir y qué no.** La caída coincide con la lista. No demuestra que la lista la haya causado. Los comentarios sí muestran una duda que la pieza no contestó. La hipótesis es que la lista perfecta cierra la historia antes de mostrar lo difícil.

**Un solo cambio.** La próxima pieza empieza por la foto que se lee mal y deja la lista para el final.

**Pieza 2.** «Esta foto salió movida. ¿Es un 3 o un 8? La IA no lo adivina. Lo marca y te deja escrito qué preguntarle al cliente. Mandás el mensaje, te confirma que es un 8 y se completa la fila. Las otras dos ya estaban. ¿Qué dato te llega siempre borroso?»

| | Pieza 1 | Pieza 2 |
| --- | --- | --- |
| Pregunta que abre | Cuántos tenés así | Es un 3 o un 8 |
| Qué se descubre en el medio | La lista terminada | Qué hace la IA cuando no sabe |
| Qué decide la persona | Revisar y cargar | Preguntar antes de cargar una fecha equivocada |
| Qué se mira después | Si la caída del segundo 6 al 9 se repite | Si vuelven a preguntar por las fotos movidas |

Si la segunda retiene más, queda como indicio. Cambiaron el tema de la apertura y el orden, y son dos videos. Repetilo con otra pieza antes de convertirlo en regla.

## Contarlo desde el productor

| Enfoque técnico | Beneficio para el productor |
| --- | --- |
| «Claude se conecta con herramientas y procesa imágenes» | «Las fechas de las fotos quedan en una lista y sabés de qué foto salió cada una» |
| «El modelo detecta baja confianza» | «Si no se lee, te avisa antes de que cargues mal un vencimiento» |
| «Un ciclo de mejora con métricas» | «El próximo video contesta lo que te preguntaron en este» |

El enfoque técnico puede ir en una pieza para quien ya arma procesos con IA. Para el productor, dejá visible el trabajo que se ahorra y dónde sigue decidiendo.

## Antes de usarlo

- **Falta una medición real:** la pieza es un concepto. Decilo en la imagen o en la voz y no la subas como caso.
- **La referencia es de otra cuenta:** tomá por qué funcionó, con las [cinco preguntas](../preproduccion.md#partir-de-un-video-ajeno). Nunca sus frases ni sus planos.
- **Ya hay una pieza anterior:** conservala tal cual. La nueva es otra versión u otro guion, y necesita su propia lectura.
- **Hay números:** seguí [Después de publicar](audience.md#después-de-publicar). Un cero medido cuenta y un dato que falta queda en blanco.
