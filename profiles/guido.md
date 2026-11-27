# Guido

**Quién es:** el dueño de esta carpeta.
**Redes:** Instagram y TikTok. Usuario: @guidoasesor.ia (va en el botón «Seguir» y en el perfil del celular).
**Contenido:** reels verticales sobre cómo usar la inteligencia artificial para potenciar el trabajo.
**Le habla a:** profesionales de un rubro.
**Estilo de siempre:** `kinetic` (copia de zache.fs).

## Lo que le gusta y lo que no
- No le gusta: palabras separadas con huecos grandes (líneas repartidas a lo ancho). Siempre espacio normal entre palabras. Tampoco su cara en elementos gráficos (documentos, papeles).
- **Le gusta mucho el pixel art:** los gráficos de sus videos (robotito, manitos, íconos, cosas de juego) van en pixel art.
- No le gusta que el robotito señale hacia el frente (a la cámara): cuando señala algo, que sea al costado (palabras, objetos).
- Quiere mejorar: más ritmo (cortar silencios y pausas), subtítulos palabra por palabra claros y lindos, ganchos más fuertes en los primeros segundos y un look más prolijo y coherente (colores, tipografías, textos).

## Su marca
- **Su robotito, en pixel art** (`styles/kinetic/pixel_robot.py`, versión «16 bits con sombras» que eligió el 2026-11-26): mascota propia, original (no es EVA ni ningún personaje con derechos), de **traje con corbata** (es asesor), con auriculares rojos con micrófono, mechón de pelo oscuro, ojos y cejas de luz amarilla y un propulsor con fueguito abajo (le salen piernitas para correr). Vestuarios: `traje` (el de siempre), `profesor` (birrete y anteojos) y los de fechas, siempre sobre el traje: `navidad` (gorro de Papá Noel y bufanda), `san_valentin` (ojos de corazón y corazoncitos) y `pascuas` (orejas de conejo y huevo). Lo acompaña **en todos sus videos**. En EXEN6302: saluda al presentarse, de profe toca «tu trabajo» con un puntero y cruza corriendo en «más productivo». La versión dibujada anterior se borró el 2026-11-26 (sus disfraces pasaron al pixel art). Los PNG están en `assets/robot/pixel/`.
- **Su perfil de Instagram real** (`assets/guido/instagram/profile.json` y `profile_photo.png`): «Guido | IA para profesionales», bio de tres renglones con emojis. Lo ve en modo oscuro. Antes de usarlo en un video nuevo, actualizá los números (publicaciones, seguidores, seguidos).

## Reglas aprendidas
(Lo que se aprende del feedback de sus videos, con la fecha. Lo que es de un estilo va a la ficha de ese estilo.)
- 2026-11-26 · Cuando aparece su cuenta, se muestra su **perfil real** (foto, nombre, bio, números), no uno inventado; con solo las publicaciones que tiene de verdad (más el reel que se está publicando).
- 2026-11-26 · **A su voz no se le filtran los graves.** Escuchó el A/B de EXEN6302 e IMG_4554 con un filtro de graves a 100 Hz antes de normalizar y dijo «igual o peor», aunque los números mejoraban (la voz se despegaba del ruido de 6,8 a 12,1 dB). Ese filtro le saca a la voz la octava de 63–125 Hz (−4,7 dB en EXEN6302, `cutting/voice_ab.py` lo mide en «timbre»).
- 2026-11-26 · **Para el fondo eligió la D** («usa la D»): el fondo de las pausas 8 dB más bajo y `arnndn` al 50 %, entre tal cual, solo las pausas y las pausas con afftdn (EXEN6302) o anlmdn (IMG_4554). Es lo de siempre en `cutting/cut.py`. Ojo: la D también le baja la octava de 63–125 Hz (−2,7 dB en EXEN6302, −1,1 en IMG_4554), menos que el filtro rechazado, y aun así la eligió: lo que no le gustó del filtro no se reduce a esa octava. Ante otra limpieza, que la escuche.
- 2026-11-27 · **Quiere videos más creativos, con gráficos propios de lo que dice**, sin forzar un estilo: en cualquier estilo, los gráficos se inventan para cada video según lo que se dice, en pixel art, y no se repiten escenas que no tienen que ver (detalle en «Reglas del estilo» de `styles/kinetic/STYLE.md`).
- 2026-11-27 · **Los subtítulos van con vos** (eligió «Todo con vos» en IMG_4554): habla en rioplatense, y cuando el transcriptor duda entre tú y vos («construyes», «Imagínate que necesitas», «identifica»), se escribe con vos («construís», «Imaginate que necesitás», «identificá»).
- 2026-11-26 · **Todo asset que se crea se guarda para reusar:** el PNG en `assets/` (con su lugar en el catálogo `assets/README.md`, regenerable con `python assets/export_assets.py`) y el código en el motor; y se sube al repo.
