"""Generator PDF yang bersih dan rapi untuk tabel hasil rekomendasi rakitan PC."""

from __future__ import annotations

from datetime import datetime
from io import BytesIO
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


def _format_idr(amount: int) -> str:
    return f"Rp {int(amount):,.0f}".replace(",", ".")


def generate_recommendation_pdf(
    parts: list[dict[str, Any]],
    total_info: dict[str, Any] | None = None,
    compatibility: dict[str, Any] | None = None,
    shop_name: str = "Wini Knight Komputer",
    title: str = "Ringkasan Rekomendasi Rakitan PC",
) -> bytes:
    """Menghasilkan file PDF (bytes) berisi tabel rekomendasi komponen yang clean dan siap cetak."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=15 * mm,
        rightMargin=15 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"{title} - {shop_name}",
        author=shop_name,
    )

    styles = getSampleStyleSheet()
    navy = colors.HexColor("#1F4E78")
    slate_dark = colors.HexColor("#0F172A")
    slate_muted = colors.HexColor("#475569")
    border_light = colors.HexColor("#CBD5E1")
    row_zebra = colors.HexColor("#F8FAFC")
    total_bg = colors.HexColor("#E2E8F0")

    style_shop = ParagraphStyle(
        "ShopName",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=15,
        leading=18,
        textColor=navy,
        spaceAfter=2,
    )
    style_title = ParagraphStyle(
        "DocTitle",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=14,
        textColor=slate_dark,
        spaceAfter=2,
    )
    style_meta = ParagraphStyle(
        "DocMeta",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=11,
        textColor=slate_muted,
        spaceAfter=6,
    )
    style_cell = ParagraphStyle(
        "CellText",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=11,
        textColor=slate_dark,
    )
    style_cell_bold = ParagraphStyle(
        "CellBold",
        parent=style_cell,
        fontName="Helvetica-Bold",
    )
    style_header = ParagraphStyle(
        "HeaderText",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8.5,
        leading=11,
        textColor=colors.white,
    )
    style_footer = ParagraphStyle(
        "FooterNote",
        parent=styles["Normal"],
        fontName="Helvetica-Oblique",
        fontSize=8,
        leading=10,
        textColor=slate_muted,
    )

    story: list[Any] = []
    now_str = datetime.now().strftime("%d-%m-%Y %H:%M")

    # Header dokumen
    story.append(Paragraph(escape(shop_name), style_shop))
    story.append(Paragraph(escape(title), style_title))
    story.append(Paragraph(f"Tanggal cetak: {now_str} | Jumlah komponen: {len(parts)}", style_meta))
    story.append(HRFlowable(width="100%", thickness=1.2, color=navy, spaceBefore=2, spaceAfter=10))

    # Tabel komponen
    table_data: list[list[Any]] = [
        [
            Paragraph("No", style_header),
            Paragraph("Part ID", style_header),
            Paragraph("Kategori", style_header),
            Paragraph("Nama Komponen", style_header),
            Paragraph("Brand", style_header),
            Paragraph("Stok", style_header),
            Paragraph("Garansi", style_header),
            Paragraph("Harga", style_header),
        ]
    ]

    computed_total = 0
    for idx, p in enumerate(parts, start=1):
        harga = int(p.get("harga", 0))
        computed_total += harga
        table_data.append(
            [
                str(idx),
                str(p.get("part_id", "")),
                str(p.get("kategori", "")).upper(),
                Paragraph(escape(str(p.get("nama", ""))), style_cell),
                Paragraph(escape(str(p.get("brand", ""))), style_cell),
                str(p.get("stok", 0)),
                f"{int(p.get('garansi_bulan', 0))} Bln",
                _format_idr(harga),
            ]
        )

    total_harga = int(total_info.get("total_harga", computed_total)) if total_info else computed_total
    table_data.append(
        [
            "",
            "",
            "",
            Paragraph("Total Estimasi Harga Rakitan", style_cell_bold),
            "",
            "",
            "",
            _format_idr(total_harga),
        ]
    )

    # Lebar total A4 (210mm) - margin kiri/kanan (30mm) = 180mm
    col_widths = [9 * mm, 21 * mm, 23 * mm, 55 * mm, 20 * mm, 12 * mm, 15 * mm, 25 * mm]
    table = Table(table_data, colWidths=col_widths, repeatRows=1)

    total_row_idx = len(table_data) - 1
    ts = TableStyle(
        [
            ("BACKGROUND", (0, 0), (-1, 0), navy),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 1), (-1, -1), 8.5),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            # Alignment kolom
            ("ALIGN", (0, 0), (2, -1), "CENTER"),
            ("ALIGN", (5, 0), (6, -1), "CENTER"),
            ("ALIGN", (7, 0), (7, -1), "RIGHT"),
            # Garis tabel minimalis
            ("LINEBELOW", (0, 0), (-1, 0), 1.0, navy),
            ("LINEBELOW", (0, 1), (-1, total_row_idx - 1), 0.4, border_light),
            ("BOX", (0, 0), (-1, -1), 0.6, border_light),
            # Baris Total
            ("SPAN", (0, total_row_idx), (2, total_row_idx)),
            ("SPAN", (3, total_row_idx), (6, total_row_idx)),
            ("BACKGROUND", (0, total_row_idx), (-1, total_row_idx), total_bg),
            ("FONTNAME", (0, total_row_idx), (-1, total_row_idx), "Helvetica-Bold"),
            ("LINEABOVE", (0, total_row_idx), (-1, total_row_idx), 1.0, navy),
        ]
    )

    for r in range(1, total_row_idx):
        if r % 2 == 0:
            ts.add("BACKGROUND", (0, r), (-1, r), row_zebra)

    table.setStyle(ts)
    story.append(table)
    story.append(Spacer(1, 10))

    story.append(
        Paragraph(
            f"Catatan: Harga dan ketersediaan stok mengacu pada katalog terbaru {escape(shop_name)}.",
            style_footer,
        )
    )

    doc.build(story)
    return buffer.getvalue()
