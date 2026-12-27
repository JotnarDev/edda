"""Builds the website into a folder: English at /, Spanish at /es/.

    python3 site/build.py _site

Standard library only. The pictures are the ones of the READMEs (docs/screenshots) and site/assets/covers;
the icons are the app's own (web/src/lib/icons.js)."""
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
URL = "https://jotnardev.github.io/edda/"
REPO = "https://github.com/JotnarDev/edda"
KOFI = "https://ko-fi.com/jotnardev"
COMPOSE = """services:
  edda:
    image: ghcr.io/jotnardev/edda:latest
    container_name: edda
    restart: unless-stopped
    ports: ["8000:8000"]
    volumes:
      - /path/to/your/music:/music
      - ./data:/data"""

TEXT = {
    "en": dict(
        title="Edda — your music library, in order", other=("es/", "Español"),
        desc="Self-hosted web app to fix tags, covers, lyrics and file names of your music collection, with undo for everything.",
        nav=("Features", "Install", "Skald"), h1=("Your music library,", "in order."),
        sub="Edda fixes tags, covers, lyrics and file names on your own server. Made for people who keep their music, "
            "and every change can be undone.",
        go="Install it", code="Source code", home="The home screen: library health, what to review and the latest albums",
        cmp_h="From mess to shelf", cmp_p="Two spellings of one album, no track numbers, no cover. Edda flags it, you fix "
            "it, and the files are updated. Drag to compare.", before="Before", after="After", drag="Compare before and after",
        features=[
            ("home", "Know what is missing", "A health score for the whole library and a list of what to fix. Much of it "
             "fills in by itself, only when the match is certain."),
            ("library", "Browse it like a record shelf", "Every album by its cover, with filters for what is missing. "
             "Compare any of them with MusicBrainz and apply only what you choose."),
            ("organize", "Folders that make sense", "Rename from the tags with your own template. Every move and every "
             "conflict is shown before anything happens."),
            ("sync", "Lyrics that follow the song", "Fetch them from LRCLIB, or synchronize them yourself by tapping each "
             "line while it plays."),
            ("history", "Undo it, weeks later", "Tags, covers, lyrics, renames. The history keeps what was there before.")],
        yours_h="Your files stay yours",
        yours=["It runs on your machine, with no cloud account and no telemetry.",
               "Music files are written only when you apply something, or by automation you turn on.",
               "MP3, FLAC, M4A, Ogg and Opus, in English and Spanish, made for the desktop.",
               "Free software. The AI helpers are optional, and everything else works without them."],
        inst_h="Five minutes to install", inst_p="You need a server with Docker. Save this as compose.yml, set the path to "
            "your music and start it.", inst_q="Then open http://your-server:8000. The first password is in the log.",
        ro="To look around without writing anything, set EDDA_READ_ONLY to true.", options="All the options",
        copy="Copy", copied="Copied",
        skald_h="Listen with Skald", skald_p="The companion Android player for Navidrome and Audiobookshelf. It shows the "
            "artist photos, logos, discographies and lyrics translations you keep in Edda.", skald_go="Get Skald",
        kofi_h="Like it? Keep it going", kofi_p="Edda is free. If it helps your collection, you can invite its developer to "
            "a coffee.", kofi_go="Support on Ko-fi",
        issues="Report a problem", licence="Licence: AGPL-3.0",
        credit="Album covers in the pictures belong to their owners and are shown only to illustrate how Edda works. "
               "The lyrics shown are invented. Typeface: Google Sans Flex (SIL Open Font License)."),
    "es": dict(
        title="Edda: tu colección de música, en orden", other=("../", "English"),
        desc="Aplicación web para tu servidor que ordena etiquetas, carátulas, letras y nombres de tu colección de música, "
             "y todo se puede deshacer.",
        nav=("Funciones", "Instalar", "Skald"), h1=("Tu colección de música,", "en orden."),
        sub="Edda arregla etiquetas, carátulas, letras y nombres de archivo en tu propio servidor. Para quien guarda su "
            "música, y todo cambio se puede deshacer.",
        go="Instalar", code="Código fuente", home="La pantalla de inicio: salud de la biblioteca, pendientes y últimos álbumes",
        cmp_h="Del desorden al estante", cmp_p="Un álbum escrito de dos formas, sin números de pista ni carátula. Edda lo "
            "señala, lo arreglas y se guarda en los archivos. Desliza para comparar.", before="Antes", after="Después",
        drag="Comparar antes y después",
        features=[
            ("home", "Sabe qué falta", "Una nota de salud para toda la biblioteca y la lista de lo pendiente. Buena parte "
             "se completa sola, solo cuando la coincidencia es segura."),
            ("library", "Como un estante de discos", "Cada álbum con su carátula y filtros para lo que falta. Compara "
             "cualquiera con MusicBrainz y aplica solo lo que quieras."),
            ("organize", "Carpetas con sentido", "Renombra a partir de las etiquetas con tu plantilla. Ves cada cambio y "
             "cada conflicto antes de que pase nada."),
            ("sync", "Letras al ritmo de la canción", "Descárgalas de LRCLIB o sincronízalas tú, tocando cada línea "
             "mientras suena."),
            ("history", "Deshazlo semanas después", "Etiquetas, carátulas, letras, nombres. El historial guarda lo que "
             "había antes.")],
        yours_h="Tus archivos son tuyos",
        yours=["Corre en tu equipo, sin cuentas en la nube y sin telemetría.",
               "Los archivos de música solo se escriben cuando aplicas algo, o por la automatización que actives.",
               "MP3, FLAC, M4A, Ogg y Opus, en español e inglés, pensada para el escritorio.",
               "Software libre. Las ayudas con IA son opcionales y sin ellas funciona todo lo demás."],
        inst_h="Instálala en cinco minutos", inst_p="Necesitas un servidor con Docker. Guarda esto como compose.yml, pon la "
            "ruta de tu música y arráncalo.", inst_q="Luego abre http://tu-servidor:8000. La primera contraseña está en el "
            "registro.", ro="Para mirar sin escribir nada, pon EDDA_READ_ONLY en true.", options="Todas las opciones (en inglés)",
        copy="Copiar", copied="Copiado",
        skald_h="Escúchala con Skald", skald_p="El reproductor de Android que acompaña a Edda, para Navidrome y "
            "Audiobookshelf. Muestra las fotos y logos de artistas, las discografías y las traducciones de letras que guardas "
            "en Edda.", skald_go="Descargar Skald",
        kofi_h="¿Te sirve? Apóyala", kofi_p="Edda es gratis. Si ayuda a tu colección, puedes invitar a un café a quien la "
            "desarrolla.", kofi_go="Apoyar en Ko-fi",
        issues="Reportar un problema", licence="Licencia: AGPL-3.0",
        credit="Las carátulas de las imágenes pertenecen a sus dueños y se muestran solo para ilustrar cómo funciona Edda. "
               "Las letras son inventadas. Tipografía: Google Sans Flex (SIL Open Font License)."),
}


