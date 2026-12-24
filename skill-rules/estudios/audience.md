# Público, guion y resultados

Este control sirve para cualquier persona, rubro, estilo e idioma. La revisión automática de vocabulario admite un diccionario por público. Las señales de redacción son heurísticas en español. Revisá el sentido escuchando la voz y leyendo el contexto. El diagnóstico no predice retención, ventas ni veracidad.

## Antes de escribir

Mirá primero qué enseñan los reels publicados con `preproduction.py learnings`. Con pocos reels medidos, la comparación todavía no dice nada.

1. Elegí una persona que mira, una intención y una situación que esa persona nombraría. Separá al comprador del profesional, al usuario del decisor y a quien pide un servicio de quien compra un producto. Hacé guiones distintos cuando cambien el problema o el pedido.
2. Usá la ficha, la voz, el pedido y las pruebas disponibles. Identificá qué le cuesta el problema, qué teme, qué probó, qué objeción tendría, qué cambia, cómo lo vas a mostrar y cuál es el próximo paso. Señalá las hipótesis. Si falta un dato, omitilo o proponé una demostración posible. Nunca inventes clientes, ahorros, resultados ni experiencias.
3. Para vender, traducí cada función a un beneficio y una situación concreta. Para enseñar, abrí con una duda y entregá la respuesta. Para inspirar o entretener, usá la tensión del relato y su resolución. No fuerces dolor, oferta ni pedido comercial donde no corresponde.
4. Usá las palabras de quien mira, también en las placas. Reemplazá jerga por una acción observable. Si el término hace falta, explicalo antes y nombralo después. Un tecnicismo puede ser apropiado para especialistas. Conservá los términos de citas y subtítulos fieles a la voz.

## Antes de grabar

- Contrastá cada apertura con el guion entero. Identificá qué sabe quien mira, qué va a querer descubrir y en qué frase o imagen recibe la respuesta. Verificá que la primera línea del cuerpo se entienda después de cualquiera de los tres ganchos. Usá [el método de selección y adaptación](hook-patterns.md#cómo-se-usa-al-ofrecer-ganchos). Para comparar, conservá cuerpo, oferta y cierre. Si cambia el relato, tratá la pieza como otra hipótesis.
- En cada frase anotá qué información nueva aparece, qué duda deja o responde y qué se ve. Si se repite sin un propósito, sacala. Reseñá en `para_grabar` el ángulo, la prueba que se necesita y cómo mostrarla. No proyectes datos privados.
- Para un anuncio corto se puede ensayar identificación en la apertura, curiosidad, consecuencia, demostración, beneficio, prueba y acción. Ajustá el orden según el caso. No fijes cortes por cronómetro. Una sola invitación después del valor suele alcanzar.
- En el JSON local de `preproduction.py save` usá `profile` para tomar la ficha o `audience` para reemplazar el público de esa pieza. Seguí la [revisión por apertura](../preproduccion.md#cómo-guardarlo-en-reloop) también al agregar un gancho. El chequeo estructural `check_script` solo cubre parte de esa revisión. Corregí o justificá cada aviso antes de grabar. Los tiempos son estimados y `intencion` decide si se evalúa la venta.
- Contestá cinco preguntas con una frase del guion o un plano concreto. ¿Se reconoce? ¿Hay una razón para seguir mirando? ¿Qué cambia o aprende? ¿Qué puede comprobar? ¿Queda claro qué hacer, cuando hay pedido? Reescribí las partes débiles y volvé a comprobar. No conviertas dudas de criterio en bloqueos automáticos.

## Antes de renderizar y entregar

- En la ficha privada usá `preferences.audience`. Para otra audiencia dejá `audience.json` junto a `project.txt` con el objeto que la reemplaza. Un objeto vacío excluye los criterios específicos. En el director revisá `narrative.json` en la carpeta de trabajo y la sección `direction.narrative` del informe. Los segundos salen del corte. Si ya se grabó, sugerí una toma complementaria cuando haga falta. No alteres la voz ni ocultes condiciones.
- Probá cada símbolo con la pregunta «¿Qué va a entender quien lo vea sin escuchar la explicación?». Preferí la acción que reconoce esa persona. Reservá los símbolos técnicos para el público y el sentido que los justifican. Mostrá un resultado confirmado solo si la frase lo afirma. Usá una imagen neutra ante una pregunta o una condición.
- La identidad `pixel` es opcional en perfiles kinéticos verticales. Reservá el dibujo para una idea difícil de ver. Una captura real autorizada tiene prioridad para demostrar. Mantené una sola jerarquía de texto. Acentuá cambios de idea, dejá respirar las reacciones y revisá que el sonido acompañe al gesto sin ráfagas. Conservá los controles técnicos y revisá las excepciones justificadas.
- Revisá al finalizar la transcripción y las placas. El linter de Slate vuelve a medir el guion hablado en el MP4 kinético con el público declarado. La evidencia semántica indica dónde revisar, nunca que el resultado esté probado.

## Después de publicar

En Resultados de Reloop registrá por video las mediciones que comparta la persona. Usá la misma campaña, audiencia, fechas, canal y definición de conversión. Contrastá variantes donde cambie una sola cosa. Dejá en blanco lo desconocido y conservá el cero medido. Compará costos en la misma moneda. Para vender priorizá clientes y costo por cliente. Para alcance o educación mirá la retención inicial, la curva, el tiempo medio, la finalización y los compartidos. Revisá el segundo de la caída con su frase y su escena, formulá una hipótesis y probá una variante. Ni las diferencias ni una muestra chica prueban causalidad. No cambies perfiles, publiques en redes ni declares un ganador por tu cuenta.
