# Kinético (copia de zache.fs)

**En una línea:** textos grandes apilados que entran con movimiento, la palabra clave en amarillo con brillo, clima oscuro y escenas gráficas.
**Para:** reels verticales 1080×1920 a cámara.
**Referencia:** https://www.instagram.com/p/DehkOI3qX6d/ (zache.fs)

## Cómo se ve
- **Tipografías:** grotesca negrita apretada (Arial Bold) para lo que se dice, serif fina (Times) para los conectores y mayúscula pesada (Arial Black) amarilla o roja para la palabra fuerte, a veces detrás de la cabeza.
- **Textos:** frases de 2 a 4 palabras apiladas, grandes, alternando de lado a la altura del pecho, en vez de subtítulos chicos palabra por palabra. Las palabras entran deslizándose con desenfoque de movimiento y un leve giro; lo anterior se achica.
- **Transiciones:** destello amarillo-naranja con pinceladas en los cortes, zoom con desenfoque entre «ángulos» del mismo plano y pixelado.
- **Escenas gráficas:** ventana con recuadros que siguen los ojos al presentarse, celular (con un recorrido de perfil y reel: `ProfileFlowScreen`), tarjetas con etiquetas sobre un mapa con línea roja, pantalla oscura «analizando» con texto que corre (`AnalysisScene`), carpeta a la que le caen documentos, «level up» con barra de experiencia (`LevelUpBurst`) y botón «Seguir» con manito (`FollowTap`).
- **Gráficos en pixel art** (`overlays.py`, `pixel_robot.py`, `pixel_assets.py`): robotito que saluda (`RobotWave`), enseña con un puntero (`RobotTeach`) o cruza corriendo (`RobotRun`), con vestuario de traje, de profesor o de fechas (Navidad, San Valentín, Pascua: `outfit=`), cronómetro (`StopwatchSpin`), «level up» por bloques y manito pixel. Los PNG para reusar están en `assets/` (catálogo en `assets/README.md`).
- **Color y sonido:** imagen más oscura con viñeta y grano suave; efectos suaves (whoosh, golpe grave, click) y volumen normalizado a −14 LUFS.

## Cómo se aplica
- Con el motor de esta carpeta y un plan por reel: un `reel_plan.py` en la carpeta del proyecto. El ejemplo completo es `3 Editados/EXEN6302/reel_plan.py`: copialo a la carpeta del proyecto nuevo y cambiá el video, las palabras, los encuadres, las escenas y los textos.
- `python reel_plan.py cuadros 1.5 8.2` saca cuadros sueltos para revisar el diseño (en `frames_v<VERSION>/`); sin argumentos renderiza el reel (unos 3 minutos para 37 s). Cada corrección sube `VERSION` en el plan: nunca se pisa la versión anterior.
- El render dibuja los cuadros en varios procesos a la vez (hasta 6; `KINETIC_WORKERS=1` para uno solo) y deja al lado del reel su `<reel>.layout.json`: dónde quedó cada palabra, cada gráfico y la cara en cada cuadro. El verificador lo usa para controlar las zonas de Instagram, los textos encimados y la cara.
- El render deja al lado del reel su `<reel>.cuts.json` (si el video de entrada tiene el suyo: `<video>.cuts.json`, o `<video>.cortes.json` en proyectos anteriores), con las rutas escritas con «/». Lo usa el verificador. Si el video de entrada no tiene lista, el reel sale sin ella y el hook bloquea la subida: guardala antes de renderizar.
- Pruebas del motor: `python styles/kinetic/tests/test_kinetic_style.py`.
- La primera prueba de este estilo, más simple (frases apiladas sin escenas ni transiciones), es `3 Editados/EXEN6302/estilo_referencia.py`.

## Antes de usarlo con otra grabación
- **Dónde está la cara en el crudo:** los encuadres llevan ese punto al lugar pedido. Por defecto es (650, 650), la cara de EXEN6302; con otra grabación, armá los encuadres con `Shot = face_framing((x, y))` (por ejemplo, el centro de los ojos de `EYE_TRACKING_START`) y revisá con `cuadros`.
- El texto «detrás de la cabeza» funciona con paredes lisas y poco saturadas (gris, blanco). Si la pared tiene color, el render avisa antes de dibujar (cuando más del 25 % de los costados parece persona): mirá los cuadros y, si se pierde, poné ese texto adelante.
- Una grabación que no es vertical se agranda y se recorta al centro (no se estira).
- Las fuentes (Arial Bold, Arial Black, Times, Segoe UI, Consolas y Segoe UI Emoji) se buscan en Windows, Mac y Linux (`fonts.py`, o en la carpeta de `KINETIC_FONTS_DIR`); si falta una, el error dice cuál. En Mac y Linux no se probó un reel entero: Segoe UI y los emojis a color se reemplazan por Arial y Apple Color Emoji, mirá los cuadros la primera vez.

