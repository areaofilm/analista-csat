from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from io import BytesIO
from typing import Any
import re
import unicodedata

import pandas as pd


SATISFACTION_ORDER = ["otimo", "bom", "regular", "ruim", "pessimo"]
RESOLUTION_ORDER = ["sim", "parcialmente", "nao"]
COMMENT_ORDER = ["elogio", "encerrar pesquisa", "sugestao", "critica"]
SPECIALIST_ORDER = ["sim", "nao"]

DISPLAY_LABELS = {
    "otimo": "Otimo",
    "bom": "Bom",
    "regular": "Regular",
    "ruim": "Ruim",
    "pessimo": "Pessimo",
    "sim": "Sim",
    "nao": "Nao",
    "parcialmente": "Parcialmente",
    "elogio": "Elogio",
    "encerrar pesquisa": "Encerrar pesquisa",
    "sugestao": "Sugestao",
    "critica": "Critica",
}

QUESTION_LABELS = {
    "satisfaction": "Avaliacao do atendimento",
    "resolution": "Resolucao no atendimento",
    "comments": "Comentario ou elogio",
    "specialist": "Contato com time especializado",
}

SATISFACTION_SCORE = {
    "pessimo": 1,
    "ruim": 2,
    "regular": 3,
    "bom": 4,
    "otimo": 5,
}


@dataclass(frozen=True)
class PeriodAnalysis:
    sheet_name: str
    period_label: str
    start_date: pd.Timestamp | None
    end_date: pd.Timestamp | None
    satisfaction: dict[str, int]
    resolution: dict[str, int]
    comments: dict[str, int]
    specialist: dict[str, int]
    metrics: dict[str, float | int | None]
    warnings: list[str]


def normalize_text(value: Any) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    text = str(value).strip().lower()
    text = "".join(ch for ch in unicodedata.normalize("NFD", text) if unicodedata.category(ch) != "Mn")
    text = re.sub(r"\s+", " ", text)
    return text


def canonical_answer(value: Any) -> str:
    text = normalize_text(value)
    if text in {"otimo", "bom", "regular", "ruim", "pessimo", "sim", "nao", "parcialmente", "elogio"}:
        return text
    if text in {"sugestao", "sugestao."}:
        return "sugestao"
    if text in {"critica", "criticas"}:
        return "critica"
    if "encerrar" in text and "pesquisa" in text:
        return "encerrar pesquisa"
    return text


def classify_question(header: Any) -> str | None:
    text = normalize_text(header)
    if not text:
        return None
    if "especializado" in text or "conversar" in text:
        return "specialist"
    if "avalia" in text or "atendimento que acabou" in text:
        return "satisfaction"
    if "situacao" in text or "resolvida" in text or "resolvido" in text:
        return "resolution"
    if "comentario" in text or "elogio" in text:
        return "comments"
    return None


def parse_period_dates(period_label: Any) -> tuple[pd.Timestamp | None, pd.Timestamp | None]:
    text = str(period_label or "")
    matches = re.findall(r"\d{1,2}/\d{1,2}/\d{4}", text)
    if not matches:
        return None, None

    def parse_one(item: str) -> pd.Timestamp | None:
        try:
            return pd.Timestamp(datetime.strptime(item, "%d/%m/%Y"))
        except ValueError:
            return None

    start = parse_one(matches[0])
    end = parse_one(matches[1]) if len(matches) > 1 else start
    return start, end


def _read_sheet_blocks(df: pd.DataFrame) -> tuple[str, dict[str, dict[str, int]], list[str]]:
    warnings: list[str] = []
    period_label = str(df.iat[1, 0]).strip() if df.shape[0] > 1 and df.shape[1] > 0 and pd.notna(df.iat[1, 0]) else ""
    blocks: dict[str, dict[str, int]] = {
        "satisfaction": {},
        "resolution": {},
        "comments": {},
        "specialist": {},
    }

    if df.empty or df.shape[0] < 2:
        return period_label, blocks, ["Aba sem dados suficientes para analise."]

    header = df.iloc[0].tolist()
    for col_index, header_value in enumerate(header[:-1]):
        question = classify_question(header_value)
        count_header = normalize_text(header[col_index + 1])
        if question is None or "quantitativo" not in count_header:
            continue

        for row_index in range(1, len(df)):
            answer = canonical_answer(df.iat[row_index, col_index])
            count_value = df.iat[row_index, col_index + 1]
            if not answer or pd.isna(count_value):
                continue
            try:
                count = int(float(count_value))
            except (TypeError, ValueError):
                warnings.append(f"Valor ignorado em linha {row_index + 1}: {count_value}")
                continue
            blocks[question][answer] = blocks[question].get(answer, 0) + count

    missing = [label for key, label in QUESTION_LABELS.items() if not blocks[key]]
    if missing:
        warnings.append("Blocos nao encontrados: " + ", ".join(missing))
    return period_label, blocks, warnings


