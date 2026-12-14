# Multitas

**Quién es:** la marca de un producto de Guido (antes «Redacción de Actas»). No es una persona: es la cuenta y los anuncios del producto. Lo de la ficha de Guido (su robotito, su perfil, sus palabras clave, sus reglas personales) no vale acá, salvo que se copie a esta ficha.
**Qué vende:** un kit que se descarga (un zip para usar con la IA) y redacta **descargos de actas de infracción de tránsito** de la Provincia de Buenos Aires: verifica en fuentes oficiales cada ley, artículo e inciso que cita, arma el escrito con la estructura y el formato correctos y genera el PDF. Por dentro trae reglas, ejemplos, modelos y verificaciones, pero eso no se vende: se vende el resultado.
**La promesa** (Guido, 12/12/2026): terminar cualquier descargo en mucho menos tiempo. En el caso de su amigo, un escrito que llevaba entre uno y tres días sale en alrededor de una hora, más fácil y verificado. **No se promete un tiempo fijo** (Guido, 12/12/2026: «capaz que podés tardar menos, capaz que podés tardar más»): ni en el logo ni en los textos va «1H» ni «en una hora». Se comunica «mucho más rápido» y, si hace falta un número, se cuenta como el caso de su amigo, no como garantía. Sirve igual si tenés muchos casos o pocos.
**Origen y caso real:** está basado en el trabajo de un amigo de Guido que estudia abogacía y redacta estos descargos. Guido le armó la herramienta con la misma solución que le daría a un cliente real; cuenta como cliente, solo que no le cobró porque es su amigo (Guido, 12/12/2026). Es el único caso hasta ahora, así que no se habla de más clientes ni de resultados que no estén comprobados.
**Quién aparece:** Guido, en cámara (12/12/2026). Habla él, en primera persona, desde el caso de su amigo.
**Redes y canal:** reels de Instagram como anuncios pagos (Meta Ads), publicados desde la cuenta de Guido, **@guidomodarelli.ia** (lo eligió el 12/12/2026 en lugar de una cuenta nueva del producto), que llevan a la landing page donde se compra. Si en un video aparece la cuenta, es su perfil real (`assets/guido/instagram/`). Puede sumarse TikTok. Landing: a confirmar.
**Le habla a:** quien tiene que hacer un descargo de una multa de tránsito. Lo que se vende es que **cada uno haga su propio descargo** (Guido, 12/12/2026): la persona multada lo presenta a su nombre, «por derecho propio», sin abogado (art. 46 del Decreto-Ley 8751/77: el juez la oye «personalmente o por apoderado»). También les sirve a los abogados que hacen los descargos de sus clientes. No se le vende a nadie para que cobre por redactarles descargos a otros sin matrícula: que eso esté permitido en la Provincia no se verificó.
**Estilo de siempre:** `kinetic` (el mismo que Guido).

## Cómo se cuenta
- **Primero el tiempo:** el gancho va por lo que más importa, mucho menos tiempo (de días a horas, contado como el caso de su amigo). Después, verificado (cada cita contra la fuente oficial) y el PDF listo para presentar.
- **Términos correctos:** el acta la labra el inspector; lo que se redacta es el **descargo** (o el recurso). En los textos se dice «descargo de un acta de infracción», no «hacer un acta».
- **Nada de jerga técnica de IA:** no se habla de skills, reglas ni zip. Se dice «la herramienta» o «Multitas».
- **Nada inventado:** ni porcentajes de multas anuladas, ni testimonios, ni cifras de clientes. Lo único comprobable es el caso del amigo y los tiempos que contó Guido.
- **No promete ganar:** ayuda a escribir un descargo sólido y verificado; el resultado lo decide el juzgado.
- **El pedido de un anuncio:** lleva a la landing con el botón del anuncio, no a comentar una palabra clave (Guido, 13/12/2026: «Tocar el botón»). Se dice una vez a mitad del video («el botón de abajo te lleva a Multitas»), se recuerda una vez más solo en pantalla con una flecha que baja hacia el botón del anuncio, y se repite en el cierre. **No se dibuja un botón** (Guido, 14/12/2026: «tiene que apretar el botón del anuncio, o sea, no es parte del video»): el que se toca es el que Instagram pone debajo del anuncio, así que en el video va solo la flecha (`arrow_down`) señalando hacia abajo.
- **Largo de un anuncio:** de 20 a 40 s; los primeros cuatro quedaron en 31 a 33 s (Guido, 13/12/2026: «Volver a 20 a 40 s», después de probar con 55 s).

## Lo que le gusta y lo que no
(A completar con el feedback de los primeros videos.)

## Su marca
- Nombre: **Multitas**, siempre así (en el logo va en minúscula: «multitas»).
- **Logo** (lo eligió Guido el 12/12/2026, en `assets/multitas/`): fondo amarillo con las puntas redondeadas. El nombre es «Multitas»: la M es un autito negro (el techo baja formando la V de la M y abajo, entre las ruedas, se abren las patas), seguido de «ultitas» en Baloo 2 ExtraBold negra. Al lado va el dibujo de siempre: la hoja inclinada, el reloj grande con líneas de velocidad y el check verde original (el círculo con el tilde blanco). Todo lleva una sombra corrida en amarillo oscuro (`#C98F00`). Es 2D plano con contorno oscuro.
  - Descartados: «1H» o cualquier tiempo (promete un tiempo fijo); cualquier texto en la hoja o en el logo, como «ACTA», «DESCARGO» o «descargos de tránsito»; el fondo blanco; el sello en lugar del check.
  - Versiones: `logo_icon` (cuadrado, el nombre inclinado 6° y sin rayitas), `logo_profile` (el mismo, con el dibujo achicado para que entre entero en el círculo de la foto de perfil de Instagram) y `logo_horizontal` (el nombre recto con rayitas de velocidad delante del auto, para la landing). Hoy no hay versión para fondo oscuro.
  - Se regeneran con `~/ekia/python/bin/python assets/multitas/build_logos.py`, que usa `source/drawing.svg` (el dibujo) y `fonts/Baloo2.ttf` (licencia libre OFL, en `fonts/OFL.txt`).
- **Colores:** el fondo de los logos es amarillo y las letras negras.
  - amarillo señal `#FFC629`, el de los carteles de tránsito; también es el amarillo del remate del `kinetic`;
  - negro asfalto `#141414`, para el fondo y los contornos;
  - verde tilde `#22C55E`, solo para «verificado» o «listo»;
  - blanco `#FFFFFF`, para la hoja y el texto.
  El rojo del `kinetic` queda para la multa o el problema; el verde, para la solución.
- **Tipografías:** en el logo, Baloo 2 ExtraBold. En los videos, las del `kinetic` (Arial Black para las palabras fuertes y Arial Bold para el resto).
- El robotito es la mascota de Guido: no va en los anuncios de Multitas salvo que él lo pida.

## Reglas aprendidas
(Lo que se aprende del feedback de sus videos, con la fecha. Lo que es de un estilo va a la ficha de ese estilo.)
