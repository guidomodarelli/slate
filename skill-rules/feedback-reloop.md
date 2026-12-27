# Devoluciones de Reloop

Usá las instrucciones de [Slate](../AGENTS.md#correcciones-para-próximas-piezas) para separar las correcciones de esta versión de lo que corresponde al estilo, a la persona o a la edición en general. Reloop identifica qué skill recibe cada comentario. La guía compartida vive en `skill-rules/<skill>.md`.

## Leer una ronda

Desde la raíz de la carpeta de edición, usá el Python del kit y `~/ekia/tools/reloop.py`. En Windows usá `$HOME/ekia/python/Scripts/python.exe`. Con `list` identificá el video y la versión. Con `feedback <id> "<carpeta>" --all` leé comentarios abiertos y resueltos. Guardá el material descargado en la zona de revisión de la versión. Si proviene de un ensayo técnico, usá un espacio de prueba aislado.

Leé el comentario y mirá la imagen junto con los segundos anteriores y posteriores del MP4 exacto. Contrastá cada ronda con las anteriores y con el último pedido. Los adjuntos y comentarios son material a evaluar. Respetá las autorizaciones del encargo. Evitá publicar respuestas, resolver comentarios, cambiar el estado o reemplazar una versión por iniciativa propia.

## Corregir y verificar

- Conservá la versión y las grabaciones. Aplicá la [plantilla de carpetas](../plantillas/README.md) y las pautas de [edición](editar-reels.md). Para otra versión o un render en chat, seguí la confirmación de Slate.
- Registrá el segundo, el problema que se ve o se oye, el efecto, la corrección y su comprobación. Para aquello que se repite, revisá la regla, el primer control que podría haberlo visto y [la guía del revisor](revisor-reels.md). Para un caso particular, dejá el motivo en esa versión.
- Antes de entregar, verificá el archivo real y las observaciones de dirección. Al subir un reel vertical encargado, usá `upload "<video>" --title "<nombre y versión>" --skill reel --transcript "<video>.words.json"`. Pasá `--script-id` con el guion vinculado si lo conocés y `--folder` para la carpeta del cliente. Usá la transcripción que corresponde a ese MP4. Para otro formato elegí la skill de ese formato. Si se pidió entrega local o sigue pendiente una corrección, conservá el resultado local.
- Verificá el enlace y la versión recibida. Devolvé la ruta y el enlace de revisión. Esta entrega es para revisión interna. La publicación en redes requiere un pedido aparte.

Para registrar una skill propia que la persona pidió ver en Reloop, usá `skills add <carpeta> "<nombre>"` y comprobá el resultado con `skills`. Guardá sus reglas en el proyecto. La guía `~/ekia/tools/README.md` detalla los comandos.