def _count(mapping: dict[str, int], keys: list[str]) -> int:
    return sum(int(mapping.get(key, 0)) for key in keys)


def _pct(numerator: int, denominator: int) -> float | None:
    if denominator == 0:
        return None
    return round(numerator / denominator * 100, 2)


def _weighted_score(satisfaction: dict[str, int]) -> float | None:
    total = sum(satisfaction.values())
    if total == 0:
        return None
    score = sum(SATISFACTION_SCORE.get(key, 0) * value for key, value in satisfaction.items())
    return round(score / total, 2)


def build_metrics(
    satisfaction: dict[str, int],
    resolution: dict[str, int],
    comments: dict[str, int],
    specialist: dict[str, int],
) -> dict[str, float | int | None]:
    total_satisfaction = sum(satisfaction.values())
    total_resolution = sum(resolution.values())
    total_comments = sum(comments.values())
    total_specialist = sum(specialist.values())

    positive = _count(satisfaction, ["otimo", "bom"])
    negative = _count(satisfaction, ["ruim", "pessimo"])
    regular = _count(satisfaction, ["regular"])
    resolved = _count(resolution, ["sim"])
    partial = _count(resolution, ["parcialmente"])
    not_resolved = _count(resolution, ["nao"])
    praise = _count(comments, ["elogio"])
    critique = _count(comments, ["critica"])
    suggestion = _count(comments, ["sugestao"])
    close_survey = _count(comments, ["encerrar pesquisa"])
    specialist_yes = _count(specialist, ["sim"])

    return {
        "total_satisfaction": total_satisfaction,
        "csat_positive_pct": _pct(positive, total_satisfaction),
        "negative_pct": _pct(negative, total_satisfaction),
        "regular_pct": _pct(regular, total_satisfaction),
        "average_score": _weighted_score(satisfaction),
        "positive_count": positive,
        "negative_count": negative,
        "total_resolution": total_resolution,
        "resolved_pct": _pct(resolved, total_resolution),
        "partial_pct": _pct(partial, total_resolution),
        "not_resolved_pct": _pct(not_resolved, total_resolution),
        "total_comments": total_comments,
        "praise_pct": _pct(praise, total_comments),
        "critique_pct": _pct(critique, total_comments),
        "suggestion_pct": _pct(suggestion, total_comments),
        "close_survey_pct": _pct(close_survey, total_comments),
        "praise_count": praise,
        "critique_count": critique,
        "total_specialist": total_specialist,
        "specialist_yes_pct": _pct(specialist_yes, total_specialist),
    }


def analyze_workbook(raw: bytes) -> list[PeriodAnalysis]:
    excel = pd.ExcelFile(BytesIO(raw), engine="openpyxl")
    analyses: list[PeriodAnalysis] = []
    for sheet_name in excel.sheet_names:
        df = excel.parse(sheet_name=sheet_name, header=None)
        df = df.dropna(how="all").dropna(how="all", axis=1)
        period_label, blocks, warnings = _read_sheet_blocks(df)
        start, end = parse_period_dates(period_label)
        analyses.append(
            PeriodAnalysis(
                sheet_name=sheet_name,
                period_label=period_label or sheet_name,
                start_date=start,
                end_date=end,
                satisfaction=blocks["satisfaction"],
                resolution=blocks["resolution"],
                comments=blocks["comments"],
                specialist=blocks["specialist"],
                metrics=build_metrics(
                    blocks["satisfaction"],
                    blocks["resolution"],
                    blocks["comments"],
                    blocks["specialist"],
                ),
                warnings=warnings,
            )
        )
    return sorted(analyses, key=lambda item: item.start_date or pd.Timestamp.min, reverse=True)


def period_summary_dataframe(analyses: list[PeriodAnalysis]) -> pd.DataFrame:
    rows = []
    for item in analyses:
        metrics = item.metrics
        rows.append(
            {
                "Periodo": item.period_label,
                "Aba": item.sheet_name,
                "Respostas avaliacao": metrics["total_satisfaction"],
                "CSAT positivo %": metrics["csat_positive_pct"],
                "Negativas %": metrics["negative_pct"],
                "Nota media": metrics["average_score"],
                "Resolvidas %": metrics["resolved_pct"],
                "Nao resolvidas %": metrics["not_resolved_pct"],
                "Contato especializado %": metrics["specialist_yes_pct"],
                "Elogios": metrics["praise_count"],
                "Criticas": metrics["critique_count"],
            }
        )
    return pd.DataFrame(rows)


