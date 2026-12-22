"""Quotation, invoice and requirements record as PDF. English labels, en-GB number format."""

from datetime import date
from decimal import Decimal
from io import BytesIO
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

INK = colors.HexColor("#0B1220")
BORDER = colors.HexColor("#E7E5E4")
AMBER = colors.HexColor("#F5A524")
STYLES = getSampleStyleSheet()
BODY = ParagraphStyle(
    "body", parent=STYLES["Normal"], fontName="Helvetica", fontSize=9, leading=12, textColor=INK
)
SMALL = ParagraphStyle(
    "small", parent=BODY, fontSize=7.5, leading=10, textColor=colors.HexColor("#57534E")
)
H1 = ParagraphStyle("h1", parent=BODY, fontName="Helvetica-Bold", fontSize=18, leading=22)
H2 = ParagraphStyle("h2", parent=BODY, fontName="Helvetica-Bold", fontSize=11, leading=14)


def eur(value: Decimal | str) -> str:
    """en-GB currency format: 1,234.56 EUR (thousands comma, decimal point)."""
    return f"{Decimal(str(value)):,.2f} EUR"


def num(value: Decimal | str) -> str:
    d = Decimal(str(value))
    return f"{d:,.3f}".rstrip("0").rstrip(".") if d != d.to_integral() else f"{d:,.0f}"


def gb_date(d: date) -> str:
    return d.strftime("%d %b %Y")


def _letterhead(
    company: dict[str, str], title: str, meta: list[tuple[str, str]], recipient: str
) -> list[Any]:
    left = Paragraph(
        f"<b>{company['name']}</b><br/>{company.get('street', '')}<br/>"
        f"{company['city']}<br/>VAT ID {company['vat_id']}<br/>"
        f"Tax number {company['tax_number']}",
        SMALL,
    )
    right = Table(
        [[Paragraph(k, SMALL), Paragraph(v, BODY)] for k, v in meta], colWidths=[30 * mm, 50 * mm]
    )
    head = Table([[left, right]], colWidths=[95 * mm, 85 * mm])
    head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return [
        head,
        Spacer(1, 8 * mm),
        Paragraph(f"To: {recipient}", BODY),
        Spacer(1, 6 * mm),
        Paragraph(title, H1),
        Spacer(1, 4 * mm),
    ]