# What the second layout adds to each language
EXTRA = {
    "en": dict(
        words=("Tag.", "Cover.", "Sync."), way_h=("Your library,", "your way."),
        way_b="The freedom to keep your collection the way you like it.",
        way_p="Edda reads the folder your player already uses. It points out what is wrong, proposes the fix and waits for you: "
              "nothing is written until you say so, and every change can be taken back.",
        note="One folder is one album.",
        cols=[("Tags", ["MusicBrainz match", "Batch edit", "Genres"]), ("Covers", ["Find a better one", "Embed it", "Artist photos"]),
              ("Lyrics", ["Synced from LRCLIB", "Sync by tapping"]), ("Files", ["Rename and move", "Undo anything"])],
        feat_h=("Made for people who", "keep their music"),
        feat_p="Everything a collection needs, in one place that runs on your own server.",
        grid=[("manage_search", "MusicBrainz", "Compare field by field and apply only what you choose."),
              ("image", "Covers", "Find a proper one and embed it in every track."),
              ("lyrics", "Synced lyrics", "Fetch them, or time them yourself while the song plays."),
              ("drive_file_move", "Organize", "Folders and file names from your own template."),
              ("edit_note", "Batch edit", "Change many albums at once and see the diff first."),
              ("history", "History", "Undo tags, covers, lyrics and renames."),
              ("artist", "Artists", "Photos, discographies and what you are missing."),
              ("queue_music", "Playlists", "Navidrome playlists built from your library."),
              ("file_copy", "Duplicates", "Spot the albums and songs you have twice.")],
        window_alt="The library, album by album",
        card_words=("Synced", "All tags match")),
    "es": dict(
        words=("Etiqueta.", "Ilustra.", "Sincroniza."), way_h=("Tu biblioteca,", "a tu manera."),
        way_b="La libertad de tener tu colección como a ti te gusta.",
        way_p="Edda lee la carpeta que tu reproductor ya usa. Señala lo que está mal, propone el arreglo y te espera: "
              "nada se escribe hasta que lo digas, y todo cambio se puede deshacer.",
        note="Una carpeta es un álbum.",
        cols=[("Etiquetas", ["MusicBrainz", "Editar en lote", "Géneros"]), ("Carátulas", ["Buscar una mejor", "Incrustarla", "Fotos de artista"]),
              ("Letras", ["Sincronizadas de LRCLIB", "Sincronizar a toques"]), ("Archivos", ["Renombrar y mover", "Deshacer todo"])],
        feat_h=("Hecha para quien", "guarda su música"),
        feat_p="Todo lo que pide una colección, en un solo lugar que corre en tu propio servidor.",
        grid=[("manage_search", "MusicBrainz", "Compara campo por campo y aplica solo lo que quieras."),
              ("image", "Carátulas", "Encuentra una buena e incrústala en cada pista."),
              ("lyrics", "Letras sincronizadas", "Descárgalas o márcalas tú mientras suena la canción."),
              ("drive_file_move", "Organizar", "Carpetas y nombres según tu plantilla."),
              ("edit_note", "Editar en lote", "Cambia muchos álbumes y mira antes las diferencias."),
              ("history", "Historial", "Deshaz etiquetas, carátulas, letras y nombres."),
              ("artist", "Artistas", "Fotos, discografías y lo que te falta."),
              ("queue_music", "Playlists", "Playlists de Navidrome hechas con tu biblioteca."),
              ("file_copy", "Duplicados", "Encuentra los álbumes y canciones repetidos.")],
        window_alt="La biblioteca, álbum por álbum",
        card_words=("Sincronizada", "Etiquetas en orden")),
}
ICONS = json.loads((ROOT / "web/src/lib/icons.js").read_text(encoding="utf-8").split("export default ", 1)[1].strip().rstrip(";"))


