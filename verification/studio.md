# Voz de estudio de punta a punta

Esta guía rige para cada perfil, proyecto, motor y encuadre de Slate. El gancho, las inserciones, las frases recuperadas y la última palabra tienen la misma protección que el cuerpo. Una bajada de intensidad puede ser expresiva. Un cambio accidental de micrófono, sala o tratamiento exige corrección.

Antes de leer la opinión de otra IA, fijá qué palabras oís en el empalme más dudoso y qué pausa necesitás para entender la frase. Contrastá contra la fuente y el MP4 a igual nivel, también con la mezcla en mono bajo. Si la fuente estaba bien y el efecto oculta una consonante, registrá ese instante en la escucha existente aunque el medidor esté en rango. Descartá una alarma falsa solo tras escucharla. Si falta la versión, dejá pendiente ese contraste.

## De la grabación a la voz elegida

| Momento | Qué debe quedar comprobado antes de avanzar |
|---|---|
| Origen | Identificar cada fuente por su contenido y el [criterio de voz](../skill-rules/editar-reels.md#voz-de-estudio). Ante una duda real preguntar una vez por la grabación. Mantener los originales intactos. |
| Corte | Verificar orden, tiempos y origen de cada segmento. Si cambia un tramo, incluso una despedida breve, rehacer la comprobación con las palabras y el corte actuales. |
| Preparación | El motor llama a `studio_audio.prepare_voice`. Procesa la voz humana una vez, conserva la generada y separa los tramos en piezas mixtas. Para el primer tratamiento guarda `review/avances/<nombre-del-video>.voice-processed.wav` con su huella. Es evidencia de preparación, nunca una elección automática del cliente. |
| Elección | Si se aprobó una escucha concreta, reservar el WAV completo y su transcripción antes del montaje. Una referencia de otra versión presta intención, ritmo o nivel. Está prohibido pegar audio de su grabación original. |
| Interpretación | Comprobar en voz aislada comienzo, centro, empalmes y última sílaba. Ajustar solo lo que aporta expresividad. Al mover palabras, sincronizar texto, gestos, cortes y efectos. |
| Mezcla | Recibir una sola pista de diálogo preparada. En Kinetic `build_soundtrack` acepta únicamente la pista devuelta por `prepare_voice`. Rechaza rutas de archivo y ensayos pendientes. El archivo original se usa únicamente de referencia para la sincronía y para detectar fragmentos sin procesar. Si falta una elección, cambia el corte confirmado o hay dos reservas incompatibles, detenerse y recuperar la fuente. |
| Exportación | Volver a medir desde el MP4 acabado, después de la última multiplexación. Registrar qué pista se utilizó y la huella del archivo real. Al cambiar audio o imagen se vencen los informes que dependían de esos bytes. |
| Revisión y entrega | Otra mirada compara la pista preparada y el MP4 a igual volumen, vuelve a oír el final a bajo nivel en mono y documenta el segundo, la diferencia y cualquier limitación. Verificar otra vez antes de entregar la versión exacta. |

## Reserva de una escucha concreta

La elección en el chat o el encargo autoriza solamente esa prueba. Tomá la huella al presentarla y vinculala con el archivo efectivamente escuchado. Si la prueba era un extracto, verificá su correspondencia con la locución íntegra. Nunca recalcules la huella esperada desde el archivo que el motor intenta usar. El propio render y sus informes no pueden autorizar la elección.

Desde el proyecto con `verification` en el camino de módulos, después de validar el corte y la escucha, usá las funciones compartidas. `output` indica el MP4 de destino, `media` el corte de voz alineado y `transcript` el archivo de palabras que viaja con el montaje.

```python
from studio_lock import remember_selection
from voice_origin import voice_sources

selection = remember_selection(output, media, voice_sources(media, output),
                               transcript, chosen_wav, digest_when_presented)
```

Registrá la línea devuelta una vez en el `project.txt` del montaje. El formato es `voz-estudio: vN | huella_del_corte | huella_del_WAV | huella_de_las_palabras`. Si se eligió un ensayo derivado, la función agrega la huella del mapa como quinto campo. El original de estudio queda en `cuts/studio-<huella>.wav`. La versión correspondiente y las siguientes con ese corte usan la elección más reciente que les corresponde. La copia de trabajo es `review/avances/voice-studio.wav`. Si está ausente se puede reponer de la reserva verificada. Si cambió, primero conservá la prueba distinta en los controles de esa versión y recuperá la elegida. Nunca sobrescribas en silencio una pista diferente ni desactives el tratamiento para esquivar un fallo. Un corte distinto vuelve a preparación. Mantené las pruebas privadas fuera de Git.

En `pieces/vN/` cada gancho y el cuerpo tienen su propia pista procesada y su propia copia `<pieza>.voice-studio.wav`. La elección independiente identifica la pieza con `vN/hook1` o `vN/body` y conserva el original en `cuts/` del proyecto. Una elección del gancho no autoriza la voz del cuerpo. La preparación de estudio mantiene las pausas intencionales del corte mientras conserve sus tiempos.

### Al unir piezas

`cutting/join_pieces.py` comprueba las pistas aisladas y su correspondencia con cada exportación antes de unir. Conserva la procedencia de cada pieza en la lista de cortes. Mide la ganancia de cada voz en su propia mezcla, guarda el ajuste relativo en `reference_gain_db` y arma una referencia alineada con los fotogramas. Solo atenúa lo necesario para conservar la relación entre las tomas sin saturar la pista. Vuelve a medir el MP4 completo para detectar también caídas dentro de cada frase. Los tramos exclusivamente generados conservan su duración y quedan fuera de la comparación con voz humana. En un reel con relato, el gancho se comprueba contra las palabras unidas y los subtítulos opcionales se incorporan antes de calcular la huella final. Si falla un control, se conserva la entrega anterior.

No reformatees el JSON de las palabras ya elegidas. Una modificación de sus bytes requiere comprobar la sincronía. La preparación respeta las pausas intencionales y solo retira el relleno AAC que excede la duración declarada de la fuente. Si cambiaron los tiempos de una interpretación, volvé a revisar las pausas sobre esa interpretación.

## Cambios de interpretación

En producción usá `cutting.studio_edit.rehearse` con el video elegido. Solo admite una curva de ganancia y un plan de tiempos, sin archivos de reemplazo. Obtiene la voz de la reserva y el ambiente del mismo archivo. Con labios visibles conservá el tiempo. En voz en off ajustá frases completas y respiraciones, sin variar la altura. El plan conserva la duración total, evita cortes dentro de palabras y rechaza retenciones o velocidades fuera del margen de la herramienta. Si se necesitan cambios mayores, rearmá la edición y volvé a verificar todo lo que se desplazó. Una prueba nueva conserva su procedencia y queda pendiente de escucha.

Al guardar la prueba con `ensayo.write(destino_wav)` conservá el `.cadence.json` que la acompaña y guardá la transcripción devuelta en la nueva versión. La prueba incluye el origen de estudio, los tiempos de base, el ambiente elegido, los cambios con su motivo y la curva de ganancia.

Al elegirla, `remember_selection` reproduce los ajustes desde la reserva anterior y exige que coincidan las muestras y las palabras con sus tiempos nuevos. Conserva el mapa en `cuts/` con su propia huella. Antes de mezclar y al volver a abrir, se comprueban el corte, la duración y las huellas de voz, mapa y palabras. Si el ensayo desplaza una frase, su referencia es el reloj del ensayo. Una toma sin mapa mantiene el control de coincidencia directa con el reloj del corte.

## Qué demuestran los controles

La igualdad de las huellas demuestra la identidad de la pista seleccionada. La verificación de la mezcla compara ventanas activas de 240 ms cada 120 ms. Comprueba alineación, nivel relativo y cambios persistentes de balance espectral, admitiendo ganancia general, efectos y compresión. Es una señal de riesgo, no una prueba de identidad vocal ni una garantía de que cada sílaba suene natural. Si hay una alerta, aislá la causa con la pista de voz y la mezcla. Corregí el origen y repetí los controles. Aun sin alertas, escuchá la pieza completa. Sin acceso al medio no se puede aprobar la escucha.
