"""The header of the READMEs: its own dark background, so it reads in GitHub's light and dark themes.

    python3 docs/demo/make_banner.py /tmp/demo-music <google-sans-flex-latin-rond-normal.woff2> <chrome>

The font comes from web/node_modules/@fontsource-variable/google-sans-flex/files/ after `npm ci`."""
import base64
import io
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
SHOWN = ("Radiohead", "Pink Floyd", "Daft Punk", "Miles Davis", "Fleetwood Mac", "Gorillaz", "Iron Maiden", "Metallica",
         "Soda Stereo")
TAGLINES = {"en": ("Your music library,", "in order.", "Tags · covers · lyrics · file names — on your own server"),
            "es": ("Tu colección de música,", "en orden.", "Etiquetas · carátulas · letras · nombres — en tu servidor")}


def uri(data: bytes, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(data).decode()}"


def covers(music: Path):
    """The covers of the demo library (make_real_demo.py keeps one per artist as artist.jpg)."""
    out = []
    for name in SHOWN:
        buf = io.BytesIO()
        Image.open(music / name / "artist.jpg").resize((420, 420)).save(buf, "PNG")
        out.append(uri(buf.getvalue(), "image/png"))
    return out


def main(music: Path, font: Path, chrome: str):
    pics = covers(music)
    logo = uri((ROOT / "branding/logo/edda-wordmark-reversed.svg").read_bytes(), "image/svg+xml")
    tiles = "".join(f'<img src="{p}">' for p in pics)
    for lang, (a, b, sub) in TAGLINES.items():
        html = f"""<!doctype html><meta charset="utf-8"><style>
@font-face {{ font-family: G; src: url({uri(font.read_bytes(), "font/woff2")}); font-weight: 100 900; }}
html, body {{ margin: 0; width: 1280px; height: 460px; background: transparent; overflow: hidden; }}
.card {{ position: relative; width: 1280px; height: 460px; border-radius: 36px; overflow: hidden; background: #121318;
  font-family: G, sans-serif; color: #E3E1E9; }}
.glow {{ position: absolute; inset: 0; background: radial-gradient(700px 500px at 0% 0%, #5C1D1A 0%, transparent 70%); }}
.wall {{ position: absolute; right: -70px; top: -90px; display: grid; grid-template-columns: repeat(3, 190px); gap: 18px;
  transform: rotate(8deg); }}
.wall img {{ width: 190px; height: 190px; border-radius: 22px; box-shadow: 0 14px 30px rgb(0 0 0 / .45); }}
.text {{ position: absolute; left: 68px; top: 58px; }}
.logo {{ height: 92px; margin-left: -10px; }}
h1 {{ margin: 34px 0 0; font-size: 58px; line-height: 1.06; letter-spacing: -.02em; font-weight: 700; font-variation-settings: 'ROND' 100; }}
h1 b {{ color: #FF5A4F; display: block; font-weight: 700; }}
p {{ margin: 24px 0 0; font-size: 21px; color: #C6C5D0; }}
</style><div class="card"><div class="glow"></div><div class="wall">{tiles}</div>
<div class="text"><img class="logo" src="{logo}"><h1>{a}<b>{b}</b></h1><p>{sub}</p></div></div>"""
        with tempfile.TemporaryDirectory() as tmp:
            page, png = Path(tmp) / "b.html", Path(tmp) / "b.png"
            page.write_text(html)
            subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--window-size=1280,460",
                            "--default-background-color=00000000", "--virtual-time-budget=3000", f"--screenshot={png}",
                            page.as_uri()], check=True, capture_output=True)
            Image.open(png).save(ROOT / f"docs/screenshots/{lang}-banner.webp", quality=90, method=6)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3])
