from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from utils.csat_analysis import (
    build_excel_bytes,
    comparison_dataframe,
    distribution_dataframe,
    executive_insights,
    format_number,
    format_percent,
    period_summary_dataframe,
    analyze_workbook,
)
from utils.pdf_report import generate_csat_pdf


APP_DIR = Path(__file__).resolve().parent
LOGO_PATH = APP_DIR / "assets" / "valenet_logo.png"
REPORT_DIR = APP_DIR / "output"


st.set_page_config(
    page_title="Analista CSAT",
    page_icon=str(LOGO_PATH) if LOGO_PATH.exists() else ":bar_chart:",
    layout="wide",
)


THEMES = {
    "Escuro": {
        "page": "#071426",
        "panel": "#0b111a",
        "border": "#1f2937",
        "text": "#f8fafc",
        "muted": "#aab4c3",
        "grid": "#273244",
        "accent": "#6ee7b7",
    },
    "Claro": {
        "page": "#f4f7fb",
        "panel": "#ffffff",
        "border": "#d9e2ef",
        "text": "#0f172a",
        "muted": "#475569",
        "grid": "#d9e2ef",
        "accent": "#047857",
    },
}


def _theme() -> dict[str, str]:
    return THEMES.get(st.session_state.get("app_theme", "Escuro"), THEMES["Escuro"])


