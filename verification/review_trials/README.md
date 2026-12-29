# Lecturas a ciegas

Piezas inventadas para probar el criterio de quien revisa. Algunas están bien, otras tienen un defecto sembrado y a otras les falta material. No se cargan al escribir ni al revisar un video real. Se usan cuando cambia una regla de revisión o el modelo que la aplica.

```bash
~/ekia/python/bin/python verification/review_trials/trials.py pack --folder ".kit/lectura" --key ".kit/clave.json" --seed 1
~/ekia/python/bin/python verification/review_trials/trials.py score --key ".kit/clave.json" --responses ".kit/respuestas.json"
```

1. Pasale a quien lee solo `lectura.md`. No le cuentes que hay defectos sembrados ni cuántos. `answers.json` y la clave quedan afuera.
2. Repetí con otra persona o agente y otro `--seed`. El orden y los nombres cambian.
3. `score` devuelve recuentos con su total. `missed` es un defecto que pasó y `falseAlarm`, una pieza sana que se frenó. Una objeción que no señala el tramo que falla cuenta como `missed`. Si falta una respuesta no hay resultado.

`t01`, `t04` y `t07` son los borradores B, C y A de la [tarea 206](https://github.com/guidomodarelli/slate/issues/206). `t02`, `t03`, `t05` y `t06` los alteran. `t17` es A dentro de un encargo que pide inteligencia artificial. `t08` y `t09` son el ejercicio de los cinco mensajes y su paráfrasis. `t15` y `t16` salen del [piloto](https://github.com/guidomodarelli/slate/issues/156). `t12` y `t14` son de otras cuentas. Nadie los grabó ni los aprobó.