def distribution_dataframe(analyses: list[PeriodAnalysis], block: str) -> pd.DataFrame:
    order_by_block = {
        "satisfaction": SATISFACTION_ORDER,
        "resolution": RESOLUTION_ORDER,
        "comments": COMMENT_ORDER,
        "specialist": SPECIALIST_ORDER,
    }
    rows = []
    for item in analyses:
        data = getattr(item, block)
        total = sum(data.values())
        ordered_keys = order_by_block[block] + [key for key in data if key not in order_by_block[block]]
        seen: set[str] = set()
        for key in ordered_keys:
            if key in seen or key not in data:
                continue
            seen.add(key)
            rows.append(
                {
                    "Periodo": item.period_label,
                    "Pergunta": QUESTION_LABELS[block],
                    "Resposta": DISPLAY_LABELS.get(key, key.title()),
                    "Quantidade": data[key],
                    "%": _pct(data[key], total),
                }
            )
    return pd.DataFrame(rows)


def comparison_dataframe(analyses: list[PeriodAnalysis]) -> pd.DataFrame:
    if len(analyses) < 2:
        return pd.DataFrame()
    latest, previous = analyses[0], analyses[1]
    rows = []
    labels = {
        "total_satisfaction": "Respostas avaliacao",
        "csat_positive_pct": "CSAT positivo %",
        "negative_pct": "Negativas %",
        "average_score": "Nota media",
        "resolved_pct": "Resolvidas %",
        "not_resolved_pct": "Nao resolvidas %",
        "specialist_yes_pct": "Contato especializado %",
        "praise_count": "Elogios",
        "critique_count": "Criticas",
    }
    for key, label in labels.items():
        current = latest.metrics.get(key)
        prior = previous.metrics.get(key)
        if current is None or prior is None:
            continue
        rows.append(
            {
                "Indicador": label,
                "Periodo atual": current,
                "Periodo anterior": prior,
                "Variacao": round(float(current) - float(prior), 2),
            }
        )
    return pd.DataFrame(rows)


def executive_insights(analyses: list[PeriodAnalysis]) -> list[str]:
    if not analyses:
        return []
    latest = analyses[0]
    metrics = latest.metrics
    insights = [
        f"O periodo mais recente tem {int(metrics['total_satisfaction'] or 0):,} respostas de avaliacao.".replace(",", "."),
        f"CSAT positivo em {metrics['csat_positive_pct']:.2f}% considerando Otimo + Bom." if metrics["csat_positive_pct"] is not None else "CSAT positivo indisponivel.",
        f"Resolucao no atendimento em {metrics['resolved_pct']:.2f}%." if metrics["resolved_pct"] is not None else "Resolucao indisponivel.",
    ]
    if len(analyses) >= 2:
        comparison = comparison_dataframe(analyses)
        csat_row = comparison[comparison["Indicador"] == "CSAT positivo %"]
        unresolved_row = comparison[comparison["Indicador"] == "Nao resolvidas %"]
        if not csat_row.empty:
            delta = float(csat_row.iloc[0]["Variacao"])
            direction = "subiu" if delta >= 0 else "caiu"
            insights.append(f"O CSAT positivo {direction} {abs(delta):.2f} p.p. contra o periodo anterior.")
        if not unresolved_row.empty:
            delta = float(unresolved_row.iloc[0]["Variacao"])
            direction = "subiu" if delta >= 0 else "caiu"
            insights.append(f"A taxa de nao resolucao {direction} {abs(delta):.2f} p.p.")
    if metrics.get("not_resolved_pct") is not None and float(metrics["not_resolved_pct"]) >= 20:
        insights.append("A taxa de nao resolucao ainda merece acompanhamento prioritario.")
    return insights


def build_excel_bytes(analyses: list[PeriodAnalysis]) -> bytes:
    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        period_summary_dataframe(analyses).to_excel(writer, sheet_name="Resumo", index=False)
        comparison_dataframe(analyses).to_excel(writer, sheet_name="Comparacao", index=False)
        for block, name in [
            ("satisfaction", "Avaliacao"),
            ("resolution", "Resolucao"),
            ("comments", "Comentarios"),
            ("specialist", "Especializado"),
        ]:
            distribution_dataframe(analyses, block).to_excel(writer, sheet_name=name, index=False)
    return output.getvalue()


def format_percent(value: Any) -> str:
    if value is None or pd.isna(value):
        return "-"
    return f"{float(value):.2f}%".replace(".", ",")


def format_number(value: Any) -> str:
    if value is None or pd.isna(value):
        return "-"
    if isinstance(value, float) and not value.is_integer():
        return f"{value:.2f}".replace(".", ",")
    return f"{int(value):,}".replace(",", ".")
