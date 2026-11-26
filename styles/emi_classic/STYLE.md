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
- `reel.py` no deja la lista de cortes: copiá el `<corte>.cuts.json` del corte al lado del reel como `<reel>.cuts.json` (forma en «Verificar siempre» del CLAUDE.md; en proyectos anteriores se llama `.cortes.json` y se sigue aceptando). Sin esa lista, el verificador da error y el hook bloquea la subida.
- Para una variante (por ejemplo, con caja blanca porque el fondo es claro), guardala como un estilo nuevo con su `reel_config.json`, en vez de cambiar este.

## Reglas del estilo
(Lo que se aprende del feedback de los videos con este estilo, con la fecha. Si alguna choca con lo de arriba, gana la regla.)
