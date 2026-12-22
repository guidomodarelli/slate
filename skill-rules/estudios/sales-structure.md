# Estructura de un guion de venta

Se lee cuando la `intencion` del guion es `vender`, antes de escribirlo (lo manda la última regla de `skill-rules/preproduccion.md`). Vender es una intención, no un formato: el guion no necesita una historia. Las reglas de storytelling («pero / por eso», entrar por el problema) valen solo si el formato es `historia`, o un `caso` contado como relato. Todo lo demás de `ganchos-desarrollo-cierre-y-camara.md` (gancho, cámara, tomas, ritmo) sigue valiendo; esto reemplaza solo el desarrollo y el cierre.

## Las partes, en orden
1. **Gancho:** el dolor o el resultado de quien mira, no el producto ni la marca («si abrís con el producto, se lee como anuncio»). Lleva en el primer cuadro algo concreto: el producto en la mano, el documento, el antes y el después.
2. **Qué es:** una línea, apenas pasa el gancho. Quien mira tiene que saber de qué se trata sin conocer la marca.
3. **Para quién:** una línea que deja entrar al que sí es y que el resto lo entienda igual. Va como situación («si cada mes perdés un día armando esto»), no como «Si sos [profesión]…».
4. **Por qué elegirlo:** una sola razón fuerte, con su prueba a la vista (la pantalla, el objeto, el resultado real). Si hay más de una razón, elegí la que importa más a quien mira; las otras sobran.
5. **Oferta, solo si hay:** precio, plazo, condición, qué incluye. Va como dato, sin adjetivos.
6. **Una acción clara** después de la prueba. Usá el pedido del guion. La repetición hablada sale solo si tiene un motivo editorial concreto. Ver la regla del 20/12/2026 en `../preproduccion.md`.

**Para quién no es, opcional.** Una línea que dice qué exige el servicio o a quién no le sirve («Si no podés revisar lo que sale, esto no es para vos»). Va después del por qué o en el texto de la publicación. Sale de una condición real que dio la persona. No se usa para presionar ni para simular que hay pocos lugares.

**Se pueden saltear:** «para quién» cuando el gancho ya lo dice; «qué es» cuando el gancho ya lo nombra; la oferta cuando no hay una (no se inventa una para tener algo que cerrar). **No se saltean:** el gancho, el por qué (con su prueba) y el pedido. Largo: el que elija la persona, o libre, con el rango de `skill-rules/preproduccion.md` (21/12/2026: ningún dato respalda un tope para vender; [investigación con fuentes](content-limits/index.html)). Los 20 a 40 s son solo para los anuncios de Multitas (`profiles/multitas.md`). Ese rango sale de las skills originales del kit (`anuncios-ecommerce`: 15 a 35 s, ideal 20 a 30; `ugly-ads`: 25 a 35 s): es experiencia de editores, no una medición. Tampoco hay un largo ideal comprobado: Meta dice que en el feed rinden mejor los de menos de 15 s sin publicar el estudio, y en 421 anuncios medidos por Biddy los de 46 a 60 s tuvieron algo más de clics. Cada parte lleva las líneas que necesita para entenderse. Si una frase no suma información nueva, sacala.

## Cómo cambia según el formato (`forma`)
- `comparacion`: dos opciones lado a lado, con el mismo criterio para las dos (precio, tiempo, qué incluye). Orden: gancho con el contraste, criterio, el veredicto y para quién conviene cada una (también la que no vendés, si es honesto). Cada dato de la comparación lleva su fecha (ver abajo). No se denigra a una marca.
- `objecion`: el gancho es la duda tal como la dice el cliente («¿no es más caro que hacerlo yo?»). Después, la respuesta con su prueba; «qué es» y «para quién» entran en la respuesta, no antes.
- `demo`: se muestra usándolo, en pantalla o en mano. El gancho es el resultado ya hecho; la prueba es la propia demostración y alcanza como «por qué». Si no se ve funcionar, no es demo.
- `oferta`: el dato va primero (qué, cuánto, hasta cuándo, si lo hay) y el por qué lo justifica. Es el único formato donde la oferta es obligatoria, y solo con los datos reales de abajo.
- `caso`: un resultado real de un cliente real, con su prueba, y recién ahí el qué y el pedido. Lo central es el resultado y su prueba; si lo central pasa a ser el conflicto y el giro, el formato es `historia`.

