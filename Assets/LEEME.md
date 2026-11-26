# Assets de Guido

Todo lo que se dibujó para los videos de Guido, en PNG con fondo transparente, listo para reusar en otros videos o en
cualquier editor (CapCut, Premiere, Canva…). Los PNG salen del código del motor (`Estilos/estilo_kinetico`): si
cambia un dibujo, se regeneran todos con

    python Assets/exportar_assets.py        (con el Python del kit)

Su estilo es el **pixel art**: lo nuevo (mascota, manitos, íconos, cosas de juego) se dibuja en pixel art.

## Robotito (la mascota de Guido)
Versión elegida: **pixel art de 16 bits con sombras, de traje con corbata** (2026-11-26).
- `robotito/pixel/robotito_<vestuario>_<pose>.png`: vestuarios `traje` y `profesor` (birrete y anteojos); poses
  `parado`, `saluda`, `corre_1` y `corre_2` (los dos pasos de la corrida) y `apunta` (brazo arriba, para el puntero).
  Cada píxel del dibujo mide 10 píxeles.
- `robotito/pixel/1x/`: los mismos en tamaño original (40×48). Para agrandarlos sin que se vean borrosos, usá
  «vecino más cercano» (nearest neighbor).
- `robotito/pixel/otras_versiones/`: las otras opciones que se probaron (8 bits, cabezón, negro y amarillo).
- `robotito/dibujado/`: la versión dibujada anterior, con disfraces (clásico, navidad, san valentín, pascuas, profesor).

En el estilo kinético se anima con código (`Estilos/estilo_kinetico/overlays.py`): `RobotWave` (saluda),
`RobotTeach` (de profe, toca palabras con un puntero) y `RobotRun` (cruza corriendo). El dibujo está en
`pixel_robot.py` (`render_pixel_robot`).

## Manitos
- `manitos/manito_pixel.png`: la manito pixel que toca (la de los videos).
- `manitos/manito.png`: la versión dibujada, con los cuatro dedos.
- `manitos/manito_te_senala.png`: manito dibujada que señala a quien mira.

## Juego (pixel art)
- `juego/level_up.png`, `juego/mas_xp.png`, `juego/estrellita.png`, `juego/barra_xp.png`: el «level up». Animado
  con `LevelUpBurst` (la barra sube un bloque por palabra y estalla en «LEVEL UP!»).
- `juego/cronometro_pixel.png`: cronómetro pixel. Animado con `StopwatchSpin` (la aguja gira cada vez más rápido).

## Objetos e interfaz
- `objetos/documento_doc.png`, `documento_pdf.png`, `documento_xls.png`, `documento_ppt.png`: documentos genéricos
  (sin la cara de nadie).
- `objetos/boton_seguir.png` y `objetos/boton_siguiendo.png`: el botón de Instagram (`FollowTap` lo anima con la
  manito pixel).
- `objetos/cronometro.png`: cronómetro dibujado. `objetos/cursor.png`: flechita del mouse.

## Perfil de Instagram de Guido
- `guido/instagram/perfil.json`: usuario, nombre, bio, números y foto, tal como están en Instagram (al 2026-11-26:
  0 publicaciones, 7 seguidores, 1 seguido). **Antes de usarlo en un video nuevo, actualizá los números**
  (`publicaciones`, `seguidores`, `seguidos`) y, si cambió, la bio o la foto.
- `guido/instagram/foto_perfil.png`: su foto de perfil.

El celular lo muestra con `ProfileFlowScreen` y `load_instagram_profile` (ejemplo: `3 Editados/EXEN6302/reel_plan.py`).

## Pruebas
`python Assets/tests/test_exportar_assets.py`
