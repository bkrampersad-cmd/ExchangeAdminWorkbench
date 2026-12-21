"""Build "User Manual.pdf" from help_content.py, version.py and the rendered help images.

Run:  python generate_manual.py
The in-app Help page uses the same help_content.py, so the manual and the app
always say the same thing. Re-run this after editing help or bumping the version
(build_exe.bat runs it automatically).
"""

import os
import sys

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (Image, KeepTogether, ListFlowable, ListItem, PageBreak, Paragraph,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

from help_content import TOPICS
from version import APP_NAME, APP_TAGLINE, APP_VERSION, VERSION_NAME, RELEASE_DATE, COPYRIGHT, CHANGELOG

ROOT = os.path.dirname(os.path.abspath(__file__))
HELP_IMG = os.path.join(ROOT, "assets", "help")
OUT = os.path.join(ROOT, "User Manual.pdf")

NAVY = colors.HexColor("#0E2A66")
ACCENT = colors.HexColor("#2F6FE4")
MUTED = colors.HexColor("#5B6478")

ss = getSampleStyleSheet()
H1 = ParagraphStyle("H1", parent=ss["Heading1"], fontName="Helvetica-Bold", fontSize=20, textColor=NAVY, spaceAfter=10)
H2 = ParagraphStyle("H2", parent=ss["Heading2"], fontName="Helvetica-Bold", fontSize=13.5, textColor=NAVY,
                    spaceBefore=8, spaceAfter=4)
BODY = ParagraphStyle("Body", parent=ss["BodyText"], fontName="Helvetica", fontSize=11, leading=15, alignment=TA_LEFT,
                      spaceAfter=6)
SMALL = ParagraphStyle("Small", parent=BODY, fontSize=9.5, textColor=MUTED)


def esc(t):
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def check_banner():
    """The cover banner (about.png) has the version drawn into it. Re-render it if Cairo is available; otherwise stop
    the build if it was rendered for a different version (this happened once: a 1.3 banner on the 1.4 manual)."""
    stamp = os.path.join(HELP_IMG, "about.version")
    want = f"{APP_VERSION} {VERSION_NAME}"
    try:
        import cairosvg  # noqa: F401
        import subprocess
        subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools",
                                                     "render_assets.py")], check=True)
        return
    except ImportError:
        pass
    have = open(stamp, encoding="utf-8").read().strip() if os.path.exists(stamp) else "unknown"
    if have != want:
        sys.exit(f"assets/help/about.png was rendered for version {have}, not {want}. "
                 "Run python tools/render_assets.py (needs cairosvg) and try again.")


def img(name, width=6.9 * inch):
    p = os.path.join(HELP_IMG, f"{name}.png")
    if not os.path.exists(p):
        return None
    from PIL import Image as PILImage
    w, h = PILImage.open(p).size
    return Image(p, width=width, height=width * h / w)


def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(0.8 * inch, 0.5 * inch, f"{APP_NAME} {APP_VERSION} “{VERSION_NAME}” – User Manual")
    canvas.drawRightString(letter[0] - 0.8 * inch, 0.5 * inch, f"Page {doc.page}")
    canvas.restoreState()


def build():
    story = []
    cover = img("about")
    if cover:
        story += [Spacer(1, 1.2 * inch), cover, Spacer(1, 0.4 * inch)]
    story += [Paragraph(f"{APP_NAME} User Manual", H1),
              Paragraph(f"{esc(APP_TAGLINE)}. Version {APP_VERSION} “{VERSION_NAME}”, released {RELEASE_DATE}.", BODY),
              Spacer(1, 0.2 * inch), Paragraph("Contents", H2)]
    for i, t in enumerate(TOPICS, 1):
        story.append(Paragraph(f"{i}. {esc(t['title'])}", BODY))
    story.append(Paragraph(f"{len(TOPICS) + 1}. Version history", BODY))
    story += [Spacer(1, 0.4 * inch), Paragraph(esc(COPYRIGHT), SMALL), PageBreak()]

    for i, t in enumerate(TOPICS, 1):
        block = [Paragraph(f"{i}. {esc(t['title'])}", H1)]
        im = img(t.get("image")) if t.get("image") else None
        if im:
            block += [im, Spacer(1, 8)]
        story.append(KeepTogether(block[:2]) if im else block[0])
        if im:
            story += block[2:]
        for kind, val in t["blocks"]:
            if kind == "p":
                story.append(Paragraph(esc(val), BODY))
            elif kind == "h":
                story.append(Paragraph(esc(val), H2))
            elif kind in ("bullets", "steps"):
                items = [ListItem(Paragraph(esc(v), BODY), leftIndent=14) for v in val]
                story.append(ListFlowable(items, bulletType="1" if kind == "steps" else "bullet", start="1" if kind == "steps" else None,
                                          bulletColor=ACCENT, leftIndent=16, bulletFontSize=10))
        story.append(PageBreak())

    story.append(Paragraph(f"{len(TOPICS) + 1}. Version history", H1))
    for e in CHANGELOG:
        story.append(Paragraph(f"{e['version']} “{esc(e['name'])}” – {e['date']}", H2))
        story.append(ListFlowable([ListItem(Paragraph(esc(x), BODY), leftIndent=14) for x in e["items"]],
                                  bulletType="bullet", bulletColor=ACCENT, leftIndent=16))
    story += [Spacer(1, 0.3 * inch), Paragraph(esc(COPYRIGHT), SMALL)]

    doc = SimpleDocTemplate(OUT, pagesize=letter, leftMargin=0.8 * inch, rightMargin=0.8 * inch,
                            topMargin=0.8 * inch, bottomMargin=0.8 * inch,
                            title=f"{APP_NAME} User Manual", author="Beeran Rampersad")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    print("Wrote", OUT)


if __name__ == "__main__":
    check_banner()
    build()
