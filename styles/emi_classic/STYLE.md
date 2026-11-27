# Emi clásico (el del kit)

**En una línea:** gancho arriba en dos líneas con la palabra clave sobre una línea de color, y subtítulos palabra por palabra abajo, en Poppins.
**Para:** reels verticales 1080×1920 a cámara.
**Referencia:** el criterio de Emi Pioli (skill `editar-reels`).

## Cómo se ve
- **Tipografía:** Poppins Medium blanca en todo el video; una sola palabra clave en Poppins Bold; tracking −50; nunca cursiva.
- **Gancho:** arriba (y≈330), en 2 líneas, tamaño ~64, con una línea roja (algo malo) o verde (algo bueno) detrás de la palabra clave.
- **Subtítulos:** abajo (y≈1398), palabra por palabra, centrados, Poppins Medium ~78, sin caja.
- El detalle completo está en la skill `editar-reels` («1. Estética»).

## Cómo se aplica
- Con `reel.py` del kit y sus valores de siempre: seguí la skill `editar-reels` tal cual.
- El crudo se corta antes con `cutting/cut.py` (ver «Cortar el crudo» en el CLAUDE.md): en el config de `reel.py`, `input` es `<crudo>_cut.mp4` y `words` es `<crudo>_cut.words.json`, así `reel.py` no vuelve a transcribir.
- `reel.py` no deja la lista de cortes al lado del reel: después de renderizar, `cutting/attach_cuts.py "<reel.mp4>" --corte "<crudo>_cut.mp4"` la deja como `<reel>.cuts.json`, con las rutas reescritas (si el reel no dura lo mismo que el corte, avisa y no escribe nada). Sin esa lista, el verificador da error y el hook bloquea la subida.
- Para una variante (por ejemplo, con caja blanca porque el fondo es claro), guardala como un estilo nuevo con su `reel_config.json`, en vez de cambiar este.

## Reglas del estilo
(Lo que se aprende del feedback de los videos con este estilo, con la fecha. Si alguna choca con lo de arriba, gana la regla.)
