# La Última Silla

Juego de trivia en vivo para grupos grandes (16+ jugadores), estilo reality
show. Vos leés las preguntas en voz alta como host y marcás los resultados;
cada jugador se une desde su propio celular con su nombre y avatar (o
cámara), ve su propio estado en tiempo real, y decide a quién pasarle la
pregunta cuando le toca.

## Quién controla qué

- **El host** (vos): agrega/inicia la partida, marca acierto/fallo, abre y
  revela el 50/50, manda gente a repesca, controla el pozo y las preguntas
  en pantalla. Es la única fuente de verdad del juego — así se mantiene
  justo y con el ritmo de un programa de TV.
- **Cada jugador**: elige su nombre y avatar (o cámara) al entrar, ve en su
  propio celular cuándo le toca, y si le toca, decide él mismo a quién
  pasarle la pregunta. Nada de esto puede alterar vidas ni el resultado —
  eso lo definís vos marcando acierto/fallo.

## Cómo correrlo

```bash
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000
```

Tres pantallas distintas:

- **`/host`** → tu panel de control (privado, no lo compartas).
- **`/`** → la pantalla que abre cada jugador en su propio celular: primero
  un formulario para poner su nombre y elegir avatar (o activar cámara), y
  después su vista personal (sus vidas, si le toca, botón para pasar).
  Este es el link que le mandás a cada amigo.
- **`/screen`** → la pantalla compartida/proyectada (sillas, cronómetro,
  pozo, revelación del misterio) — ideal para un TV o notebook que todos
  miran, sin necesidad de que nadie interactúe ahí.

## Desplegarlo para que tus amigos se conecten desde afuera

Este stack (FastAPI + WebSocket + SQLite) necesita un proceso que corra de
forma continua — **no funciona en Vercel**, porque sus funciones son
serverless/efímeras y no soportan WebSockets persistentes ni un disco
escribible de forma permanente (SQLite no sobreviviría ahí). Alternativas
simples que sí funcionan sin tocar nada de código:

**Railway** (recomendado, muy simple):
1. Subí esta carpeta a un repo de GitHub.
2. En Railway: "New Project" → "Deploy from GitHub repo".
3. Railway detecta Python solo; como start command poné:
   `uvicorn main:app --host 0.0.0.0 --port $PORT`
4. Te da una URL pública (`https://tu-app.up.railway.app`) — esa es la que
   compartís. `/host` para vos, `/` para tus amigos, `/screen` para la
   pantalla compartida.
5. **Importante para la persistencia**: por defecto el disco de Railway no
   es permanente entre deploys. Si querés que `rooms.db` sobreviva a un
   redeploy (no a un simple reinicio del proceso, eso sí sobrevive solo),
   agregá un "Volume" en Railway y montalo en la carpeta del proyecto.

**Render** (alternativa, plan gratuito tiene cold start):
1. "New Web Service" → conectá el repo.
2. Build command: `pip install -r requirements.txt`
3. Start command: `uvicorn main:app --host 0.0.0.0 --port $PORT`
4. Igual que Railway, para persistencia entre deploys agregá un "Disk" en
   la configuración del servicio.

Para probar rápido sin desplegar nada, `ngrok http 8000` corriendo local
también sirve para una partida puntual.

## Cómo se juega (resumen de las reglas)

1. **Lobby**: tus amigos entran por `/` desde su celular y eligen nombre +
   avatar/cámara. Vos ves aparecer a cada uno en el panel de host en vivo.
2. **Iniciar juego**: reparte 1 vida a todos, y en secreto le da 3 vidas a
   uno al azar. Nadie sabe quién es hasta que esa persona se quede sin
   vidas (se revela automáticamente en todas las pantallas).
3. En cada turno: elegís 5s o 10s, arrancás el cronómetro, leés la pregunta
   (opcionalmente también aparece escrita en las pantallas). Marcás
   **Acertó** o **Falló**.
4. **Pasar**: el jugador en turno puede pasarle la pregunta a un rival —
   él mismo lo hace desde su celular, tocando el nombre del rival.
   - Si el rival acierta → gana una vida, pero el que pasó igual pierde la suya.
   - Si el rival falla → ambos pierden una vida.
5. **Eliminación → 50/50**: al llegar a 0 vidas, se abre el panel de 50/50.
   Cargás las dos opciones (vos decidís el contenido: x2 al pozo, pierdes
   todo, premio extra, etc.) y revelás cuál salió.
6. **Pozo**: sumás manualmente lo que corresponda según lo que pase.
7. **Bono de cámara**: cada jugador puede prender su propia cámara desde su
   pantalla, o vos activarla por él desde el panel — es informativo, vos
   decidís qué representa cada orbe como premio.
8. **Repesca**: desde un jugador eliminado, un botón lo reincorpora con 1
   vida (mismas reglas, premios reducidos — eso lo manejás vos al repartir).
9. El juego termina cuando queda un solo jugador en pie.

## Preguntas en pantalla

En el panel de host hay un bloque "Preguntas en pantalla":

- Tildá **"Mostrar la pregunta en la pantalla de jugadores"** si querés que,
  además de leerla en voz alta, aparezca escrita en la pantalla de todos
  (la personal de cada jugador y la compartida en `/screen`).
- Escribí el texto y opcionalmente hasta 4 opciones (A/B/C/D).
- **"Mostrar pregunta"** la envía a todas las pantallas. **"Ocultar"** la
  saca (por ejemplo, antes de la siguiente pregunta o durante el 50/50).

## Persistencia (sobrevive reinicios del proceso)

El estado completo de la partida (jugadores, vidas, turno, pozo, log, quién
tiene el misterio de las 3 vidas, etc.) se guarda automáticamente después de
cada acción en `rooms.db`, un archivo SQLite al lado de `main.py`. Si el
proceso se cae o lo reiniciás, al levantarlo de nuevo la partida sigue
exactamente donde estaba. Los jugadores que ya se unieron desde su celular
también vuelven a su vista personal automáticamente al recargar la página
(guardan su player_id en el propio navegador).

La única excepción es el cronómetro: si estaba corriendo en el momento del
reinicio, vuelve a 0, así que conviene volver a poner el tiempo con
"5s"/"10s" antes de seguir.

Para arrancar una partida completamente nueva, usá el botón
"🔄 Reiniciar todo" del panel de host, o borrá `rooms.db` directamente.

## Un aviso sobre "seguridad"

Esto es una app pensada para jugar entre amigos que confían entre sí, no un
sistema con autenticación real. El link de `/` no pide contraseña — cualquiera
que lo tenga puede unirse o, en teoría, abrir las herramientas de
desarrollador del navegador y mandar acciones que no le corresponden (como
pasar la pregunta sin que le toque). Para una partida de amigos esto no es
un problema real, pero no lo uses para algo con apuestas de dinero serias
sin agregar autenticación antes.

## Estructura

```
main.py                backend FastAPI + WebSocket, arma el servidor y conecta la persistencia
game.py                toda la lógica del juego (estado, acciones, serialización)
db.py                  persistencia en SQLite (rooms.db)
static/host.html/js    panel de control del host
static/player.html/js  pantalla personal de cada jugador (unirse + su vista)
static/screen.html/js  pantalla compartida/proyectada (solo lectura)
static/style.css       estética compartida (tema teatro/spotlight)
```

Es una sola partida por proceso (no hay salas por código); si más adelante
querés correr varias partidas en simultáneo con links separados, avisame y
lo extiendo.
