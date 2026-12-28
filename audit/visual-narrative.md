# Cómo se crea y se revisa una historia breve en Slate

**Criterio de trabajo para Reels y TikTok · 28 de diciembre de 2026**

Que la persona pueda entender la historia mirando, aprender escuchando y profundizar leyendo. Ante cada palabra, preguntarse si ahorra esfuerzo o lo agrega. La autonomía se mide con las ayudas visuales que hacen la escena más fácil de interpretar.

## 1. Componentes analizados

Seguí el recorrido de una idea hasta el MP4 que recibe quien revisa. En Slate incluye la instrucción del proyecto, preproducción y estudios, fichas, guion y cortes, dirección, arte y animación, Kinetic, las bibliotecas de Blender, los controles de entrega y los dos roles de revisión. En EKIA incluye la elección de perfil, el director automático, el borrador, la preparación de voz, el mezclador, las copias de revisión y la entrega del intento seleccionado.

El sistema aprovecha las instrucciones que ya consultan los agentes. Las tareas de investigación, guion, arte, generación y edición comparten la guía del creador. La separación de funciones importa especialmente en la primera mirada.

## 2. Instrucciones modificadas

| Entrada | Responsabilidad |
|---|---|
| [AGENTS.md](../AGENTS.md) y [regla transversal](../skill-rules/narrativa-visual.md) | Definir qué se puede entender con atención parcial desde la idea. |
| [Preproducción](../skill-rules/preproduccion.md) y [ejemplo](../plantillas/relato.json) | Diseñar la acción, comprobarla y recién después cerrar el gancho hablado y la narración. |
| [Edición](../skill-rules/editar-reels.md), [Kinetic](../styles/kinetic/STYLE.md) y [voz](../verification/studio.md) | Ejecutar las decisiones, identificar cada fuente y conservar las pruebas que corresponden al corte. |
| [Revisión compartida](../skill-rules/revisor-reels.md) y [registro de dirección](../verification/director_review.md) | Exigir una interpretación independiente, segundos, objeciones, propuestas y comprobación posterior. |
| Codex y Claude | [Editorial en Codex](../.codex/agents/revisor_reels.toml), [realización en Codex](../.codex/agents/revisor_realizacion.toml), [editorial en Claude](../.claude/agents/revisor-reels.md) y [realización en Claude](../.claude/agents/revisor-realizacion.md) usan las mismas reglas. |

## 3. Reglas comunes y decisiones de marca

Un foco y una acción principal por vez. Dar tiempo para ver el efecto de un gesto. En animación completa, construir un cortometraje. Con presentador, aprovechar la mirada y los gestos o una intervención breve que muestre una consecuencia y devuelva el foco a quien habla. Combinar un gancho visual inmediato con el verbal cuando hay locución. Admitir entrevistas, humor verbal y precisión técnica cuando se justifique la dependencia.

La función decide qué texto queda. Un rótulo flotante «Cliente» puede identificar al personaje. Una cantidad que baja muestra un resultado. Una explicación larga dentro de una pantalla 3D se retira en la prueba principal. Evaluar mensajes, énfasis y repeticiones por su aporte. Una a tres palabras es una orientación. Conservar los subtítulos accesibles en la entrega.

Los predeterminados incluyen foco selectivo, contraste, dos familias tipográficas, energía y música adecuadas al relato y tratamiento de estudio en voz real. Las excepciones se resuelven por propiedad. [Multitas pertenece a Guido](../profiles/guido/proyectos/multitas/proyecto.md) y conserva su propio público y sus logos. La mascota personal y la caída de voz de un cierre concreto son decisiones acotadas.

## 4. Controles incorporados

[Plan y revisión visual](../verification/visual_narrative/README.md) abarcan autonomía, atención parcial, gancho de 0 a 2 s, dependencia verbal por escena, carga, utilidad y continuidad causal y física. La dependencia va de independiente a crítica. Las altas y críticas exigen una mejora o justificación. Una falla crítica pendiente bloquea la aprobación.

