# Biblioteca de recursos

## Modelos de Blender por perfil

La [plantilla por función](../plantillas/README.md) fija la ubicación de los archivos. Guardá las colecciones editables con sus dependencias en `assets/<perfil>/recursos/modelos/`. En `recursos/` quedan catálogo, muestrario, `vistas/`, `licencias/` y los generadores de `estudio/`. Los ambientes van en `assets/<perfil>/fondos/`, cualquiera sea el soporte. En Slate se versiona la biblioteca autorizada de Guido. Para sumar otra colección comprobá que el cliente haya autorizado ese destino y que figure en el índice de Git. Integrá una miniatura y agrupá las colecciones en el catálogo nativo de Blender por categoría y estado. Reabrí los editables desde la carpeta de destino y comprobá cámaras, luz, materiales y dependencias antes de ofrecerlos.

En la misma biblioteca guardá las **escenas reutilizables** en `escenas/<acción>/` con el `.blend`, una muestra breve y las claves o el generador que la hacen editable. En `sonidos/<acción>/` dejá cada efecto aislado, su punto de ataque y la información de uso que corresponda. Separá las variantes con y sin narración. Una escena puede servir de punto de partida para otra puesta.

Los tiempos del guion, la voz, las máscaras de la persona, la mezcla, los cuadros de cada toma y el MP4 quedan en la versión. Antes de dar un recurso por reutilizable, abrilo desde una copia aislada de la biblioteca con Blender en modo headless. Comprobá que no falten texturas, tipografías, sonidos ni enlaces, que funcione fuera del montaje de origen y que se mantengan las aprobaciones. Verificá también las referencias que Blender retiene al anexar una colección. Aunque sus materiales estén incorporados, una ruta absoluta de autoría puede apuntar a otra máquina. Usá rutas relativas dentro de la biblioteca. Al trasladarlo, conservá los originales y excluí grabaciones y datos de otros proyectos.

`catalogo.json` identifica a la persona en `profile` y reúne en `assets` una entrada por código. Cada entrada lleva `category` (usá `Robot` para la mascota), `title`, las rutas relativas `model` y `preview`, sus huellas SHA-256 en `sha256` y `preview_sha256`, y `status` con valor `propuesta` al crearla. Para una elección explícita del modelo completo, registrá `aprobado` y en `approval` la fecha y la decisión real. Una preferencia parcial se anota en `design` y mantiene la propuesta pendiente. Si cambia el diseño, conservá el anterior y prepará otra variante. Una casilla del muestrario solo prepara una selección para comunicar.

