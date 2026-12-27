"""Builds the website into a folder: English at /, Spanish at /es/.

    python3 site/build.py _site

Standard library only. The pictures are the ones of the READMEs (docs/screenshots)."""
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
               "MP3, FLAC, M4A, Ogg and Opus, in English and Spanish, on a computer or a phone.",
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
               "MP3, FLAC, M4A, Ogg y Opus, en español e inglés, en computador o teléfono.",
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


def page(lang: str) -> str:
    t = TEXT[lang]
    up = "" if lang == "en" else "../"
    img = lambda name, alt, extra="": (f'<img class="shot{extra}" src="{up}shots/{lang}-{name}.webp" alt="{alt}" '
                                       'width="1440" height="900" loading="lazy">')
    features = "".join(
        f'<article class="feature rise{" flip" if i % 2 else ""}"><div><h3>{head}</h3><p>{text}</p></div>{img(name, head)}</article>'
        for i, (name, head, text) in enumerate(t["features"]))
    yours = "".join(f"<li>{x}</li>" for x in t["yours"])
    canonical = URL if lang == "en" else URL + "es/"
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
<meta name="theme-color" content="#121318">
<link rel="icon" href="{up}assets/favicon.svg" type="image/svg+xml">
<link rel="stylesheet" href="{up}style.css">
</head>
<body>
<header class="wrap">
  <a class="logo" href="./"><img src="{up}assets/logo.svg" alt="Edda"></a>
  <a href="#features">{t["nav"][0]}</a><a href="#install">{t["nav"][1]}</a><a href="#skald">{t["nav"][2]}</a>
  <a href="{REPO}">GitHub</a><a href="{t["other"][0]}" lang="{"es" if lang == "en" else "en"}">{t["other"][1]}</a>
</header>
<main>
  <div class="wrap hero">
    <h1>{t["h1"][0]} <em>{t["h1"][1]}</em></h1>
    <p>{t["sub"]}</p>
    <div class="row"><a class="button" href="#install">{t["go"]}</a><a class="button quiet" href="{REPO}">{t["code"]}</a></div>
    <img class="shot" src="{up}shots/{lang}-home.webp" alt="{t["home"]}" width="1440" height="900">
  </div>
  <section class="wrap">
    <div class="lead rise"><h2>{t["cmp_h"]}</h2><p>{t["cmp_p"]}</p></div>
    <div class="compare rise">
      {img("before", t["before"])}
      {img("after", t["after"], " top")}
      <input type="range" min="0" max="100" value="50" aria-label="{t["drag"]}">
      <span class="handle" aria-hidden="true"></span>
    </div>
    <div class="ends"><span>{t["before"]}</span><span>{t["after"]}</span></div>
  </section>
  <section class="wrap" id="features">{features}</section>
  <div class="yours"><div class="wrap"><h2>{t["yours_h"]}</h2><ul>{yours}</ul></div></div>
  <section class="wrap install" id="install">
    <div class="rise"><h2>{t["inst_h"]}</h2><p>{t["inst_p"]}</p><p>{t["inst_q"]}</p><p>{t["ro"]}</p>
      <p><a href="{REPO}/blob/main/docs/configuration.md">{t["options"]}</a></p></div>
    <div class="rise">
      <pre id="compose"><code>{COMPOSE}</code></pre>
      <pre id="run"><code>docker compose up -d
docker compose logs edda | grep "created the login"</code></pre>
      <div class="row"><button class="button quiet" type="button" data-copy="compose" data-done="{t["copied"]}">{t["copy"]} compose.yml</button></div>
    </div>
  </section>
  <section class="wrap pair">
    <div class="rise" id="skald"><h2>{t["skald_h"]}</h2><p>{t["skald_p"]}</p><a class="button quiet" href="https://github.com/JotnarDev/skald">{t["skald_go"]}</a></div>
    <div class="rise"><h2>{t["kofi_h"]}</h2><p>{t["kofi_p"]}</p><a class="button" href="{KOFI}">{t["kofi_go"]}</a></div>
  </section>
</main>
<footer class="wrap">
  <div class="row"><a href="{REPO}">GitHub</a><a href="{REPO}/issues/new/choose">{t["issues"]}</a><a href="{REPO}/blob/main/LICENSE">{t["licence"]}</a></div>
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
    (out / "index.html").write_text(page("en"), encoding="utf-8")
    (out / "es/index.html").write_text(page("es"), encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
