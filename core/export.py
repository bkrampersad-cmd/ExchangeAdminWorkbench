"""Export a results table to Excel (.xlsx), CSV, PDF or Word (.docx).

Used by every tool page's Export menu and by the Reports section. Each export carries a title, the tenant,
when it was made and any filter, so a printed or emailed report stands on its own.
"""

import csv
from datetime import datetime

FORMATS = {
    "xlsx": ("Excel workbook (.xlsx)", ".xlsx"),
    "csv": ("CSV (.csv)", ".csv"),
    "pdf": ("PDF (.pdf)", ".pdf"),
    "docx": ("Word document (.docx)", ".docx"),
}
DEFAULT_FORMATS = ("xlsx", "csv")      # tools that don't say otherwise
APP = "Exchange Admin Workbench"


def cell(v):
    """A value as report text: Yes/No for booleans, lists joined, None as blank."""
    if v is None:
        return ""
    if v is True:
        return "Yes"
    if v is False:
        return "No"
    if isinstance(v, (list, tuple)):
        return ", ".join(cell(x) for x in v)
    if isinstance(v, dict):
        return "; ".join(f"{k}: {cell(x)}" for k, x in v.items())
    if isinstance(v, float):
        return f"{v:,.2f}".rstrip("0").rstrip(".") if abs(v) < 1e15 else str(v)
    return str(v)


def _numeric(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def export(path, fmt, title, columns, rows, subtitle_lines=()):
    """Write rows (dicts) to path. columns is the ordered list of keys to include."""
    fmt = fmt.lower()
    meta = [f"Created {datetime.now():%B %d, %Y %I:%M %p}".replace(" 0", " ")] + [s for s in subtitle_lines if s]
    if fmt == "csv":
        _csv(path, columns, rows)
    elif fmt == "xlsx":
        _xlsx(path, title, columns, rows, meta)
    elif fmt == "pdf":
        _pdf(path, title, columns, rows, meta)
    elif fmt == "docx":
        _docx(path, title, columns, rows, meta)
    else:
        raise ValueError(f"Unknown export format: {fmt}")
    return path


def _csv(path, columns, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:      # BOM: Excel opens accents correctly
        w = csv.writer(f)
        w.writerow(columns)
        for r in rows:
            w.writerow([cell(r.get(c)) for c in columns])


def _xlsx(path, title, columns, rows, meta):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = (title[:31] or "Report").replace("/", "-").replace("\\", "-").replace("?", "").replace("*", "") \
        .replace("[", "(").replace("]", ")").replace(":", "-")
    head_font, head_fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="2D5BD7")
    ws.append(columns)
    for c in ws[1]:
        c.font, c.fill = head_font, head_fill
        c.alignment = Alignment(vertical="center")
    widths = [len(c) for c in columns]
    for r in rows:
        line = []
        for i, c in enumerate(columns):
            v = r.get(c)
            val = v if _numeric(v) else cell(v)
            if isinstance(val, str) and val[:1] in "=+-@":     # never let a value run as a formula
                val = "'" + val
            line.append(val)
            widths[i] = max(widths[i], min(60, len(cell(v))))
        ws.append(line)
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = max(8, w + 2)
    ws.freeze_panes = "A2"
    if rows:
        ws.auto_filter.ref = f"A1:{get_column_letter(len(columns))}{len(rows) + 1}"
    info = wb.create_sheet("About this report")
    for line in [title, APP] + list(meta) + [f"{len(rows)} row(s)"]:
        info.append([line])
    info["A1"].font = Font(bold=True, size=14)
    info.column_dimensions["A"].width = 90
    wb.properties.title = title
    wb.properties.creator = APP
    wb.save(path)


def _col_weights(columns, rows):
    """Relative column widths from the header and a sample of the values (long text gets more room)."""
    sample = rows[:300]
    out = []
    for c in columns:
        longest = max([len(c)] + [len(cell(r.get(c))) for r in sample])
        out.append(max(6, min(40, longest)))
    return out


def _pdf(path, title, columns, rows, meta):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape

    page = landscape(letter) if len(columns) > 4 else letter
    doc = SimpleDocTemplate(path, pagesize=page, leftMargin=0.5 * inch, rightMargin=0.5 * inch,
                            topMargin=0.6 * inch, bottomMargin=0.6 * inch, title=title, author=APP)
    n = len(columns)
    size = 9 if n <= 5 else 8 if n <= 8 else 7 if n <= 11 else 6
    h1 = ParagraphStyle("h1", fontName="Helvetica-Bold", fontSize=16, leading=20, spaceAfter=4)
    small = ParagraphStyle("s", fontName="Helvetica", fontSize=9, leading=12, textColor=colors.HexColor("#555555"))
    body = ParagraphStyle("b", fontName="Helvetica", fontSize=size, leading=size + 2.5)
    head = ParagraphStyle("h", parent=body, fontName="Helvetica-Bold", textColor=colors.white)
    story = [Paragraph(escape(title), h1)]
    for line in list(meta) + [f"{len(rows)} row(s)"]:
        story.append(Paragraph(escape(line), small))
    story.append(Spacer(1, 10))
    if not rows:
        story.append(Paragraph("Nothing found.", small))
    else:
        weights = _col_weights(columns, rows)
        avail = page[0] - doc.leftMargin - doc.rightMargin
        widths = [avail * w / sum(weights) for w in weights]
        data = [[Paragraph(escape(c), head) for c in columns]]
        for r in rows:
            data.append([Paragraph(escape(cell(r.get(c)))[:2000], body) for c in columns])
        t = Table(data, colWidths=widths, repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2D5BD7")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F4FA")]),
            ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#C9D1E0")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3),
        ]))
        story.append(t)

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor("#777777"))
        canvas.drawString(d.leftMargin, 0.35 * inch, f"{title}  ·  {APP}")
        canvas.drawRightString(page[0] - d.rightMargin, 0.35 * inch, f"Page {d.page}")
        canvas.restoreState()
    doc.build(story, onFirstPage=footer, onLaterPages=footer)


