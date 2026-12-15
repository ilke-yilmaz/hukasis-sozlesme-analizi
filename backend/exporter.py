from io import BytesIO
import os
from typing import Any
from xml.sax.saxutils import escape as xml_escape

from docx import Document
from docx.shared import Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


_FONTS_REGISTERED = False
_FONT_REGULAR = "Helvetica"
_FONT_BOLD = "Helvetica-Bold"


def _register_turkish_fonts() -> tuple[str, str]:
    """Türkçe UTF-8 karakter destekli TrueType fontları (Segoe UI / Arial) kaydeder."""
    global _FONTS_REGISTERED, _FONT_REGULAR, _FONT_BOLD
    if _FONTS_REGISTERED:
        return _FONT_REGULAR, _FONT_BOLD

    candidates = [
        ("HukasisSans", r"C:\Windows\Fonts\segoeui.ttf", "HukasisSans-Bold", r"C:\Windows\Fonts\segoeuib.ttf"),
        ("HukasisSans", r"C:\Windows\Fonts\arial.ttf", "HukasisSans-Bold", r"C:\Windows\Fonts\arialbd.ttf"),
        ("HukasisSans", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "HukasisSans-Bold", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ]

    for reg_name, reg_path, bold_name, bold_path in candidates:
        if os.path.exists(reg_path) and os.path.exists(bold_path):
            try:
                pdfmetrics.registerFont(TTFont(reg_name, reg_path))
                pdfmetrics.registerFont(TTFont(bold_name, bold_path))
                _FONT_REGULAR = reg_name
                _FONT_BOLD = bold_name
                _FONTS_REGISTERED = True
                return _FONT_REGULAR, _FONT_BOLD
            except Exception:
                continue

    _FONTS_REGISTERED = True
    return _FONT_REGULAR, _FONT_BOLD


RISK_LABELS = {
    "RED": "Yüksek Risk",
    "YELLOW": "Orta Risk",
    "GREEN": "Güvenli",
}


def generate_pdf_report(report: dict[str, Any]) -> bytes:
    """
    HUKASIS analiz raporunu UTF-8 Türkçe karakter destekli,
    minimalist ve sunuma hazır PDF dosyası (bytes) olarak üretir.
    """
    font_reg, font_bold = _register_turkish_fonts()
    buffer = BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"HUKASIS Analiz Raporu - {report.get('document_title', '')}",
        author="HUKASIS - Hukukta YZ Sözleşme Analizi",
    )

    navy = colors.HexColor("#1E3A6D")
    ink = colors.HexColor("#111827")
    muted = colors.HexColor("#4B5563")
    border = colors.HexColor("#E5E7EB")
    bg_soft = colors.HexColor("#F8FAFC")
    red_hex = colors.HexColor("#B43636")
    yellow_hex = colors.HexColor("#9A6510")
    green_hex = colors.HexColor("#22734A")

    base_styles = getSampleStyleSheet()
    s_brand = ParagraphStyle(
        "Brand", parent=base_styles["Normal"], fontName=font_bold, fontSize=16, textColor=navy, leading=20
    )
    s_sub = ParagraphStyle(
        "Sub", parent=base_styles["Normal"], fontName=font_reg, fontSize=9.2, textColor=muted, leading=13
    )
    s_h2 = ParagraphStyle(
        "H2", parent=base_styles["Normal"], fontName=font_bold, fontSize=11.5, textColor=navy, spaceBefore=12, spaceAfter=6, leading=15
    )
    s_body = ParagraphStyle(
        "Body", parent=base_styles["Normal"], fontName=font_reg, fontSize=9.2, textColor=ink, leading=13.5
    )
    s_body_muted = ParagraphStyle(
        "BodyMuted", parent=base_styles["Normal"], fontName=font_reg, fontSize=8.7, textColor=muted, leading=12.5
    )
    s_bold = ParagraphStyle(
        "Bold", parent=base_styles["Normal"], fontName=font_bold, fontSize=9.5, textColor=ink, leading=13.5
    )

    story: list[Any] = []

    # 1. Üst Başlık
    story.append(Paragraph("HUKASIS — Sözleşme Analizi ve Risk Değerlendirme Raporu", s_brand))
    meta_line = (
        f"Belge: <b>{xml_escape(str(report.get('document_title', '-')))}</b> "
        f"({xml_escape(str(report.get('file_name', '-')))}) &nbsp;|&nbsp; "
        f"Tür: <b>{xml_escape(str(report.get('contract_type_label', 'İş Sözleşmesi')))}</b> &nbsp;|&nbsp; "
        f"Tarih: {xml_escape(str(report.get('analyzed_at', '-')))}"
    )
    story.append(Paragraph(meta_line, s_sub))
    story.append(
        Paragraph(
            f"Mevzuat Kapsamı: {xml_escape(str(report.get('applicable_legislation', '')))} &nbsp;|&nbsp; "
            f"NLP Motoru: {xml_escape(str(report.get('nlp_entities', {}).get('engine_mode', 'hibrit')))}",
            s_sub,
        )
    )
    story.append(Spacer(1, 5))
    story.append(HRFlowable(width="100%", thickness=1.2, color=navy))
    story.append(Spacer(1, 10))

    # 2. Özet KPI Tablosu
    summary = report.get("summary", {})
    score = report.get("overall_risk_score", 0)
    level = report.get("overall_risk_level", "GREEN")
    kpi_data = [
        [
            Paragraph("<b>Genel Risk Skoru</b>", s_body_muted),
            Paragraph("<b>İncelenen Madde</b>", s_body_muted),
            Paragraph("<b>Mantıksal Çelişki</b>", s_body_muted),
            Paragraph("<b>Eksik Zorunlu Bölüm</b>", s_body_muted),
            Paragraph("<b>Tespit Edilen Taraf</b>", s_body_muted),
        ],
        [
            Paragraph(f"<b>{score}/100 ({RISK_LABELS.get(level, level)})</b>", s_bold),
            Paragraph(
                f"<b>{summary.get('total_clauses', 0)}</b> "
                f"(R:{summary.get('red_count', 0)} Y:{summary.get('yellow_count', 0)} G:{summary.get('green_count', 0)})",
                s_body,
            ),
            Paragraph(f"<b>{summary.get('contradiction_count', 0)}</b>", s_bold),
            Paragraph(f"<b>{summary.get('missing_count', 0)}</b>", s_bold),
            Paragraph(f"<b>{summary.get('party_count', 0)}</b>", s_bold),
        ],
    ]
    kpi_table = Table(kpi_data, colWidths=[38 * mm, 38 * mm, 32 * mm, 35 * mm, 31 * mm])
    kpi_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), bg_soft),
                ("BOX", (0, 0), (-1, -1), 0.7, border),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, border),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.append(kpi_table)
    story.append(Spacer(1, 8))

    # 3. NER Bulguları
    story.append(Paragraph("1. Doğal Dil İşleme (NER) Varlık Bulguları", s_h2))
    ner_tags = report.get("nlp_entities", {}).get("ner_tags", [])
    if ner_tags:
        ner_rows = [[Paragraph("<b>Varlık Türü</b>", s_body_muted), Paragraph("<b>Tespit Edilen Değer</b>", s_body_muted)]]
        for tag in ner_tags:
            ner_rows.append(
                [
                    Paragraph(xml_escape(str(tag.get("label", ""))), s_body),
                    Paragraph(f"<b>{xml_escape(str(tag.get('value', '')))}</b>", s_body),
                ]
            )
        ner_table = Table(ner_rows, colWidths=[55 * mm, 119 * mm])
        ner_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), bg_soft),
                    ("BOX", (0, 0), (-1, -1), 0.6, border),
                    ("INNERGRID", (0, 0), (-1, -1), 0.4, border),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        story.append(ner_table)
    else:
        story.append(Paragraph("Varlık tespit edilmedi.", s_body_muted))

    # 4. Maddeler Arası Mantıksal Çelişkiler
    contradictions = report.get("contradictions", [])
    if contradictions:
        story.append(Paragraph("2. Maddeler Arası Mantıksal Çelişkiler", s_h2))
        for idx, c in enumerate(contradictions, start=1):
            c_color = "#B43636" if c.get("level") == "RED" else "#9A6510"
            story.append(
                Paragraph(
                    f"<font color='{c_color}'><b>{idx}. [{RISK_LABELS.get(c.get('level', 'RED'))}] "
                    f"{xml_escape(str(c.get('title', '')))}</b></font> "
                    f"({xml_escape(' ↔ '.join(c.get('clause_titles', [])))})",
                    s_body,
                )
            )
            story.append(Paragraph(f"Dayanak: {xml_escape(str(c.get('law_reference', '')))}", s_body_muted))
            story.append(Paragraph(xml_escape(str(c.get("explanation", ""))), s_body))
            story.append(Paragraph(f"<b>Öneri:</b> {xml_escape(str(c.get('suggestion', '')))}", s_body_muted))
            story.append(Spacer(1, 5))

    # 5. Madde Bazlı Hukuki Denetim
    sec_num = 3 if contradictions else 2
    story.append(Paragraph(f"{sec_num}. Madde Bazlı Hukuki Risk Analizi", s_h2))
    for cl in report.get("clause_analyses", []):
        rl = cl.get("risk_level", "GREEN")
        badge_color = "#B43636" if rl == "RED" else ("#9A6510" if rl == "YELLOW" else "#22734A")
        story.append(
            Paragraph(
                f"<b>{xml_escape(str(cl.get('title', '')))}</b> &nbsp; "
                f"<font color='{badge_color}'><b>[{RISK_LABELS.get(rl, rl)}]</b></font>",
                s_bold,
            )
        )
        story.append(Paragraph(xml_escape(str(cl.get("content", ""))), s_body_muted))
        findings = cl.get("findings", [])
        if not findings:
            story.append(Paragraph("<font color='#22734A'>• Mevzuata aykırı bulgu tespit edilmedi.</font>", s_body))
        else:
            for f in findings:
                f_col = "#B43636" if f.get("level") == "RED" else "#9A6510"
                story.append(
                    Paragraph(
                        f"• <font color='{f_col}'><b>{xml_escape(str(f.get('title', '')))}</b></font> "
                        f"({xml_escape(str(f.get('law_reference', '')))}): "
                        f"{xml_escape(str(f.get('explanation', '')))} "
                        f"<b>Öneri:</b> {xml_escape(str(f.get('suggestion', '')))}",
                        s_body,
                    )
                )
        story.append(Spacer(1, 6))

    # 6. Eksik Zorunlu Bölümler
    story.append(Paragraph(f"{sec_num + 1}. Eksik Zorunlu Bölümler", s_h2))
    missing = report.get("missing_clauses", [])
    if not missing:
        story.append(Paragraph("Sözleşmede zorunlu temel bölümler eksiksizdir.", s_body))
    else:
        for idx, m in enumerate(missing, start=1):
            story.append(
                Paragraph(
                    f"<b>{idx}. {xml_escape(str(m.get('section', '')))}</b> "
                    f"({xml_escape(str(m.get('law_reference', '')))}) — {xml_escape(str(m.get('explanation', '')))} "
                    f"<i>Öneri: {xml_escape(str(m.get('suggestion', '')))}</i>",
                    s_body,
                )
            )
            story.append(Spacer(1, 3))

    story.append(Spacer(1, 10))
    story.append(HRFlowable(width="100%", thickness=0.6, color=border))
    story.append(
        Paragraph(
            "Not: Bu rapor HUKASIS yapay zeka destekli hukuki ön inceleme sistemi tarafından oluşturulmuştur; "
            "nihai hukuki görüş yerine geçmez, avukat incelemesini hızlandırmayı hedefler.",
            s_sub,
        )
    )

    doc.build(story)
    return buffer.getvalue()


