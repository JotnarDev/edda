<p align="center"><img src="docs/screenshots/es-banner.webp" alt="Edda: tu colección de música, en orden." width="100%"></p>

<p align="center">
  <a href="https://github.com/JotnarDev/edda/releases"><img alt="Última versión" src="https://img.shields.io/github/v/tag/JotnarDev/edda?label=version&color=1A73E8"></a>
  <a href="https://jotnardev.github.io/edda/es/"><img alt="Página web" src="https://img.shields.io/badge/P%C3%A1gina%20web-jotnardev.github.io-5C1D1A"></a>
  <a href="https://github.com/JotnarDev/edda/stargazers"><img alt="Estrellas" src="https://img.shields.io/github/stars/JotnarDev/edda?color=FFC21A"></a>
  <a href="https://github.com/JotnarDev/edda/issues"><img alt="Incidencias" src="https://img.shields.io/github/issues/JotnarDev/edda"></a>
  <a href="https://github.com/JotnarDev/edda/pkgs/container/edda"><img alt="Docker amd64 arm64" src="https://img.shields.io/badge/Docker-amd64%20%7C%20arm64-2496ED?logo=docker&logoColor=white"></a>
  <a href="LICENSE"><img alt="AGPL-3.0" src="https://img.shields.io/badge/license-AGPL--3.0-5C1D1A"></a>
  <a href="https://ko-fi.com/jotnardev"><img alt="Ko-fi" src="https://img.shields.io/badge/Ap%C3%B3yame-Ko--fi-FF5A4F?logo=kofi&logoColor=white"></a>
</p>

<p align="center">
  <a href="docs/configuration.md#install"><img alt="Instalar con Docker" width="360" src="https://img.shields.io/badge/Instalar%20con%20Docker-FF5A4F?style=for-the-badge&logo=docker&logoColor=white"></a>
  <br>
  <sub>amd64 y arm64 · sin cuentas en la nube · tus archivos se quedan en tu servidor</sub>
</p>

<p align="center">Si te gusta, una ⭐ ayuda a que más gente la encuentre.</p>

<p align="center">🇬🇧 <a href="README.md">English version</a></p>

Para quien todavía guarda su propia música. Edda es una aplicación web que corre en tu servidor y arregla etiquetas,
carátulas, letras y nombres de archivo. Y todo cambio se puede deshacer.

<img src="docs/screenshots/es-home.webp" alt="Tu colección de música, en orden.">

## De una carpeta desordenada a un disco en su estante

Faltan los números de pista, el álbum está escrito de dos formas y no hay carátula. Edda lo señala, lo arreglas y se guarda en los archivos.

| Antes | Después |
|---|---|
| <img src="docs/screenshots/es-before.webp" alt="Antes"> | <img src="docs/screenshots/es-after.webp" alt="Después"> |

## Qué obtienes

### Mira qué le falta a tu colección

Una nota de salud para toda la biblioteca y la lista de lo pendiente: carátulas, letras, etiquetas, datos de artistas. Buena parte se completa sola, y solo cuando la coincidencia es segura.

### Recórrela como un estante de discos

Cada álbum con su carátula y filtros para lo que falta. Compara cualquiera con MusicBrainz campo por campo y aplica solo lo que quieras.

<img src="docs/screenshots/es-library.webp" alt="Recórrela como un estante de discos" width="800">

### Carpetas y nombres con sentido

Renombra a partir de las etiquetas con tu propia plantilla. Ves cada cambio y cada conflicto antes de que pase nada.

<img src="docs/screenshots/es-organize.webp" alt="Carpetas y nombres con sentido" width="800">

### Letras que siguen la canción

Descárgalas de LRCLIB o sincronízalas tú, tocando cada línea mientras suena.

<img src="docs/screenshots/es-sync.webp" alt="Letras que siguen la canción" width="800">

### Miles de álbumes, una sola tabla

Una fila por canción. Ordena, filtra por formato, calidad, año, género o compositor, selecciona muchas y edítalas a
la vez. Revisas cada cambio antes de que se escriba. Pulsa `?` para ver los atajos de teclado.

### Deshaz cualquier cosa, incluso semanas después

Etiquetas, carátulas, letras, nombres: el historial guarda lo que había antes.

<img src="docs/screenshots/es-history.webp" alt="Deshaz cualquier cosa, incluso semanas después" width="800">

Además: edición en lote con vista de diferencias, limpieza de géneros, discografías con lo que te falta, duplicados, revisión de archivos dañados,
ReplayGain, playlists de Navidrome, MP3 · FLAC · M4A · Ogg · Opus · WAV · AIFF · DSF · WavPack · APE · WMA, pensada para el escritorio, en inglés y español.

<sub>Las carátulas de las imágenes pertenecen a sus dueños y se muestran solo para ilustrar cómo funciona Edda.</sub>

## Instálala en cinco minutos

Necesitas un servidor con Docker. Guarda esto como `compose.yml` y cambia la ruta de tu música:

```yaml
services:
  edda:
    image: ghcr.io/jotnardev/edda:latest
    container_name: edda
    restart: unless-stopped
    ports: ["8000:8000"]
    volumes:
      - /path/to/your/music:/music   # the folder Navidrome, Jellyfin or Plex already read
      - ./data:/data                 # undo history and backups
```

```bash
docker compose up -d
```

Luego abre `http://tu-servidor:8000`. La primera contraseña aparece en el registro:

```bash
docker compose logs edda | grep "created the login"
```

¿Quieres mirar sin tocar nada? Añade `EDDA_READ_ONLY: "true"` en `environment:`. Para guardar, Edda necesita poder
escribir en tu música; mira [los permisos y todas las opciones](docs/configuration.md) (en inglés).

## Tus archivos son tuyos

- Corre en tu equipo. Sin cuentas en la nube y sin telemetría.
- Los archivos de música solo se escriben cuando aplicas algo, o por la automatización que actives.
- Para buscar datos consulta MusicBrainz, Cover Art Archive, LRCLIB, Wikipedia y Wikidata; [la lista completa](docs/configuration.md#services-used).
- La IA es opcional. Sin ella funciona todo lo demás.

## Escúchala con Skald

[**Skald**](https://github.com/JotnarDev/skald) es el reproductor de Android que acompaña a Edda, para tu servidor
Navidrome y Audiobookshelf. Con `EDDA_SKALD=true` muestra las fotos y logos de artistas, las discografías y las
traducciones de letras que guardas en Edda.

## Ayuda

¿Encontraste un fallo o tienes una idea? [Abre una incidencia](https://github.com/JotnarDev/edda/issues/new/choose).
¿Quieres programar? Lee [CONTRIBUTING](CONTRIBUTING.md). Los problemas de seguridad se reportan [en privado](SECURITY.md).

## Apoya a Edda

Edda es gratis. Si te ayuda a mantener tu colección en orden, puedes [invitarme a un café en Ko-fi](https://ko-fi.com/jotnardev).

## Licencia

[GNU AGPL-3.0](LICENSE): libre para usar, estudiar, modificar y compartir.