def _lines_table(lines: list[dict[str, Any]], extra: list[list[Any]] | None = None) -> Table:
    data: list[list[Any]] = [["Pos.", "Description", "Qty", "Unit", "Unit price", "Total"]]
    for ln in lines:
        data.append(
            [
                ln["line_id"],
                Paragraph(ln["description"], BODY),
                num(ln["qty"]),
                ln["unit"],
                eur(ln["unit_price"]),
                eur(ln["total"]),
            ]
        )
    data += extra or []
    t = Table(data, colWidths=[14 * mm, 76 * mm, 18 * mm, 16 * mm, 26 * mm, 30 * mm], repeatRows=1)
    t.setStyle(
        TableStyle(
            [
                ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8),
                ("FONT", (0, 1), (-1, -1), "Helvetica", 8),
                ("TEXTCOLOR", (0, 0), (-1, -1), INK),
                ("LINEBELOW", (0, 0), (-1, 0), 0.8, INK),
                ("LINEBELOW", (0, 1), (-1, -1), 0.25, BORDER),
                ("ALIGN", (2, 0), (2, -1), "RIGHT"),
                ("ALIGN", (4, 0), (-1, -1), "RIGHT"),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    return t


def _totals(rows: list[tuple[str, str]]) -> Table:
    t = Table([[Paragraph(k, BODY), eur(v)] for k, v in rows], colWidths=[150 * mm, 30 * mm])
    t.setStyle(
        TableStyle(
            [
                ("ALIGN", (1, 0), (1, -1), "RIGHT"),
                ("FONT", (0, -1), (-1, -1), "Helvetica-Bold", 9),
                ("LINEABOVE", (0, -1), (-1, -1), 0.8, INK),
            ]
        )
    )
    return t


def _build(story: list[Any], footer: str) -> bytes:
    buf = BytesIO()

    def page(canvas: Any, doc: Any) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#57534E"))
        canvas.drawString(15 * mm, 10 * mm, footer)
        canvas.drawRightString(195 * mm, 10 * mm, f"Page {doc.page}")
        canvas.setFillColor(AMBER)
        canvas.rect(15 * mm, 287 * mm, 180 * mm, 1.2 * mm, stroke=0, fill=1)
        canvas.restoreState()

    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=18 * mm,
    )
    doc.build(story, onFirstPage=page, onLaterPages=page)
    return buf.getvalue()


FOOTER = "Indicative reference prices and fictional examples (seminar demo, FAU Group 3)."


def quote_pdf(
    q: dict[str, Any], company: dict[str, str], issued: date, valid_until: date, draft: bool
) -> bytes:
    t = q["totals"]
    title = "Quotation" + (" (draft, not valid for acceptance)" if draft else "")
    meta = [
        ("Quotation no.", q["id"]),
        ("Version", str(q.get("version") or "draft")),
        ("Date", gb_date(issued)),
        ("Valid until", gb_date(valid_until)),
    ]
    story = _letterhead(company, title, meta, q.get("customer_name") or "Customer")
    story += [
        Paragraph(q.get("title", ""), H2),
        Spacer(1, 3 * mm),
        _lines_table(q["lines"]),
        Spacer(1, 4 * mm),
        _totals(
            [
                ("Net amount", t["net"]),
                (f"VAT {Decimal(t['vat_rate']) * 100:.0f} %", t["vat"]),
                ("Total", t["gross"]),
            ]
        ),
        Spacer(1, 6 * mm),
        Paragraph(
            f"Payment terms: {Decimal(q['deposit_percent']) * 100:.0f} % deposit on "
            "acceptance, balance on completion within 14 days of invoice.",
            BODY,
        ),
        Paragraph("Changes are quoted and confirmed in writing before work starts.", BODY),
        Paragraph(f"This quotation is valid until {gb_date(valid_until)}.", BODY),
    ]
    return _build(story, FOOTER)


def invoice_pdf(inv: dict[str, Any], recipient: str, issued: date) -> bytes:
    t = inv["totals"]
    company = inv["company"]
    meta = [
        ("Invoice no.", inv["number"]),
        ("Invoice date", gb_date(issued)),
        ("Service period", inv["service_period"]),
        ("Project", inv["project_id"]),
    ]
    story = _letterhead(company, "Invoice", meta, recipient)
    extra = [
        [
            nc["change_id"],
            Paragraph(f"No charge: {nc['request']} (included in position {nc['cites']})", BODY),
            "1",
            "pc",
            eur("0"),
            eur("0"),
        ]
        for nc in inv["no_charge"]
    ]
    story += [
        Paragraph(
            "Description of services: shop fit-out as per accepted quotation and "
            "signed change orders.",
            BODY,
        ),
        Spacer(1, 3 * mm),
        _lines_table(inv["lines"], extra),
        Spacer(1, 4 * mm),
    ]
    rows = [("Net amount", t["net"]), ("VAT 19 %", t["vat"]), ("Total", t["gross"])]
    if Decimal(t["deposit"]) > 0:
        rows = [
            *rows[:2],
            ("Total", t["gross"]),
            ("Less deposit received", f"-{t['deposit']}"),
            ("Amount due", t["due"]),
        ]
    story.append(_totals(rows))
    if inv["approved_changes"]:
        story += [Spacer(1, 5 * mm), Paragraph("Signed change orders", H2)]
        for c in inv["approved_changes"]:
            story.append(
                Paragraph(
                    f"{c['change_id']}: {c['request']} ({eur(c['delta'])}), "
                    f"approved by {c['approved_by']} on "
                    f"{c['approved_at'][:10]}",
                    BODY,
                )
            )
    story += [
        Spacer(1, 5 * mm),
        Paragraph(
            f"Please pay within {inv['payment_terms_days']} days to IBAN "
            f"{company.get('iban', '')}.",
            BODY,
        ),
    ]
    return _build(story, FOOTER)


def requirements_pdf(title: str, extraction: dict[str, Any], issued: date) -> bytes:
    story: list[Any] = [
        Paragraph("Requirements record", H1),
        Paragraph(title, H2),
        Paragraph(
            f"Generated {gb_date(issued)} from the meeting transcript. "
            "Every requirement quotes the transcript verbatim.",
            SMALL,
        ),
        Spacer(1, 4 * mm),
    ]
    for r in extraction.get("requirements", []):
        flag = "" if r["authoritative"] else " (superseded)"
        changed = " Customer changed mind." if r["customer_changed_mind"] else ""
        story.append(
            Paragraph(
                f"<b>[{r['timestamp']}] {r['speaker']}</b> {r['kind']}{flag}."
                f'{changed}<br/>"{r["quote"]}"',
                BODY,
            )
        )
        story.append(Spacer(1, 2 * mm))
    if extraction.get("budget_mentions"):
        story.append(
            Paragraph("Budget mentions: " + " | ".join(extraction["budget_mentions"]), BODY)
        )
    if extraction.get("deadline_mentions"):
        story.append(
            Paragraph("Deadline mentions: " + " | ".join(extraction["deadline_mentions"]), BODY)
        )
    return _build(story, FOOTER)
