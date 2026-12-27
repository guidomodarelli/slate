# Cómo justificar la nota de cada reel

La [plantilla del revisor](../skill-rules/revisor-reels.md) sirve para juzgar el montaje. El verificador controla que cada nota esté respaldada y corresponda al MP4 que se quiere subir. La calidad de la observación sigue a cargo de quien vio y escuchó la pieza.

1. Corré `verification/verify_reel.py` sobre el MP4. En la primera pasada genera las hojas de revisión y deja pendiente la entrega hasta que se complete el registro. Una revisión pendiente por sí sola se resuelve revisando el archivo existente, sin volver a renderizar.
2. El revisor independiente devuelve sus observaciones. El editor las contrasta con el pedido, el crudo y el resultado. Guardá las decisiones y los límites de cada pasada en `review/direccion.md`.
3. El editor guarda `review/<nombre sin extensión>.review.json` en la carpeta de esa versión. Usá el SHA-256 del **MP4 revisado**, calculado con `kinetic_delivery.video_digest(ruta)` o `sha256sum`. Si cambia el montaje o la mezcla, repetí la revisión sobre el nuevo archivo.
4. Volvé a verificar el MP4. La verificación y la subida a Reloop exigen el registro para los reels hablados en carpetas de versión de `3 Edited`, incluidos los de varias aperturas. Las piezas sueltas de `pieces/`, las pruebas del motor y los cortes intermedios quedan fuera. Los clips marcados y verificados como mudos conservan su control propio.

## Formato

El objeto raíz tiene `video_sha256`, `reviewer`, `criteria` y los [campos de cobertura y revisión creativa](#cobertura-y-revisión-creativa). En `reviewer` identificá a los responsables con `{"editorial": "nombre", "realization": "nombre"}`. Usá el mismo nombre si una sola persona hizo las dos pasadas. Registrá quién completó cada tramo en `coverage`. En `criteria` usá las ocho claves de la tabla. Cada observación contiene el segundo `at` dentro del video, una evidencia concreta y distinta en `evidence` y la lista `deductions`. Para sonido confirmá la escucha completa con `"listened": true`.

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

## Cobertura y revisión creativa

Completá estos campos en la raíz del registro de cada versión hablada. Usá segundos del archivo exportado. Compará la duración que indica el verificador con la de la mezcla. El control comprueba la consistencia y cobertura del informe. Ver la pieza y escucharla sigue siendo imprescindible.

| Campo | Contenido |
| --- | --- |
| `coverage` | Lista de tramos con `by` (quién), `pass` (`silent` a tamaño celular o `sound` con la mezcla), `at` y `until` (fin exclusivo). Cada pasada debe cubrir de cero al fin del archivo sin huecos. Se admiten solapes y varios revisores. Las hojas de muestra por sí solas no equivalen a una pasada completa. |
| `first_view` | `frame`, `one`, `three` con lo que se entiende al inicio, al segundo y a los tres segundos que existan. `question` con la incógnita y `exit` con `at` y `evidence` sobre el primer riesgo de abandono. Registrá la lectura previa a las notas y sus límites. |
| `creative` | Una respuesta con `at` y `evidence` por cada [pregunta editorial](../skill-rules/revisor-reels.md#preguntas-que-sobreviven-a-una-verificación-en-verde). Las claves son `clarity`, `curiosity`, `surprise`, `recall`, `identification`, `desire`, `originality` y `action`. Usá evidencia distinta para cada respuesta, sin puntajes adicionales. |
| `arc` | Lista ordenada de tres o más momentos con `at`, `energy` (1, 2 o 3, relativa a la pieza), `picture` y `sound`. Empezá en los primeros tres segundos e incluí el último tercio. Mostrá un ascenso y un descenso. Las piezas por debajo del mínimo del linter quedan exceptuadas. |
| `depth` | Por cada plano en `blender_frames` del layout, anotá `shot` con el identificador exacto y sus códigos cuando corresponda, dos instantes visibles distintos `at` y `until` (ambos dentro del plano, iguales solo si dura un cuadro), `shape`, `reflection` y `shadow`. Contrastá en el video final qué transmite el relieve. |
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
