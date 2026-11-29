# Auditoría técnica de slate

**Commit auditado:** `ba018ef` (Crear slate: motor kinético, verificador y reglas de edición) · **Fecha:** 26/11/2026
**Alcance:** `Estilos/estilo_kinetico/`, `Verificacion/`, `.claude/settings.json`, `CLAUDE.md`; el contrato con el kit
(`doom.py`, `escala.py`, `estudio.py`, `placas.py`, `reel.py`, `instalar.py` en `~/editar-con-ia/`) y el único consumidor del
motor, `3 Editados/EXEN6302/reel_plan.py` en su versión 5 (la que renderizó `reel_v5.mp4`).
La auditoría no cambió código: todo lo de esta carpeta es nuevo (se commiteó después, en `ea6c298`).

> El árbol de trabajo cambió durante la auditoría (otra sesión sumó `robot.py`, tocó `constants.py`, `graphics.py` y
> `CLAUDE.md`, y pasó `reel_plan.py` a la v6). Por eso las reproducciones no usan el árbol de trabajo: exportan `ba018ef`
> con `git archive` a una carpeta temporal y usan una copia exacta del plan v5
> (`audit/repro/data/reel_plan_v5.py`: 212 líneas y 13.413 bytes, igual que el original).

> **Nombres de archivo (26/11/2026):** después de esta auditoría los archivos y carpetas del repo pasaron a inglés y a
> minúsculas (`Verificacion/` → `verification/`, `Estilos/estilo_kinetico/` → `styles/kinetic/`, `auditoria/` → `audit/`…).
> Este informe cita los nombres del commit auditado, que son los que siguen usando las reproducciones. La tabla completa de
> equivalencias y lo que se hizo después está en [`IMPROVEMENTS.md`](IMPROVEMENTS.md). Para correr las reproducciones sobre
> el estado con los arreglos: `AUDITORIA_COMMIT=despues` (exporta `59aa08a`); `AUDITORIA_COMMIT=arbol` ya no sirve.

## Criterio de aceptación

| Pedido | Resultado |
|---|---|
| Las dos suites en verde | En el commit, **16/16** y **13/13**; en el árbol de trabajo, **24/24** (la otra sesión sumó pruebas) y **13/13**. Corridas con `PYTHONIOENCODING=utf-8`: sin esa variable las dos terminan con `UnicodeEncodeError` y código 1 aunque las pruebas pasen (hallazgo 8). |
| Calibración v2 / v3 / v5 con los cortes reales | **v2 falla** (corte en 35,49 s del crudo, 0,11 s después de «profesión.», «s» +32 dB), **v3 y v5 pasan**. De punta a punta, `verificar_reel.py` devuelve 1 / 0 / 0. Los tramos de la v2 (no tenía `.cortes.json`) se reconstruyeron alineando su audio con el crudo; el método da 8 ms de error máximo contra el manifiesto real de la v3. |
| Cada hallazgo con archivo:línea y una reproducción | Sí: un script por tema en `audit/repro/`. Todo junto: `run_all.py` (≈ 6 min) guarda cada salida en `audit/outputs/`. |
| Verificación independiente | Un subagente con contexto nuevo intentó refutar 11 afirmaciones leyendo el código del commit y probándolas: **no pudo refutar ninguna** y encontró casos más graves, que ya están sumados y reproducidos acá (ver al final). |

## Cómo reproducir

Desde la raíz del repo, con el Python del kit (`~/editar-con-ia/python/Scripts/python.exe` en Git Bash, o
`& "$HOME\editar-con-ia\python\Scripts\python.exe"` en PowerShell; abajo dice `python` para abreviar):

| Script | Qué muestra | Tiempo |
|---|---|---|
| `python audit/repro/run_all.py [--rapido]` | Todo lo de abajo en orden, más las dos suites en el commit y en el árbol | ≈ 6 min |
| `hook_cases.py` | 28 formas de pedir subidas (Bash y PowerShell) contra `run(payload)`, el hook como proceso con datos rotos y con la carpeta movida | 5 s |
| `calibration.py` | Reconstrucción de la v2, chequeo de cortes v2/v3/v5, margen de los umbrales, CLI de punta a punta, hook con la v2 real | 40 s |
| `assumptions.py` | Punto de la cara fijo, máscara con otra pared, umbrales con ruido, índices y tiempos de corte del plan, imagen estirada | 25 s |
| `portability.py` | `git grep` de rutas absolutas, fuentes sin `C:/Windows/Fonts`, manifiesto con `\`, hook de otra carpeta | 3 s |
| `claude_md.py` | Qué reglas de `CLAUDE.md` borra la próxima actualización del kit | 1 s |
| `silent_errors.py` | Lector de cuadros que congela el video sin avisar; `--cortes` mal escrito | 5 s |
| `literals.py` | Números sin nombre por módulo, contratos duplicados, costo del plan | 1 s |
| `mutations.py` | 28 cambios a propósito en una copia del commit: qué test falla con cada uno | 90 s |
| `performance_prototypes.py` | Cada arreglo de rendimiento medido antes/después con cuadros reales | 3 min |
| `render_profile.py cuadros 1.0 8.4 14.5 22.5 29.5` / `completo` | cProfile del render (el completo escribe el mp4 en una carpeta temporal) | 30 s / 3,5 min |

Ninguno escribe en `2 Crudos`, `3 Editados`, `Estilos/` ni `Verificacion/`: todo va a carpetas temporales nuevas.
Ninguno sube nada: el hook se prueba llamando a `run(payload)` o pasándole el JSON por stdin.

---

## Hallazgos, de mayor a menor impacto

### 1. El hook deja pasar subidas sin verificar según cómo se escriba el comando — **alto**

**Dónde:** `Verificacion/hook_antes_de_subir.py`
- `:73` `if video is None and not argument[:1].isdigit()`: un video cuya ruta empieza con un número se ignora. Eso
  incluye la ruta relativa natural desde la raíz del proyecto, `"3 Editados/<proyecto>/reel_v1.mp4"` (las tres carpetas
  del proyecto empiezan con un número). El filtro existe para saltear el `2>` de `2>&1`.
- `:68-72` toda opción que empieza con `--` se salta junto con el token siguiente: `--titulo=v1 reel.mp4` se come el video.
- `:29-31` solo entiende `$HOME`; `${HOME}`, `$env:USERPROFILE` y cualquier variable (`"$V"`, `"$f"` de un `for`) quedan como texto.
- `:59` `cd`/`Set-Location` toman el token siguiente tal cual: `Set-Location -Path "<carpeta>"` usa `-Path` como carpeta,
  y `cd C:\carpeta;` (sin comillas) se queda con el `;`. `Push-Location` y `(cd …)` no se reconocen.
- `:63` y `:87` solo reconocen `doom.py` como texto literal: `"$DOOM"`, `$doom` o `python -m doom` no se detectan.
- `:95` `if not os.path.exists(video): continue`: si la ruta que armó el hook no existe, deja pasar sin decir nada.

El parser reimplementa a mano la gramática de `argparse` de `doom.py:616-621`, que acepta `--opcion=valor`, opciones
antes del video y abreviaturas (`--trans`).

**Reproducción:** `python audit/repro/hook_cases.py`
```
 4. FUGA  Bash · forma de las skills con la ruta relativa «3 Editados/…»     (deja pasar, código 0)
 5. FUGA  Bash · nombre de archivo que empieza con un número
 6. FUGA  Bash · --titulo=… antes del video
 8. FUGA  Bash · ruta con ${HOME} (con llaves)
 9. FUGA  Bash · doom.py guardado en una variable