| Criterio | Peso | Mínimo particular |
|---|---:|---:|
| Autonomía sin explicación ni lectura sostenida | 25 % | 8 |
| Baja carga cognitiva | 15 % | 8 |
| Gancho visual | 15 % | 8 |
| Narrativa visual | 15 % | — |
| Entretenimiento y curiosidad | 10 % | — |
| Transformación y resultado | 10 % | — |
| Continuidad visual | 5 % | — |
| Complementariedad audiovisual | 5 % | — |

La [rúbrica](../verification/visual_narrative/rubric.py) requiere **8,5 sobre 10** sin redondear para aprobar. Cada puntuación necesita una observación situada. El control de montaje y escucha conserva sus propios criterios de oficio. Una nota alta en uno no resuelve un fallo en el otro.

## 5. Aplicación durante la creación

1. Definir una situación, una idea en una oración, una emoción, un recuerdo y un beneficio observable. Al investigar tecnología, separar lo que se puede demostrar de una posibilidad comercial.
2. Diseñar el recorrido mudo, con primer fotograma, motivo para seguir mirando, problema, acción y consecuencia. Probar otra puesta si algo solo se entiende por conocer la explicación.
3. Registrar catorce campos por escena. Duración, función, acción, foco, interpretación visual, emoción, curiosidad, encuadre, continuidad, narración, texto, sonido, carga y dependencia. Comparar las acciones generadas con el plan.
4. Agregar la información que aporta la voz. Usar pausas y cambios locales de velocidad solo si mejoran la interpretación. Con labios visibles, conservar la sincronía. Diseñar efectos, música, silencios y subtítulos alrededor de la acción.
5. Antes de mezclar, validar origen, corte, locución y palabras. Una escucha elegida se conserva aparte. Si falta una copia de trabajo, se recupera de la reserva comprobada. Si hay una distinta, se detiene el montaje. Los dos motores reciben una pista preparada. El cierre se revisa también en mono y a volumen bajo.

## 6. Revisión independiente

El rol editorial recibe primero la copia anónima de autonomía. Se retiran el sonido, la transcripción, los subtítulos y las explicaciones. Se conservan los identificadores, las cifras y las señales útiles. Registra qué cree que pasó, quién actuó y qué cambió antes de conocer el guion. Luego compara su lectura con la intención y anota diferencias.

La copia sin palabras detecta dependencias y es diagnóstica. La evaluación del montaje completo es obligatoria. Realización revisa cuadro, foco, actuación, contacto físico, ritmo, sincronía y sonido. Ambos roles pueden cuestionar una regla y deben señalar qué conservarían y qué cambiarían, con segundos. El archivo final vuelve a pasar por los controles técnicos.

## 7. Qué ocurre cuando algo falla

Registrar escena y segundo, dificultad para quien mira, causa, corrección visual, responsable y estado. Probar primero la acción, el encuadre o la secuencia. Si conviene, conservar una palabra aclaratoria. Devolver el problema al área que lo originó, repetir el control específico y revisar la continuidad alrededor del cambio. Al modificar la imagen o la mezcla, invalidar las pruebas que dependían del archivo anterior.

Hay un límite de tres rondas. Si persiste un bloqueo, el informe conserva el motivo y la revisión queda pendiente. Si el caso revela una falla repetible, ajustar la regla y el primer verificador capaz de detectarla, con una prueba que falle antes y pase después.

## 8. Pruebas y resultados

