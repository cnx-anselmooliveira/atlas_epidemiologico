"""Constantes e parâmetros comuns da previsão de dengue, usados pelo orquestrador.

O treino dos seis modelos roda no Cloud Run, disparado só pelo orquestrador (atlas_dengue_forecast_br).
As DAGs por modelo (atlas_forecast_<modelo>), que treinavam dentro do Airflow da VPS, foram removidas
(mudança remove-model-dags-publish-quality-release). Para treinar um modelo ou horizonte isolado,
execute o Cloud Run Job à mão (ml/README.md, "Imagem de treino").
"""

from __future__ import annotations

from airflow.sdk import Param

MODELOS = ("baseline_bayes", "chronos", "catboost", "svr", "lstm", "ensemble")
BASES = ("baseline_bayes", "chronos", "catboost", "svr", "lstm")
HORIZONTES = [1, 2, 3, 4]  # semanas à frente


def validar_horizontes(pedidos) -> list[int]:
    """Horizontes de 1 a 4 semanas, sem repetição e em ordem; erro claro fora disso."""
    horizontes = sorted({int(h) for h in (pedidos or [])})
    if not horizontes or horizontes[0] < 1 or horizontes[-1] > 4:
        raise ValueError(f"horizons deve ter valores de 1 a 4; recebido {pedidos}")
    return horizontes


def params_comuns() -> dict:
    """Parâmetros do orquestrador da previsão: todos opcionais."""
    return {
        "window": Param(12, type="integer", minimum=1, description="Opcional. Semanas de histórico."),
        "horizons": Param(
            HORIZONTES,
            type="array",
            items={"type": "integer", "minimum": 1, "maximum": 4},
            description="Opcional. Horizontes em semanas (1 a 4).",
        ),
        "seed": Param(42, type="integer", description="Opcional. Semente."),
        "fonte": Param(
            "",
            # vazio vira None no disparo pela etl_brasil (e no formulário da UI): None = gold inteira
            type=["null", "string"],
            description="Opcional. Tabela projeto.dataset.tabela no lugar da gold (ex.: amostra avulsa).",
        ),
    }