def generate_revised_docx(report: dict[str, Any]) -> bytes:
    """
    Riskli maddeleri önerilen mevzuata uyumlu metinlerle güncelleyip eksik zorunlu
    bölümleri taslak madde olarak ekleyen temiz bir Word (.docx) belgesi üretir.
    """
    doc = Document()
    style_normal = doc.styles["Normal"]
    style_normal.font.name = "Calibri"
    style_normal.font.size = Pt(11)

    title = str(report.get("document_title", "Sözleşme"))
    doc.add_heading(f"{title} (HUKASIS Revize Taslak)", level=0)

    intro = doc.add_paragraph()
    run_intro = intro.add_run(
        f"Sözleşme Türü: {report.get('contract_type_label', '')} | "
        f"Mevzuat: {report.get('applicable_legislation', '')} | "
        f"Revizyon Tarihi: {report.get('analyzed_at', '')}"
    )
    run_intro.italic = True
    run_intro.font.size = Pt(9.5)
    run_intro.font.color.rgb = RGBColor(0x4B, 0x55, 0x63)

    clauses = report.get("clause_analyses", [])
    for cl in clauses:
        doc.add_heading(str(cl.get("title", "")), level=2)
        revised_text = str(cl.get("revised_content") or cl.get("content", ""))
        doc.add_paragraph(revised_text)

        if cl.get("risk_level") in {"RED", "YELLOW"} and cl.get("findings"):
            refs = ", ".join(dict.fromkeys(str(f.get("law_reference", "")) for f in cl["findings"]))
            note_p = doc.add_paragraph()
            note_run = note_p.add_run(f"[HUKASIS Revizyon Dayanağı: {refs}]")
            note_run.italic = True
            note_run.font.size = Pt(9)
            note_run.font.color.rgb = RGBColor(0x1E, 0x3A, 0x6D)

    # Eksik zorunlu maddeleri taslak olarak sona ekle
    missing = report.get("missing_clauses", [])
    if missing:
        next_num = len(clauses) + 1
        for m in missing:
            doc.add_heading(f"MADDE {next_num} - {m.get('section', '')} (EKLENEN TASLAK)", level=2)
            doc.add_paragraph(str(m.get("draft_clause") or m.get("suggestion", "")))
            note_p = doc.add_paragraph()
            note_run = note_p.add_run(f"[Eksik Bölüm Önerisi — {m.get('law_reference', '')}]")
            note_run.italic = True
            note_run.font.size = Pt(9)
            note_run.font.color.rgb = RGBColor(0x22, 0x73, 0x4A)
            next_num += 1

    buf = BytesIO()
    doc.save(buf)
    return buf.getvalue()
