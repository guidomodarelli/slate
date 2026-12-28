# Dónde va cada archivo

El criterio es **para qué sirve y en qué piezas se va a usar**. Un salón, una oficina y un exterior que ambientan la acción se guardan en `fondos/`, aunque uno sea una imagen y otro sea una escena de Blender.

La [plantilla de edición](edicion.json) define las carpetas comunes de Slate. [Kinetic](../styles/kinetic/STYLE.md) las consulta con `verification/folder_layout.py`. Para crear una carpeta, usá `folder_for(raiz, ambito, funcion, create=True)`. Si una necesidad nueva cumple una función existente, aprovechá su ruta. Agregá una función solo si cambia el uso y actualizá la plantilla, esta guía y sus pruebas en el mismo cambio.

## Cómo se planifica y revisa una versión

Usá [relato.json](relato.json) como ejemplo completo de una idea, una apertura y ocho tomas. El [contrato del relato](../verification/visual_narrative/README.md) describe el plan de cada versión y la lectura independiente. El plan `reel_vN.story.json` acompaña el video. Las copias para el revisor se guardan en `review/avances/`. La primera mirada, el registro de revisión y la transcripción accesible van en `review/`.

## Lo que se vuelve a usar

Partí de `assets/<perfil>/`. Conservá la identidad de cada cliente. Los recursos elegidos para una persona quedan en su biblioteca.

| Función en el ámbito `perfil` | Carpeta | Contenido |
|---|---|---|
| fondos | `fondos/` | Escenografía, sets, interiores y exteriores. Guardá el editable y la vista de cada ambiente con el mismo nombre. |
| modelos | `recursos/modelos/` | Objetos, logos y personajes editables. |
| escenas | `recursos/escenas/<acción>/` | Secuencia reutilizable con cámara, luces, claves, materiales, muestra y sonido aislado cuando corresponda. |
| fuentes | `recursos/fuentes/` | Tipografías originales, ejes variables y versiones listas para usar. |
| sonidos | `recursos/sonidos/<acción>/` | Efectos, capas, ataques y versiones para usar con locución. |
| musica | `recursos/musica/` | Pistas autorizadas y curvas de nivel, separadas de la voz. |
| licencias | `recursos/licencias/` | Licencias y atribuciones de los recursos. |
| vistas | `recursos/vistas/` | Muestras para elegir modelos. Las de ambiente van con los fondos. |
| generadores | `recursos/estudio/` | Código, parámetros y herramientas con que se crean los recursos. |

En `recursos/` quedan el catálogo y el muestrario. Antes de elegir un diseño nuevo, mostrá sus propuestas juntas si así lo pide el perfil. Podés crear un ambiente, sonido o recurso propio según la historia. Una biblioteca es un punto de partida. Revisá las aprobaciones antes de integrar.

## Lo que pertenece a un video

Conservá intactos `1 References/` y `2 Raw/`. Usá esta distribución en `3 Edited/<proyecto>/`. Creá cada carpeta recién al necesitarla.

| Ámbito | Destino | Contenido |
|---|---|---|
| proyecto | `project.txt`, `guiones/`, `planes/` | Perfil, estilo, guiones y planes compartidos entre versiones. Antes de reservar versión, las muestras del plan van en `planes/review/cuadros/vN/`. |
| proyecto | `cuts/`, `pieces/` | Transcripciones y cortes de los originales, piezas intermedias separadas por versión. |
| versión | `vN/` | `reel_vN.mp4`, transcripción, controles JSON y decisiones de esa entrega. |
| trabajo | `vN/reel_vN.work/` | `planes/`, `fondos/`, `recursos/`, `escenas/`, `audio/` y `video/` para adaptar este montaje. `controles/` para pruebas técnicas y `registros/` para sus resultados. |
| revision | `vN/review/` | `direccion.md`, registro de dirección y hojas de control. `fondos/`, `recursos/`, `cuadros/`, `avances/` e `informes/` para alternativas y devoluciones. |

Para un proyecto con varios ganchos, cada pieza tiene sus propias carpetas de versión. Si una creación de un montaje sirve para otros, extraé una copia autónoma a la biblioteca, conservá el original y probala sin el proyecto de origen.

## Qué se versiona

En el repositorio autorizado del perfil guardá la fuente editable, sus dependencias, permisos y receta. Incluí resultados de uso directo, costosos de reproducir o necesarios para comparar y elegir. Para decidir si conviene una optimización, compará la misma tarea y verificá imagen, sonido, tiempo y controles. La [biblioteca](../assets/README.md#modelos-de-blender-por-perfil) detalla cómo comprobarlo. Los crudos, las entregas del cliente, los datos privados de Reloop, cachés, pruebas, secuencias intermedias y ZIP generados quedan fuera de Git.