def page(lang: str) -> str:
    t = {**TEXT[lang], **EXTRA[lang]}
    up = "" if lang == "en" else "../"
    shot = lambda name, alt, cls="shot": f'<img class="{cls}" src="{up}shots/{lang}-{name}.webp" alt="{alt}" loading="lazy">'
    cover = lambda name, cls="", alt="": f'<img class="{cls}" src="{up}assets/covers/{name}.webp" alt="{alt}" width="600" height="600">'
    words = "".join(f"<span>{w}</span> " for w in t["words"])
    cols = "".join(f'<div class="col rise"><h3>{h}</h3>{"".join(f"<span>{c}</span>" for c in chips)}</div>' for h, chips in t["cols"])
    tabs = "".join(f'<button type="button" data-card="{i}"{" aria-current=\'true\'" if i == 0 else ""}>{head}</button>'
                   for i, (_n, head, _t) in enumerate(t["features"]))
    cards = "".join(f'<article class="card c{i}"><h3>{head}</h3><p>{text}</p>{shot(name, head, "peek")}</article>'
                    for i, (name, head, text) in enumerate(t["features"]))
    grid = "".join(f'<li class="rise"><i>{ICONS[icon + "-fill" if icon + "-fill" in ICONS else icon]}</i><h3>{h}</h3><p>{p}</p></li>'
                   for icon, h, p in t["grid"])
    yours = "".join(f"<li>{x}</li>" for x in t["yours"])
    canonical = URL if lang == "en" else URL + "es/"
    other = "es" if lang == "en" else "en"
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{t["title"]}</title>
<meta name="description" content="{t["desc"]}">
<link rel="canonical" href="{canonical}">
<link rel="alternate" hreflang="en" href="{URL}">
<link rel="alternate" hreflang="es" href="{URL}es/">
<meta property="og:title" content="{t["title"]}">
<meta property="og:description" content="{t["desc"]}">
<meta property="og:image" content="{URL}shots/{lang}-banner.webp">
<meta property="og:url" content="{canonical}">
<meta name="theme-color" content="#0b0b0e">
<link rel="icon" href="{up}assets/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="{up}style.css">
</head>
<body>
<nav class="bar" aria-label="Edda">
  <a class="logo" href="./"><img src="{up}assets/logo.svg" alt="Edda"></a>
  <a href="#features">{t["nav"][0]}</a><a href="#skald">{t["nav"][2]}</a><a href="{REPO}">GitHub</a>
  <a href="{t["other"][0]}" lang="{other}">{t["other"][1]}</a>
  <a class="pill" href="#install">{t["nav"][1]}</a>