def _apply_theme(theme_name: str) -> None:
    st.session_state["app_theme"] = theme_name
    theme = _theme()
    st.markdown(
        f"""
        <style>
        .stApp {{ background: {theme["page"]}; color: {theme["text"]}; }}
        .main .block-container {{ padding-top: 1.4rem; max-width: 1480px; }}
        h1, h2, h3, h4, label, .stMarkdown {{ color: {theme["text"]}; }}
        div[data-testid="stMetric"] {{
            background: {theme["panel"]};
            border: 1px solid {theme["border"]};
            border-radius: 8px;
            padding: 14px 16px;
        }}
        div[data-testid="stMetric"] label,
        div[data-testid="stMetric"] [data-testid="stMetricValue"] {{
            color: {theme["text"]};
        }}
        .insight-panel {{
            background: {theme["panel"]};
            border: 1px solid {theme["border"]};
            border-radius: 8px;
            padding: 14px 16px;
            min-height: 164px;
        }}
        .insight-panel li, .insight-panel p {{ color: {theme["muted"]}; }}
        div[data-testid="stDataFrame"] {{
            border: 1px solid {theme["border"]};
            border-radius: 8px;
        }}
        .signature-footer {{
            margin-top: 2.5rem;
            padding-top: .8rem;
            border-top: 1px solid {theme["border"]};
            color: {theme["muted"]};
            font-size: .78rem;
            text-align: center;
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def _chart_layout() -> dict:
    theme = _theme()
    return {
        "paper_bgcolor": theme["panel"],
        "plot_bgcolor": theme["panel"],
        "font": {"color": theme["text"]},
        "margin": {"l": 45, "r": 45, "t": 70, "b": 45},
        "legend": {"font": {"color": theme["text"]}},
        "xaxis": {"gridcolor": theme["grid"]},
        "yaxis": {"gridcolor": theme["grid"]},
    }


def _format_df_for_display(df: pd.DataFrame) -> pd.DataFrame:
    formatted = df.astype("object").copy()
    for column in formatted.columns:
        if "%" in column:
            formatted[column] = formatted[column].map(format_percent)
        elif column in {"Respostas avaliacao", "Elogios", "Criticas", "Quantidade", "Periodo atual", "Periodo anterior", "Variacao"}:
            formatted[column] = formatted[column].map(format_number)
    return formatted


def _format_comparison_for_display(df: pd.DataFrame) -> pd.DataFrame:
    formatted = df.astype("object").copy()
    if formatted.empty:
        return formatted
    for index, row in formatted.iterrows():
        is_percent = "%" in str(row["Indicador"])
        for column in ["Periodo atual", "Periodo anterior", "Variacao"]:
            formatted.at[index, column] = format_percent(row[column]) if is_percent else format_number(row[column])
    return formatted


@st.cache_data(show_spinner=False)
def _analyze_uploaded_file(raw: bytes):
    return analyze_workbook(raw)


def _bar_chart(df: pd.DataFrame, title: str):
    fig = px.bar(
        df,
        x="Resposta",
        y="Quantidade",
        color="Periodo",
        barmode="group",
        text="Quantidade",
        title=title,
        color_discrete_sequence=px.colors.qualitative.Set2,
    )
    fig.update_traces(textposition="outside")
    fig.update_layout(**_chart_layout())
    return fig


def _line_chart(summary_df: pd.DataFrame):
    plot_df = summary_df.iloc[::-1].copy()
    fig = px.line(
        plot_df,
        x="Periodo",
        y=["CSAT positivo %", "Resolvidas %", "Nao resolvidas %"],
        markers=True,
        title="Evolucao dos indicadores principais",
        color_discrete_sequence=["#22c55e", "#3b82f6", "#ef4444"],
    )
    fig.update_layout(**_chart_layout())
    fig.update_yaxes(title="Percentual", ticksuffix="%")
    return fig


def _render_footer() -> None:
    st.markdown('<div class="signature-footer">2026 Walace.gorino. Analista CSAT.</div>', unsafe_allow_html=True)


def main() -> None:
    header_cols = st.columns([1, 4, 1])
    with header_cols[0]:
        if LOGO_PATH.exists():
            st.image(str(LOGO_PATH), width=150)
    with header_cols[1]:
        st.title("Analista CSAT")
        st.caption("Importe a planilha XLSX para comparar periodos, ver indicadores e gerar relatorio.")
    with header_cols[2]:
        selected_theme = st.selectbox(
            "Tema",
            ["Escuro", "Claro"],
            index=0 if st.session_state.get("app_theme", "Escuro") == "Escuro" else 1,
            key="theme_selector",
        )
    _apply_theme(selected_theme)

    uploaded_file = st.file_uploader("Planilha XLSX de CSAT", type=["xlsx", "xlsm"], key="csat_upload")
    if uploaded_file is None:
        st.info("Envie a planilha para iniciar a analise.")
        _render_footer()
        return

    raw = uploaded_file.getvalue()
    try:
        with st.spinner("Lendo planilha e calculando indicadores..."):
            analyses = _analyze_uploaded_file(raw)
    except Exception as exc:  # noqa: BLE001 - friendly Streamlit error.
        st.error(f"Nao foi possivel analisar a planilha: {exc}")
        _render_footer()
        return

    if not analyses:
        st.warning("Nenhuma aba valida foi encontrada na planilha.")
        _render_footer()
        return

    latest = analyses[0]
    metrics = latest.metrics
    for analysis in analyses:
        for warning in analysis.warnings:
            st.warning(f"{analysis.sheet_name}: {warning}")

    st.subheader("Resumo executivo")
    metric_items = [
        ("Periodo mais recente", latest.period_label),
        ("Respostas avaliacao", format_number(metrics["total_satisfaction"])),
        ("CSAT positivo", format_percent(metrics["csat_positive_pct"])),
        ("Nota media", format_number(metrics["average_score"])),
        ("Resolvidas", format_percent(metrics["resolved_pct"])),
        ("Nao resolvidas", format_percent(metrics["not_resolved_pct"])),
        ("Contato especializado", format_percent(metrics["specialist_yes_pct"])),
        ("Avaliacoes negativas", format_percent(metrics["negative_pct"])),
    ]
    for start in range(0, len(metric_items), 4):
        cols = st.columns(4)
        for col, (label, value) in zip(cols, metric_items[start : start + 4]):
            col.metric(label, value)

    insights = executive_insights(analyses)
    insight_items = "".join(f"<li>{item}</li>" for item in insights)
    st.markdown(
        f"""
        <div class="insight-panel">
          <h4>Leitura automatica</h4>
          <ul>{insight_items}</ul>
        </div>
        """,
        unsafe_allow_html=True,
    )

    summary_df = period_summary_dataframe(analyses)
    comparison_df = comparison_dataframe(analyses)

    st.subheader("Graficos")
    chart_cols = st.columns(2)
    with chart_cols[0]:
        st.plotly_chart(_line_chart(summary_df), use_container_width=True)
    with chart_cols[1]:
        st.plotly_chart(_bar_chart(distribution_dataframe(analyses, "satisfaction"), "Distribuicao da avaliacao"), use_container_width=True)

    chart_cols = st.columns(2)
    with chart_cols[0]:
        st.plotly_chart(_bar_chart(distribution_dataframe(analyses, "resolution"), "Resolucao no atendimento"), use_container_width=True)
    with chart_cols[1]:
        st.plotly_chart(_bar_chart(distribution_dataframe(analyses, "comments"), "Comentarios e encerramento"), use_container_width=True)

    st.subheader("Tabelas")
    tab_summary, tab_comparison, tab_dist, tab_downloads = st.tabs(["Resumo", "Comparacao", "Distribuicoes", "Relatorio e downloads"])
    with tab_summary:
        st.dataframe(_format_df_for_display(summary_df), use_container_width=True, hide_index=True)
    with tab_comparison:
        if comparison_df.empty:
            st.info("A planilha tem apenas um periodo, entao nao ha comparacao.")
        else:
            st.dataframe(_format_comparison_for_display(comparison_df), use_container_width=True, hide_index=True)
    with tab_dist:
        selected_block = st.selectbox(
            "Pergunta",
            ["satisfaction", "resolution", "comments", "specialist"],
            format_func={
                "satisfaction": "Avaliacao do atendimento",
                "resolution": "Resolucao",
                "comments": "Comentarios",
                "specialist": "Contato especializado",
            }.get,
        )
        st.dataframe(_format_df_for_display(distribution_dataframe(analyses, selected_block)), use_container_width=True, hide_index=True)
    with tab_downloads:
        st.subheader("Relatorio em PDF")
        if st.button("Gerar PDF completo", type="primary", use_container_width=True):
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_path = REPORT_DIR / f"relatorio_analista_csat_{timestamp}.pdf"
            try:
                REPORT_DIR.mkdir(parents=True, exist_ok=True)
                pdf_bytes = generate_csat_pdf(
                    analyses=analyses,
                    summary_df=_format_df_for_display(summary_df),
                    comparison_df=_format_comparison_for_display(comparison_df),
                    logo_path=LOGO_PATH,
                )
                output_path.write_bytes(pdf_bytes)
                st.session_state["csat_pdf_bytes"] = pdf_bytes
                st.session_state["csat_pdf_name"] = output_path.name
                st.success(f"PDF gerado e salvo localmente em: {output_path}")
            except Exception as exc:  # noqa: BLE001 - keep UI friendly.
                st.error(f"Nao foi possivel gerar o PDF: {exc}")

        if st.session_state.get("csat_pdf_bytes"):
            st.download_button(
                "Baixar PDF",
                data=st.session_state["csat_pdf_bytes"],
                file_name=st.session_state.get("csat_pdf_name", "relatorio_analista_csat.pdf"),
                mime="application/pdf",
                use_container_width=True,
            )

        st.subheader("Excel da analise")
        st.download_button(
            "Baixar Excel da analise",
            data=build_excel_bytes(analyses),
            file_name="analista_csat.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )
        with st.expander("Dados detectados por periodo"):
            for analysis in analyses:
                st.markdown(f"**{analysis.period_label}**")
                st.json(
                    {
                        "avaliacao": analysis.satisfaction,
                        "resolucao": analysis.resolution,
                        "comentarios": analysis.comments,
                        "especializado": analysis.specialist,
                    }
                )

    _render_footer()


if __name__ == "__main__":
    main()