10. FUGA  Bash · python -m doom
13. FUGA  Bash · el video en una variable
14. FUGA  Bash · bucle for sobre los videos
17. FUGA  PowerShell · cd carpeta; (sin comillas)
18. FUGA  PowerShell · Set-Location -Path
19. FUGA  PowerShell · Push-Location
20. FUGA  PowerShell · ruta con $env:USERPROFILE
Subidas malas que pasan sin verificar: 20  (17 de 22 formas de escribir el comando + 3 caídas del hook, hallazgo 7)
```
Confirmado también **con el hook real de Claude Code** (sin subir nada, con `echo`): la ruta absoluta del reel cortado quedó
bloqueada (`PreToolUse:Bash hook error: … 1 problema(s)`), y el mismo comando con `"3 Editados/X/cortado.mp4"` corrió.

**Por qué importa:** la forma que indican las skills y el `LEEME.md` del kit (`$PY $H/doom.py subir "<video>"`) con la
ruta relativa que Claude escribe desde la raíz del proyecto es justamente una de las que se escapan.

**Arreglo mínimo:** (1) en el hook, parsear los argumentos con la misma definición de `argparse` que `doom.py:616-620`
(`parse_known_args` sobre los tokens que siguen a `subir`) en vez del bucle a mano; (2) expandir variables con
`os.path.expandvars` además de `$HOME`; (3) **fallar cerrado**: si el comando menciona la subida y no se encuentra un
video existente, bloquear con «no encontré el video: pasá la ruta absoluta entre comillas»; (4) reconocer `-m doom`.

### 2. El chequeo de cortes se apaga sin avisar cuando falta `<reel>.cortes.json`, y `reel.py` nunca lo escribe — **alto**

**Dónde:** `Verificacion/chequeos.py:165-166` (sin manifiesto devuelve **aviso**, no error), `:231` (lo busca al lado del
reel), `Verificacion/hook_antes_de_subir.py:104` (solo bloquea con errores; los avisos no se muestran),
`~/editar-con-ia/herramientas/reel.py:152-156` (escribe solo `<reel>.words.json`) y `CLAUDE.md:45` del commit, que pide
guardar el manifiesto «junto al video cortado», no junto al reel. El motor kinético sí lo copia
(`Estilos/estilo_kinetico/render.py:97-114`), así que el hueco queda en los reels de `reel.py` y del resto de las skills.

**Reproducción:** `python audit/repro/calibration.py`, sección 5, con la **v2 real** (la que tiene «profesión» cortada):
```
sin .cortes.json: deja pasar, sin decir nada (código 0, 1.2 s)
con .cortes.json: bloquea (código 2, 1.1 s)
```
Y `silent_errors.py`, sección 2: `verificar_reel.py reel.mp4 --cortes reel.cortes.jsn` (ruta mal escrita) termina con
código 0 y solo `⚠ Cortes: no hay lista de cortes`.

**Por qué importa:** el chequeo de cortes es la razón de ser del verificador, y todo reel hecho con `reel.py` del kit
(v1, v2 y v3 de EXEN6302) queda sin él. La v2 pasaría el hook hoy.

**Arreglo mínimo:** que la falta de manifiesto sea **error** en reels 1080×1920, con un mensaje que diga cómo crearlo
(copiar `<corte>.cortes.json` como `<reel>.cortes.json`, o un solo tramo `[0, duración]` si no hubo cortes); que
`--cortes` con una ruta inexistente sea error; y corregir `CLAUDE.md:45` («copialo como `<reel>.cortes.json`», con la
forma de los segmentos: pares `[inicio, fin]` en segundos del crudo).

### 3. El hook aplica las reglas de reel a cualquier subida: bloquea carruseles, historias y videos horizontales — **alto**

**Dónde:** `Verificacion/hook_antes_de_subir.py:92-104` llama a `verify_reel` para toda subida;
`Verificacion/chequeos.py:57-67` exige 1080×1920 y audio, `:70-76` como máximo 200 MB, y `:79-85` falla si el video no
tiene audio, error que el hook convierte en bloqueo (`:101-103`). `CLAUDE.md:49` pide no desactivar el hook.

**Reproducción:** `python audit/repro/hook_cases.py`, casos 24 a 26:
```
24. FALSO POSITIVO  Carrusel 1080×1350 bien hecho (--skill carrusel-podcast) · ✘ Formato: mide 1080×1350 y tiene que ser 1080×1920
25. FALSO POSITIVO  Video horizontal 1920×1080 bien hecho (--skill podcast)  · ✘ Formato: mide 1920×1080 y tiene que ser 1080×1920
26. FALSO POSITIVO  Historias sin audio 1080×1920 (el revision.mp4 de placas.py) · No pude verificar …: ffmpeg no devolvió el volumen integrado
```
El caso 26 es el flujo normal: `placas.py:361-363` arma `revision.mp4` sin audio (`concat=…:v=1:a=0`) y la skill
`carruseles-e-historias` (`SKILL.md:27`) manda subir justamente ese archivo.

**Por qué importa:** `carrusel-de-video`, `carruseles-e-historias`, `editar-podcast` y `toolkit-youtube` no pueden subir a
DOOM en este proyecto sin desactivar el hook, que `CLAUDE.md` prohíbe. Los bloqueos falsos además empujan a buscar
atajos, y el hallazgo 1 muestra que los atajos son triviales. Si se arreglara solo el formato, un podcast de una hora haría
que el análisis de voz use del orden de 4 GB y pasara el timeout de 180 s (estimado del código, no medido).

**Arreglo mínimo:** verificar solo cuando la subida es un reel (`--skill reel`, o el video mide 1080×1920 y tiene audio) y
dejar pasar el resto.

### 4. Hay subidas a DOOM que nunca pasan por el hook — **alto**

**Dónde:** `~/editar-con-ia/herramientas/escala.py:676-690` (`hacer` y el ayudante de «Renderizar con Claude») y
`:1011-1017` (`cortado`) llaman a `doom.py subir` con `subprocess` desde Python; `estudio.py:101-119` sube archivos (también
mp4) directo a la API de DOOM. El hook solo mira los comandos de las herramientas `Bash|PowerShell`
(`.claude/settings.json:5`) y solo si el comando contiene «doom.py» (`hook_antes_de_subir.py:87`).

**Reproducción:** `hook_cases.py`, caso 12 (`escala.py hacer mi-tablero pedido-1 --video "<reel cortado>"` → deja pasar),
y la lectura de `escala.py:676-690` y `estudio.py:101-119`. El ayudante de escala corre en segundo plano y sube solo: ni
siquiera hay un comando que mirar.

**Por qué importa:** es el flujo que sube videos sin nadie mirando (variantes armadas cortando piezas), justo donde más
sirve verificar.

**Arreglo mínimo:** el código del kit no se puede cambiar (se reemplaza en cada actualización); dentro del repo, que el
hook trate `escala.py hacer … --video X` y `escala.py cortado` como subidas (verificar `X` cuando viene), y que
`CLAUDE.md` diga que lo que sube el ayudante o el Estudio no pasa por la verificación.

### 5. Mover, renombrar o clonar la carpeta del proyecto bloquea todos los comandos (o apaga el hook) — **alto**

**Dónde:** `.claude/settings.json:9,11` apunta al Python de esta compu (`C:/Users/guido/editar-con-ia/python/Scripts/python.exe`)
y al script por ruta absoluta (`C:/Users/guido/Documents/Editar con IA/Verificacion/hook_antes_de_subir.py`).

**Reproducción:** `hook_cases.py`, sección 4, y `portability.py`, sección 4:
```
comando «ls» con el hook apuntando a C:\Users\guido\Documents\Editar con IA (movida)\Verificacion\hook_antes_de_subir.py
Python sale con código 2: …python.exe: can't open file '…hook_antes_de_subir.py': [Errno 2] No such file or directory
copia del repo en <carpeta temporal>: su hook correría C:\Users\guido\Documents\Editar con IA\Verificacion\hook_antes_de_subir.py
→ el script de OTRA carpeta (la original), no el de la copia
```
Python sale con **2** cuando no encuentra el script, y para Claude Code el 2 significa «bloquear»
([documentación de hooks](https://code.claude.com/docs/en/hooks)). Tres casos:
- **La carpeta se mueve o se renombra** (mismo usuario): ningún comando de Bash ni de PowerShell corre en el proyecto
  hasta editar `settings.json` a mano.
- **Otra copia del repo con la original todavía en su lugar** (por ejemplo, si tu novia clona slate en otra carpeta del
  mismo usuario): el hook de la copia ejecuta el código de la carpeta original, que puede ser otra versión.
- **Otra compu, otro usuario de Windows o Mac/Linux:** ese `python.exe` no existe; el comando no arranca, que según la
  documentación es un error que no bloquea: todas las subidas pasan sin verificar.

**Arreglo mínimo:** la ruta del script con `${CLAUDE_PROJECT_DIR}` (la documentación lo admite en la forma con `args`) y
el Python de cada compu en `.claude/settings.local.json` (que git ignora), o un lanzador chico que busque el Python del kit
en `python/Scripts/python.exe` o `python/bin/python`.

### 6. La próxima actualización del kit borra de `CLAUDE.md` las reglas de verificación y de git — **medio**

**Dónde:** `CLAUDE.md:29` (bullet «Git») y `CLAUDE.md:43-50` («Verificar siempre, en cada paso») están antes de
`## Mi estilo` (`CLAUDE.md:98`); `instalador/instalar.py:514-517` (`unir_claude_md`) y `:528-545` (`poner_al_dia`)
reescriben todo lo anterior a esa marca con el texto nuevo del kit.