Con `reels.approve_models` activo, mostrá varias opciones y esperá la elección de cada recurso. Para Guido, primero el robot y después logos, objetos y letras de impacto. Para integrar usá la [secuencia de la escena](../styles/kinetic/STYLE.md#escenas-originales-en-blender). Las vistas son para elegir y comparar. Comprobá que cada aparición cumpla una función distinta.

### Biblioteca de Guido

Abrí el [muestrario](guido/recursos/muestrario.html) desde una copia local. El [índice](guido/recursos/catalogo.json) distingue las elecciones de las propuestas. En Blender 4.5 LTS abrí una copia del modelo o de la escena para modificarla. Conservá juntos `fondos/` y `recursos/`, incluidas las texturas.

Desde `assets/guido/recursos/` podés crear un paquete nuevo para otra máquina y comprobar los modelos y las acciones sin renderizar. En los comandos de Blender usá el ejecutable local.

```bash
~/ekia/python/bin/python -c "from estudio.empaquetar import pack; pack('medianoche.zip')"
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P estudio/reabrir.py -- modelos
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P estudio/validar-escenas.py
```

En la biblioteca de Guido, buscá **La pregunta en persona**, **El asesor elige los datos** y **De la lista al guion** para editar la misma hoja en tres planos. El color de las guías y la posición de los renglones se comparten en `estudio/consulta.py`. La pista de película está en `estudio/film_track.py`. Para reconstruir las tomas que figuran en `ACTIONS` de `estudio/cortometraje.py`, trabajá sobre una copia de la biblioteca. Este comando reemplaza los tres editables de esa copia. Para publicar los reemplazos, regenerá sus muestras y actualizá las huellas de `escenas/tomas.json`.

```bash
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P estudio/cortometraje.py -- consulta-presencial hoja-del-asesor lista-guion
```

Desde la raíz de Slate, comprobá que el control detecte guías ausentes, un lápiz separado de la tinta y ruedas fuera de la superficie. La prueba altera objetos en memoria y conserva los archivos originales.

```bash
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P assets/tests/blender_contacts.py
```

Los sonidos y las letras ya vienen listos. Para probar otros acentos o pesos tipográficos, modificá una copia de las fuentes de autoría en `estudio/`. Estos comandos reconstruyen el audio a partir de las pistas y curvas guardadas, y las letras a partir de sus originales. Usá una carpeta de salida nueva en cada prueba.

```bash
~/ekia/python/bin/python -c "from estudio.audio_sources import rebuild; rebuild('pruebas/audio')"
uv run --no-project --python 3.11 --with fonttools==4.60.1 --with skia-pathops==0.9.2 --with uharfbuzz==0.53.2 python -c "from estudio.typefaces import rebuild; rebuild('pruebas/tipos')"
```

## Referencias del plan de Kinetic

Las referencias anteriores en PNG transparente ayudan a identificar la idea y el gesto que propone el plan nativo. Los PNG salen del código del motor (`styles/kinetic`): si
cambia un dibujo, se regeneran todos con

    python assets/export_assets.py        (con el Python del kit)

El catálogo técnico de referencia conserva los dibujos pixel de la mascota, la mano, los íconos y los juegos. Lo único que
no es pixel art es lo que imita una interfaz real y lo usa el motor (el botón «Seguir» de Instagram, los documentos
y la flechita del mouse) y la foto de perfil, que es una foto. Lo dibujado que ya no se usaba (el robotito dibujado
con sus disfraces, las manitos dibujadas y el cronómetro dibujado) se borró el 2026-11-26; sus disfraces de fechas
pasaron al robotito pixel. Una prueba falla si en `assets/` queda un PNG que el motor ya no exporta.

Los nombres de archivo van en inglés y en minúsculas. Adentro del motor las poses y vestuarios siguen en castellano
(`traje`, `saluda`…): el exportador los traduce con las tablas `OUTFIT_FILE_NAMES`, `PIXEL_ROBOT_POSES` y
`LOOK_FILE_NAMES` de `export_assets.py`.

## Robotito (la mascota de Guido): `robot/`
Versión de referencia de 2026-11-26. Para un reel nuevo usá el modelo de la biblioteca privada elegido por la persona.
- `robot/pixel/robot_<vestuario>_<pose>.png`: poses `idle` (parado), `wave` (saluda), `run_1` y `run_2` (los dos
  pasos de la corrida) y `point` (brazo arriba, para el puntero). Cada píxel del dibujo mide 10 píxeles. Vestuarios
  (siempre con el traje, que es su marca):
  - `suit`: el de siempre, traje con corbata.
  - `teacher`: profesor, con birrete y anteojos.
  - `christmas`: Navidad, con gorro de Papá Noel (sin el mechón, que queda abajo del gorro) y bufanda verde a rayas.
  - `valentines`: San Valentín, con ojos de corazón y corazoncitos flotando alrededor de la cabeza.
  - `easter`: Pascua, con orejas de conejo y un huevo de Pascua celeste al lado de la mano.
- `robot/pixel/1x/`: los mismos en tamaño original (120×144). Para agrandarlos sin que se vean borrosos, usá
  «vecino más cercano» (nearest neighbor).
- `robot/pixel/other_versions/`: las otras opciones en pixel art que se probaron (`robot_8bit`, `robot_big_head`
  cabezón y `robot_black_yellow` negro y amarillo).

En el estilo kinético se anima con código (`styles/kinetic/overlays.py`): `RobotWave` (saluda),
`RobotTeach` (de profe, toca palabras con un puntero) y `RobotRun` (cruza corriendo). Las tres aceptan
`outfit=` con la clave del motor: `traje`, `profesor`, `navidad`, `san_valentin` o `pascuas`. El dibujo está en
`pixel_robot.py` (`render_pixel_robot`; los vestuarios, en `PIXEL_OUTFITS`).

## Manito: `hands/`
- `hands/hand_pixel.png`: la manito pixel que toca (la de los videos: el botón «Seguir» y la pantalla del celular).

## Juego (pixel art): `game/`
- `game/level_up.png`, `game/plus_xp.png`, `game/star.png`, `game/xp_bar.png`: el «level up». Animado
  con `LevelUpBurst` (la barra sube un bloque por palabra y estalla en «LEVEL UP!»).
- `game/stopwatch_pixel.png`: cronómetro pixel. Animado con `StopwatchSpin` (la aguja gira cada vez más rápido).

## Objetos pixel de lo que se dice: `props/`
Para ilustrar lo que dice la persona (regla de Guido del 2026-11-27: «Crea assets según lo que está diciendo la
persona en el video»). Pixel art con contorno oscuro y sombra dura. Cada píxel del objeto ocupa 4 × 4 píxeles en el PNG. El dibujo
está en `styles/kinetic/pixel_props.py` (`PROPS`, `make_prop`, y `make_gear` para un engranaje girado).
- `props/contract.png` (contrato firmado y sellado) y `props/contract_blank.png` (sin firmar).
- `props/scales.png` (balanza de la justicia) y `props/gavel.png` (martillo de juez): lo legal.
- `props/padlock.png` (candado: «seguro»), `props/magnifier.png` (lupa: «revisar»), `props/warning.png`
  (advertencia: «importante») y `props/bug.png` (bichito: «errores»).
- `props/chat_short.png`, `props/chat.png` y `props/chat_long.png`: un globo de chat cada vez más largo.
- `props/gear.png` (pieza mecánica de una máquina), `props/book.png` (libro de consulta),
  `props/checklist.png` (lista con tildes: «instrucciones», «reglas») y `props/shield.png` (escudo: «control»).
- `props/briefcase.png` (maletín: «un profesional»), `props/folder.png` (carpeta con hojas: «la información») y
  `props/target.png` (diana con la flecha en el centro: «el resultado», «los criterios»).
- `props/report.png` (informe con gráfico de barras: «informes»), `props/report_checked.png` (hoja verificada con una
  tilde verde grande), `props/link.png` (dos eslabones de cadena: «el
  enlace de donde salió») y `props/building.png` (edificio oficial con columnas: «fuentes oficiales»).
- `props/check.png` (tilde verde) y `props/cross.png` (X roja): para contraponer lo que está bien o es fácil y lo que
  está mal o es difícil. En la portada pueden reemplazar esas palabras; en el guion van al lado. Hechos para #4
  (27/11/2026).
- La cocina, para el reel «La cocina» (30/11/2026: la IA es un chef y hay que armarle la cocina):
  `props/fridge.png` (heladera de dos puertas), `props/stove.png` (cocina con dos hornallas prendidas y el horno),
  `props/knives.png` (tres cuchillos colgados de una barra imantada), `props/counter.png` (mesada de madera con un
  anotador con tildes y un lápiz: «donde anota lo que ya hizo»), `props/recipe.png` (tarjeta de receta con una olla),
  `props/chef_hat.png` (gorro de chef), `props/plate.png` (plato de fideos con una cuchara probando: «que pruebe el
  plato antes de servirlo»), `props/ingredients.png` (zanahoria, tomate y huevo) y `props/kitchen.png` (la cocina
  entera en un dibujo más ancho: heladera, mesada con el anotador, receta en la pared, cocina prendida y cuchillos).
- La valija que es tu semana, para el reel «No sos desorganizado» (08/12/2026). Los seis estados tienen el mismo tamaño
  y la misma base, así uno se transforma en el otro sin moverse: `props/suitcase_empty.png` (abierta y vacía),
  `props/suitcase_full.png` (llena de carpetas gordas, no cierra), `props/suitcase_squeezed.png` (la misma, empujada),
  `props/suitcase_room.png` (las mismas cinco carpetas, finitas, con lugar), `props/suitcase_new_client.png` (entra la
  del cliente nuevo) y `props/suitcase_closed.png`. Sueltas: `props/folder_fat.png`, `props/folder_thin.png` y
  `props/folder_client.png` (la verde, del cliente nuevo).
- Del mismo reel: `props/agenda.png`, `props/alarm_clock.png` (despertador), `props/phone_unread.png` (celu con mensajes
  sin contestar) y `props/hours_table.png` (la tabla de HORAS).
- Los [logos y editables de Multitas](guido/proyectos/multitas/recursos/) pertenecen al proyecto de Guido. El catálogo exige `guido/multitas` y deja fuera los recursos personales de Guido.
- De Multitas (14/12/2026): `props/traffic_ticket.png` (acta de infracción de tránsito), `props/pdf_file.png` y
  `props/pdf_ready.png` (el PDF y el mismo con el sello verde de listo) y `props/arrow_down.png` (flecha amarilla que
  baja hacia el botón del anuncio de Instagram; el botón no se dibuja).

En el estilo kinético se animan con `styles/kinetic/prop_overlays.py`: `PixelProp` (aparece creciendo de a
píxeles enteros, flota y se va; con `move_to` se desliza, como la lupa sobre el contrato), `PixelPropSequence`
(cambia de dibujo en cada palabra: el chat que se alarga), `SpinningGears` (dos engranajes que giran) y
`PromptBubble` (globo de chat con un pedido que se escribe mientras se dice). `styles/kinetic/system_scene.py`
(`SystemScene`) pone el robotito al centro y conecta con cables, de a uno, los objetos que se nombran.

## Objetos e interfaz: `objects/`
No van en pixel art porque imitan una interfaz real; los usa el motor.
- `objects/document_doc.png`, `document_pdf.png`, `document_xls.png`, `document_ppt.png`: documentos genéricos
  (sin la cara de nadie). Caen en la carpeta de `FolderScene` (`DocumentDrop`).
- `objects/follow_button.png` y `objects/following_button.png`: el botón «Seguir» / «Siguiendo» de Instagram
  (`FollowTap` lo anima con la manito pixel).
- `objects/cursor.png`: flechita del mouse (la de `FolderScene`).

El motor y el exportador usan Poppins Bold para los rótulos de los documentos y Poppins SemiBold para los dos
botones. Las fuentes vienen en `~/ekia/fonts/` con [licencia OFL](https://github.com/guidomodarelli/ekia/blob/main/fonts/OFL.txt).
Estos seis objetos usan el [trazado básico de Pillow](https://pillow.readthedocs.io/en/stable/reference/ImageFont.html#PIL.ImageFont.Layout.BASIC)
para que el espaciado se mantenga al cambiar de computadora. Los subtítulos y la pantalla del perfil mantienen
su tipografía y su trazado habituales.

## Perfil de Instagram de Guido: `guido/instagram/`
- `guido/instagram/profile.json`: usuario, nombre, bio, números y foto, tal como están en Instagram (al 2026-11-26:
  0 publicaciones, 7 seguidores, 1 seguido). Las claves van en castellano (`usuario`, `seguidores`…), que es lo que lee
  `load_instagram_profile`. **Antes de usarlo en un video nuevo, actualizá los números** (`publicaciones`,
  `seguidores`, `seguidos`) y, si cambió, la bio o la foto.
- `guido/instagram/profile_photo.png`: su foto de perfil (la nombra `"foto"` en `profile.json`).

El celular lo muestra con `ProfileFlowScreen` y `load_instagram_profile` (ejemplo: `3 Edited/EXEN6302/reel_plan.py`).

## Pruebas

Con el Python del kit, ejecutá `python assets/tests/test_export_assets.py`. Se comprueban los nombres, el formato,
las dimensiones, los metadatos y cada byte de los canales rojo, verde, azul y alfa, incluso en las zonas transparentes.
La [compresión PNG](https://pillow.readthedocs.io/en/stable/handbook/image-file-formats.html#png) puede cambiar
entre equipos. Si solo varía la compresión, el exportador conserva el archivo existente. Si cambia el dibujo o
está dañado un bloque del PNG, lo vuelve a generar desde el motor.

## Objetos para la identidad pixel

Los dibujos se hacen en una grilla de tres puntos por lado de cada celda anterior. El motor mantiene las dimensiones y anclas de los planes existentes. Para revisar la legibilidad, mirá también el resultado a tamaño de celular.

- `wallet` y `wallet_cash` muestran cómo entra o sale dinero. `client` y `queue` distinguen una persona de una fila. `worried` y `relieved` expresan preocupación y alivio.
- `dialogue` y `dialogue_reply` representan una conversación. En el perfil de Guido, `robot_head` y `robot_reply` muestran la cara de su mascota y la respuesta. `processor` y `processor_active` sirven para hablar del componente físico.
- `tasks_pending` muestra tareas por hacer. Para completar trabajo en el mismo tiempo, `tasks_open`, `tasks_first`, `tasks_next` y `tasks_done` mantienen el reloj quieto mientras aparecen las tildes.
- `review_page` y `report_checked` son los extremos de la animación de verificación. La tilde se dibuja en dos trazos. Conservá la página simple si la voz deja el resultado en duda.
