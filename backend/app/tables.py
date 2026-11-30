"""Tabelas gold servidas pela API: colunas devolvidas, filtros permitidos e ordenação.

É a whitelist da API: só o que está aqui chega ao SQL como identificador. Valores de filtro
sempre vão como parâmetro de consulta (ver repository.py).
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class GoldTable:
    table: str
    columns: tuple[str, ...]
    # dataset de origem: "gold" (padrão) ou "forecast" (previsões exportadas do MLflow)
    origem: str = "gold"
    # coluna filtrável → tipo do parâmetro no BigQuery
    filters: dict[str, str] = field(default_factory=dict)
    order_by: tuple[str, ...] = ()


_COLUNAS_SEMANA = (
    "week_start",
    "epi_year",
    "epi_week",
    "notified_cases",
    "probable_cases",
    "confirmed_cases",
    "alarm_cases",
    "severe_cases",
    "deaths",
    "population",
    "incidence",
    "gold_generated_at",
    # qualidade do dado (página Qualidade dos dados): classificação final e regras de fallback
    "discarded_cases",
    "inconclusive_cases",
    "investigation_cases",
    "other_cases",
    "date_fallback_cases",
    "place_fallback_cases",
    "population_year",
)

CASOS_PROVAVEIS_BRASIL_SEMANAL = GoldTable(
    table="gold_dengue_casos_provaveis_brasil_semanal",
    columns=_COLUNAS_SEMANA,
    filters={"epi_year": "INT64"},
    order_by=("week_start",),
)

CASOS_PROVAVEIS_UF_SEMANAL = GoldTable(
    table="gold_dengue_casos_provaveis_uf_semanal",
    columns=("uf", *_COLUNAS_SEMANA, "population_origin"),
    filters={"uf": "STRING", "epi_year": "INT64"},
    order_by=("week_start", "uf"),
)

# --- Argentina: casos confirmados (a fonte publica confirmados, não prováveis); a região é a
# província, no código ISO 3166-2:AR sem prefixo, na coluna `uf` como no Brasil ---
_COLUNAS_SEMANA_ARGENTINA = (
    "week_start",
    "epi_year",
    "epi_week",
    "confirmed_cases",
    "pregnancy_cases",
    "population",
    "population_year",
    "population_origin",
    "incidence",
    "gold_generated_at",
)

CASOS_ARGENTINA_SEMANAL = GoldTable(
    table="gold_dengue_casos_argentina_semanal",
    # unknown_province_cases: casos sem província, que entram só no total nacional
    columns=(*_COLUNAS_SEMANA_ARGENTINA, "unknown_province_cases"),
    filters={"epi_year": "INT64"},
    order_by=("week_start",),
)

CASOS_PROVINCIA_SEMANAL_ARGENTINA = GoldTable(
    table="gold_dengue_casos_provincia_semanal_argentina",
    columns=("uf", "province_name", *_COLUNAS_SEMANA_ARGENTINA),
    filters={"uf": "STRING", "epi_year": "INT64"},
    order_by=("week_start", "uf"),
)


@dataclass(frozen=True)
class SeriesPais:
    """As duas séries de casos de um país: o país inteiro e por região (UF, província...)."""

    nacional: GoldTable
    regiao: GoldTable


# Países com dados publicados (códigos ISO 3166-1 alfa-2 em minúsculas). Outro código é 404, sem consulta.
PAISES = {
    "br": SeriesPais(nacional=CASOS_PROVAVEIS_BRASIL_SEMANAL, regiao=CASOS_PROVAVEIS_UF_SEMANAL),
    "ar": SeriesPais(nacional=CASOS_ARGENTINA_SEMANAL, regiao=CASOS_PROVINCIA_SEMANAL_ARGENTINA),
}

# --- previsões (dataset forecast, mantido pela DAG process_forecast_export_atlas) ---
# Só as visões forecast_current_*: a run vigente de cada modelo e horizonte.
FORECAST_MODELS = GoldTable(
    table="forecast_current_models",
    origem="forecast",
    columns=(
        "model",
        "horizon",
        "family",
        "model_version",
        "data_version",
        "trained_at",
        "env",
        "nrmse",
        "mae",
        "rmse",
        "r2",
        "interval_coverage",
        "fit_seconds",
        "nrmse_br",
    ),
    filters={"model": "STRING", "horizon": "INT64"},
    order_by=("model", "horizon"),
)

FORECAST_METRICS_UF = GoldTable(
    table="forecast_current_metrics_uf",
    origem="forecast",
    columns=("model", "horizon", "split", "uf", "n", "nrmse", "mae", "rmse", "r2"),
    filters={"model": "STRING", "horizon": "INT64", "split": "STRING", "uf": "STRING"},
    order_by=("model", "horizon", "split", "uf"),
)

FORECAST_PREDICTIONS = GoldTable(
    table="forecast_current_predictions",
    origem="forecast",
    columns=(
        "model",
        "horizon",
        "split",
        "uf",
        "origin_date",
        "target_date",
        "y_true",
        "y_pred",
        "lower",
        "upper",
        "population",
    ),
    filters={"model": "STRING", "horizon": "INT64", "split": "STRING", "uf": "STRING"},
    order_by=("target_date", "split", "uf"),
)

# Figuras: a coluna gcs_path só é lida pelo servidor (nunca devolvida em JSON)
FORECAST_FIGURES = GoldTable(
    table="forecast_current_figures",
    origem="forecast",
    columns=("model", "horizon", "name", "caption", "gcs_path"),
    filters={"model": "STRING", "horizon": "INT64", "name": "STRING"},
    order_by=("horizon", "name"),
)

TABELAS = (
    CASOS_PROVAVEIS_BRASIL_SEMANAL,
    CASOS_PROVAVEIS_UF_SEMANAL,
    CASOS_ARGENTINA_SEMANAL,
    CASOS_PROVINCIA_SEMANAL_ARGENTINA,
    FORECAST_MODELS,
    FORECAST_METRICS_UF,
    FORECAST_PREDICTIONS,
    FORECAST_FIGURES,
)
