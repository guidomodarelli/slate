# Registro de mejoras de slate

> Se genera desde [`improvements.json`](improvements.json) con `python audit/improvements.py`: no se edita a mano. El detalle de la auditoría del 26/11/2026 (hallazgos 1 a 17, con reproducciones) está en [`REPORT.md`](REPORT.md).

**Resumen:** 28 hechas (2 sin commit todavía) · 1 en curso · 23 pendientes (alto 4, medio 12, bajo 8).

**Cómo se usa:** cada sesión que cambia algo del flujo (transcribir, cortar, renderizar, verificar, subir) suma o actualiza una entrada en `improvements.json`: qué cambió, por qué, cómo se comprobó y en qué commit quedó. Lo que se descubre y no se arregla en el momento entra como pendiente, con la medición o la reproducción que lo muestra. Después: `python audit/improvements.py`.

## Hecho (28)

| Fecha | Commit | Id | Qué | Cómo se comprobó |
|---|---|---|---|---|
| 2026-11-25 | `ba018ef` | B1 | **Nace slate: motor del estilo kinético, verificador de reels, hook antes de subir a DOOM y reglas de edición.** Motor kinético copiando la referencia de zache.fs; verificador de formato, volumen, cortes y final; hook que bloquea subidas con errores. | Suites del motor 16/16 y del verificador 13/13. |
| 2026-11-26 | `905f663` | B2 | **Assets reutilizables (robotito en pixel art, manitos, objetos, perfil real de Instagram) con catálogo y exportador.** Cada asset nuevo se guarda como PNG en assets/ y como código en el motor. | assets/tests/test_export_assets.py 2/2. |
| 2026-11-26 | `450d3fe` | B3 | **Estilos guardados por carpeta y una ficha por persona.** Cada estilo con su ficha (hoy styles/<estilo>/STYLE.md) y cada persona con la suya (hoy profiles/<nombre>.md). | Revisión de CLAUDE.md y de las fichas. |
| 2026-11-26 | *sin commit todavía* | E4 | **Pruebas de los umbrales del verificador cerca del límite.** Sobrevivían mutaciones como SIBILANT_EXCESS_DB 12 → 40 o VOICE_EXCESS_DB 9 → 5: la «s» sintética de las pruebas también subía la banda de la voz (+17 dB), así que nunca dependía del umbral de las «s», y ninguna prueba tenía un golpe con +5 a +9 dB en la banda de la voz. audit/repro/mutations.py corre sobre el commit auditado (Verificacion/…), así que no servía para medir el código de hoy. | audit/repro/verifier_mutations.py (nuevo: mutaciones con los nombres de hoy, sobre el árbol de trabajo o --commit <ref>). En b02d194: 15 de 20 detectadas; sobrevivían SIBILANT 12 → 40, SIBILANT 12 → 8, VOICE 9 → 5, «cualquier tamaño de video» y «cualquier volumen da OK». Con este cambio: 28 de 28 detectadas (incluye las 6 nuevas de las respiraciones). Pruebas nuevas con una «s» solo en su banda (3–7,5 kHz), una cola de +10,6 dB que no es voz contra una «s» de +16,4 que sí, un golpe con +7 dB en la banda de la voz y el formato y el volumen. |
| 2026-11-26 | `415d818` | E5 | **La suite de Assets no se cae con la salida por un pipe.** UnicodeEncodeError en el ✔ con la salida por un pipe, igual que el hallazgo 8. | python assets/tests/test_export_assets.py > archivo: 2/2, código 0. |
| 2026-11-26 | `894cb91` | H1 | **El hook encuentra el video en todas las formas de escribir la subida y falla cerrado.** Antes, 17 de 22 formas de escribir la subida pasaban sin verificar (ruta «3 Editados/…», --opcion=valor, ${HOME}, $env:USERPROFILE, variables, python -m doom, Set-Location -Path, Push-Location). | audit/repro/hook_cases.py: 0 de 22 formas se escapan; 0 de 18 mutaciones sobre los arreglos sobreviven. |
| 2026-11-26 | `894cb91` | H2 | **Sin <reel>.cortes.json la verificación da error, y se valida la forma de la lista.** La v2 real, con «profesión» cortada, pasaba el hook porque reel.py no deja la lista de cortes. | audit/repro/calibration.py: la v2 real se bloquea; la v3 y la v5 pasan. |
| 2026-11-26 | `894cb91` | H3 | **El hook verifica solo reels (carruseles, historias y videos horizontales pasan).** Bloqueaba carruseles 1080×1350, videos 1920×1080 y el revision.mp4 sin audio de placas.py. | audit/repro/hook_cases.py, casos 24 a 26: 0 bloqueos falsos. |
| 2026-11-26 | `894cb91` | H4 | **escala.py hacer --video se verifica; sin --video se bloquea con el camino verificable.** escala.py y estudio.py suben a DOOM por dentro. Lo que sube el ayudante de escala por su cuenta y el Estudio sigue sin pasar por el hook (CLAUDE.md lo dice). | audit/repro/hook_cases.py, caso 12. |
| 2026-11-26 | `894cb91` | H5 | **Mover o clonar la carpeta ya no traba los comandos (lanzador portable del hook).** settings.json tenía rutas absolutas: con la carpeta movida, Python salía con 2 y Claude Code bloqueaba todos los comandos. | audit/repro/hook_cases.py, sección 4: con la carpeta movida avisa y no traba. |
| 2026-11-26 | `450d3fe` | H6 | **Las reglas propias de CLAUDE.md pasan debajo de «Mi estilo» para sobrevivir a la actualización del kit.** La actualización del kit reescribe todo lo que está antes de «## Mi estilo». | audit/repro/claude_md.py. |
| 2026-11-26 | `894cb91` | H7 | **Una excepción inesperada del hook bloquea la subida en vez de dejarla pasar.** Un TypeError (segmentos escritos como objetos) terminaba con código 1 y la subida pasaba. | audit/repro/hook_cases.py, sección 3: código 2. |
| 2026-11-26 | `59aa08a` | H8 | **Suites y render no se caen con la salida por un pipe (UTF-8 en Windows).** En Windows la salida por un pipe es cp1252: el ✔ rompía las suites y el render salía con 1 después de escribir el reel. | Prueba que renderiza un crudo sintético por un pipe; suite del motor 37/37. |
| 2026-11-26 | `de8459f` | K2 | **Anotar la versión del kit con la que se probó slate y avisar si cambia.** El instalador, los «Abrir DOOM en …», EMPEZÁ ACÁ.txt y QUÉ SE INSTALA.txt son del kit: el actualizador los reemplaza en cada versión (instalar.py, «ARCHIVOS_DE_LA_CARPETA» y la carpeta instalador/), así que versionarlos llenaría git de cambios ajenos. Lo que sí importa es qué versión del kit usa slate: el hook copia la gramática de doom.py subir, la transcripción usa ff.py y el modelo, el registro de reglas depende de cómo el instalador conserva «Mis reglas». Hoy el kit está en 2.7.4 (actualizar.py revisar). | kit-check/tests/test_check_kit.py 11/11: un kit falso con otra versión, otro doom.py y otro sherpa-onnx sale con 1 y dice qué revisar de cada uno; --anotar lo deja como probado y conserva qué revisar; sin kit no frena. Contra el kit real: 2.7.4, los 9 archivos y paquetes iguales y las 13 skills iguales a su copia del instalador. Sin --carpeta compara contra la carpeta que el kit anotó en ~/editar-con-ia/.instalado («kit=…»), así que también anda desde un worktree o un clon, que no tienen instalador/. |
| 2026-11-26 | `415d818` | N1 | **Nombres de los archivos de datos de cada proyecto en inglés, leyendo también los de antes.** La lista de cortes pasa a <reel>.cuts.json, el archivo del proyecto a project.txt, la hoja de revisión a review/<reel>_frames.jpg, los cuadros sueltos del motor a frames_v<N>/ y el video cortado a <crudo>_cut.mp4. El verificador, el hook (vía el verificador), el motor y el transcriptor buscan primero el nombre nuevo y después el viejo (.cortes.json, proyecto.txt), así EXEN6302 sigue andando sin tocar sus archivos. Las claves de adentro (fuente, segmentos, para, estilo) quedan igual: son contenido y cambiarlas rompería las listas existentes. | Pruebas nuevas: el verificador y el hook leen una lista .cortes.json y, si están las dos, gana .cuts.json (verification 18/18); el motor copia la lista vieja como <reel>.cuts.json (styles/kinetic 38/38); el transcriptor lee project.txt o proyecto.txt (transcription 28/28). La v7 de EXEN6302, con su lista vieja, se sigue verificando. |
| 2026-11-26 | `415d818` | N2 | **Nombres de los PNG de assets/ en inglés.** robotito/ → robot/ (pixel, pixel/1x, pixel/other_versions, drawn), manitos/ → hands/, juego/ → game/, objetos/ → objects/, y cada archivo (robot_suit_wave.png, follow_button.png…); perfil.json → profile.json y foto_perfil.png → profile_photo.png. Las claves del motor siguen en castellano: el exportador las traduce con tablas, y una clave nueva sin nombre en inglés corta la exportación con un mensaje claro. | Los 45 PNG que exporta el código con los nombres nuevos son idénticos byte a byte a los anteriores (se renombraron, no se regeneraron). assets/tests 5/5: nombres sin palabras en castellano, en minúsculas, y el perfil encuentra su foto. |
| 2026-11-26 | *sin commit todavía* | Q1 | **El verificador toma una inhalación como voz en los cortes.** _voice_is_on contaba como voz +12 dB de agudos: una inhalación da +12 a +17 en EXEN6302 (14,14–14,42 s) y hasta +30 en IMG_4554, donde la habitación está 22 dB más silenciosa. El nivel no las separa de una «s»; el silencio sí. Medido en las dos grabaciones (agudos sin voz y su distancia a la voz sostenida): la «s» final arranca hasta 0,07 s después de la vocal («técnicos.») y las respiraciones después de hablar desde 0,17 s; antes de hablar, la «s» o la consonante inicial llega a la voz con hasta 0,04 s de silencio y las respiraciones dejan desde 0,06 s. En el borde de un tramo (fuera de la palabra), unos agudos separados de la voz por más de 0,12 s (después) o 0,05 s (antes) son una respiración y no cuentan; una respiración pegada a la voz se sigue contando (no se distingue de una «s» larga). De paso apareció un agujero: la «s» de un corte pedía volumen total sobre la habitación, y en EXEN6302 cortar la «s» final de «técnicos.» (+24 dB en su banda, 3 dB sobre el volumen total) pasaba sin aviso. Ahora en un corte la «s» solo tiene que superar el ruido de su banda y no haberse apagado respecto de la palabra; el final del video, con música y efectos, sigue pidiendo volumen. | verification/tests 28/28 (pruebas nuevas cerca de los límites: respiración 0,18 s después de la palabra pasa y «s» 0,08 s después se marca; respiración con 0,10 s de silencio antes de la voz pasa y «s» inicial a 0,03 s se marca; «s» final en una habitación con zumbido se marca). audit/benchmarks/verifier_margins.py con EXEN6302 e IMG_4554 (cortes simulados en cada pausa de la transcripción precisa): EXEN6302 salidas malas marcadas 5/7 → 6/7, buenos sin marcar 7/7 y 7/7; IMG_4554 entradas buenas 20/22 → 19/22 (la nueva marca es una inhalación de 0,35 s pegada a «Podés», que la transcripción pone como principio de la palabra: X3) y el resto igual. Los cortes reales de EXEN6302 (con la transcripción del kit y con la precisa): v3, v5 y v7 sin problemas, v2 marcada en «profesión». transcription/tests 28/28 con el crudo real. |
| 2026-11-26 | `415d818` | R1 | **Nombres de archivos y carpetas del repo en inglés y en minúsculas.** Verificacion → verification, Estilos → styles (kinetic, emi_classic), Personas → profiles, Assets → assets, auditoria → audit, más cada archivo (equivalencias abajo). Quedan igual las carpetas del kit (1 Referencias, 2 Crudos, 3 Editados), porque las crea y las nombra el kit, y CLAUDE.md, que es el nombre que busca Claude Code. Las reproducciones de la auditoría siguen usando los nombres del commit auditado (ba018ef) o, con AUDITORIA_COMMIT=despues, los de 59aa08a. Al commitear: git en esta compu no distingue mayúsculas (core.ignorecase=true), así que Assets → assets necesita «git rm -r --cached Assets» antes de agregar assets/; si no, el repo sigue diciendo Assets/ y en Mac o Linux el código no encuentra la carpeta. | Las cuatro suites pasan (verificador, motor, transcripción y assets); el hook con la ruta nueva bloquea una subida rota con código 2; audit/repro/hook_cases.py da 20 subidas sin verificar en ba018ef (lo del informe) y 0 con despues. |
| 2026-11-26 | `415d818` | R2 | **Registro de mejoras en JSON con el Markdown generado y validado.** El registro vivía solo en Markdown y se podía desincronizar. | audit/tests/test_improvements.py: valida el JSON y que IMPROVEMENTS.md esté al día. |
| 2026-11-26 | `1ebb246` | R3 | **Las reglas propias de las skills del kit viven en el repo.** Las 5 reglas de «Mis reglas» de editar-reels estaban solo en ~/.claude/skills (fuera de git): se perdían con una compu nueva. Ahora su fuente única es skill-rules/editar-reels.md y en la skill queda una línea que apunta al repo (el instalador conserva «Mis reglas» al actualizar). Las otras 12 skills del kit no tenían reglas propias (solo la ruta de Python que adapta el instalador). El glosario del kit no tenía agregados y no hay skills propias sumadas a DOOM. La skill completa no se copia al repo: es de Emi, el kit la actualiza y una copia quedaría congelada y duplicada. | skill-rules/tests/test_link_skill_rules.py 6/6 (incluye el caso de feedback-doom, que nombra «## Mis reglas» en una oración, y un --check sobre las skills instaladas de verdad). El contenido del kit de editar-reels quedó idéntico al del instalador. |
| 2026-11-26 | `de8459f` | R4 | **El registro fallaba en un clon nuevo porque nombra audit/outputs/, que git ignora.** renamed_paths nombra «audit/outputs/», que no se versiona (la arma audit/repro/run_all.py): en una copia del repo sin esa carpeta, improvements.py --check salía con 1 y el hook frenaba todos los commits. | audit/tests/test_improvements.py 7/7 (prueba nueva con un clon sin audit/outputs/) y el primer commit de githooks/tests/test_pre_commit.py, que antes del arreglo fallaba con ese error. |
| 2026-11-26 | `415d818` | T1 | **Transcripción precisa: el fin de cada palabra es donde la voz se apaga.** transcribir.py del kit pone como fin el inicio de la palabra siguiente o, antes de una pausa, 0,30 s fijos: 18 de las 96 palabras de EXEN6302. «profesión.» figuraba de 35,08 a 35,38 s y la voz sigue hasta 35,59 s. | transcription/tests/test_transcription.py con el crudo real: «profesión» termina entre 35,50 y 35,70 s (da 35,59). Medición independiente (audit/benchmarks/transcription_vs_kit.py): cortando 50 ms después del fin que dice cada transcripción, el verificador marca la palabra cortada en 11 de 18 pausas con la del kit y en 0 de 9 con la precisa (la del kit ve más pausas porque acorta las palabras). |
| 2026-11-26 | `415d818` | T2 | **Se usan la duración y la confianza que da el modelo (el kit las descartaba).** sherpa-onnx 1.13.8 devuelve result.durations y result.ys_log_probs; el kit solo usaba timestamps. | Pruebas de word_timing.py: el fin sale del último pedazo con letras y la puntuación no baja la confianza. |
| 2026-11-26 | `415d818` | T3 | **El audio se parte para el modelo solo en silencios de verdad, nunca adentro de una palabra.** El kit cortaba un tramo en 35,54 s, adentro de «profesión» (decodificando de corrido, «ón» empieza en 35,60 s): causa de fondo del corte de la v2 en 35,49 s. | Prueba con el crudo real: ningún borde de tramo cae adentro de una palabra. |
| 2026-11-26 | `415d818` | T4 | **Cada palabra trae su confianza y las dudosas se listan para el borrador.** Las palabras dudosas (menos de 0,85) coinciden con los errores reales: «enseñar usar» (falta la «a»), «pueda» por «puedas», «ver»/«dar» según el tramo. | Prueba con el crudo real: «enseñar» y «usar» salen dudosas. |
| 2026-11-26 | `415d818` | T5 | **Glosario en el repo y uno por persona, con un comando para sumar reglas.** El glosario del kit vive en ~/editar-con-ia/herramientas y instalar.py copia esa carpeta entera encima en cada actualización: lo que sumaba la persona se perdía. | Pruebas del glosario: gana la regla de la persona, las líneas mal escritas se avisan sin cortar y la regla sumada se vuelve a leer. |
| 2026-11-26 | `415d818` | T7 | **Una inhalación no cuenta como principio de palabra.** Entre 14,14 y 14,38 s de EXEN6302 hay una inhalación (agudos +12 a +17 dB, voz +0 a +5). Con el umbral de corte (+12) era el principio de «Vamos» y el verificador marcaba como malo el corte bueno de la v3 en 14,20 s. Las «s» de verdad dan +30 a +38 dB: para ubicar palabras se usa +22. | Prueba con el crudo real: con los tiempos nuevos el verificador aprueba los 8 cortes de la v3 y sigue marcando el de la v2. |
| 2026-11-26 | `de8459f` | X2 | **Que git no deje commitear con el registro viejo o con reglas fuera del repo.** Las pruebas solo corren cuando alguien se acuerda. En esta sesión R3 quedó sin su commit en el registro hasta la tanda siguiente, y una regla escrita en la skill solo se detecta si se corre la suite de skill-rules. | githooks/tests/test_pre_commit.py 6/6, con commits de verdad en una copia del repo: con todo al día el commit pasa; con IMPROVEMENTS.md viejo o un impacto inválido en el index, git no commitea y dice cómo arreglarlo. Revisa lo que está en el index (copia de git checkout-index, también con git commit -a), no el disco: la prueba del Markdown viejo en el index con el disco arreglado falla con el hook anterior y pasa con este (lo marcó Codex en el PR 1). Activado en esta compu con git config core.hooksPath githooks (ruta relativa: cada worktree corre su copia). |

## En curso (1)

### Repo

- **K1. El instalador del kit duplica parte de feedback-doom al actualizar.** Impacto medio. instalar.py «reglas_guardadas» busca «## Mis reglas» con find() en cualquier parte del texto. feedback-doom lo nombra en una oración (línea 60) y no tiene la sección: simulando esa función sobre la skill instalada, la próxima actualización le pegaría 25 líneas de su propio texto al final. Es código del kit (se reemplaza en cada versión), así que no se arregla acá; link_skill_rules.py no cae en ese error porque exige el título en su propia línea. Reproducido con el instalador real (instalar.py, reglas_guardadas y adaptar_a_windows) en kit-check/tests: la skill queda más larga que su copia del instalador. *Próximo paso:* Ya está la red: después de actualizar el kit, python kit-check/check_kit.py detecta el texto repetido y --reparar lo saca (guarda antes una copia en ~/editar-con-ia/respaldos). Falta que Guido le avise a Emi: «En instalar.py, reglas_guardadas busca ## Mis reglas con find() en cualquier parte del texto; en feedback-doom la marca aparece en una oración (línea 60) y la actualización le pega al final 25 líneas de su propio texto. Buscar el título en su propia línea (^## Mis reglas$) lo arregla.» *Origen:* Revisión de las reglas de las skills (26/11/2026).

## Pendiente (23)

### Transcripción

- **T6. reel.py y doom.py subir vuelven a transcribir con el transcriptor del kit.** Impacto medio. Si no se les pasa la transcripción (o es más larga que el video), transcriben con transcribir.py del kit: los subtítulos pueden no coincidir con el borrador aprobado. Hoy se evita transcribiendo el corte con transcription/transcribe.py y pasándolo en «words» y en --transcripcion. *Próximo paso:* Que cortar.py (C1) escriba la transcripción del corte recalculando los tiempos de la del crudo, sin volver a transcribir. *Depende de:* C1. *Origen:* Revisión del flujo completo (26/11/2026).
- **X3. En una habitación silenciosa, la transcripción toma una inhalación como principio de palabra.** Impacto medio. SPEECH_SIBILANT_EXCESS_DB = 22 se midió contra la habitación de EXEN6302, donde las respiraciones llegan a +17 dB. En IMG_4554 (iPhone 17 Pro Max, habitación 22 dB más silenciosa) las respiraciones llegan a +30 dB sobre la habitación: «Podés» empieza en 24,06 s, al principio de una inhalación de 0,35 s, y la voz recién en 24,40; «pero» (30,55–30,87) cae entero sobre una respiración o un susurro sin voz. Para cortar no es grave (el corte deja la respiración), pero el subtítulo aparece antes y el verificador marca de más un corte justo antes de «Podés». *Próximo paso:* Medir los agudos de una palabra contra el nivel de la voz de la grabación (y no solo contra la habitación) o pedir voz sostenida cerca del principio; probarlo con EXEN6302 e IMG_4554. *Origen:* Calibración con IMG_4554 (26/11/2026).
- **Q3. La primera palabra de una frase queda en el silencio antes de la voz.** Impacto bajo. Después de una pausa, el modelo a veces pone la primera palabra antes de tiempo y el ajuste del principio no la corre porque la voz empieza recién después de su fin: «No» en EXEN6302 (25,80 s; la voz a las 26,06) y 7 palabras en IMG_4554 («No» 78,95 s con la voz a las 79,29, «Y» 55,24, «Un» 64,54, «En» 138,98 y 148,50, «Podés», «pero»). El subtítulo sale antes y un corte puesto «adentro» de esa palabra no se come nada (el verificador no lo marca, y está bien). *Próximo paso:* En transcription/word_timing.py, si una palabra después de una pausa no tiene voz adentro, correrla hasta la primera voz de la siguiente y repartir el tramo; con prueba sobre los casos de las dos grabaciones. *Origen:* Calibración con IMG_4554 (26/11/2026).

### Corte

- **C1. Herramienta para cortar el crudo: cortes en silencio, fundidos, lista de cortes y transcripción del corte.** Impacto alto. Hoy Claude arma ffmpeg y cortes.json a mano cada vez, y el verificador encuentra los errores después. *Próximo paso:* cortar.py: ubica cada corte donde la voz se apaga (con verification/voice_analysis.py), fundidos de 12 ms, escribe <crudo>_cut.mp4, <crudo>_cut.cuts.json y <crudo>_cut.words.json con los tiempos recalculados. *Depende de:* T1. *Origen:* Revisión del flujo completo (26/11/2026).
- **C2. Detectar muletillas que el modelo no escribe.** Impacto medio. Parakeet suele omitir los «eh»: los huecos entre palabras donde igual suena voz son candidatos. *Próximo paso:* Listar en el borrador los huecos con voz entre dos palabras (con la máscara de habla de transcription/transcriber.py). *Origen:* Revisión del flujo completo (26/11/2026).

### Sonido

- **S1. Cadena de voz antes de normalizar el volumen.** Impacto alto. En EXEN6302 las pausas están a −37/−39 dB RMS y la voz a −28 dB (≈10 dB). Un filtro de graves a 100 Hz baja la pausa a −43,6 dB y deja la voz en −28,5. El motor solo aplica loudnorm (que también sube el ruido) y reel.py nada. *Próximo paso:* Graves fuera, reducción de ruido suave, compresión y después loudnorm; escuchar el antes y el después. *Origen:* Revisión del flujo completo (26/11/2026).

### Revisión visual

- **V1. Hoja de cuadros con un cuadro por cambio de texto y las zonas de Instagram marcadas.** Impacto medio. Hoy son 24 cuadros de 180×320 tomados cada 1,55 s: no alcanzan para ver huecos o textos encimados. *Origen:* Revisión del flujo completo (26/11/2026).
- **V2. Controlar las zonas de Instagram.** Impacto medio. En la v7, la barra de XP queda entre 90 y 210 px del borde de arriba y el «Seguir» con la manito al borde de la zona de abajo (zonas aproximadas, marcadas a ojo). *Origen:* Revisión del flujo completo (26/11/2026).
- **V3. El motor guarda dónde dibuja cada texto y el verificador lo controla.** Impacto medio. El motor sabe la caja de cada texto en cada cuadro y no la guarda. *Próximo paso:* Que nada se salga del cuadro, caiga en una zona de Instagram, se encime con otro texto o tape la cara (el seguimiento de ojos ya existe). *Depende de:* V2. *Origen:* Revisión del flujo completo (26/11/2026).

### Verificación

- **X1. Calibrar los umbrales con más grabaciones que EXEN6302.** Impacto alto. Todos los umbrales se calibraron con un solo crudo (una voz, un micrófono, una habitación): la «s» de +22 dB y la confianza de 0,85 de la transcripción, y la voz de +9 dB y las «s» de +12 dB del verificador. Los videos son también para la familia, amigos y clientes de Guido, con otras voces y otros lugares. La auditoría ya mostró que el margen más chico es de 1,9 dB (el corte bueno después de «trabajar.»). *Próximo paso:* Juntar 3 o 4 crudos distintos (otra persona, otro micrófono, una habitación con eco o ruido) y repetir la medición de audit/benchmarks/transcription_vs_kit.py y la calibración del verificador con cada uno. *Origen:* Revisión de lo pendiente (26/11/2026).
- **S2. El verificador avisa si el ruido de la habitación está muy cerca de la voz.** Impacto medio. Con un soplido 15 dB debajo de la voz el corte de «profesión» ya no se detecta; el crudo real está a ≈10 dB. *Próximo paso:* Aviso cuando el tono de la habitación queda a menos de 20 dB de la voz. *Origen:* Auditoría, hallazgo 11.
- **Q2. El aire mínimo de 0,30 s después de una palabra compensaba el fin inventado.** Impacto bajo. MIN_TAIL_AFTER_WORD_SECONDS = 0,30 y la regla «dejar 0,4 s después de -sión» de la skill editar-reels existen porque el fin de palabra del kit era falso. Con T1, el fin es el real. *Próximo paso:* Cuando todos los proyectos usen la transcripción precisa, recalibrar el aire mínimo con los cortes reales. *Depende de:* T1. *Origen:* Revisión del flujo completo (26/11/2026).

### Motor kinético

- **M1. Plan del reel por texto y no por número de palabra; tiempos desde la lista de cortes.** Impacto alto. 146 referencias por número de palabra: un «eh» nuevo corre 140. Los 7 cortes están copiados a mano como números. *Origen:* Auditoría, hallazgo 14.
- **M2. Cuadros sueltos rápidos para iterar el diseño.** Impacto medio. 27 s para 5 cuadros; ≈4,5 s con lectura por -ss y cachés de seguimiento y pergaminos (medido). *Origen:* Auditoría, hallazgo 12.
- **M4. Supuestos de esta grabación: cara fija, video no vertical estirado, máscara por saturación.** Impacto medio. FACE_SOURCE_POINT = (650, 650); con otra grabación la cara cae a 300–406 px del lugar pedido. Un círculo de una grabación horizontal llega 3,16 veces más alto que ancho. *Origen:* Auditoría, hallazgo 11.
- **M6. Portabilidad: fuentes de Windows.** Impacto medio. Las fuentes salen de C:/Windows/Fonts (en Mac o Linux no anda). La otra mitad ya está: desde el 26/11/2026 el motor escribe las rutas de la lista de cortes con «/» (antes, reel_v7.cortes.json decía «..\\..\\2 Crudos\\EXEN6302.MP4»). *Origen:* Auditoría, hallazgo 10.
- **M3. Render completo más rápido.** Impacto bajo. ≈32–35 s menos de 185 s con los arreglos medidos uno por uno. *Origen:* Auditoría, hallazgo 13.
- **M5. El lector de cuadros congela el video sin avisar.** Impacto bajo. Con un mp4 cortado a la mitad devuelve los últimos cuadros repetidos sin error. *Origen:* Auditoría, hallazgo 15.
- **M7. Reels a 25 cuadros por segundo desde un crudo de 30.** Impacto bajo. Se descarta 1 de cada 6 cuadros. No se miró en el video. *Próximo paso:* Renderizar una versión a 30 y compararlas. *Origen:* Revisión del flujo completo (26/11/2026).
- **M8. Literales sin nombre y módulos con varias responsabilidades.** Impacto bajo. 384 números sin nombre dentro de funciones; contratos escritos dos veces («.cortes.json», claves del manifiesto, −14 LUFS, 1080×1920). *Origen:* Auditoría, hallazgo 16.

### Estilos y assets

- **E1. Pasar las reglas medibles de los estilos a chequeos o pruebas.** Impacto medio. El estilo kinético juntó 14 reglas en dos días; las medibles (zonas, textos encimados, escenas repetidas) pueden controlarse solas, como ya pasa con los huecos entre palabras y las manitos. *Origen:* Revisión del flujo completo (26/11/2026).
- **E2. emi_classic deja de pedir copiar la lista de cortes a mano.** Impacto bajo. reel.py del kit no escribe <reel>.cuts.json. *Depende de:* C1. *Origen:* Revisión del flujo completo (26/11/2026).
- **E3. Un plan de ejemplo del motor dentro del repo.** Impacto bajo. El único ejemplo vive en 3 Editados/, que git ignora: un clon de slate no tiene cómo usar el motor. *Origen:* Auditoría, hallazgo 14.

## Equivalencias de nombres (26/11/2026)

Los archivos y carpetas del repo pasaron a inglés y a minúsculas. El informe de la auditoría y sus reproducciones citan los nombres de antes, que son los del commit auditado.

| Antes | Ahora |
|---|---|
| `Verificacion/` | `verification/` |
| `Verificacion/audio_voz.py` | `verification/voice_analysis.py` |
| `Verificacion/chequeos.py` | `verification/checks.py` |
| `Verificacion/hook_antes_de_subir.py` | `verification/pre_upload_hook.py` |
| `Verificacion/informe.py` | `verification/terminal_report.py` |
| `Verificacion/umbrales.py` | `verification/thresholds.py` |
| `Verificacion/verificar_reel.py` | `verification/verify_reel.py` |
| `Verificacion/tests/test_verificacion.py` | `verification/tests/test_verification.py` |
| `Estilos/` | `styles/` |
| `Estilos/estilo_kinetico/` | `styles/kinetic/` |
| `Estilos/estilo_emi_clasico/` | `styles/emi_classic/` |
| `Estilos/<estilo>/ESTILO.md` | `styles/<estilo>/STYLE.md` |
| `Estilos/estilo_kinetico/tests/test_estilo_kinetico.py` | `styles/kinetic/tests/test_kinetic_style.py` |
| `Personas/` | `profiles/` |
| `Assets/` | `assets/` |
| `Assets/exportar_assets.py` | `assets/export_assets.py` |
| `Assets/LEEME.md` | `assets/README.md` |
| `Assets/tests/test_exportar_assets.py` | `assets/tests/test_export_assets.py` |
| `auditoria/` | `audit/` |
| `auditoria/INFORME.md` | `audit/REPORT.md` |
| `auditoria/salidas/` | `audit/outputs/` |
| `auditoria/repro/comun.py` | `audit/repro/common.py` |
| `auditoria/repro/correr_todo.py` | `audit/repro/run_all.py` |
| `auditoria/repro/calibracion.py` | `audit/repro/calibration.py` |
| `auditoria/repro/errores_silenciosos.py` | `audit/repro/silent_errors.py` |
| `auditoria/repro/hook_casos.py` | `audit/repro/hook_cases.py` |
| `auditoria/repro/literales.py` | `audit/repro/literals.py` |
| `auditoria/repro/mutaciones.py` | `audit/repro/mutations.py` |
| `auditoria/repro/perfil_render.py` | `audit/repro/render_profile.py` |
| `auditoria/repro/portabilidad.py` | `audit/repro/portability.py` |
| `auditoria/repro/prototipos_rendimiento.py` | `audit/repro/performance_prototypes.py` |
| `auditoria/repro/supuestos.py` | `audit/repro/assumptions.py` |
| `auditoria/repro/datos/` | `audit/repro/data/` |
| `Estilos/<estilo>/config_reel.json` | `styles/<estilo>/reel_config.json` |
| `Assets/robotito/` | `assets/robot/` |
| `Assets/robotito/dibujado/` | `assets/robot/drawn/` |
| `Assets/robotito/pixel/otras_versiones/` | `assets/robot/pixel/other_versions/` |
| `robotito_<vestuario>_<pose>.png (traje, profesor · parado, saluda, corre_1, corre_2, apunta)` | `robot_<outfit>_<pose>.png (suit, teacher · idle, wave, run_1, run_2, point)` |
| `Assets/manitos/manito_pixel.png` | `assets/hands/hand_pixel.png` |
| `Assets/manitos/manito.png` | `assets/hands/hand.png` |
| `Assets/manitos/manito_te_senala.png` | `assets/hands/hand_pointing_at_you.png` |
| `Assets/juego/level_up.png` | `assets/game/level_up.png` |
| `Assets/juego/mas_xp.png` | `assets/game/plus_xp.png` |
| `Assets/juego/estrellita.png` | `assets/game/star.png` |
| `Assets/juego/cronometro_pixel.png` | `assets/game/stopwatch_pixel.png` |
| `Assets/juego/barra_xp.png` | `assets/game/xp_bar.png` |
| `Assets/objetos/boton_seguir.png` | `assets/objects/follow_button.png` |
| `Assets/objetos/boton_siguiendo.png` | `assets/objects/following_button.png` |
| `Assets/objetos/cronometro.png` | `assets/objects/stopwatch.png` |
| `Assets/objetos/cursor.png` | `assets/objects/cursor.png` |
| `Assets/objetos/documento_<tipo>.png` | `assets/objects/document_<kind>.png` |
| `Assets/guido/instagram/perfil.json` | `assets/guido/instagram/profile.json` |
| `Assets/guido/instagram/foto_perfil.png` | `assets/guido/instagram/profile_photo.png` |
| `<reel>.cortes.json (se sigue leyendo)` | `<reel>.cuts.json` |
| `3 Editados/<proyecto>/proyecto.txt (se sigue leyendo)` | `3 Editados/<proyecto>/project.txt` |
| `<carpeta del reel>/revision/<reel>_cuadros.jpg` | `<carpeta del reel>/review/<reel>_frames.jpg` |
| `3 Editados/<proyecto>/cuadros_v<N>/` | `3 Editados/<proyecto>/frames_v<N>/` |
| `3 Editados/<proyecto>/<crudo>_corte.mp4` | `3 Editados/<proyecto>/<crudo>_cut.mp4` |
