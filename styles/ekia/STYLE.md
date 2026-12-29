# EKIA (el del kit)

**En una línea:** gancho de dos líneas con la palabra clave sobre una línea de color y subtítulos por sentido cerca del centro, en Poppins.
**Para:** reels verticales 1080×1920 y videos horizontales 1920×1080.
**Referencia:** la skill `editar-reels`.

## Cómo se ve
- **Tipografía:** Poppins Medium blanca en todo el video; una sola palabra clave en Poppins Bold; tracking −50; nunca cursiva.
- **Gancho:** en la [franja de lectura](../../skill-rules/editar-reels.md#tipografía-y-foco-selectivo), en 2 líneas, tamaño ~64, con una línea roja (algo malo) o verde (algo bueno) detrás de la palabra clave.
- **Subtítulos:** estables en la misma franja, cerca del gesto y sin taparlo, Poppins Medium ~78, sin caja.
- El detalle completo está en la skill `editar-reels` («1. Estética»).

## Cómo se aplica

### Desde las grabaciones

Para una edición completa seguí el [recorrido del pedido](../../AGENTS.md#cómo-encarar-un-pedido-de-edición). Por defecto, ejecutá `~/ekia/tools/auto_edit.py` con el Python del kit. El director usa este estilo en un proyecto sin perfil ni estilo indicado. Para pedirlo expresamente, agregá `--style ekia`. Las tomas de voz se transcriben y se cortan en el mismo recorrido. Elegí solo recursos autorizados según el perfil y las indicaciones del proyecto. La opción de gráficos `auto` puede sumar una plantilla 3D si ayuda a explicar la frase y el equipo la admite.

El comando ya guarda `.director.json`, `.editorial.json`, `.words.json` y `.cuts.json` junto al MP4. Conservá también la carpeta `.work/`. Revisá la versión completa y los avisos de la entrega. Cuando la persona quiera intervenir antes de exportar, usá `--draft` y retomá con `finish` al aprobar el borrador.

### Desde un corte con configuración propia

- En `reel.py` del kit, `format` es `vertical` u `horizontal`. Los números de arriba corresponden al vertical. El plan animará el texto y elegirá zooms, gráficos y sonidos sincronizados. En `editorial.style` van intensidad y separación entre acentos, en `editorial.profile` los ajustes de la persona y en `editorial.cues` las indicaciones por palabra de esta versión. Por ejemplo, `{"word_index": 4, "intent": "action", "reason": "Mostrar el paso siguiente"}` dirige la quinta palabra. Marcá `rest` para conservar una pausa sin nuevos acentos. Seguí `~/ekia/tools/editorial/plan.md`.
- Conservá `<video>.editorial.json` y `<video>.words.json`. Revisá los acentos propuestos, los avisos y el resultado en pantalla. El control de entrega vuelve a evaluar las capas, los tiempos, el dibujo, la mezcla y la exportación. En horizontal usá la revisión del propio render y del hook de subida. El comando `verification/verify_reel.py` exige el formato vertical de reel.
- El crudo se corta antes con `cutting/cut.py` (ver «Cortar el crudo» en el AGENTS.md): en el config de `reel.py`, `input` es `<crudo>_cut.mp4` y `words` es `<crudo>_cut.words.json`, así `reel.py` no vuelve a transcribir.
- `reel.py` no deja la lista de cortes al lado del reel: después de renderizar, `cutting/attach_cuts.py "<reel.mp4>" --corte "<crudo>_cut.mp4"` la deja como `<reel>.cuts.json`, con las rutas reescritas (si el reel no dura lo mismo que el corte, avisa y no escribe nada). Sin esa lista, el verificador da error y el hook bloquea la subida.
- Para una variante (por ejemplo, con caja blanca porque el fondo es claro), guardala como un estilo nuevo con su `reel_config.json`, en vez de cambiar este.

## Reglas del estilo
(Lo que se aprende del feedback de los videos con este estilo, con la fecha. Si alguna choca con lo de arriba, gana la regla.)
