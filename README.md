# Neon Race 2D (versión resumida)

Versión compacta y fácil de explicar del juego Neon Race 2D en Python con `pygame`.

## Estructura (separación de responsabilidades)

- `main.py`: bucle principal (ventana, reloj con `dt` acotado, eventos de entrada, lectura de eventos de red, actualización y dibujo).
- `game.py`: lógica/simulación (estado, reglas, puntuación, colisiones, temporizadores, autoridad multijugador). No dibuja.
- `render.py`: renderizado (lee el estado y dibuja). No modifica la lógica.
- `net.py`: red TCP independiente (JSON por líneas `\n`, hilos daemon y cola segura). No depende de `pygame` ni de las reglas.

## Reglas principales

### 1 jugador (local)
- Carrera cenital por 2 carriles esquivando obstáculos que descienden.
- Puntuación continua: **1000 puntos por cada minuto** transcurrido.
- Ítems básicos con duración limitada: **Turbo (T)** y **Escudo (S)**.
  - Turbo: **+800 puntos** al recogerlo.
  - Escudo/invulnerabilidad: **+500 puntos** al recogerlo.
- Al chocar sin escudo termina la partida. El récord de la sesión se conserva al reiniciar o volver al menú.

**Controles:** `←/→` mover, `P` o `ESC` pausar, `Q` volver al menú desde pausa, `ENTER/R` reiniciar al terminar.

### Multijugador LAN (2 jugadores, host autoritativo)
- Pista de 4 carriles, ronda de 120 segundos.
- El **host (J1)** simula la partida (coches, obstáculos, ítems, colisiones, puntuación) y envía periódicamente el estado al cliente.
- El **cliente (J2)** envía movimientos (`←/→`) y dibuja el estado recibido.
- Cada impacto sin escudo resta **600 puntos** al jugador que choca (con un breve tiempo de gracia para evitar restas repetidas). La partida no termina por chocar.
- **Emojis en partida:** teclas `1-4` (`😄 🔥 😎 💀`) envían una reacción por la misma conexión TCP (JSON). Se muestra brevemente sobre el jugador con cooldown para evitar spam. `Q`/`ESC` salir de la partida.

**Controles de lobby:** `TAB/↑/↓` cambiar campo, escribir IP/puerto, `H` crear partida (host), `J` unirse, `ESC` volver.

## Ejecución en Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install pygame
python main.py
```

## Ejecución en Windows

### Opción rápida (recomendada): doble clic en `INICIAR_WINDOWS.bat`

Incluido en el ZIP `NeonRace2D-Windows.zip`. El lanzador:
1. Comprueba que Python esté instalado.
2. Crea un entorno virtual `.venv` si no existe.
3. Instala `pygame` desde `requirements.txt`.
4. Abre el juego.

> Requisito: **Python 3.10+** instalado desde https://www.python.org/downloads/ con la opción **"Add Python to PATH"** marcada.

### Opción manual

1. Abre PowerShell o CMD en la carpeta del juego.
2. Crea y activa el entorno virtual:

   ```powershell
   py -m venv .venv
   .venv\Scripts\activate
   ```

3. Instala pygame:

   ```powershell
   pip install -r requirements.txt
   ```

4. Ejecuta el juego:

   ```powershell
   python main.py
   ```

### Notas para LAN en Windows (Firewall)

- El host y el cliente deben estar en la misma red local.
- En el equipo **host**, Windows puede mostrar un aviso del Firewall al abrir el puerto: permite el acceso en **redes privadas**. Si no aparece o hay bloqueo, crea una regla de entrada para `python.exe` o para el puerto TCP elegido (por defecto el que indiques en el lobby, ej. `5000`) en **Firewall de Windows Defender con seguridad avanzada**.
- El cliente debe introducir la IP local del host (ej. `192.168.x.x`) y el mismo puerto.

### Generar el ejecutable `.exe` (Windows)

El proyecto incluye `CREAR_EXE_WINDOWS.bat`. Haz doble clic en Windows y espera a que termine:

- Instala `pygame` y `PyInstaller` en el entorno virtual.
- Genera **`dist\NeonRace2D.exe`** (un solo archivo, sin consola).
- Ese `.exe` se puede copiar a otro PC Windows y ejecutar sin instalar Python.

También puedes hacerlo manualmente:

```powershell
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt pyinstaller
pyinstaller --noconfirm --clean --onefile --noconsole --name NeonRace2D main.py
```

> Nota: PyInstaller **no cross-compila**. Un `.exe` de Windows debe generarse en Windows (o en una máquina Windows virtual). Desde Linux se puede entregar el ZIP con el código y los `.bat`, pero no un `.exe` nativo de Windows.
>
> Al ejecutar un `.exe` sin firma digital, Windows SmartScreen puede mostrar un aviso. Es normal en ejecutables caseros; pulsa "Más información" → "Ejecutar de todas formas".

## Ejecutables ya compilados (Linux y Windows)

Cada vez que se sube un cambio, **GitHub Actions** compila el juego en Linux y en Windows con PyInstaller (`.github/workflows/build.yml`). Los binarios de la versión publicada están en:

**https://github.com/Ajt223/neon-race-2d/releases/latest**

- **Windows:** [`NeonRace2D.exe`](https://github.com/Ajt223/neon-race-2d/releases/download/v1.1.0/NeonRace2D.exe) (un solo archivo, sin consola). Se descarga y se ejecuta con doble clic; no requiere instalar Python.
- **Linux:** [`NeonRace2D-linux-x86_64`](https://github.com/Ajt223/neon-race-2d/releases/download/v1.1.0/NeonRace2D-linux-x86_64) o el [`tar.gz`](https://github.com/Ajt223/neon-race-2d/releases/download/v1.1.0/NeonRace2D-linux-x86_64.tar.gz). Después de descargarlo:

  ```bash
  chmod +x NeonRace2D-linux-x86_64
  ./NeonRace2D-linux-x86_64
  ```

> Los binarios se generan de forma nativa en cada sistema, porque PyInstaller no puede cross-compilar desde Linux a Windows.

## Compatibilidad

- Rutas manejadas sin asumir separadores de Unix; si se agregan archivos externos, usar `pathlib.Path` y `encoding="utf-8"`.
- Sin comandos de shell específicos de plataforma ni llamadas exclusivas de Linux.
