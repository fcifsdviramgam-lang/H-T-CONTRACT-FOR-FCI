import io
from html import escape
from datetime import datetime
from typing import List, Dict, Any
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle


def _add_page_number(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.HexColor("#475569"))
    canvas.drawString(15 * mm, 10 * mm, f"H&T Contract of FCI — Generated {datetime.utcnow().strftime('%Y-%m-%d %H:%M UTC')}")
    canvas.drawRightString(A4[0] - 15 * mm, 10 * mm, f"Page {doc.page}")
    canvas.restoreState()


def generate_table_pdf(
    title: str,
    subtitle: str,
    metadata_rows: List[List[str]],
    headers: List[str],
    rows: List[List[Any]],
    totals_row: List[str] | None = None,
    include_signatures: bool = False,
) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=18 * mm,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle("TitleCustom", parent=styles["Heading1"], fontSize=14, textColor=colors.HexColor("#0f172a"), spaceAfter=2)
    sub_style = ParagraphStyle("SubCustom", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#475569"), spaceAfter=8)
    cell_style = ParagraphStyle("CellCustom", parent=styles["Normal"], fontSize=8, leading=10)

    story = [
        Paragraph(escape(title), title_style),
        Paragraph(escape(subtitle), sub_style),
    ]

    if metadata_rows:
        meta_tbl = Table([[Paragraph(escape(str(v)), cell_style) for v in row] for row in metadata_rows], hAlign="LEFT")
        meta_tbl.setStyle(
            TableStyle([
                ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
                ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("INNERGRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#e2e8f0")),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ])
        )
        story.extend([meta_tbl, Spacer(1, 8)])

    table_data = [[Paragraph(f"<b>{escape(str(h))}</b>", cell_style) for h in headers]]
    for r in rows:
        table_data.append([Paragraph(escape(str(v if v is not None else "")), cell_style) for v in r])
    if totals_row:
        table_data.append([Paragraph(f"<b>{escape(str(v))}</b>", cell_style) for v in totals_row])

    usable_w = A4[0] - 28 * mm
    col_w = usable_w / max(1, len(headers))
    tbl = Table(table_data, colWidths=[col_w] * len(headers), repeatRows=1)
    ts = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#cbd5e1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]
    if totals_row:
        ts.append(("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#e2e8f0")))
    tbl.setStyle(TableStyle(ts))
    story.append(tbl)

    if include_signatures:
        story.append(Spacer(1, 18))
        sig_data = [
            ["___________________________", "___________________________", "___________________________"],
            ["Prepared By (Field / Depot)", "Verified By (In-Charge)", "Approved By (Administrator / Manager)"],
        ]
        sig_tbl = Table(sig_data, colWidths=[usable_w / 3] * 3)
        sig_tbl.setStyle(
            TableStyle([
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
            ])
        )
        story.append(sig_tbl)

    doc.build(story, onFirstPage=_add_page_number, onLaterPages=_add_page_number)
    return buf.getvalue()


def generate_table_excel(
    sheet_title: str,
    title: str,
    metadata_rows: List[List[str]],
    headers: List[str],
    rows: List[List[Any]],
    totals_row: List[Any] | None = None,
) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_title[:31]

    thin = Side(border_style="thin", color="CBD5E1")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    header_fill = PatternFill("solid", fgColor="1E293B")
    header_font = Font(bold=True, color="FFFFFF", size=10)
    title_font = Font(bold=True, size=13, color="0F172A")
    total_fill = PatternFill("solid", fgColor="E2E8F0")

    ws.append([title])
    ws["A1"].font = title_font
    ws.append([])

    for mrow in metadata_rows:
        ws.append(mrow)
    if metadata_rows:
        ws.append([])

    header_row_idx = ws.max_row + 1
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=header_row_idx, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        cell.border = border

    for r in rows:
        ws.append(r)
        cur_r = ws.max_row
        for col_idx in range(1, len(headers) + 1):
            c = ws.cell(row=cur_r, column=col_idx)
            c.border = border
            c.alignment = Alignment(vertical="center", wrap_text=True)

    if totals_row:
        ws.append(totals_row)
        cur_r = ws.max_row
        for col_idx in range(1, len(headers) + 1):
            c = ws.cell(row=cur_r, column=col_idx)
            c.fill = total_fill
            c.font = Font(bold=True)
            c.border = border

    for col in ws.columns:
        max_len = max(len(str(c.value or "")) for c in col)
        ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 3, 12), 42)

    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.page_setup.orientation = ws.ORIENTATION_LANDSCAPE if len(headers) > 7 else ws.ORIENTATION_PORTRAIT

    # Every text surface, including metadata and totals, may contain user input.
    for row in ws:
        for cell in row:
            if isinstance(cell.value, str) and cell.value.lstrip().startswith(('=', '+', '-', '@')):
                cell.value = "'" + cell.value
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
