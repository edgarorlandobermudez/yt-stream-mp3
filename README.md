# 🎵 yt-stream-mp3

Descargador de audio en formato **MP3** desde YouTube, usando Python y `yt-dlp`.

---

## 📋 Requisitos

| Dependencia | Instalación |
|-------------|-------------|
| Python 3.10+ | [python.org](https://www.python.org/) |
| `uv` | Gestor de Python y dependencias: [instalación](https://docs.astral.sh/uv/getting-started/installation/) |
| Python | `uv` instala la versión exacta indicada en `.python-version` (3.14.3) |
| Runtime JS para YouTube | `Deno 2+` o `Node.js 20+` recomendado. La app intenta detectar uno automáticamente. |

> **No necesitas instalar ffmpeg manualmente.** El paquete `static-ffmpeg` lo descarga e integra automáticamente.

> **YouTube ahora requiere un runtime JavaScript compatible** para extraer algunas pistas y resolver desafíos de firma. La app intenta usar `deno` primero y luego `node`; si ninguno está disponible, mostrará un error claro antes de iniciar la descarga.

---

## 🚀 Instalación

```bash
# 1. Clona o descarga el proyecto
git clone <URL-del-repo>
cd yt-stream-mp3

# 2. Instala Python 3.14.3 y las dependencias bloqueadas con uv
./start.sh
```

---

## 🖥️ Interfaz Web (recomendado)

La interfaz web funciona en **cualquier dispositivo** con navegador: Linux, Windows, Mac, Android, iOS.

```bash
./start.sh
```

El primer inicio instala Python 3.14.3 y sincroniza las librerías desde
`pyproject.toml` y `uv.lock`. Abre `http://127.0.0.1:5000`. Para cerrar la
aplicación ejecuta `./stop.sh`; el registro queda en `.run/app.log`.

Para cambiar el host o puerto al iniciar:

```bash
YT_STREAM_MP3_HOST=127.0.0.1 YT_STREAM_MP3_PORT=8516 ./start.sh
```

Luego abre en tu navegador:
- **Mismo equipo:** http://localhost:5000
- **Otro dispositivo en la misma red (celular, tablet):** `http://<IP-LOCAL>:5000`

### Ejecución en Platform Control Center

Cuando el repositorio se monta como submódulo de la consola, el launcher
configura automáticamente `YT_STREAM_MP3_HOST=127.0.0.1` y
`YT_STREAM_MP3_PORT=8516`. La aplicación queda disponible en:

`http://localhost:8000/yt-stream-mp3/`

El endpoint `GET /health` se usa para el estado de la tarjeta en el portal.

> La IP local se muestra en la consola al iniciar la app.

### Funciones de la interfaz:
- Pegar URL de YouTube (video o playlist)
- Seleccionar calidad de audio
- Limitar número de canciones de playlist
- Elegir modo de descarga:
	- **Descargar playlist completa**
	- **Descargar solo el video del enlace** (útil con URL que trae `index=`)
- Barra de progreso en tiempo real
- Botón **⏹ Detener descarga** (normal y flotante)
- Lista de archivos descargados con:
	- **⬇ Guardar**
	- **✕ Eliminar archivo individual**
- Botón **🗑 Eliminar archivos descargados** para limpiar todo
- Módulo **Normalizar biblioteca musical** para revisar archivos en `/home/ebermudez/MUSICA`, corregir artista y canción, y guardar ambos campos en las etiquetas del audio y el nombre `Artista - Canción.extensión`. Muestra 100 archivos por página y permite revisar antes de aplicar.
- Módulo **Sincronizar música con un dispositivo** para elegir carpetas de `/home/ebermudez/MUSICA`, explorar y abrir el destino, estimar espacio y comparar cada audio del origen con el destino. La comparación lista cuáles ya están, cuáles faltan y los conflictos de nombres. La sincronización copia solo audios faltantes, conserva la estructura de carpetas y omite archivos existentes y archivos que no sean de audio. En Linux usa KIO para destinos AFC como `afc://iphone/Music/`; también admite montajes GVFS, unidades bajo `/media/<usuario>` o `/mnt`, y la carpeta local `~/iPhoneMusic/Music` si existe. La carpeta local se puede cambiar con `YT_STREAM_MP3_SYNC_DESTINATION`. Para KIO, se escribe una ruta relativa como `Music`, no la URL completa `afc://...`.
- Módulo **Completar lista de canciones**: carga `.txt`, `.csv` o scripts `.py` con una asignación literal `TRACKS`; compara artista y canción con las etiquetas y nombres de los archivos de la biblioteca, marca cuáles faltan, busca candidatos en YouTube y descarga la opción elegida. La lista, el informe y las canciones seleccionadas quedan en `descargas/Listas/<nombre-de-lista>/`.
- Si varias pistas terminan con el mismo nombre, compara tamaño y contenido: elimina solo copias idénticas y mantiene las versiones distintas con sufijos cortos como `(2)`.

Para listas de texto, usa una canción por línea en el formato `Artista - Canción`. En CSV, se admite una columna para artista y otra para canción, o una columna con ese mismo formato. Los scripts Python se leen sin ejecutarse y deben tener `TRACKS` como texto o lista literal.

---

## ⌨️ Uso por línea de comandos (opcional)

### Video individual

```bash
python3 yt_mp3.py https://www.youtube.com/watch?v=WcIcVapfqXw
```

### Playlist completa (crea subcarpeta automática)

```bash
python3 yt_mp3.py "https://www.youtube.com/playlist?list=PLxxxxxx"
```

### URL con playlist + índice (descargar solo esa canción)

En la **interfaz web**, desactiva **Descargar playlist completa** y usa la URL con `index`, por ejemplo:

```text
https://www.youtube.com/watch?v=xnKhsTXoKCI&list=PLenUrOlreSp6EXV4PJWLEvLIdnacjn-2w&index=1
```

Así descargará solo el video apuntado por ese enlace.

### Radio Mix / Auto-playlist de YouTube

```bash
python3 yt_mp3.py "https://www.youtube.com/watch?v=LzInU71ljJQ&list=RDLzInU71ljJQ"
```

### Solo las primeras N canciones de una playlist

```bash
python3 yt_mp3.py --limit 10 "https://www.youtube.com/playlist?list=PLxxxxxx"
```

### Con directorio de salida y calidad máxima

```bash
python3 yt_mp3.py -q 320 -o ~/Musica "https://www.youtube.com/playlist?list=PLxxxxxx"
```

### Múltiples URLs a la vez

```bash
python3 yt_mp3.py https://youtu.be/VIDEO1 https://youtu.be/VIDEO2
```

### Sin crear subcarpeta por playlist

```bash
python3 yt_mp3.py --no-playlist-folder "https://www.youtube.com/playlist?list=PLxxxxxx"
```

---

## ⚙️ Opciones

| Flag | Descripción | Valor por defecto |
|------|-------------|-------------------|
| `URL` | Una o más URLs de YouTube | — |
| `-o`, `--output` | Directorio base donde se guardan los MP3 | `./descargas` |
| `-q`, `--quality` | Calidad en kbps: `64`, `128`, `192`, `256`, `320` | `192` |
| `--limit N` | Descargar solo las primeras N canciones de una playlist | sin límite |
| `--no-playlist-folder` | No crear subcarpeta por playlist | subcarpeta activada |
| `-h`, `--help` | Muestra la ayuda | — |

## 📦 Compilar ejecutable (.exe / binario)

Genera un archivo ejecutable que **no requiere tener Python instalado**.

### Windows → `.exe`

1. Instala [Python 3.10+](https://www.python.org/) en Windows
2. Copia la carpeta del proyecto al PC con Windows
3. Doble clic en **`build_windows.bat`**
4. El `.exe` se genera en `dist\yt-stream-mp3.exe`

```bat
build_windows.bat
```

### Linux / macOS → binario nativo

```bash
bash build_linux_mac.sh
# El binario queda en:  dist/yt-stream-mp3
./dist/yt-stream-mp3
```

> **Nota:** el ejecutable es de \~170 MB porque incluye Python, ffmpeg y todas las dependencias embebidas. No necesita instalación.

---



```
yt-stream-mp3/
├── yt_mp3.py          # Script principal
├── requirements.txt   # Dependencias Python
└── README.md          # Esta documentación
```

---

## 📦 Dependencias

- [`yt-dlp`](https://github.com/yt-dlp/yt-dlp) — Descargador de videos/audio de YouTube y más de 1000 sitios.
- [`ffmpeg`](https://ffmpeg.org/) — Herramienta de sistema para convertir el audio a MP3.

---

## ⚠️ Notas

- Los archivos MP3 se guardan con nombre limpio y metadatos (artista/título) cuando están disponibles.
- Si un título o una playlist es demasiado largo para el sistema de archivos, el nombre se recorta de forma automática priorizando `artista/grupo - canción` y conserva un sufijo hash para evitar colisiones.
- El límite total de ruta puede ajustarse con `--max-path-length` en CLI, con la variable `YT_STREAM_MP3_MAX_PATH_LENGTH`, o directamente desde la interfaz web y la GUI.
- La interfaz web y la GUI comparten `~/.yt-stream-mp3-settings.json` para recordar la longitud máxima de ruta, la carpeta de salida, el último modo usado, la última calidad usada, el último límite de canciones, el estado de `Crear subcarpeta por playlist`, un historial corto de límites recientes y un historial corto de carpetas de salida recientes.
- Los temporales de descarga (por ejemplo `.webm`, `.m4a`, `.opus`) se eliminan al finalizar la conversión.
- Si YouTube bloquea un video por derechos de autor, la app mostrará error y ese video no podrá descargarse.
- Respetar los términos de uso de YouTube. Usar solo para contenido con licencia libre o de uso personal.

---

## 🧩 Problemas frecuentes

### 1) El botón detener no responde de inmediato en playlists largas

- Usa el botón **⏹ Detener ahora** (flotante) para interrumpir el proceso aunque estés haciendo scroll.
- Si acabas de actualizar código, reinicia la app y recarga el navegador con **Ctrl+F5**.

### 2) Mensaje "Video unavailable... blocked on copyright grounds"

- Es una restricción de YouTube para ese contenido específico.
- No es un error del botón ni del borrado local.

### 3) Error de JS runtime o `HTTP Error 403: Forbidden`

- Instala un runtime compatible para `yt-dlp`: `Deno 2+` o `Node.js 20+`.
- Si ya tienes `node` pero la app sigue avisando, verifica que esté en tu `PATH` y reinicia la terminal.
- La app usa el runtime detectado automáticamente; si no encuentra ninguno, aborta antes de seguir reintentando la descarga.

### Diagnóstico integrado

- Usa **🧪 Verificar entorno** para ver el runtime detectado y la versión de `yt-dlp`.
- Usa **🔎 Diagnóstico verbose** para capturar el log detallado de `yt-dlp` sobre la URL actual.
- Usa **🧪 Prueba segura** para validar el flujo end-to-end con un video local generado por la app.
- La prueba segura escribe sus archivos temporales en `/tmp/yt-stream-mp3-diagnostics/` y no toca tu carpeta de descargas.