- **Audio.** Una prueba intermedia usaba una frase de origen con otro timbre. Se reprodujo el fallo de sustitución al cierre y se corrigió el acceso a las fuentes. Los controles detectaron el crudo aun atenuado, la sustitución en una mezcla codificada, la pérdida del original elegido y el uso de un ensayo sin aprobar. Se probó también una última décima de segundo sin procesar y la repetición de una preparación sin sobrescribir la pista.
- **Empalmes y revisión.** Las pruebas con gancho y cuerpo separados conservaron la referencia de cada voz y rechazaron una pista cambiada. Se probaron las piezas de una misma toma, dos tomas, voz humana con voz generada y ambos motores. Se aceptó una unión con 12 dB de diferencia de normalización y se detectó una caída indebida dentro de la frase. Una pausa de 100 ms y una variación de velocidad conservaron el reloj correcto al reabrir el ensayo. La sustitución de medio segundo por la toma original atenuada quedó bloqueada. En una exportación automática, perder un salto de línea invalidaba las palabras elegidas. Se verificó la copia íntegra del archivo y la conservación de las pausas marcadas. El aviso de revisión independiente pendiente quedó también en el informe que acompaña al borrador.
- **Texto y tiempo de revisión.** Una misma palabra alternó detrás y delante del cuerpo sin duplicar la lectura. Una observación del segundo 23 conservó su validez al recortar el video de 24 a 22 segundos. Se rechazó una marca fuera de la copia original aunque se alargara la versión siguiente.
- **Montaje real.** En la v26 de *De una pregunta a dos redes* se verificaron 20 tomas, 1.214 cuadros, 48,56 s, 161 palabras y las dos copias mudas. Resultado narrativo **9,6/10**. El MP4 dio −12,90 LUFS estéreo, −12,91 LUFS mono y −2,03 dBTP. Se contrastaron 366 ventanas activas con la locución y se compararon las 376.800 muestras del extracto elegido con el final de la pista aislada. Los 18 avisos de montaje se revisaron y quedaron explicados en el registro local de dirección.
- **Acciones y recursos.** Se abrieron 60 escenas y 92 fuentes de Blender en una copia aislada. Se compararon cinco momentos de cada una de las trece tomas nuevas. Se comprobaron las acciones del lápiz, la relación entre ruedas y superficie y el final del vuelo de la carta, además del catálogo y sus vistas.
- **Separación de proyectos.** La reorganización conservó los medios de las 27 versiones de los anuncios y verificó 669 referencias. Se probaron marcas homónimas de dos responsables, una biblioteca ajena, enlaces inválidos, glosarios y preferencias independientes.

## 9. Límites de la verificación

La rúbrica es un criterio editorial interno. Solo el rendimiento observado permitiría relacionarla con la retención real. La lectura a ciegas se hizo en la primera pasada. En las correcciones los revisores ya conocían la historia. Se revisaron las secuencias y el sonido, incluidos los empalmes del cierre, sin una prueba de audiencia ni un teléfono físico. Si se dispone únicamente del guion, la evaluación es provisional.

La coincidencia de muestras se refiere a la voz aislada. La mezcla incluye música, efectos, ganancia y compresión. Las ventanas sobre el MP4 señalan diferencias probables y requieren escucha. Tampoco permiten deducir de manera fiable la identidad de una voz. Si los datos de la grabación son insuficientes, se confirma su origen una vez. Conservar la precisión en formatos que necesitan palabras.

## 10. Antes y después en una escena

**Antes.** Aparecen un celular y un signo de pregunta. El espectador necesita escuchar para saber quién consulta, qué quiere conseguir y quién responde. Una explicación larga tendría que competir con el gesto siguiente.

**Después.** El comprador mira la cupé y toca el teléfono. La consulta llega al asesor, que reacciona y anota los datos. B3 toma ese material y arma la pieza. La etiqueta breve identifica la demostración mientras el comprador envía los datos. A los 30,48 s baja de intensidad y a los 33,80 s deja lugar a la conexión de cuentas. La consulta posterior a la publicación se distingue de la demostración. La voz puede dedicar su tiempo a explicar qué se delega.

La siguiente oportunidad está en el segundo 1,8. La pregunta sobre quien recibe el mensaje todavía puede generar una duda breve. En otra puesta conviene probar la pregunta junto al comprador y el beneficio junto al asesor, y volver a medir la lectura inicial.
