"""Fábrica das DAGs de modelagem dbt por país (dbt_brasil e dbt_argentina), pelo Cosmos.

    decidir_dbt ──► [seed] ──► [bronze] ──► [silver] ──► [gold] ──► gerar_docs
                  (uma tarefa por model, testes logo depois)      (dispara a process_dbt_docs_atlas)

Cada país seleciona só os seus nós pela tag do dbt (`brasil` ou `argentina`, em dbt_project.yml): um
país não reconstrói os models do outro. decidir_dbt roda o dbt se a bronze do país foi modificada
depois da gold do país (decisão pelo estado das tabelas: uma ingestão que não chegou ao dbt ontem é
modelada hoje), ou com `forcar_dbt=true`. Quando o dbt roda, a documentação do projeto é disparada no
fim, sem esperar; quando decidir_dbt pula, ela também é pulada.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from airflow.providers.standard.operators.trigger_dagrun import TriggerDagRunOperator
from airflow.sdk import DAG, Param, chain, get_current_context, task
from cosmos import DbtTaskGroup, ExecutionConfig, ProfileConfig, ProjectConfig, RenderConfig
from cosmos.constants import InvocationMode, TestIndirectSelection

# absolute(), não resolve(): no stack a pasta das DAGs é o link `current` do git-sync, que aponta para uma
# árvore nova a cada commit; seguir o link mudaria o caminho do projeto a cada merge e invalidaria o
# cache do Cosmos. Pelo link o caminho é estável e o cache vale pelo conteúdo do projeto.
DBT_DIR = Path(__file__).absolute().parent.parent / "utfpr_dengue"
DBT_EXECUTABLE = "/opt/dbt/bin/dbt"


@dataclass(frozen=True)
class PaisDbt:
    dag_id: str
    tag: str  # tag do dbt com os seeds e models do país
    nome: str
    bronze: str  # nome da função de atlas_ingest.ambiente com a bronze que decide
    gold: str  # idem, gold


PAISES = {
    "br": PaisDbt("dbt_brasil", "brasil", "Brasil", bronze="bronze_sinan", gold="gold_casos"),
    "ar": PaisDbt(
        "dbt_argentina", "argentina", "Argentina", bronze="bronze_argentina", gold="gold_argentina"
    ),
}


def camadas(tag: str) -> dict[str, list[str]]:
    """Seletores de cada camada só com os nós do país (juntas, as camadas cobrem todos eles)."""
    return {
        "seed": [f"resource_type:seed,tag:{tag}"],
        "bronze": [f"path:models/bronze,tag:{tag}"],
        "silver": [f"path:models/silver,tag:{tag}"],
        # metricflow_time_spine fica na raiz de models/, mas é materializado no schema gold
        "gold": [f"path:models/gold,tag:{tag}", f"path:models/metricflow_time_spine.sql,tag:{tag}"],
    }


project_config = ProjectConfig(dbt_project_path=DBT_DIR, install_dbt_deps=True)
profile_config = ProfileConfig(
    profile_name="utfpr_dengue",
    target_name="dev",
    profiles_yml_filepath=DBT_DIR / "profiles.yml",
)
# dbt só existe no venv /opt/dbt (não no Python do Airflow): chamar o executável, nunca o
# dbtRunner em processo. Teste que referencia vários models só roda quando os outros já foram
# construídos (BUILDABLE); com a seleção padrão ele comparava dado novo com tabela ainda velha.
execution_config = ExecutionConfig(
    dbt_executable_path=DBT_EXECUTABLE,
    invocation_mode=InvocationMode.SUBPROCESS,
    test_indirect_selection=TestIndirectSelection.BUILDABLE,
)


def criar_dag_dbt(pais: str) -> DAG:
    cfg = PAISES[pais]

    @task.short_circuit(ignore_downstream_trigger_rules=True)
    def decidir_dbt() -> bool:
        """Roda o dbt se a bronze do país é mais nova que a gold do país, ou se o disparo pediu forcar_dbt."""
        from atlas_ingest import ambiente, gcp
        from atlas_ingest.etl_brasil import dbt_precisa_rodar

        forcar = bool(get_current_context()["params"].get("forcar_dbt"))
        print(ambiente.descrever())
        cliente = gcp.bigquery()
        bronze, gold = getattr(ambiente, cfg.bronze)(), getattr(ambiente, cfg.gold)()
        decisao = dbt_precisa_rodar(
            gcp.modificada_em(cliente, bronze), gcp.modificada_em(cliente, gold), forcar
        )
        print(f"bronze={bronze} gold={gold}")
        print(("roda o dbt: " if decisao.rodar else "pula o dbt: ") + decisao.motivo)
        return decisao.rodar

    with DAG(
        dag_id=cfg.dag_id,
        description=f"Modelagem dbt (Cosmos) do Atlas, {cfg.nome} (tag:{cfg.tag}), só quando a bronze mudou.",
        schedule=None,
        start_date=datetime(2026, 11, 1),
        catchup=False,
        max_active_runs=1,
        # Cada tarefa do Cosmos é um processo dbt dentro do scheduler (LocalExecutor), e
        # 4 de uma vez (o padrão da imagem) já derrubavam o scheduler na VPS de hml (3 CPUs, 3,5 GB):
        # o scheduler parava de dar heartbeat, o Swarm o reiniciava e as tarefas morriam junto.
        max_active_tasks=2,
        tags=["atlas", "dbt", "etl", "cosmos", cfg.tag],
        params={
            "forcar_dbt": Param(
                False, type="boolean", description="Opcional. Roda o dbt mesmo sem dados novos na bronze."
            ),
        },
        # Teste falhando não deve repetir sozinho: quem decide é a pessoa
        default_args={"owner": "atlas", "retries": 0},
        doc_md=__doc__,
    ) as dag:
        groups = [
            DbtTaskGroup(
                group_id=layer,
                project_config=project_config,
                profile_config=profile_config,
                execution_config=execution_config,
                render_config=RenderConfig(
                    select=selectors,
                    dbt_executable_path=DBT_EXECUTABLE,
                    invocation_mode=InvocationMode.SUBPROCESS,
                ),
            )
            for layer, selectors in camadas(cfg.tag).items()
        ]
        decidir_dbt() >> groups[0]
        chain(*groups)
        # documentação do dbt do ambiente (dbt_docs/<ambiente>/), só depois de uma modelagem completa
        groups[-1] >> TriggerDagRunOperator(
            task_id="gerar_docs",
            trigger_dag_id="process_dbt_docs_atlas",
            wait_for_completion=False,
        )
    return dag