</nav>
<main>
  <header class="hero wrap">
    <div class="pitch">
      <h1 class="rise">{words}</h1>
      <p class="rise">{t["sub"]}</p>
      <div class="row rise"><a class="pill big" href="#install">{t["go"]}</a><a class="pill big ghost" href="{REPO}">{t["code"]}</a></div>
    </div>
    <div class="stack" aria-hidden="true">
      {cover("pink-floyd", "tile t1")}{cover("soda-stereo", "tile t2")}
      <div class="tile t3"><b>{t["card_words"][0]}</b><i></i><i class="on"></i><i></i><i></i></div>
      {cover("gorillaz", "tile t4")}
      <div class="badge">✓ {t["card_words"][1]}</div>
    </div>
  </header>

  <section class="wrap">
    <h2 class="huge rise">{t["way_h"][0]} <span>{t["way_h"][1]}</span></h2>
    <div class="panel way">
      <div class="scene">
        <div class="disc d1">{cover("daft-punk")}</div><div class="disc d2">{cover("iron-maiden")}</div>
        <div class="window tilt">{shot("library", t["window_alt"], "")}</div>
        <div class="disc d3">{cover("miles-davis")}</div>
      </div>
      <div class="says rise"><h3>{t["way_b"]}</h3><p>{t["way_p"]}</p><small>{t["note"]}</small></div>
    </div>
    <div class="panel cols">{cols}</div>
  </section>

  <section id="features"><div class="stick">
    <div class="wrap centred rise"><h2>{t["feat_h"][0]}<br>{t["feat_h"][1]}</h2><p>{t["feat_p"]}</p><div class="tabs">{tabs}</div></div>
    <div class="rail">{cards}</div>
  </div></section>

  <section class="wrap">
    <div class="lead rise"><h2>{t["cmp_h"]}</h2><p>{t["cmp_p"]}</p></div>
    <div class="compare rise">
      {shot("before", t["before"])}
      {shot("after", t["after"], "shot top")}
      <input type="range" min="0" max="100" value="50" aria-label="{t["drag"]}">
      <span class="handle" aria-hidden="true"></span>
    </div>
    <div class="ends"><span>{t["before"]}</span><span>{t["after"]}</span></div>
  </section>

  <section class="wrap gridwrap"><div class="ghostword" aria-hidden="true">edda</div><ul class="grid">{grid}</ul></section>

  <section class="wrap" id="install">
    <h2 class="huge rise">{t["yours_h"].rsplit(" ", 2)[0]} <span>{" ".join(t["yours_h"].rsplit(" ", 2)[1:])}</span></h2>
    <div class="panel install">
      <div class="rise">
        <h3>{t["inst_h"]}</h3><p>{t["inst_p"]}</p>
        <pre id="compose"><code>{COMPOSE}</code></pre>
        <pre><code>docker compose up -d
docker compose logs edda | grep "created the login"</code></pre>
        <p>{t["inst_q"]} {t["ro"]}</p>
        <div class="row"><button class="pill big" type="button" data-copy="compose" data-done="{t["copied"]}">{t["copy"]} compose.yml</button>
          <a class="pill big ghost" href="{REPO}/blob/main/docs/configuration.md">{t["options"]}</a></div>
      </div>
      <ul class="rise">{yours}</ul>
    </div>
  </section>

  <section class="wrap pair">
    <div class="panel rise" id="skald"><h3>{t["skald_h"]}</h3><p>{t["skald_p"]}</p><a class="pill big ghost" href="https://github.com/JotnarDev/skald">{t["skald_go"]}</a></div>
    <div class="panel rise warm"><h3>{t["kofi_h"]}</h3><p>{t["kofi_p"]}</p><a class="pill big" href="{KOFI}">{t["kofi_go"]}</a></div>
  </section>
</main>
<footer class="wrap">
  <img class="mark" src="{up}assets/mark.svg" alt="">
  <div class="links">
    <a href="{REPO}">GitHub</a><a href="{REPO}/issues/new/choose">{t["issues"]}</a><a href="{REPO}/blob/main/LICENSE">{t["licence"]}</a>
    <a href="https://github.com/JotnarDev/skald">Skald</a><a href="{KOFI}">Ko-fi</a><a href="{t["other"][0]}" lang="{other}">{t["other"][1]}</a>
  </div>
  <p>{t["credit"]}</p>
</footer>
<script src="{up}site.js"></script>
</body>
</html>
"""


def main(out: Path):
    shutil.rmtree(out, ignore_errors=True)
    (out / "es").mkdir(parents=True)
    shutil.copytree(ROOT / "site/assets", out / "assets")
    shutil.copytree(ROOT / "docs/screenshots", out / "shots")
    for name in ("style.css", "site.js"):
        shutil.copy(ROOT / "site" / name, out / name)
    shutil.copy(ROOT / "branding/logo/edda-wordmark-reversed.svg", out / "assets/logo.svg")
    shutil.copy(ROOT / "branding/web/favicon.svg", out / "assets/favicon.svg")
    shutil.copy(ROOT / "branding/logo/edda-symbol-mono-ff5a4f.svg", out / "assets/mark.svg")
    (out / "index.html").write_text(page("en"), encoding="utf-8")
    (out / "es/index.html").write_text(page("es"), encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
