# Investigaciones

Acá quedan las investigaciones que cambian cómo se escriben, se graban y se editan los videos. Cada una guarda la evidencia y sus límites. Lo que hay que hacer está en las reglas que la enlazan.

| Investigación | Fecha | Qué responde | Dónde se aplica |
| --- | --- | --- | --- |
| [Ganchos, desarrollo, cierre y cámara](ganchos-desarrollo-cierre-y-camara.md) | 30/11/2026 | Qué sostiene un reel a cámara según la intención y el formato. 23 reels y 27 shorts medidos | `skill-rules/preproduccion.md` |
| [Estudio de Guido](../../profiles/guido.study.md) | 30/11/2026 | Quién es, a quién le habla y desde dónde puede contar | `profiles/guido.md` |
| [Patrones de gancho](hook-patterns.md) | 08/12/2026 | Qué formas de abrir hay y cómo adaptarlas ([dos fotos](hook-example.json) y [primer borrador](first-draft.json)) | `skill-rules/preproduccion.md` |
| [Estructura de un guion de venta](sales-structure.md) | 08/12/2026 | Qué partes lleva una pieza para vender y qué datos reales pide | `skill-rules/preproduccion.md` |
| [Público, guion y resultados](audience.md) | 20/12/2026 | Cómo revisar una pieza desde quien mira, antes y después de publicar | `AGENTS.md`, `skill-rules/preproduccion.md` |
| [Límites de guiones e historias](content-limits/index.html) | 21/12/2026 | Cifras, duración y cantidad de pantallas, con sus [fuentes](content-limits/sources.json) | `skill-rules/preproduccion.md`, `stories/guide.md` |
| [Motion graphics sin saturar](motion-graphics-clarity/index.html) | 23/12/2026 | Cuándo una animación deja de entenderse y qué sacar primero. 15 videos medidos. Sus siete cambios a las reglas ya están aplicados (mejora M68) | `profiles/guido.md`, `styles/voxel-night/STYLE.md`, `verification/editorial_lint/` |
| [Enseñar con intriga en 45 segundos](teaching-with-intrigue/report.md) | 23/12/2026 | Cómo enseñar entreteniendo, con curiosidad hasta el final. 65 fuentes y 39 videos medidos ([página](teaching-with-intrigue/index.html), [datos](teaching-with-intrigue/study.json)) | `skill-rules/preproduccion.md` |
| [Contradicciones al escribir y publicar guiones](script-audit/index.html) | 25/12/2026 | Qué reglas chocan, qué falta comprobar y por dónde empezar. [41 casos con fuentes](script-audit/study.json) | `skill-rules/preproduccion.md`, EKIA y Reloop |
| [Agente Viral de AI Mastery, síntesis propia](audience.md#de-dónde-sale-este-criterio) | 25/12/2026 | Cómo elegir una necesidad, adaptar una referencia y contrastar las aperturas con lo publicado. Aplicación a [Guido](../../profiles/guido.study.md#su-público) y a [los dos públicos de Multitas](../../profiles/guido/proyectos/multitas/estudio.md) | [Guiones e ideas](../preproduccion.md#cómo-escribir-y-revisar-un-guion), [patrón 8](hook-patterns.md#8-contra-la-corriente) y perfiles de marca |
| [Que un video mejore el siguiente](observation-cycle.md) | 29/12/2026 | Qué hace Claude y qué hace una persona al investigar, crear, publicar, medir y ajustar. Ejemplo inventado con dos piezas | `skill-rules/preproduccion.md` |

## Qué verifica cada investigación

Antes de ofrecer una apertura aplicá [las reglas de guion](../preproduccion.md). Al tener la pieza completa usá [el control por versión](../../verification/script_lint/README.md). Esta tabla permite localizar qué quedó automatizado y qué se revisa con el material.

| Antecedente | Comprobación disponible | Revisión de quien prepara la pieza |
| --- | --- | --- |
| Guion, cámara y patrones de gancho · [#43](https://github.com/guidomodarelli/slate/pull/43), [#44](https://github.com/guidomodarelli/slate/pull/44), [#65](https://github.com/guidomodarelli/slate/pull/65), [#78](https://github.com/guidomodarelli/slate/pull/78) | Apertura completa con el cuerpo común, [once patrones y cinco variantes](../../verification/script_lint/README.md#cómo-comparar-los-ganchos), descartes fundamentados y comparación de cada par. Se aceptan consejos directos, relatos e intriga. | Leer las frases sin etiquetas, verificar el motivo para seguir mirando, la transición y si la toma explica la idea. Comparar las pruebas disponibles de esa cuenta. Sin límites arbitrarios de palabras. |
| Ficha y estudio de la persona · [#76](https://github.com/guidomodarelli/slate/pull/76), [#83](https://github.com/guidomodarelli/slate/pull/83) | El kit señala público tardío y jerga. | Leer solo la marca del encargo. Distinguir datos confirmados e hipótesis en las fichas de Guido, Multitas y marcas nuevas. |
| [Agente Viral y audiencia](audience.md) | En la revisión se identifica el alcance, la necesidad y el tema, el subnicho si corresponde y, por apertura, la emoción propuesta y una cita de la voz, la placa o la toma. | Comprobar si se reconoce la misma persona hasta el cierre, si el ejemplo cumple la promesa y si el contraste admite matices. Analizar referencias con [cinco preguntas](../preproduccion.md#partir-de-un-video-ajeno). Medir solo la apertura publicada, sin atribuir causas. |
| Venta y público · [#76](https://github.com/guidomodarelli/slate/pull/76), [#86](https://github.com/guidomodarelli/slate/pull/86) | Beneficio localizable, origen de la prueba, avisos de venta y cierre coherente con el pedido en cada alternativa. | Comprobar la oferta, las condiciones y el permiso. Separar la aspiración del comprador del resultado que se puede mostrar. |
| Límites y duración · [#79](https://github.com/guidomodarelli/slate/pull/79), [#80](https://github.com/guidomodarelli/slate/pull/80), [#81](https://github.com/guidomodarelli/slate/pull/81) | Estimación por lectura, rango del kit y señales de cantidades sin respaldo. | Respetar los límites del pedido y el perfil, verificar cada cifra y distinguir un dato de una expresión figurada. Para historias rige [su guía](../../stories/guide.md). |
| Enseñar con intriga · [#92](https://github.com/guidomodarelli/slate/pull/92) | Preguntas 1–7 con citas, tiempos, pistas y pruebas. Los casos medidos y las excepciones se reproducen en [las pruebas](../../verification/tests/test_script_lint.py). | Leer como espectador, probar que cada pregunta encuentra su respuesta y revisar la credibilidad de cualquier creencia atribuida al público. La comprensión se mide con personas. |
| Claridad visual y edición · [#88](https://github.com/guidomodarelli/slate/pull/88), [#92](https://github.com/guidomodarelli/slate/pull/92), [#94](https://github.com/guidomodarelli/slate/pull/94) | El guion deja pendientes las preguntas 8–12. El [linter de edición](../../verification/editorial_lint/README.md) mide señales sobre la versión renderizada. | Revisar el video real con y sin sonido, comprobar la revelación y las pausas, sacar lo que distrae y respetar las excepciones del perfil. |
| [Auditoría de guiones](script-audit/index.html) | Se comprobó el ejemplo con tres aperturas, cámara fija y recursos por frase en el kit y en Reloop. El informe enlaza las versiones auditadas. | Al cambiar una apertura, contrastar el público, la promesa, el cierre y la descripción de la versión elegida. Las propuestas pendientes están identificadas por separado. |

## Al sumar una

1. Guardala acá en el mismo cambio que las reglas que salen de ella, con sus fuentes, sus datos y lo que no se pudo comprobar.
2. Enlazala desde cada regla que cambia y agregá su fila en esta tabla.
3. Si tiene una página armada con datos, incluí el script que la genera y una prueba que falle cuando quede vieja, como `content-limits/` y `teaching-with-intrigue/`.
4. Antes de dar por aplicada una regla, ubicá la decisión donde se usa y actualizá esta tabla. Si se puede medir, probá un incumplimiento y un caso legítimo en ese punto del flujo. Si depende de criterio, indicá qué frase, fuente, toma o medición se debe revisar, cuándo y con qué límites. Una correlación o una preferencia personal no crea un umbral universal.

## Qué queda afuera a propósito

- El material pago o privado de otras personas, como las transcripciones y el resumen de «Cash Content». Vive en `1 References/`, que git ignora. Acá van las reglas que salieron de él, escritas con palabras propias.
- Las investigaciones de otros proyectos, que se guardan en el suyo.
