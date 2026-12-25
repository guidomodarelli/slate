# Estructura de un guion de venta

Aplicá esta guía al vender, junto con los [criterios por intención](../preproduccion.md#criterios-por-intención). Elegí la estructura según el formato y la oferta. Si hay un relato, podés abrir con el problema o con la consecuencia y reconstruir el camino.

## Las partes, en orden
1. **Gancho.** Abrí con algo que el público reconozca de inmediato, como un problema, un resultado o un detalle que despierte una pregunta. Mostrá una situación concreta en el primer cuadro. Evitá arrancar con la marca sola.
2. **Qué es:** una línea, apenas pasa el gancho. Quien mira tiene que saber de qué se trata sin conocer la marca.
3. **Para quién:** una línea que deja entrar al que sí es y que el resto lo entienda igual. Va como situación («si cada mes perdés un día armando esto»), no como «Si sos [profesión]…».
4. **Por qué elegirlo.** Mostrá una razón fuerte con una prueba visible. Si el gancho promete un paso, enseñalo antes del pedido. Si ofrece un beneficio, demostrá qué cambia y en qué condiciones.
5. **Oferta, solo si hay:** precio, plazo, condición, qué incluye. Va como dato, sin adjetivos.
6. **Una acción clara** después de la prueba. Usá el pedido del guion. La repetición hablada sale solo si tiene un motivo editorial concreto. Ver la regla del 20/12/2026 en `../preproduccion.md`.

**Para quién no es, opcional.** Una línea que dice qué exige el servicio o a quién no le sirve («Si no podés revisar lo que sale, esto no es para vos»). Va después del por qué o en el texto de la publicación. Sale de una condición real que dio la persona. No se usa para presionar ni para simular que hay pocos lugares.

**Se pueden saltear:** «para quién» cuando el gancho ya lo dice; «qué es» cuando el gancho ya lo nombra; la oferta cuando no hay una (no se inventa una para tener algo que cerrar). **No se saltean:** el gancho, el por qué (con su prueba) y el pedido. Largo: el que elija la persona, o libre, con el rango de `skill-rules/preproduccion.md` (21/12/2026: ningún dato respalda un tope para vender; [investigación con fuentes](content-limits/index.html)). Respetá el rango particular del perfil cuando corresponda. El rango de los [anuncios de Multitas](../../profiles/multitas.md) sale de las skills originales del kit (`anuncios-ecommerce`: 15 a 35 s, ideal 20 a 30; `ugly-ads`: 25 a 35 s): es experiencia de editores, no una medición. Tampoco hay un largo ideal comprobado: Meta dice que en el feed rinden mejor los de menos de 15 s sin publicar el estudio, y en 421 anuncios medidos por Biddy los de 46 a 60 s tuvieron algo más de clics. Cada parte lleva las líneas que necesita para entenderse. Si una frase no suma información nueva, sacala.

## Cómo cambia según el formato (`forma`)
- `comparacion`: dos opciones lado a lado, con el mismo criterio para las dos (precio, tiempo, qué incluye). Orden: gancho con el contraste, criterio, el veredicto y para quién conviene cada una (también la que no vendés, si es honesto). Cada dato de la comparación lleva su fecha (ver abajo). No se denigra a una marca.
- `objecion`: el gancho es la duda tal como la dice el cliente («¿no es más caro que hacerlo yo?»). Después, la respuesta con su prueba; «qué es» y «para quién» entran en la respuesta, no antes.
- `demo`: mostrá el producto en uso. Podés adelantar el resultado o partir de una pregunta que la demostración responda. Si no se ve funcionar, no es demo.
- `oferta`: el dato va primero (qué, cuánto, hasta cuándo, si lo hay) y el por qué lo justifica. Es el único formato donde la oferta es obligatoria, y solo con los datos reales de abajo.
- `caso`: un resultado real de un cliente real, con su prueba, y recién ahí el qué y el pedido. Lo central es el resultado y su prueba; si lo central pasa a ser el conflicto y el giro, el formato es `historia`.

## Producto o servicio profesional
- **Producto** (se compra y se usa solo): el cómo es la propia demostración; mostrarlo usándose es parte de vender. Sí van precio, envío, stock o plazo si son reales.
- **Servicio profesional.** Mostrá un paso útil y comprobable que ayude a entender cómo empezar. Reservá el diagnóstico y la implementación a medida para la conversación. Aclará qué incluye el servicio, cuánto cuesta o cómo se cotiza, los plazos y el próximo paso cuando tengas esos datos.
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