def _docx(path, title, columns, rows, meta):
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Inches, Pt, RGBColor

    d = Document()
    sec = d.sections[0]
    if len(columns) > 4:
        sec.orientation = WD_ORIENT.LANDSCAPE
        sec.page_width, sec.page_height = sec.page_height, sec.page_width
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, side, Inches(0.6))
    d.core_properties.title = title
    d.core_properties.author = APP
    d.add_heading(title, level=1)
    for line in list(meta) + [f"{len(rows)} row(s)"]:
        p = d.add_paragraph(line)
        p.paragraph_format.space_after = Pt(0)
        for run in p.runs:
            run.font.size = Pt(9)
            run.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
    d.add_paragraph()
    if not rows:
        d.add_paragraph("Nothing found.")
        d.save(path)
        return
    n = len(columns)
    size = Pt(9 if n <= 5 else 8 if n <= 8 else 7 if n <= 11 else 6)
    table = d.add_table(rows=1, cols=n)
    table.style = "Table Grid"
    avail = sec.page_width - sec.left_margin - sec.right_margin
    weights = _col_weights(columns, rows)

    def shade(c, hexcolor):
        tc = c._tc.get_or_add_tcPr()
        el = OxmlElement("w:shd")
        el.set(qn("w:val"), "clear")
        el.set(qn("w:color"), "auto")
        el.set(qn("w:fill"), hexcolor)
        tc.append(el)

    hdr = table.rows[0]
    trpr = hdr._tr.get_or_add_trPr()          # repeat the header row on every page
    rh = OxmlElement("w:tblHeader")
    rh.set(qn("w:val"), "true")
    trpr.append(rh)
    for i, c in enumerate(columns):
        cl = hdr.cells[i]
        cl.text = ""
        run = cl.paragraphs[0].add_run(c)
        run.bold = True
        run.font.size = size
        run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        shade(cl, "2D5BD7")
    for k, r in enumerate(rows):
        cells = table.add_row().cells
        for i, c in enumerate(columns):
            cells[i].text = ""
            run = cells[i].paragraphs[0].add_run(cell(r.get(c))[:2000])
            run.font.size = size
            if k % 2 and len(rows) <= 2000:          # banding is slow on very long tables
                shade(cells[i], "F1F4FA")
    table.autofit = False
    for i, w in enumerate(weights):
        width = int(avail * w / sum(weights))
        table.columns[i].width = width
        for row in table.rows:
            row.cells[i].width = width
    d.save(path)
