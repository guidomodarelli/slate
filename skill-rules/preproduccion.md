# Reglas propias de la skill «preproduccion»

Lo que se aprendió con los guiones de esta carpeta y vale para cualquier guion hecho con la skill `preproduccion` del
kit. La skill vive en `~/.claude/skills/preproduccion`; estas reglas son de la carpeta y su fuente única es este
archivo. Si alguna choca con lo que dice la skill, gana la de acá. Lo que es de una persona va a su ficha
(`profiles/<nombre>.md`): por ejemplo, que los videos de Guido se cuentan desde su experiencia.

En «Mis reglas» de la skill instalada queda solo una línea que apunta acá. Si aparecen reglas sueltas ahí,
`python skill-rules/link_skill_rules.py` las pasa a este archivo.

## Reglas
- 2026-11-28 · **Los 3 ganchos son Trial Reels por igual** (Guido: «en realidad los 3 son trial reel, y el que mejor enganche es el que va al perfil después»). No hay un gancho «principal» que va al perfil y dos «extra» para probar: se publica un video con cada gancho en Trial Reels y el que más engancha se publica después en el perfil. En el guion, el primero va en `gancho` y los otros dos en `ganchos_extra` solo porque así los guarda Felia; al hablar de ellos decí «gancho 1, 2 y 3», nunca «principal» ni «extra». Felia ya los muestra así (G1, G2 y G3, los tres como Trial Reel). Pesa más que lo que dice la skill sobre «ganchos extra».
- 2026-11-28 · **Todo guion cierra con una pregunta final** (Guido: «preguntas abiertas que tengan relación con lo que se está hablando para dar pie a la comunidad, a la gente que me ve, a que comente, que comparta, que dé me gusta»). Es lo último que se dice, después del cierre del cuerpo, y va en el campo `cierre` del guion (no como una línea más): Felia la muestra aparte como «Pregunta final», la cuenta en la duración y la lee en «Leer mientras grabo», también en el celu. Cómo se escribe:
  - **Abierta y sobre el tema del video:** que se conteste contando algo, no con sí o no. Por ejemplo, si conociste el problema, qué otros problemas tuviste, cuál de los pasos te falta, qué te gustaría que cuente en el próximo video. Si arranca con una de sí o no («¿Te pasó?»), sumale una abierta o «contame en los comentarios».
  - **Le habla a quien mira, con vos,** como habla la persona, y lo invita a comentar («Contame en los comentarios»). De 6 a 25 palabras: una o dos frases cortas.
  - **Tres para elegir, como los ganchos** (Guido, el mismo día: «sugerir 2 o 3 preguntas finales, al igual que haces con los ganchos […] y de las 3, tener la posibilidad de seleccionar uno»): la que recomendás va en `cierre` y otras dos en `cierres_extra`, cada una desde otro ángulo (lo que le pasó a quien mira, qué otro problema tuvo, de qué quiere el próximo video). En la página, «Elegir» cambia cuál es la pregunta final; la elegida es la que se copia, se cuenta en la duración y se lee mientras graba.
  - **Distinta en cada guion:** con otras palabras cada vez, nunca la misma fórmula. Ejemplos de forma (no para copiar): «¿Y vos, cuál de estas cinco partes te falta? Contame en los comentarios», «¿Qué otro error cometiste con la IA? Te leo abajo», «¿De qué te gustaría que hable en el próximo video?».
  - **No promete nada que la persona no ofreció** (mandar una guía, un link): eso va solo si lo pidió en su idea.
  - **Entra en el largo pedido:** se cuenta con el resto del guion. Si el guion se pasa, se acorta el cuerpo, no la pregunta.
  - **Se revisa sola:** `verification/script_hook.py` frena `preproduccion.py guardar` si falta la pregunta final o no tiene «?», y `preproduccion.py` avisa si es muy corta, muy larga o de sí o no. Que tenga que ver con el tema lo cuidás vos.
