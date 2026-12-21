"""Render the Workbench's SVG artwork to the PNG/ICO files the app and installer use.

The SVGs in assets/ are the source of truth; never hand-edit the PNGs or ICO.
Run after changing any SVG or the version:   python tools/render_assets.py
Needs: pip install cairosvg pillow   (cairosvg needs the Cairo library; on
Windows the easiest route is `pip install cairosvg` plus the GTK runtime, or
run this script on any machine with Cairo and copy assets/ back.)

about.svg contains {{VERSION}} and {{VERSION_NAME}}, filled from version.py.
"""

import io
import os
import sys

import cairosvg
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from version import APP_VERSION, VERSION_NAME  # noqa: E402

A = os.path.join(ROOT, "assets")


def png(svg_text, width):
    return Image.open(io.BytesIO(cairosvg.svg2png(bytestring=svg_text.encode("utf-8"), output_width=width))).convert("RGBA")


def main():
    icon = open(os.path.join(A, "icon.svg"), encoding="utf-8").read()
    big = png(icon, 512)
    for size in (64, 256):
        png(icon, size).save(os.path.join(A, f"icon-{size}.png"))
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    frames = [png(icon, s) for s in sizes]
    frames[-1].save(os.path.join(A, "icon.ico"), format="ICO", sizes=[(s, s) for s in sizes], append_images=frames[:-1])
    big.save(os.path.join(A, "icon-512.png"))
    hd = os.path.join(A, "help")
    for f in sorted(os.listdir(hd)):
        if f.endswith(".svg"):
            s = open(os.path.join(hd, f), encoding="utf-8").read()
            s = s.replace("{{VERSION}}", APP_VERSION).replace("{{VERSION_NAME}}", VERSION_NAME)
            png(s, 1560).save(os.path.join(hd, f[:-4] + ".png"))
            print("rendered", f)
    with open(os.path.join(hd, "about.version"), "w", encoding="utf-8") as fh:   # generate_manual checks this
        fh.write(f"{APP_VERSION} {VERSION_NAME}\n")
    print("icon.ico, icon-64.png, icon-256.png, icon-512.png written")


if __name__ == "__main__":
    main()
