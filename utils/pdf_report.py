from __future__ import annotations

from io import BytesIO
from pathlib import Path

import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .csat_analysis import PeriodAnalysis, executive_insights, format_number, format_percent


def _cell(value: object, style: ParagraphStyle) -> Paragraph:
    text = str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return Paragraph(text, style)


def _table(
    data: list[list[str]],
    widths: list[float] | None = None,
    *,
    font_size: float = 8,
    header_font_size: float | None = None,
) -> Table:
    header_style = ParagraphStyle(
        name="TableHeader",
        fontName="Helvetica-Bold",
        fontSize=header_font_size or font_size,
        leading=(header_font_size or font_size) + 1.5,
        textColor=colors.white,
    )
    body_style = ParagraphStyle(
        name="TableBody",
        fontName="Helvetica",
        fontSize=font_size,
        leading=font_size + 1.5,
        textColor=colors.HexColor("#111827"),
    )
    wrapped_data = []
    for row_index, row in enumerate(data):
        style = header_style if row_index == 0 else body_style
        wrapped_data.append([_cell(value, style) for value in row])

    table = Table(wrapped_data, colWidths=widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0b3d75")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), font_size),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#d5dbe5")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f3f6fb")]),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return table


def _column_widths(columns: list[str]) -> list[float] | None:
    summary_widths = {
        "Periodo": 4.5 * cm,
        "Aba": 2.4 * cm,
        "Respostas avaliacao": 2.6 * cm,
        "CSAT positivo %": 2.2 * cm,
        "Negativas %": 2.0 * cm,
        "Nota media": 1.8 * cm,
        "Resolvidas %": 2.0 * cm,
        "Nao resolvidas %": 2.3 * cm,
        "Contato especializado %": 2.9 * cm,
        "Elogios": 1.6 * cm,
        "Criticas": 1.6 * cm,
    }
    comparison_widths = {
        "Indicador": 6.6 * cm,
        "Periodo atual": 3.1 * cm,
        "Periodo anterior": 3.3 * cm,
        "Variacao": 2.5 * cm,
    }
    if set(columns).issubset(summary_widths):
        return [summary_widths[column] for column in columns]
    if set(columns).issubset(comparison_widths):
        return [comparison_widths[column] for column in columns]
    return None


def _df_table(df: pd.DataFrame, max_rows: int = 14) -> Table:
    visible = df.head(max_rows).copy()
    for column in visible.columns:
        visible[column] = visible[column].astype(str)
    return _table(
        [list(visible.columns)] + visible.values.tolist(),
        widths=_column_widths(list(visible.columns)),
        font_size=7,
        header_font_size=6.7,
    )


def generate_csat_pdf(
    *,
    analyses: list[PeriodAnalysis],
    summary_df: pd.DataFrame,
    comparison_df: pd.DataFrame,
    logo_path: Path | None = None,
) -> bytes:
    output = BytesIO()
    doc = SimpleDocTemplate(
        output,
        pagesize=landscape(A4),
        rightMargin=1.2 * cm,
        leftMargin=1.2 * cm,
        topMargin=1.1 * cm,
        bottomMargin=1.1 * cm,
    )
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="CenterTitle", parent=styles["Title"], alignment=TA_CENTER, textColor=colors.HexColor("#08213f")))
    styles.add(ParagraphStyle(name="SmallMuted", parent=styles["BodyText"], fontSize=8, textColor=colors.HexColor("#4b5563"), leading=10))
    styles.add(ParagraphStyle(name="Section", parent=styles["Heading2"], textColor=colors.HexColor("#0b3d75"), spaceBefore=10, spaceAfter=6))

    story: list = []
    if logo_path and logo_path.exists():
        story.append(Image(str(logo_path), width=4.2 * cm, height=1.4 * cm, kind="proportional"))
        story.append(Spacer(1, 0.15 * cm))
    story.append(Paragraph("Analista CSAT", styles["CenterTitle"]))
    story.append(Paragraph("Relatorio executivo de satisfacao, resolucao e contato especializado", styles["SmallMuted"]))
    story.append(Spacer(1, 0.35 * cm))

    latest = analyses[0]
    metrics = latest.metrics
    kpis = [
        ["Indicador", "Valor"],
        ["Periodo mais recente", latest.period_label],
        ["Respostas de avaliacao", format_number(metrics["total_satisfaction"])],
        ["CSAT positivo", format_percent(metrics["csat_positive_pct"])],
        ["Avaliacoes negativas", format_percent(metrics["negative_pct"])],
        ["Nota media", format_number(metrics["average_score"])],
        ["Resolvidas", format_percent(metrics["resolved_pct"])],
        ["Nao resolvidas", format_percent(metrics["not_resolved_pct"])],
        ["Contato especializado - Sim", format_percent(metrics["specialist_yes_pct"])],
    ]
    story.append(_table(kpis, widths=[7 * cm, 9.7 * cm]))

    story.append(Paragraph("Leitura executiva", styles["Section"]))
    for insight in executive_insights(analyses):
        story.append(Paragraph(f"- {insight}", styles["BodyText"]))

    story.append(Paragraph("Resumo por periodo", styles["Section"]))
    story.append(_df_table(summary_df))

    if not comparison_df.empty:
        story.append(
            KeepTogether(
                [
                    Paragraph("Comparacao", styles["Section"]),
                    _df_table(comparison_df),
                ]
            )
        )

    doc.build(story)
    return output.getvalue()