## Reglas del estilo
(Lo que se aprende del feedback de los videos con este estilo, con la fecha. Si alguna choca con lo de arriba, gana la regla.)
- 2026-11-25 · Copiar la referencia «al máximo» (v4 de EXEN6302): tipografías, transiciones, escenas gráficas y sonidos de la referencia, con el motor de esta carpeta.
- 2026-11-25 · Nunca separar palabras con huecos grandes: las líneas van con el espacio normal; si una línea tiene que llenar el ancho, se agranda la letra (en el motor ya no existe la opción de abrir líneas a lo ancho, y una prueba lo controla).
- 2026-11-26 · **No usar la cara de la persona en elementos gráficos** (papeles, documentos, miniaturas sueltas): en la carpeta caen documentos genéricos (DOC, PDF, XLS) que «se importan», no tarjetas con su cara. Su video va en tarjetas grandes, en el celular o a pantalla completa.
- 2026-11-26 · **No repetir una escena gráfica en el mismo video:** si ya hubo mapa, la segunda vez va otra cosa y tiene que pasar algo (por ejemplo, la pantalla «analizando» con texto que corre y una línea que escanea).
- 2026-11-26 · **Cuando dice «esta cuenta» o habla de su perfil:** en el celular se busca su usuario, se entra al perfil, se toca su reel y el video sigue adentro como reel; al final la cámara entra en la pantalla y sigue a pantalla completa. Títulos arriba del celular en negro con resaltador amarillo (sobre fondo claro el amarillo con brillo no se lee).
- 2026-11-26 · **El «seguime» es un botón azul «Seguir» con su usuario arriba,** que una manito toca y pasa a «Siguiendo»; no una palabra amarilla.
- 2026-11-26 · **«Siguiente nivel» / subir de nivel:** barra de experiencia que se llena y estalla en «LEVEL UP!» con estrellas, arriba de la cabeza (fuera de la zona donde Instagram pone sus botones).
- 2026-11-26 · **Los gráficos van en pixel art** (robotito, manitos, cronómetro, «level up»), con contorno oscuro y creciendo de a píxeles enteros para que no se deformen. Lo que imita a Instagram (perfil, botón «Seguir») queda como en la app.
- 2026-11-26 · **El perfil del celular es el real** (`assets/<persona>/instagram/profile.json` con `load_instagram_profile`), en modo oscuro como lo ve Guido, y la grilla solo con sus publicaciones reales más el reel que se publica.
- 2026-11-26 · **El «level up» empieza en la primera palabra de la frase** («llevar»), no en «siguiente nivel»: la barra sube un bloque por palabra con un «+XP» y estalla en «nivel». Así dura más de un segundo y se entiende.
- 2026-11-26 · **El robotito nunca señala a la cámara.** Para marcar algo, de profe y al costado, toca las palabras con un puntero de maestro (`RobotTeach`); la palabra que toca va un poco más grande.
- 2026-11-26 · **«Más productivo» / rapidez:** el robotito cruza corriendo de izquierda a derecha (piernitas, polvo y rayitas de velocidad) por una franja libre, antes de que entren las palabras de abajo.
- 2026-11-26 · **«Menos tiempo»:** un solo cronómetro pixel con la aguja cada vez más rápida, al costado de la cabeza. Dos relojes comparados no se llegan a leer en el segundo que dura la frase.
- 2026-11-26 · **Nada debajo de lo que pone Instagram** (pedido de Guido): ni la barra de arriba, ni la columna de íconos de la derecha (me gusta, comentar, compartir, guardar, audio), ni la descripción de abajo, y con aire en los cuatro bordes. Todo texto y gráfico va adentro de `safe_area()` (`verification/instagram_zones.py`; en 1080×1920, de x 65 a 853 y de y 270 a 1500, y arriba de los íconos —hasta y 1040— se llega hasta x 1015). En el plan, las posiciones salen de `safe_layout.py` (`SAFE_LEFT`, `SAFE_BOTTOM`…, `pin(bloque, left=…, bottom=…)`) y `keep_inside(TEXT_BLOCKS)` corre lo que quede adentro de una zona y avisa lo que no entra. En la v7 de EXEN6302, 33 de sus 38 textos y gráficos tocaban una zona.
- 2026-11-26 · **Lo que va detrás de la cabeza se tiene que leer** (Guido, con la v8: «El no importa no se ve nunca. Eso también quiero que lo evites. O sea, si vos ves que la palabra nunca se va a ver, bueno, podés comer un poco de margen»). Antes de dibujar, el motor mide con la máscara de la persona qué parte de cada palabra de detrás se ve (`legibility.py`): se lee si se ve al menos el 75 % de su tinta durante 0,5 s seguidos (con 81–82 % se tapa una letra de «POTENCIAR» y se lee; con 69–71 %, dos letras o media palabra, y cuesta). Si no se lee nunca, lo sube lo justo para que se lea al menos la mitad del tiempo, comiendo margen hasta 140 px dentro de la barra de arriba de Instagram (`TOP_BAR_TRADEOFF_MAX_PX`); si ni así, lo pasa adelante de la persona. El layout lo marca (`visible`, `margin_tradeoff`) y el verificador avisa en «Legible» si igual quedó tapado.
- 2026-11-26 · **Las manitos tienen los cuatro dedos bien separados** (índice, tres doblados con su rayita y el pulgar): la anterior parecía que le faltaba uno. Una prueba lo controla.
