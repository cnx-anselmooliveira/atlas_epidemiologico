"""Ingestão da Argentina: datos.salud.gob.ar (vigilância de dengue e Zika) → landing → bronze.

Sem agendamento: disparada pela etl_argentina (todo dia às 04h00) ou à mão.

    detectar_diferencas ─► baixar[arquivo] ─┐
                       └─► apagar[arquivo] ─┴─► planejar_carga ─┐
        ┌───────────────────────────────────────────────────────┘
        ├─► carga_ano[ano]: carregar ─► validar ─► marcar ─┐
        └─► remover_da_bronze[ano] ─────────────────────────┴─► resumo

- detectar_diferencas: lista os arquivos do dataset no CKAN e compara com o landing, uma vez só, sem
  esperar. Novo ou republicado (data de publicação diferente) é baixado; o que saiu da fonte é apagado.
  Sem diferença, o plano sai vazio e a DAG termina com sucesso, "sem dados novos".
- baixar[arquivo]: lê o CSV ou XLSX, normaliza para o esquema único da bronze e grava no landing um CSV
  por ano coberto, e o original com o estado na metadata.
- planejar_carga: a fonte publica arquivos que se sobrepõem; para cada ano vale o arquivo publicado por
  último que o cobre (o "vigente"). Carrega os anos cujo vigente ainda não está na bronze.
- carga_ano[ano]: substitui a partição do ano pelo arquivo vigente, confere linhas e soma de casos contra
  o arquivo e só então marca o ano como carregado; com falha, o ano volta na execução seguinte.

Onde ler o que aconteceu: detectar_diferencas (decisão por arquivo), baixar (colunas da origem, anos,
linhas descartadas), planejar_carga (arquivo vigente de cada ano e os descartados), carga_ano (casos
antes × depois) e resumo. A lógica está em atlas_ingest/argentina.py (testada sem rede em
airflow/tests/test_argentina_ingest.py).
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from airflow.sdk import DAG, get_current_context, task, task_group

log = logging.getLogger(__name__)


@task(task_id="detectar_diferencas", retries=2, retry_delay=timedelta(minutes=5))
def detectar_diferencas() -> dict:
    """Plano de download (origem × landing), verificado uma vez."""
    from atlas_ingest import ambiente, gcp
    from atlas_ingest.argentina import listar_landing, listar_origem, planejar_download, tabela_plano

    log.info(ambiente.descrever())
    origem = listar_origem(gcp.http())
    landing = listar_landing(gcp.bucket())
    plano = planejar_download(origem, landing)
    log.info(
        "%s\n%s",
        "sem arquivos novos na fonte" if plano.vazio() else "diferenças encontradas",
        tabela_plano(origem, landing, plano),
    )
    return plano.as_dict()


@task
def lista_do_plano(plano: dict, chave: str) -> list:
    """Uma lista do plano, para mapear as tarefas (lista vazia = tarefa mapeada "skipped")."""
    itens = plano.get(chave, [])
    log.info(
        "%s: %d item(ns) %s",
        chave,
        len(itens),
        [i.get("nome", i.get("ano", i)) if isinstance(i, dict) else i for i in itens],
    )
    return itens


@task(
    retries=2, retry_delay=timedelta(minutes=5), map_index_template="{{ task.op_kwargs['recurso']['nome'] }}"
)
def baixar(recurso: dict) -> dict:
    from atlas_ingest import gcp
    from atlas_ingest.argentina import baixar_para_landing

    return baixar_para_landing(gcp.http(), gcp.bucket(), recurso)


@task(retries=2, retry_delay=timedelta(minutes=5))
def apagar(recurso_id: str) -> list[str]:
    from atlas_ingest import gcp
    from atlas_ingest.argentina import apagar_do_landing, listar_landing

    bucket = gcp.bucket()
    return apagar_do_landing(bucket, recurso_id, listar_landing(bucket).get(recurso_id, {}))


# none_failed: roda quando baixar/apagar foram "skipped" (um ano cuja carga anterior falhou volta
# sem nada para baixar), mas não com um download falho.
@task(trigger_rule="none_failed", retries=1)
def planejar_carga() -> dict:
    """Arquivo vigente de cada ano × o que está na bronze."""
    from atlas_ingest import gcp
    from atlas_ingest.argentina import anos_na_bronze, explicar_carga, listar_landing
    from atlas_ingest.argentina import planejar_carga as planejar

    landing = listar_landing(gcp.bucket())
    plano = planejar(landing, anos_na_bronze(gcp.bigquery(), gcp.PROJETO))
    log.info("%s", explicar_carga(landing, plano))
    return plano.as_dict()


# Sem map_index_template: o mapeamento é do grupo (carga_ano), e o argumento `item` não está em
# task.op_kwargs na hora de renderizar; o template quebrava a tarefa depois de a carga terminar.
@task(retries=1)
def carregar_bronze(item: dict) -> dict:
    """Substitui a partição do ano pelo arquivo vigente e devolve as contagens para a validação."""
    from atlas_ingest import gcp
    from atlas_ingest.argentina import carregar_ano_na_bronze, listar_landing

    bucket = gcp.bucket()
    meta = listar_landing(bucket)[item["recurso_id"]]
    resultado = carregar_ano_na_bronze(gcp.bigquery(), bucket, item, meta, gcp.PROJETO)
    return {**resultado, "objeto": meta.get("objeto")}


@task
def validar(resultado: dict) -> dict:
    """Linhas e soma de casos da partição iguais às do arquivo; senão o ano não é marcado."""
    from atlas_ingest.argentina import validar_contagens

    validar_contagens(resultado["ano"], resultado["esperado"], resultado["obtido"])
    return resultado


@task
def marcar_carregado(validado: dict) -> int:
    from atlas_ingest import gcp
    from atlas_ingest.argentina import marcar_carregado as marcar

    marcar(gcp.bucket(), validado["ano"], validado["recurso_id"], validado["versao"], validado["objeto"])
    return validado["ano"]


@task_group(group_id="carga_ano")
def carga_ano(item: dict):
    """Uma cadeia por ano: a falha de um ano não impede os outros."""
    marcar_carregado(validar(carregar_bronze(item)))


@task(trigger_rule="none_failed", retries=1)
def remover_da_bronze(ano: int) -> int:
    from atlas_ingest import gcp
    from atlas_ingest.argentina import remover_ano_da_bronze

    return remover_ano_da_bronze(gcp.bigquery(), ano, gcp.PROJETO)


def _lista(ti, task_ids: str) -> list:
    valor = ti.xcom_pull(task_ids=task_ids, default=None)
    if valor is None:
        return []
    itens = [valor] if isinstance(valor, dict | str | int) else list(valor)
    return [v for v in itens if v is not None]


@task(trigger_rule="none_failed")
def resumo() -> dict:
    """O que a ingestão mudou (as decisões seguintes olham o estado das tabelas)."""
    from atlas_ingest.sinan import fmt_delta, fmt_int, formatar_tabela

    ti = get_current_context()["ti"]
    carregados = _lista(ti, "carga_ano.marcar_carregado")
    removidos = _lista(ti, "remover_da_bronze")
    cargas = {c["ano"]: c for c in _lista(ti, "carga_ano.carregar_bronze")}
    novos = bool(carregados or removidos)
    linhas = []
    for ano, c in sorted(cargas.items()):
        antes = c.get("antes_casos")
        linhas.append(
            [
                ano,
                "carregado e validado" if ano in carregados else "carregado, mas NÃO validado (volta amanhã)",
                c["recurso_id"][:8],
                fmt_int(antes),
                fmt_int(c["obtido"]["casos"]),
                fmt_delta(antes, c["obtido"]["casos"]),
            ]
        )
    if linhas:
        log.info(
            "%s",
            formatar_tabela(
                ["ano", "situação", "arquivo", "casos antes", "casos depois", "variação"],
                linhas,
                titulo="Resumo da ingestão da Argentina:",
            ),
        )
    log.info(
        "%s carregados=%s removidos=%s",
        "dados novos na bronze:" if novos else "sem dados novos",
        carregados,
        removidos,
    )
    return {"novos": novos, "carregados": carregados, "removidos": removidos}


with DAG(
    dag_id="ingestao_argentina",
    description="Ingestão da Argentina: datos.salud.gob.ar → landing → bronze (via etl_argentina).",
    schedule=None,  # só por disparo: etl_argentina (04h00) ou à mão
    start_date=datetime(2026, 11, 1),
    catchup=False,
    max_active_runs=1,
    tags=["atlas", "etl", "argentina"],
    default_args={"owner": "atlas", "retries": 0},
) as dag:
    plano = detectar_diferencas()

    def lista(origem, chave):
        return lista_do_plano.override(task_id=f"lista_{chave}")(origem, chave)

    baixados = baixar.expand(recurso=lista(plano, "baixar"))
    apagados = apagar.expand(recurso_id=lista(plano, "apagar"))
    carga = planejar_carga()
    [baixados, apagados] >> carga
    cargas = carga_ano.expand(item=lista(carga, "carregar"))
    removidos = remover_da_bronze.expand(ano=lista(carga, "remover_da_bronze"))
    [cargas, removidos] >> resumo()