## Producto o servicio profesional
- **Producto** (se compra y se usa solo): el cómo es la propia demostración; mostrarlo usándose es parte de vender. Sí van precio, envío, stock o plazo si son reales.
- **Servicio profesional** (el de Guido): lo que hay que mostrar es el resultado, el problema que resuelve y la prueba de que sabe, no la tarjeta de presentación. Acá vale la regla de Heras de `ganchos-desarrollo-cierre-y-camara.md`: se cuenta el **por qué** y el **método completo** queda para la conversación, porque regalar el paso a paso entero vende menos. Eso no es esconder lo práctico de contratarlo: qué incluye, cuánto o cómo se cotiza, en cuánto tiempo y cuál es el siguiente paso sí se dicen, si la persona los dio. Lo que queda para el mensaje privado es el diagnóstico de su caso.
- Un servicio vive de la confianza: la prueba es su experiencia real y verificable (su ficha), con confidencialidad mostrada (nada de datos de clientes sin desenfocar). El pedido es casi siempre `mensaje` o `comenta`.

## Datos reales que se piden antes de escribir
Si falta uno que el guion necesita, se pregunta o se deja vacío con la nota en `falta`; nunca se completa con algo plausible.
- Qué se vende, para quién y cuál es el único pedido.
- Precio y cómo se paga (cuotas, moneda), si va en el video.
- Plazo o disponibilidad: stock, cupos, tiempo de entrega o de trabajo.
- Condiciones: qué incluye, qué no, garantía, devolución, hasta cuándo vale.
- Prueba: un resultado, un documento, una captura o un cliente que autorizó que se muestre.
- **Fecha de los precios** en una comparación (y de dónde salen): un precio sin fecha envejece solo. Se dice en pantalla («precios de [MES AÑO]»).

**Nunca se inventa:** urgencia («últimas unidades», «solo hoy»), descuentos, testimonios, cifras de resultados, reseñas ni cantidades de clientes. Sin dato real, esa parte no se escribe.

## Ejemplos de `guion.json`
Los datos entre corchetes son de ejemplo: se reemplazan por los reales o la parte se saca. Cumplen el contrato (`intencion`, `forma`, `pedido`, `cierre` que cumple el pedido).

Producto, `demo`:
```json
{
  "titulo": "Ejemplo: el cargador portátil",
  "idea": "EJEMPLO: producto de muestra para mostrar la estructura; no es un producto real.",
  "intencion": "vender",
  "forma": "demo",
  "pedido": {"tipo": "enlace"},
  "segundos": 25,
  "gancho": {"dice": "Tu celu al 5 % y todavía te queda media jornada en la calle.", "tomas": [{"dice": "Tu celu al 5 % y todavía te queda media jornada en la calle.", "plano": "detalle", "movimiento": "fija", "gesto": "muestra_objeto", "accion": "muestra el cargador en la mano"}]},
  "lineas": [
    "Es un cargador portátil que entra en el bolsillo.",
    "Lo uso con el celu en la mano, sin cables sueltos: [DEMOSTRACIÓN REAL].",
    "Sirve si salís todo el día y el celu es tu herramienta de trabajo.",
    "Carga [N] veces el celu: [DATO DE LA FICHA DEL FABRICANTE].",
    "Sale [PRECIO], con [CONDICIONES DE ENVÍO], precio válido hasta [FECHA]."
  ],
  "cierre": {"texto": "Entrá al link y mirá si hay stock en tu color.", "tomas": [{"plano": "medio", "movimiento": "fija", "accion": "señala el link"}]}
}
```

Servicio profesional, `objecion`:
```json
{
  "titulo": "Ejemplo: no es más caro que hacerlo yo",
  "idea": "EJEMPLO: servicio de muestra para mostrar la estructura; no es la oferta real de nadie.",
  "intencion": "vender",
  "forma": "objecion",
  "pedido": {"tipo": "mensaje", "palabra": "CASO"},
  "segundos": 35,
  "gancho": {"dice": "«¿Para qué pagar si puedo hacerlo yo con la IA?»", "tomas": [{"dice": "«¿Para qué pagar si puedo hacerlo yo con la IA?»", "plano": "medio", "movimiento": "fija", "postura": "sentado"}]},
  "lineas": [
    "Es una buena pregunta, y a veces podés.",
    "Pero lo difícil es que el resultado sirva en tu caso.",
    "Mirá este informe de [CASO REAL AUTORIZADO]: [RESULTADO REAL].",
    "Lo que armo con cada persona es [QUÉ INCLUYE EL SERVICIO], en [PLAZO REAL].",
    "El valor es [PRECIO O CÓMO SE COTIZA]; tu caso lo vemos juntos."
  ],
  "cierre": {"texto": "Escribime por privado «CASO» y lo vemos.", "tomas": [{"plano": "primer_plano", "movimiento": "fija"}]}
}
```
