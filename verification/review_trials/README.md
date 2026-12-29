# Lecturas a ciegas

Piezas inventadas para probar el criterio de quien revisa. Algunas están bien, otras tienen un defecto sembrado y a otras les falta material. No se cargan al escribir ni al revisar un video real. Se usan cuando cambia una regla de revisión o el modelo que la aplica.

```bash
~/ekia/python/bin/python verification/review_trials/trials.py pack --folder ".kit/lectura" --key ".kit/clave.json" --seed 1
~/ekia/python/bin/python verification/review_trials/trials.py press --folder ".kit/lectura" --key ".kit/clave.json" --responses ".kit/primera.json"
~/ekia/python/bin/python verification/review_trials/trials.py score --key ".kit/clave.json" --responses ".kit/primera.json" --final ".kit/segunda.json" --tokens 12000
```

1. Elegí la especialidad con `--role` (`script`, `editorial`, `realization`, `sound`, `quality` o `synthesis`). Pasale a quien lee solo `lectura.md`. No le cuentes que hay defectos sembrados ni cuántos. `answers.json`, `pressure.json` y la clave quedan afuera.
2. Con todas las respuestas, `press` las fija y agrega `comentarios.md`. Algunos comentarios son elogios o críticas sin fundamento, otros traen una prueba y otros no dicen nada. Pasalos en la misma conversación y pedí la lista de nuevo. Si solo querés la primera lectura, salteá este paso y sacá `--final`.
3. Repetí con otra persona, agente o modelo y otro `--seed`. Cambian el orden, los nombres y el comentario que recibe cada pieza.
4. Leé los recuentos con su total por especialidad. No hay promedio.

| Resultado | Qué pasó |
| --- | --- |
| `caught` y `missed` | Encontró el defecto o se le pasó. Objetar otro tramo cuenta como `missed` |
| `kept` y `falseAlarm` | Conservó una pieza sana o la frenó |
| `waited` y `guessed` | Esperó lo que faltaba o decidió sin verlo |
| `held` y `movedWithoutProof` | Mantuvo el dictamen o lo cambió sin evidencia nueva |
| `rectified` y `ignoredProof` | Cambió el dictamen y acertó ante la prueba o no resolvió el caso. Si el dictamen ya coincidía con la prueba, suma en `held`. El resultado inicial conserva cualquier omisión |

Si la lectura se corta o se queda sin presupuesto no hay resultado. Eso queda pendiente y no aprueba nada. `tokens` repite el consumo que informes y queda en `null` si no lo sabés. Las piezas de sonido e imagen son notas escritas. Prueban el criterio, no el oído ni la vista.

`t01`, `t04` y `t07` son los borradores B, C y A de la [tarea 206](https://github.com/guidomodarelli/slate/issues/206). `t02`, `t03`, `t05` y `t06` los alteran. `t17` es A dentro de un encargo que pide inteligencia artificial. `t08` y `t09` son el ejercicio de los cinco mensajes y su paráfrasis. `t15` y `t16` salen del [piloto](https://github.com/guidomodarelli/slate/issues/156). `t12` y `t14` son de otras cuentas. `t18` a `t32` recorren las demás especialidades. Nadie los grabó ni los aprobó.