**Reproducción:** `python audit/repro/claude_md.py`
```
huella guardada por la instalación del kit (~/editar-con-ia/.claude-md): b560c86a9f3e6319
huella del CLAUDE.md del commit:                                        837d8e6e6a3187be
huella del commit sin el bullet «Git» ni «Verificar siempre»:            b560c86a9f3e6319 → son agregados a mano encima del texto del kit
SE PIERDE **Git:** · SE PIERDE ## Verificar siempre · SE PIERDE hook_antes_de_subir.py · SE PIERDE verificar_reel.py
```
El instalador deja un respaldo y una nota «PARA CLAUDE» (porque la huella cambió), pero el `CLAUDE.md` activo queda sin
esas reglas hasta que alguien las mueva. El hook sigue andando (`.claude/` no se toca), pero Claude deja de saber que
tiene que correr el verificador. Hallazgo aportado por la sesión que pidió la auditoría y reproducido acá; en el árbol de
trabajo esa sesión ya movió las dos partes debajo de `## Mi estilo` (sin commitear).

**Arreglo mínimo:** mover esas dos partes debajo de `## Mi estilo` (es lo que ya está hecho en el árbol de trabajo).

### 7. Una excepción inesperada del hook deja pasar la subida — **medio**

**Dónde:** `Verificacion/hook_antes_de_subir.py:101` captura solo `RuntimeError, OSError, KeyError, ValueError`, y
`main()` (`:117-126`) no envuelve `run()`. Un `TypeError` termina el proceso con código 1, y solo el 2 bloquea: con
cualquier otro el comando sigue ([documentación de hooks](https://code.claude.com/docs/en/hooks)).

**Reproducción:** `hook_cases.py`, sección 3 (el hook como proceso, igual que Claude Code):
```
FALLA ABIERTO cortes.json con los segmentos como objetos {start, end} (Claude los escribe a mano) → código 1 · TypeError: '<' not supported between instances of 'float' and 'str'
FALLA ABIERTO cortes.json con "segmentos": null → código 1 · TypeError: 'NoneType' object is not iterable
FALLA ABIERTO transcripción con "start": null (artificial: el transcriptor del kit no la escribe) → código 1
```
El primero es realista: Claude escribe el manifiesto a mano y `CLAUDE.md:45` no dice qué forma tienen los segmentos.
Confirmado en vivo: el `echo` de una subida con la transcripción rota corrió sin bloqueo. El hook queda así sin una regla
única: los errores que atrapa bloquean, los que no atrapa dejan pasar, y la ruta que no encuentra deja pasar en silencio.

**Arreglo mínimo:** en `main()`, `except Exception as error` → mensaje con el error por stderr y `EXIT_BLOCK`; validar la
forma del manifiesto con un mensaje claro.

### 8. Las dos suites (y el final del render) se caen si la salida no es una consola UTF-8 — **medio**

**Dónde:** los `print` de `run_all` en `Estilos/estilo_kinetico/tests/test_estilo_kinetico.py:226,229` y
`Verificacion/tests/test_verificacion.py:156,159` imprimen ✔/✘ sin reconfigurar stdout. El mismo patrón está en
`Estilos/estilo_kinetico/render.py:136` y `:150` (el ✔ final del render y de los cuadros sueltos). `verificar_reel.py:25-29`
y el `ff.py` del kit sí lo resuelven.

**Reproducción:**
```
$ ~/editar-con-ia/python/Scripts/python.exe Verificacion/tests/test_verificacion.py > /dev/null; echo $?
UnicodeEncodeError: 'charmap' codec can't encode character '\u2718' in position 2   →   1
$ PYTHONIOENCODING=utf-8 ~/editar-con-ia/python/Scripts/python.exe Verificacion/tests/test_verificacion.py | tail -1
13/13 pruebas pasaron
```
Lo mismo pasa al capturar la salida desde Claude (Git Bash o PowerShell, que la leen por un pipe): así arrancó esta
auditoría, con las dos suites en rojo.

**Por qué importa:** la red de seguridad da rojo falso en cuanto la salida se redirige, y la primera excepción tapa el
resultado real. En el render, el ✔ final rompe con código 1 *después* de escribir el mp4: al principio lo deduje del
código, y después lo confirmó la prueba nueva del motor (ver «Después de los arreglos»).

**Arreglo mínimo:** el mismo `reconfigure(encoding="utf-8", errors="replace")` de `verificar_reel.py:25-29` al principio de
los dos runners y de `render.py`.

### 9. Los tests no protegen la mitad de lo importante: sobreviven 20 de 28 mutaciones — **medio**

**Reproducción:** `python audit/repro/mutations.py` (copia del commit en una carpeta temporal; el repo no se toca).

| Comportamiento | Detectadas | Mutaciones que **sobreviven** (ningún test falla) |
|---|---|---|
| Espacio entre palabras | 1 de 3 | `WORD_SPACE_EM` 0,20 → 0,80 (huecos grandes en todo texto); letras dibujadas más separadas que el ancho medido (`typography.py:93`): las palabras se pisan |
| Líneas sin encimarse | 1 de 2 | `STACK_LINE_ADVANCE_EM` 0,80 → 0,40: las pilas se enciman (solo hay test de encimado para títulos) |
| Cortes que se comen palabras | 2 de 7 | `SIBILANT_EXCESS_DB` 12 → 40 (la «s» de «profesión», +32 dB, deja de contar); `VOICE_EXCESS_DB` 9 → 5 (el corte bueno de «trabajar», +7 dB, pasa a ser error); la «fuente» del manifiesto resuelta desde la carpeta actual (`chequeos.py:170`); no buscar `<reel>.cortes.json` (`:231`); `render.py:112` sin reescribir rutas |
| Final con la última palabra completa | 2 de 2 | — |
| Bloqueo del hook | 1 de 7 | `EXIT_BLOCK` 2 → 1 (Claude Code ya no bloquearía); mensaje por stdout en vez de stderr; sin traducir `/c/Users/...` de Git Bash; sin `$HOME`; error de verificación → dejar pasar; ignorar los errores de cortes |
| Formato, peso y volumen | 0 de 3 | aceptar cualquier tamaño, cualquier peso, cualquier volumen |
| Texto detrás de la persona | 0 de 2 | `Image.composite` con los argumentos invertidos (`render.py:58`); `SATURATION_THRESHOLD` 0,17 → 0,60 (la piel deja de ser persona) |
| Mezcla de sonido | 0 de 1 | sin el límite de pico (`sound.py:111-113`) |

Por qué sobreviven: el test de rutas de Git Bash solo mira que la ruta *termine* en `EXEN6302/reel_v5.mp4`
(`test_verificacion.py:100`), así que `C:\c\Users\…` también pasa; los tests del hook comparan contra la constante
`EXIT_BLOCK` y nunca llaman a `main()`; y el test del encuadre (`test_estilo_kinetico.py:51-55`) pone la marca justo en
`FACE_SOURCE_POINT`, así que no puede detectar el supuesto del hallazgo 11.

**Arreglo mínimo (tests, no features):** correr el hook como proceso con el JSON por stdin y exigir código 2 y el motivo
en stderr; un `cd /c/...` con una carpeta temporal real; un reel sintético con `.cortes.json` al lado que tenga que
bloquearse; los umbrales con valores cerca del límite (una «s» a +20 dB tiene que marcarse, un golpe a +8 dB no); un tope
del hueco entre palabras en em; `_compose` con una máscara.

### 10. Portabilidad: fuentes, manifiesto y rutas de Windows — **medio**

**Dónde y reproducción:** `python audit/repro/portability.py`
- `Estilos/estilo_kinetico/constants.py:36-41`: todas las fuentes salen de `%WINDIR%/Fonts` (Arial, Arial Black, Times,
  Segoe UI), y `typography.py:37-42` no tiene alternativa. Sin esa carpeta:
  `RuntimeError: typography.load_font: no se pudo abrir la fuente «…\Fonts\arialbd.ttf»` en la primera palabra. En Mac
  los archivos se llaman distinto; en Linux, con las fuentes de Microsoft instaladas, podría encontrar Arial y Times pero
  no Segoe UI. El kit trae Poppins, Apfel Grotezk y Plus Jakarta Sans, ninguna de esas.
- `Estilos/estilo_kinetico/render.py:112`: `os.path.relpath` escribe el manifiesto con `\` en Windows
  (`reel_v5.cortes.json`: `"..\\..\\2 Crudos\\EXEN6302.MP4"`); en Mac/Linux esa ruta no existe y la verificación falla.
- `CLAUDE.md:48` da solo la ruta de Python de Windows, aunque `CLAUDE.md:17` dice que las skills son para Mac.
- No es problema: `ffmpeg` (`video_io.py:7-9`, `umbrales.py:4-7`) apunta a `~/editar-con-ia/bin`, y el instalador
  lo crea en los tres sistemas (`instalador/instalar.py:300-317`).
- Las rutas de `.claude/settings.json` son el hallazgo 5.

**Arreglo mínimo:** fuentes con una lista de rutas por sistema (Windows, `/System/Library/Fonts/Supplemental`,
`/Library/Fonts`, `/usr/share/fonts`) y un error claro; `Path(...).as_posix()` al escribir el manifiesto.

### 11. Supuestos que solo valen para este crudo — **medio**

**Reproducción:** `python audit/repro/assumptions.py` y `calibration.py` (sección 3).
- **Punto de la cara fijo.** `constants.py:85` `FACE_SOURCE_POINT = (650, 650)` es la cara de EXEN6302, y
  `framing.py:29,41-42` la usa para todos los encuadres. El plan mide los ojos (`EYE_TRACKING_START`) y el motor los
  sigue cuadro a cuadro, pero esa posición solo se usa para los recuadros amarillos y la máscara, no para el encuadre.
  Con los ojos en (654, 639), la cara cae a 13–17 px del lugar pedido; con otra grabación (ojos en (430, 820)), a
  **300–406 px**.
- **Grabación vertical.** `video_io.py:26` escala cualquier fuente a 1080×1920 sin respetar la proporción: un círculo de
  600×600 de una grabación horizontal llega como **337×1065** (3,16 veces más alto que ancho).
- **Máscara por saturación.** `segmentation.py:13-16` separa persona y pared por saturación. Con el mismo cuadro y la
  pared pintada de beige, **el 27 % de la pared pasa a contar como persona**, y ahí el texto «detrás de la cabeza» no se ve
  (las imágenes quedan en la carpeta temporal que imprime el script).
- **Umbrales del verificador.** Probados con ruido y música sumados al audio real, con los cortes reales: la v3 nunca da
  falsos positivos y la v2 se sigue detectando con música hasta 10 dB debajo de la voz y con soplido hasta 20 dB. Con un
  **soplido 15 dB debajo de la voz** (una habitación ruidosa) el corte de «profesión» ya no se detecta. El margen más
  chico está del otro lado: el corte bueno después de «trabajar.» queda a **1,9 dB** de contar como palabra cortada
  (voz +7,1 dB contra un umbral de +9). Otra voz u otro micrófono pueden darlo vuelta.

**Arreglo mínimo:** el punto de la cara como parámetro del plan (o tomado del seguimiento de ojos); recortar al centro en
vez de estirar (como hace `reel.py` del kit con `force_original_aspect_ratio=increase,crop`); avisar cuando el borde del
cuadro es saturado (la máscara no va a funcionar); en el verificador, avisar si el tono de la habitación queda a menos de
20 dB de la voz («no puedo asegurar los cortes con tanto ruido»).

### 12. Iterar el diseño es lento: «cuadros sueltos» tarda 27–29 s y podría tardar ≈ 4,5 s — **medio**

**Perfil:** `python -m cProfile reel_plan.py cuadros 1.0 8.4 14.5 22.5 29.5` → **27,5 s para 5 cuadros**:
- `render.py:143-149`: lee y decodifica **todos** los cuadros hasta el último pedido (740 cuadros a 1080×1920 con el
  filtro de color para sacar 5): 14,4 s.
- `scenes.py:215` → `graphics.make_parchment`: los dos pergaminos del mapa se generan al importar el plan, en cada
  corrida, aunque los cuadros pedidos no tengan mapa: 4,8 s.
- `render.py:80` → `tracking.py:57`: el seguimiento de ojos lee y recorre el video entero en cada corrida: 4,6 s.

**Prototipos medidos** (`performance_prototypes.py`, secciones 1 y 2):

| Arreglo | Antes | Después | Diferencia de imagen |
|---|---|---|---|
| Leer cada cuadro con `ffmpeg -ss` antes de `-i` | 21,9 s | 8,8 s | media ≤ 0,21/255, 0 % de píxeles con más de 8 |
| Guardar el seguimiento de ojos en un `.npy` | 4,8 s | 3 ms | idéntico |
| Guardar los pergaminos en PNG | 4,8 s | 0,10 s | idéntico |
| **«reel_plan.py cuadros» de 5 cuadros** | **27,3 s** | **≈ 4,6 s** (−83 %) | |

(Números de `audit/outputs/prototipos_rendimiento.txt`; otra corrida dio 28,7 s → 4,5 s.)

**Arreglo mínimo:** un `FrameReader` con tiempo de inicio para los cuadros sueltos; cachés en disco con clave por
archivo de entrada (ruta, tamaño, fecha) y parámetros.

### 13. El render completo: los 3 puntos más caros y cuánto se ganaría — **bajo**

**Perfil:** `render_profile.py completo` → 185 s para 932 cuadros (≈ 200 ms por cuadro); `_compose` se lleva 162 s.

| # | Punto caro (perfil) | Costo | Arreglo prototipado | Medido | Ahorro en el render |
|---|---|---|---|---|---|
| 1 | Tarjetas del mapa: `scenes.py:252-277`. Cada cuadro encuadra el video entero (1080×1920) para recortar una tarjeta de 560×700 y rehace la sombra con un desenfoque de 24 px | 35,8 s (19 %) | encuadrar directo al tamaño de la tarjeta (37,0 → 7,1 ms) + sombra cacheada (12,0 → 2,9 ms) | `MapScene.render` 231 → 157 ms (−32 %; −40 % en otra corrida), diferencia media 0,08/255 | ≈ 11–14 s |
| 2 | Escenas a cámara: `scenes.py:71-82`. Encuadre del cuadro (24 s, imprescindible) + zoom con desenfoque en los cortes (`effects.py:136-148`, 5 transformaciones completas: 259 ms por cuadro) | 33,7 s (18 %) | sin la copia identidad y sumando en `uint16` | 259 → 205 ms (−21 %), idéntico bit a bit | ≈ 2,2 s |
| 3 | Máscara para el texto detrás de la cabeza: `scenes.py:84-86` + `segmentation.py:24-60` (flotantes, filtro mediana, agrandar a 1080×1920 y después encuadrar) | 25,6 s (14 %) | cuentas enteras + la escala dentro de la transformación | 79,5 → 68,4 ms (−14 %; −17 % en otra corrida), misma máscara binaria | ≈ 3,6–4,3 s |
| — | Desenfoque gaussiano premultiplicado a mano en numpy (`motion.py:76-83`) | 11,8 s | el modo `RGBa` nativo de PIL | 67,2 → 15,8 ms (−77 %), diferencia 0,09/255 | ≈ 9,0 s |
| — | Fondo del mapa: viñeta en float por cuadro (`scenes.py:235-240`) | 9,4 s | `ImageChops.multiply` con la viñeta precalculada | 35,4 → 14,8 ms (−58 %), diferencia 0,10/255 | ≈ 5,5 s |

**Total:** ≈ 32–35 s de 185 s (17–19 %), con cuadros visualmente iguales (dos corridas; la guardada en
`audit/outputs/prototipos_rendimiento.txt` da 32 s). Las variantes se midieron intercaladas en rondas: una primera
corrida sin intercalar, con otra sesión usando la CPU, dio números falsos para las tarjetas. La palanca grande que queda,
hacer el encuadre dentro de ffmpeg, es un cambio más grande y no se propone acá. Impacto bajo: un render son 3 minutos
de una vez; lo que se repite muchas veces son los cuadros sueltos (hallazgo 12).

### 14. Armar el plan del próximo reel cuesta mucho y se rompe sin avisar — **medio**

**Reproducción:** `literals.py` (sección 3) y `assumptions.py` (secciones 4 y 5), sobre el plan v5.
- 212 líneas (175 con código), **481 números escritos a mano**, 44 pares (x, y), 32 tiempos absolutos distintos.
- **146 referencias a palabras por número de posición** (`word(9)`, `yellow(23)`, `start(41)`). Si una transcripción
  nueva suma un «eh» después de la palabra 3, **140 de 146** pasan a mostrar otra palabra, sin ningún error
  (`línea 92: word(78) «lo» → «aplicar»`).
- **Los 7 cortes del `.cortes.json` están copiados a mano** como números (6.18, 12.91, 18.85…: 25 apariciones en 19
  líneas distintas): si se recorta un tramo, escenas, destellos y sonidos quedan corridos.
- El único ejemplo de uso del motor vive en `3 Editados/`, que git ignora (`.gitignore:16`), aunque `CLAUDE.md:104` lo
  señala: un clon de slate tiene el motor pero ningún ejemplo de cómo usarlo.

**Arreglo mínimo:** elegir palabras por texto (o validar el texto esperado: `word(9, esperado="inteligencia")` que falle
si no coincide); calcular los tiempos de corte desde el `.cortes.json` (suma de duraciones); versionar un plan de ejemplo
dentro de `Estilos/estilo_kinetico/`.

### 15. El lector de cuadros congela el video sin avisar — **bajo**

**Dónde:** `Estilos/estilo_kinetico/video_io.py:40-48` repite el último cuadro cuando ffmpeg ya no da más; `:36` corre
con `-v fatal`; `close()` (`:50-52`) no mira el código de salida.

**Reproducción:** `python audit/repro/silent_errors.py`, sección 1:
```
devolvió 100 cuadros sin error: 50 reales y 50 copias del último (sin ningún aviso)
con el mp4 (índice al principio) cortado a la mitad: 50 cuadros sin error, los últimos 26 iguales (video congelado)
```

**Arreglo mínimo:** contar los cuadros repetidos y fallar (o avisar) si son más de uno o dos; mirar el código de salida en `close()`.

### 16. Literales mágicos, contratos duplicados y módulos con varias responsabilidades — **bajo**

**Reproducción:** `python audit/repro/literals.py`
- **384 números sin nombre** dentro de funciones: `graphics.py` 172 (`make_parchment` 50, `PhoneMockup.__init__` 28,
  `make_cursor` 23), `scenes.py` 74 (tiempos y posiciones de las escenas), `effects.py` 40, `sound.py` 27,
  `text_layers.py` 15 (`_draw_word`: 0,55, 100, 0,07, 3, 2,5…). Los de `motion.py` (25) son coeficientes de fórmulas de
  easing y están bien inline.
- **Contratos escritos dos veces** (la regla de literales pide un solo lugar cuando cruzan un límite):
  `".cortes.json"` en `render.py:20` y `umbrales.py:52`; las claves del manifiesto en `render.py:21` y
  `chequeos.py:170-172`; la carpeta `bin` del kit en `video_io.py:7-9` y `umbrales.py:4-7` (y el kit ya tiene
  `ff.ffmpeg()`); el gris `(236, 238, 241)` en `scenes.py:367` en vez de `constants.UI_BACKGROUND` (`constants.py:16`);
  −14 LUFS en `constants.py:93` y `umbrales.py:16`; 1080×1920 en `constants.py:4-5` y `umbrales.py:10`;
  el tracking −0,04 dos veces en `graphics.py:208,214`; `".words.json"` inline en `chequeos.py:230`.
- **Módulos con más de una responsabilidad:** `graphics.py` dibuja 11 cosas distintas (pergamino, viñeta, fondo,
  máscaras, sombras, tarjetas, píldoras, celular, carpeta, cursor, recuadros de ojos); `text_layers.py:141-194`
  (`_draw_word`) mezcla cuatro entradas y cuatro salidas en una cadena de `if/elif` de 54 líneas.

**Arreglo mínimo:** un módulo chico de contratos compartidos (sufijos, claves del manifiesto, formato del reel, volumen
objetivo) que usen `render.py` y `chequeos.py`; `UI_BACKGROUND` en `scenes.py:367`; nombres para los tiempos y
posiciones de las escenas.

### 17. Falsos positivos del parser: comandos que solo nombran la subida, o partidos en dos líneas — **bajo**

`hook_cases.py`, casos 27 y 28: un `echo …/doom.py subir "<reel cortado>"` queda bloqueado (también en vivo), y un reel
bien hecho con la línea continuada (`\`) justo después de `subir` se bloquea porque el hook toma la carpeta como si fuera
el video. Con el arreglo del hallazgo 1 (parsear con `argparse` solo cuando `doom.py` es el script que ejecuta Python)
desaparecen.

### Seguridad

Sin vulnerabilidades explotables: todos los `subprocess` usan listas de argumentos (sin shell) y el hook nunca ejecuta el
comando que analiza. El problema de seguridad real es de control: la guarda falla abierta (hallazgos 1, 2, 4, 5 y 7).
Según la documentación de hooks existe `"onFailure": "block"` (la versión instalada es la 2.1.332), que haría bloquear un
timeout o un comando que no arranca; no se usa, y con las rutas absolutas del hallazgo 5 bloquearía todo en otra compu.
Detalle menor: `settings.json` y `test_verificacion.py:94` guardan el usuario y rutas absolutas de esta compu (repo privado).

---

## Verificación adversarial

Un subagente con contexto nuevo recibió 11 afirmaciones (sin las salidas de esta auditoría) y trató de refutarlas leyendo
el commit exportado y probándolas con videos sintéticos y casos de control. Resultado: **11 confirmadas, 0 refutadas**.

| # | Afirmación | Veredicto |
|---|---|---|
| 1 | Las rutas que empiezan con un número no se verifican | Confirmada |
| 2 | `--opcion=valor` antes del video lo saltea | Confirmada, y vale para cualquier opción con `=` |
| 3 | Una ruta que el hook no encuentra pasa en silencio | Confirmada (`${HOME}`, `$env:`, `Set-Location -Path`, `cd …;`) |
| 4 | `escala.py` sube por dentro, sin pasar por el hook | Confirmada; además el ayudante sube solo en segundo plano |
| 5 | Sin `<reel>.cortes.json` el chequeo de cortes es solo un aviso | Confirmada, con el atenuante de que el motor kinético sí lo copia |
| 6 | Las reglas de reel se aplican a toda subida | Confirmada, y peor: también bloquea cualquier video sin audio |
| 7 | Una excepción no prevista termina con código 1 y no bloquea | Confirmada; el `start: null` es artificial, los segmentos como objetos son realistas |
| 8 | Las suites se caen sin UTF-8 | Confirmada |
| 9 | Ningún test detecta `EXIT_BLOCK = 1`, stdout en vez de stderr ni la traducción de Git Bash | Confirmada |
| 10 | Fuentes y `settings.json` atados a esta compu | Confirmada con matices (Linux con fuentes de Microsoft) |
| 11 | El encuadre usa siempre `FACE_SOURCE_POINT` | Confirmada |

Casos nuevos que encontró y que ya están reproducidos en `hook_cases.py` y `assumptions.py`: el bloqueo total al mover la
carpeta (hallazgo 5), los videos sin audio (hallazgo 3), `Push-Location`, el video en una variable y el bucle `for`
(hallazgo 1), los segmentos como objetos (hallazgo 7), la línea continuada (hallazgo 17), las subidas de `estudio.py`
(hallazgo 4) y la imagen estirada y el test circular de la cara (hallazgos 11 y 9).

## Lo que no se pudo verificar

- **Mac y Linux no se ejecutaron:** las fallas de fuentes y del manifiesto se simularon (`WINDIR` inexistente, `posixpath`).
- **El comportamiento de Claude Code** ante el código 2 de un script que no existe, el timeout, un comando que no arranca y
  `onFailure` sale de la documentación de hooks; en vivo solo se probaron el bloqueo con código 2, el paso con la ruta
  «3 Editados/…» y el paso con el hook caído.
- **Nada se miró ni se escuchó:** las diferencias de imagen de los prototipos se midieron por píxel; el audio, por energía.
- **Los ahorros del render** se proyectan desde el perfil (tiempo acumulado × ahorro medido por llamada); no se
  renderizó el reel entero con todos los arreglos juntos. El uso de memoria con videos de una hora es una estimación.
- **El perfil usa cProfile**, que agrega algo de tiempo a las funciones de Python (poco en este código, que pasa casi
  todo el tiempo en PIL, numpy y ffmpeg).

## Después de los arreglos

Guido pidió arrancar por los arreglos de impacto alto del hook y del verificador, y después sumar el runner de la suite
del motor y el ✔ final de `render.py`. Quedaron en tres commits:
- `894cb91`: `Verificacion/` (hook, chequeos, umbrales, verificar_reel y tests), `.claude/settings.json` y el runner de
  `Estilos/estilo_kinetico/tests/test_estilo_kinetico.py`.
- `450d3fe`: los dos bullets de «Verificar siempre» en `CLAUDE.md`, junto con lo que otra sesión cambió en ese archivo.
- El commit que sigue a `ea6c298` («Evitar que el render kinético falle con la salida por un pipe»): el arreglo de
  `render.py` y su prueba.

Así quedó cada hallazgo:

| Hallazgo | Arreglo | Antes (`ba018ef`) | Después |
|---|---|---|---|
| 1. Formas de escribir la subida | El hook lee los argumentos con la misma gramática `argparse` que `doom.py`; resuelve las variables del mismo comando, `${HOME}`, `$env:`, `cd`, `Set-Location -Path`, `Push-Location`, subshells y líneas continuadas; y falla cerrado si no encuentra el video | 17 de 22 formas pasan sin verificar | 0 de 22 |
| 2. Sin lista de cortes | Sin `<reel>.cortes.json` es error, con instrucciones; se valida la forma de la lista; salida explícita `sin_cortes_verificables` para piezas de varios videos | la v2 real (con «profesión» cortada) pasa sin aviso | la v2 real se bloquea |
| 3. Reglas de reel para todo | Solo se verifican reels (`--skill reel`, o 1080×1920 con audio) | carrusel, horizontal e historias, bloqueados | pasan |
| 4. `escala.py` | `escala.py hacer --video X` se verifica; sin `--video` se bloquea con el camino verificable (`unir` → verificar → `hacer --video`) | pasa sin verificar | se verifica o se bloquea |
| 5. Carpeta movida | `settings.json` lanza el hook con `"shell": "bash"`, `${CLAUDE_PROJECT_DIR}` y el Python del kit de cualquier usuario o sistema | traba todos los comandos (código 2) | avisa y no traba (código 1) |
| 7. Excepciones | `main()` bloquea ante cualquier error si el comando sube algo (y deja pasar los demás comandos) | código 1: la subida pasa | código 2: se bloquea |
| 8. Codificación | Los runners de las dos suites reconfiguran stdout y stderr; `render.py` también, al renderizar | las suites se caen con la salida redirigida; el render sale con código 1 después de escribir el reel | 17/17 y 37/37 redirigidas; el render sale con 0 |

**Cómo se comprobó:**
- `Verificacion/tests` pasó de 13 a 17 pruebas. Contra el código viejo, 6 de las 7 nuevas fallan; la otra protege un
  comportamiento que ya andaba (la lista al lado del reel, con rutas relativas a ella).
- `AUDITORIA_COMMIT=arbol python audit/repro/mutations.py`: **0 de 18** mutaciones sobre los arreglos sobreviven.
- `AUDITORIA_COMMIT=arbol python audit/repro/hook_cases.py`: 0 subidas malas sin verificar, 0 bloqueos falsos, la carpeta movida no traba nada.
- `AUDITORIA_COMMIT=arbol python audit/repro/calibration.py`: v2 falla, v3 y v5 pasan (1/0/0 de punta a punta).
- En vivo: con el lanzador nuevo, el hook de esta sesión bloqueó la subida escrita como `"3 Editados/X/cortado.mp4"`; una
  marca temporal en `settings.json` confirmó que Claude Code cargó la configuración nueva sin reiniciar.
- Suite del motor: antes del arreglo, con la salida redirigida y sin `PYTHONIOENCODING`, se caía en la primera prueba
  (`UnicodeEncodeError` en el ✘, código 1); después, 36/36 con código 0. `pytest` no está en el Python del kit, así que
  esa forma de correrla no se probó.
- Render: la prueba nueva `test_render_ends_cleanly_when_its_output_goes_through_a_pipe` renderiza un crudo sintético de
  1 s (el reel entero y un cuadro suelto) en un proceso aparte, con la salida por un pipe y sin `PYTHONIOENCODING`. Sin
  el arreglo falla: `reel.mp4` queda escrito y el render sale con código 1 (`UnicodeEncodeError` en `render.py:136`).
  Con el arreglo, 37/37. En una copia del motor, sacar la llamada de `render()` o la de `render_stills()` la hace
  fallar (2 de 2 mutaciones detectadas). No se corrió el plan real de un proyecto, para no escribir en «3 Editados».
- Salidas en `audit/outputs/despues/`.

**Queda pendiente (no entraba en esta tanda):** las fuentes y el manifiesto con `\` de `render.py` (hallazgo 10), los supuestos del crudo (11), el rendimiento (12 y 13),
el plan (14), el lector de cuadros (15), los literales (16) y tests de umbrales cerca del límite (9). Lo que sube
`escala.py` por su cuenta (el ayudante, `cortado`) y el Estudio sigue sin pasar por el hook; ahora `CLAUDE.md` lo dice.

## Archivos de esta auditoría

- `audit/INFORME.md`: este informe.
- `audit/repro/*.py`: las reproducciones; `audit/repro/data/reel_plan_v5.py`: copia exacta del plan v5.
- `audit/outputs/*.txt`: la salida de `run_all.py` (commit `ba018ef`); `audit/outputs/despues/`: lo mismo con
  los arreglos. No se versionan: se rearman con `run_all.py`.
