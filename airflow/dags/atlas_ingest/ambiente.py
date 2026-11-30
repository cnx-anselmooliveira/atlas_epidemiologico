"""Onde cada ambiente lê e escreve os dados do Atlas (mudança add-env-data-isolation).

Uma só configuração, `ATLAS_ENV` (dev, hml ou prod), decide (mudança invert-env-dataset-naming):
- os datasets do BigQuery escritos pelo Atlas: `<camada>_dev` em dev, `<camada>_hml` em hml e os nomes
  limpos (`bronze`, `silver`, `gold`, `forecast`) em prod. Os de origem só de leitura (microdados) não mudam;
- o landing no bucket pela mesma regra: `landing/dev/...` e `landing/hml/...`, e `landing/...` em prod.

Ambiente desconhecido é erro: nada é lido ou escrito sem saber de quem são os dados.
A mesma regra existe no dbt (macro generate_schema_name e fonte sinan_opendatasus) e no atlas_ml.
"""

from __future__ import annotations

import os

AMBIENTES = ("dev", "hml", "prod")
TABELA_BRONZE_SINAN = "sinan_dengue_opendatasus"
TABELA_BRONZE_ARGENTINA = "bronze_dengue_argentina_arquivos"
TABELA_GOLD_CASOS = "gold_dengue_casos_provaveis_uf_semanal"
TABELA_GOLD_ARGENTINA = "gold_dengue_casos_provincia_semanal_argentina"


class AmbienteInvalido(ValueError):
    pass


def ambiente(valor: str | None = None) -> str:
    """O ambiente em uso (`valor` ou `ATLAS_ENV`, padrão dev)."""
    bruto = os.environ.get("ATLAS_ENV", "dev") if valor is None else valor
    amb = (bruto or "").strip().lower()
    if amb not in AMBIENTES:
        raise AmbienteInvalido(f"ATLAS_ENV inválido: {bruto!r} (use {', '.join(AMBIENTES)})")
    return amb


# sufixo de cada ambiente: prod usa os nomes limpos (mesmo mapa da macro do dbt, do atlas_ml e do backend)
SUFIXOS = {"dev": "_dev", "hml": "_hml", "prod": ""}


def sufixo(valor: str | None = None) -> str:
    return SUFIXOS[ambiente(valor)]


def _landing(caminho: str, valor: str | None = None) -> str:
    """`landing/<amb>/<caminho>` em dev e hml; `landing/<caminho>` em prod."""
    amb = ambiente(valor)
    return f"landing/{caminho}" if amb == "prod" else f"landing/{amb}/{caminho}"


def dataset(camada: str, valor: str | None = None) -> str:
    """Dataset da camada no ambiente (ex.: gold → gold_hml em hml)."""
    return f"{camada}{sufixo(valor)}"


def prefixo_landing(valor: str | None = None) -> str:
    return _landing("sinan/dengue/", valor)


def prefixo_landing_argentina(valor: str | None = None) -> str:
    """Landing dos arquivos de vigilância de dengue da Argentina (mesma regra do SINAN)."""
    return _landing("argentina/dengue/", valor)


def bronze_argentina(valor: str | None = None) -> str:
    """`dataset.tabela` da bronze dos arquivos da Argentina no ambiente."""
    return f"{dataset('bronze', valor)}.{TABELA_BRONZE_ARGENTINA}"


def bronze_sinan(valor: str | None = None) -> str:
    """`dataset.tabela` da bronze do SINAN no ambiente."""
    return f"{dataset('bronze', valor)}.{TABELA_BRONZE_SINAN}"


def gold_casos(valor: str | None = None) -> str:
    """`dataset.tabela` da gold de casos prováveis por UF e semana no ambiente."""
    return f"{dataset('gold', valor)}.{TABELA_GOLD_CASOS}"


def gold_argentina(valor: str | None = None) -> str:
    """`dataset.tabela` da gold de casos confirmados por província e semana da Argentina no ambiente."""
    return f"{dataset('gold', valor)}.{TABELA_GOLD_ARGENTINA}"


def descrever(valor: str | None = None) -> str:
    """Linha para o log das tarefas: de onde e para onde os dados vão."""
    amb = ambiente(valor)
    return (
        f"ambiente={amb} landing={prefixo_landing(amb)} bronze={dataset('bronze', amb)} "
        f"gold={dataset('gold', amb)} forecast={dataset('forecast', amb)}"
    )
