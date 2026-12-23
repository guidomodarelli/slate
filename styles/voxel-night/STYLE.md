# Vóxel nocturno

**En una línea:** un personaje de cubitos en un estudio de noche, y pantallas de texto con una estela de luz, chispas, dibujos en bloques y un fondo que habla del tema.
**Para:** reels verticales 1080×1920 desde una voz en off, sin grabación a cámara.
**Referencia:** `3 Edited/Agenda-llena/v3/` (23/12/2026).

## Cómo se ve
- **Personaje y objetos:** hechos de cubitos y en 3D de verdad, con luz lateral cálida, foco y sombras suaves. El robotito es el protagonista por defecto.
- **Lugar:** estudio nocturno, negro cálido con petróleo y madera. El naranja `#FF6B1A` marca lo valioso; lo repetitivo va en gris.
- **Pantallas de texto** (el gancho y la idea clave). Nunca son letras sobre negro. Llevan cuatro cosas:
  1. **Fondo del tema**, muy oscuro y fuera de foco: un almanaque lleno para la falta de turnos, barras y relojes para ingresos y tiempo. La luz lo recorre.
  2. **Estela** con brillo profundo que pasa por detrás de las letras y acompaña la frase. Al frenar, se recoge.
  3. **Chispas** en cada palabra fuerte. Casi todas van detrás del texto, para que se lea.
  4. **Dibujos en bloques** que cuentan algo con su movimiento: caritas que se ponen tristes, monedas que se apilan, un reloj que vuelve a la misma hora.
- **Tipografía:** Bricolage extra negrita, alineada a la izquierda. Cada palabra entra cuando la voz la dice.
- **Movimiento:** todo con aceleración y frenado, y con desenfoque de movimiento. Nada se mueve a velocidad pareja, salvo un giro continuo.
- **Subtítulos:** dos líneas abajo, con la palabra clave en naranja. En las pantallas de texto no van.

## Cómo se aplica
`auto_edit.py` no conoce este estilo: la pieza se escribe con el motor 3D del kit (`~/ekia/tools/motion/README.md`).

1. Transcribí la voz con `transcription/transcribe.py`: los tiempos de todo salen de ahí. La voz no se modifica.
2. Copiá la plantilla a la versión: `cp -r styles/voxel-night/template "3 Edited/<proyecto>/v1/studio"`.
3. Poné los cortes, los contactos y los subtítulos en `script.ts`, y la duración, la voz y los sonidos en `movie.json`. Cada contacto usa el mismo instante en los dos archivos.
4. Armá los planos en `movie.tsx`. Lo que trae `kit/`:

   | Archivo | Qué da |
   |---|---|
   | `robot.tsx` | El robotito: `<Character look={robot} />` |
   | `energy.tsx` | `LivingBackdrop`, `LightTrail` y `Sparks`, adentro de `<Pixels>` |
   | `backdrops.ts` | Fondos: `fullCalendar`, `growthOverTime` y `circuit` (solo si se habla de tecnología) |
   | `icons.tsx` | `WaitingFace`, `CoinStack`, `LoopingClock` y `WorkCase` |
   | `voxels.tsx` | `Voxels`, para dibujar un objeto nuevo en cubitos |

5. Mirá cuadros sueltos con `~/ekia/python/bin/python ~/ekia/tools/reel_3d.py stills "<carpeta studio>" --at 0,1.3,2.5 --samples 12`.
6. Exportá con `reel_3d.py render "<carpeta studio>" -o "3 Edited/<proyecto>/v1/reel_v1.mp4"`, dejá al lado `reel_v1.words.json` y `reel_v1.cuts.json`, y corré `verification/verify_reel.py`.

Un fondo o un dibujo nuevo que sirva para otras piezas se suma a `template/kit/`.

## Las cuatro capas
- **Texto animado:** las palabras de las pantallas de texto y los subtítulos.
- **Cámara:** cada plano tiene un avance lento, y el golpe principal la sacude apenas.
- **Gráficos animados:** el personaje, los objetos y los dibujos en bloques.
- **Sonido:** cada contacto suena en su cuadro (`slam`, `block`, `press`, `pen`, `ring`), siempre por debajo de la voz.

Para comprobarlas, mirá las tiras de movimiento del verificador y escuchá la versión completa.

## Reglas del estilo
- **23/12/2026 · El fondo tiene que ver con lo que se dice** (Guido: «¿y si el fondo tiene más relación con lo que dice el texto, en lugar de que sea un fondo genérico de tecnología?»). Se elige o se dibuja uno por pantalla.
- **23/12/2026 · El fondo no se come el protagonismo** (Guido: «El fondo tiene que ser un fondo»). `LivingBackdrop` ya lo deja fuera de foco, con un tope de brillo y más apagado detrás de las letras. Si al mirar el cuadro chico se ve antes el fondo que el texto, sobra detalle.
- **23/12/2026 · Ninguna pantalla lleva solo texto** (Guido: «agregar tipo emojis o diseños personalizados en las pantallas donde solo hay texto»). Los dibujos van en cubitos, no como emojis del sistema.
- **23/12/2026 · Inicio con detalle y movimiento:** chispas, estela con brillo profundo y todo fluido, con aceleración y frenado.
- **Curvas de la estela:** dos vueltas seguidas giran para el mismo lado. Si cambian de sentido, la luz hace un quiebre.
- **Zonas de Instagram:** desde y = 900, los dibujos y el texto terminan antes de x = 845; nada importante pasa de y = 1460. La estela y el fondo pueden pasar.
