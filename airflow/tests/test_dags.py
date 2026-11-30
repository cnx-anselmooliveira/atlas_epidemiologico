"""Integridade das DAGs. Roda dentro da imagem do Airflow, sem banco nem pytest:

    docker run --rm atlas-epidemiologia-airflow:local python /opt/atlas/tests/test_dags.py

As DAGs do Cosmos rodam `dbt ls` na leitura: o profile exige DBT_BQ_KEYFILE definida (o
`dbt ls` não conecta ao BigQuery, então um caminho fictício basta) e, sem banco, o cache
do Cosmos fica desligado (AIRFLOW__COSMOS__ENABLE_CACHE_DBT_LS=False).

Também é compatível com pytest (funções test_*).
"""

import functools
import os
import sys

DAGS_FOLDER = os.environ.get("ATLAS_DAGS_FOLDER", "/opt/airflow/dags")


@functools.lru_cache(maxsize=1)
def _dagbag():
    # uma leitura só: as DAGs do Cosmos rodam `dbt ls` ao serem lidas
    try:
        from airflow.dag_processing.dagbag import DagBag
    except ImportError:  # versões anteriores do Airflow 3
        from airflow.models.dagbag import DagBag
    # como o BundleDagBag do dag-processor e do task runner: a pasta das DAGs no sys.path, para os
    # arquivos importarem atlas_ingest (as DAGs de modelo de previsão usam a fábrica de lá)
    if DAGS_FOLDER not in sys.path:
        sys.path.append(DAGS_FOLDER)
    # exemplos já desligados por AIRFLOW__CORE__LOAD_EXAMPLES=False na imagem
    return DagBag(dag_folder=DAGS_FOLDER)


def test_sem_erros_de_import():
    bag = _dagbag()
    assert not bag.import_errors, bag.import_errors
    assert bag.dags, "nenhuma DAG carregada"


ETL_LAYERS = ["seed", "bronze", "silver", "gold"]


def _project_nodes() -> dict[str, str]:
    """Seeds e models do projeto dbt → camada esperada (pela pasta), lidos do próprio projeto."""
    from pathlib import Path

    root = Path(DAGS_FOLDER) / "utfpr_dengue"
    nodes = {p.stem: "seed" for p in (root / "seeds").glob("*.csv")}
    for p in (root / "models").rglob("*.sql"):
        rel = p.relative_to(root / "models").parts
        if rel[0] == "adhoc":  # modelos avulsos (desligados por padrão, fora da ETL)
            continue
        nodes[p.stem] = rel[0] if len(rel) > 1 else "gold"  # raiz de models/ (time spine) → gold
    return nodes


def _layer_of(task_id: str) -> str:
    return task_id.split(".", 1)[0]


def _dbt_task_ids(dag):
    return [t for t in dag.task_ids if _layer_of(t) in ETL_LAYERS]


DBT_PAISES = {"dbt_brasil": "brasil", "dbt_argentina": "argentina"}


def test_etl_cosmos_grupos_em_cadeia():
    for dag_id in DBT_PAISES:
        dag = _dagbag().dags[dag_id]
        assert dag.max_active_runs == 1, dag_id
        # cada tarefa é um processo dbt dentro do scheduler: limitado para não derrubá-lo na VPS
        assert dag.max_active_tasks == 2, dag_id
        dbt = _dbt_task_ids(dag)
        assert {_layer_of(t) for t in dbt} == set(ETL_LAYERS), dag_id
        for task_id in dbt:
            assert dag.get_task(task_id).retries == 0, f"{dag_id}: {task_id} não pode ter retentativa"
        # cada camada só depende da anterior (ou dela mesma)
        order = {layer: i for i, layer in enumerate(ETL_LAYERS)}
        crossings = set()
        for task_id in dbt:
            for up in dag.get_task(task_id).upstream_task_ids:
                if _layer_of(up) not in order:
                    continue
                a, b = order[_layer_of(up)], order[_layer_of(task_id)]
                assert a <= b, f"{dag_id}: {up} -> {task_id} volta de camada"
                if a < b:
                    crossings.add((a, b))
        assert crossings == {(0, 1), (1, 2), (2, 3)}, (dag_id, crossings)


def _pais_do_node(node: str) -> str:
    # os nós da Argentina têm o país no nome; todo o resto (legados multi-país inclusos) é do Brasil
    return "argentina" if "argentina" in node else "brasil"


def test_etl_cosmos_cobre_cada_model_uma_vez():
    """Cada seed e model da ETL numa DAG só (a do seu país) e na camada certa."""
    bag = _dagbag()
    dbt = {dag_id: _dbt_task_ids(bag.dags[dag_id]) for dag_id in DBT_PAISES}
    for node, expected in _project_nodes().items():
        for dag_id, tag in DBT_PAISES.items():
            layers = {
                _layer_of(t)
                for t in dbt[dag_id]
                if t.split(".")[1] == node or t.split(".")[1].startswith(node + "_")
            }
            esperado = {expected} if _pais_do_node(node) == tag else set()
            assert layers == esperado, f"{dag_id}: {node} esperado em {esperado}, encontrado em {layers}"
    assert any(t.startswith("gold.gold_dengue_casos_provaveis_uf_semanal") for t in dbt["dbt_brasil"])
    gold_ar = "gold.gold_dengue_casos_provincia_semanal_argentina"
    assert any(t.startswith(gold_ar) for t in dbt["dbt_argentina"])


def test_dbt_seleciona_pela_tag_do_pais():
    _dagbag()  # põe a pasta das DAGs no sys.path, como o Airflow
    from atlas_ingest.dbt_pais import PAISES, camadas

    assert {p.dag_id: p.tag for p in PAISES.values()} == DBT_PAISES
    for tag in DBT_PAISES.values():
        seletores = [s for lista in camadas(tag).values() for s in lista]
        assert all(s.endswith(f",tag:{tag}") for s in seletores), seletores
    assert (PAISES["ar"].bronze, PAISES["ar"].gold) == ("bronze_argentina", "gold_argentina")
    assert (PAISES["br"].bronze, PAISES["br"].gold) == ("bronze_sinan", "gold_casos")


SINAN = [
    "detectar_diferencas",
    "lista_baixar",
    "baixar",
    "apagar",
    "carga_ano.carregar_bronze",
    "carga_ano.validar",
    "carga_ano.marcar_carregado",
    "remover_da_bronze",
    "resumo",
]


def _sem_agenda(dag) -> bool:
    return dag.schedule is None or str(dag.timetable.summary) in ("None", "Never")


def test_ingestao_argentina():
    from airflow.sdk.definitions.mappedoperator import MappedOperator

    dag = _dagbag().dags["ingestao_argentina"]
    assert _sem_agenda(dag), "a ingestão só roda disparada (etl_argentina ou à mão)"
    assert dag.catchup is False and dag.max_active_runs == 1
    detectar = dag.get_task("detectar_diferencas")
    assert type(detectar).__name__ != "PythonSensor" and not hasattr(detectar, "poke_interval")
    for t in ("baixar", "apagar", "remover_da_bronze"):
        assert isinstance(dag.get_task(t), MappedOperator), t
    for t in ("carga_ano.carregar_bronze", "carga_ano.validar", "carga_ano.marcar_carregado"):
        assert dag.get_task(t).get_closest_mapped_task_group() is not None, t
        # no grupo mapeado o argumento não está em task.op_kwargs: um template assim falha a tarefa no fim
        assert "op_kwargs" not in str(getattr(dag.get_task(t), "map_index_template", None) or ""), t
    # o plano de carga sai depois dos downloads (os anos de cada arquivo só se conhecem lendo-o)
    planejar = dag.get_task("planejar_carga")
    assert {"baixar", "apagar"} <= planejar.upstream_task_ids and planejar.trigger_rule == "none_failed"
    assert "planejar_carga" in dag.get_task("lista_carregar").upstream_task_ids
    assert dag.get_task("carga_ano.validar").upstream_task_ids == {"carga_ano.carregar_bronze"}
    resumo = dag.get_task("resumo")
    assert {"carga_ano.marcar_carregado", "remover_da_bronze"} <= resumo.upstream_task_ids
    assert resumo.trigger_rule == "none_failed"
    assert not _dbt_task_ids(dag), "o dbt fica na dbt_argentina"


def test_ingestao_sinan_brasil():
    from airflow.sdk.definitions.mappedoperator import MappedOperator

    dag = _dagbag().dags["ingestao_sinan_brasil"]
    assert _sem_agenda(dag), "a ingestão só roda disparada (etl_brasil ou à mão)"
    assert dag.catchup is False and dag.max_active_runs == 1
    assert "janela_horas" not in dag.params  # verifica uma vez, sem esperar dados novos
    assert set(SINAN) <= set(dag.task_ids)
    detectar = dag.get_task("detectar_diferencas")
    assert type(detectar).__name__ != "PythonSensor" and not hasattr(detectar, "poke_interval")
    for t in ("baixar", "apagar", "remover_da_bronze"):
        assert isinstance(dag.get_task(t), MappedOperator), t
    for t in ("carga_ano.carregar_bronze", "carga_ano.validar", "carga_ano.marcar_carregado"):
        assert dag.get_task(t).get_closest_mapped_task_group() is not None, t
    # landing antes da bronze; tudo antes do resumo
    carregar = dag.get_task("carga_ano.carregar_bronze")
    assert {"baixar", "apagar"} <= carregar.upstream_task_ids
    assert dag.get_task("carga_ano.validar").upstream_task_ids == {carregar.task_id}
    assert "apagar" in dag.get_task("remover_da_bronze").upstream_task_ids
    resumo = dag.get_task("resumo")
    assert {"carga_ano.marcar_carregado", "remover_da_bronze"} <= resumo.upstream_task_ids
    assert resumo.trigger_rule == "none_failed"
    for t in ("carga_ano.carregar_bronze", "remover_da_bronze"):
        assert dag.get_task(t).trigger_rule == "none_failed", t
    assert not _dbt_task_ids(dag), "o dbt fica na dbt_brasil"


def test_dbt_decide_antes_do_dbt():
    for dag_id in DBT_PAISES:
        dag = _dagbag().dags[dag_id]
        assert _sem_agenda(dag), f"{dag_id} só roda disparada (etl do país ou à mão)"
        assert dag.params["forcar_dbt"] is False
        decidir = dag.get_task("decidir_dbt")
        assert decidir.ignore_downstream_trigger_rules is True
        assert decidir.upstream_task_ids == set()
        roots_seed = [t for t in decidir.downstream_task_ids if _layer_of(t) == "seed"]
        assert roots_seed, f"{dag_id}: decidir_dbt precisa vir antes do grupo seed"
        # docs do dbt no fim: depois do gold, sem esperar, e pulada junto quando decidir_dbt pula
        docs = dag.get_task("gerar_docs")
        assert docs.trigger_dag_id == "process_dbt_docs_atlas" and docs.wait_for_completion is False
        assert docs.upstream_task_ids and all(_layer_of(u) == "gold" for u in docs.upstream_task_ids)
        assert docs.trigger_rule == "all_success"
    assert "process_dbt_docs_atlas" in _dagbag().dags


def test_etl_brasil_encadeia_as_etapas():
    dag = _dagbag().dags["etl_brasil"]
    assert dag.catchup is False and dag.max_active_runs == 1
    assert dag.params["forcar_dbt"] is False and dag.params["forcar_treino"] is False
    ordem = ["ingestao_sinan", "modelagem_dbt", "decidir_treino", "treino_previsao"]
    assert set(dag.task_ids) == set(ordem)
    for antes, depois in zip(ordem, ordem[1:], strict=False):
        assert dag.get_task(depois).upstream_task_ids == {antes}, (antes, depois)
    alvos = {
        "ingestao_sinan": "ingestao_sinan_brasil",
        "modelagem_dbt": "dbt_brasil",
        "treino_previsao": "atlas_dengue_forecast_br",
    }
    for task_id, dag_id in alvos.items():
        t = dag.get_task(task_id)
        assert type(t).__name__ == "TriggerDagRunOperator", task_id
        assert t.trigger_dag_id == dag_id and dag_id in _dagbag().dags, task_id
        assert t.wait_for_completion is True and t.deferrable is True, task_id
        assert list(t.failed_states) == ["failed"] and list(t.allowed_states) == ["success"], task_id
    assert dag.get_task("ingestao_sinan").conf == {}  # verifica uma vez; sem dados novos, pula
    assert dag.get_task("treino_previsao").conf == {"fonte": ""}  # base inteira, nunca a amostra
    assert "forcar_dbt" in str(dag.get_task("modelagem_dbt").conf["forcar_dbt"])
    assert dag.get_task("decidir_treino").ignore_downstream_trigger_rules is True


def _ler_dag(arquivo: str, ambiente: str):
    """Lê uma DAG isolada com ATLAS_ENV definido (o agendamento depende do ambiente)."""
    import importlib.util

    anterior = os.environ.get("ATLAS_ENV")
    os.environ["ATLAS_ENV"] = ambiente
    try:
        spec = importlib.util.spec_from_file_location(f"_dag_{ambiente}", os.path.join(DAGS_FOLDER, arquivo))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod.dag
    finally:
        if anterior is None:
            os.environ.pop("ATLAS_ENV", None)
        else:
            os.environ["ATLAS_ENV"] = anterior


def test_exportacao_dataset_pelo_ambiente():
    import importlib.util

    def dataset(amb, override=None):
        anterior = {k: os.environ.get(k) for k in ("ATLAS_ENV", "ATLAS_FORECAST_DATASET")}
        os.environ["ATLAS_ENV"] = amb
        os.environ.pop("ATLAS_FORECAST_DATASET", None)
        if override:
            os.environ["ATLAS_FORECAST_DATASET"] = override
        try:
            caminho = os.path.join(DAGS_FOLDER, "process_forecast_export_atlas.py")
            spec = importlib.util.spec_from_file_location(f"_exp_{amb}", caminho)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod.DATASET
        finally:
            for k, v in anterior.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)

    assert dataset("dev") == "forecast_dev" and dataset("hml") == "forecast_hml"
    assert dataset("prod") == "forecast"
    assert dataset("prod", "forecast_teste") == "forecast_teste"


def test_etl_brasil_agenda_por_ambiente():
    # hml e prod em horários diferentes: dividem a VPS
    for ambiente, cron in (("hml", "0 2 * * *"), ("prod", "0 3 * * *")):
        dag = _ler_dag("etl_brasil.py", ambiente)
        tt = dag.timetable
        assert type(tt).__name__ == "CronTriggerTimetable", (ambiente, tt)
        assert tt._expression == cron, (ambiente, tt._expression)
        assert str(tt._timezone.name) == "America/Sao_Paulo", tt._timezone
    assert _sem_agenda(_ler_dag("etl_brasil.py", "dev")), "em dev a etl_brasil roda só à mão"


def test_so_a_etl_brasil_tem_agenda():
    bag = _dagbag()
    assert "process_etl_atlas" not in bag.dags, "substituída por ingestao_sinan_brasil + dbt_brasil"
    for dag_id in (
        "ingestao_sinan_brasil",
        "dbt_brasil",
        "ingestao_argentina",
        "dbt_argentina",
        "atlas_dengue_forecast_br",
        "process_forecast_export_atlas",
        "process_dbt_docs_atlas",
    ):
        assert _sem_agenda(bag.dags[dag_id]), f"{dag_id} não pode ter agendamento próprio"


def test_docs_dag():
    dag = _dagbag().dags["process_dbt_docs_atlas"]
    assert dag.schedule is None or str(dag.timetable.summary) in ("None", "Never"), "não pode ter agendamento"
    assert dag.task_ids == ["dbt_docs_gcs"]
    task = dag.get_task("dbt_docs_gcs")
    assert type(task).__name__ == "DbtDocsGCSLocalOperator"
    assert task.connection_id == "google_cloud_default"
    assert task.bucket_name == os.environ.get("ATLAS_DBT_DOCS_BUCKET", "ppgcc-bucket")
    assert task.folder_dir == f"dbt_docs/{os.environ.get('ATLAS_ENV', 'dev')}"
    assert task.retries == 0


VENV_ML = "/opt/atlas-ml/bin/python"


def _forecast():
    return _dagbag().dags["atlas_dengue_forecast_br"]


def test_forecast_horizontes_validados():
    sys.path.insert(0, DAGS_FOLDER)
    from atlas_ingest.forecast_modelo import validar_horizontes

    assert validar_horizontes([3, 1, 3]) == [1, 3]
    for invalido in ([5], [0, 1], []):
        try:
            validar_horizontes(invalido)
        except ValueError as exc:
            assert "1 a 4" in str(exc)
        else:
            raise AssertionError(f"horizontes {invalido} aceitos")


def test_forecast_orquestrador():
    dag = _forecast()
    assert _sem_agenda(dag), "não pode ter agendamento"
    assert dag.max_active_runs == 1
    assert dag.dagrun_timeout is not None and dag.dagrun_timeout.total_seconds() == 12 * 3600
    esperado = {
        "configuracao",
        "lista_de_horizontes",
        "iniciar_execucao",
        "pedido_do_treino",
        "treinar_na_nuvem",
        "comparar",
        "algum_resultado",
        "promover",
        "exportar",
    }
    assert set(dag.task_ids) == esperado, dag.task_ids
    # o treino é só no Cloud Run: não há DAGs de modelo nem tarefas de treino no Airflow
    assert not any(t.startswith("modelo_") or t.startswith("horizonte.") for t in dag.task_ids)
    assert not [d for d in _dagbag().dags if d.startswith("atlas_forecast_")]
    # os seis modelos de todos os horizontes num Cloud Run Job, com a espera no triggerer
    treino = dag.get_task("treinar_na_nuvem")
    assert type(treino).__name__ == "CloudRunExecuteJobOperator"
    assert treino.job_name == "atlas-treino-dev-tudo" and treino.region == "us-central1"
    assert treino.deferrable is True and treino.retries == 0
    assert treino.execution_timeout.total_seconds() == 4.5 * 3600
    assert treino.upstream_task_ids == {"pedido_do_treino"}
    assert dag.get_task("pedido_do_treino").upstream_task_ids == {
        "configuracao",
        "lista_de_horizontes",
        "iniciar_execucao",
    }
    # comparação por horizonte (mapeada) depois do treino, mesmo com falha; exportação só com resultado
    from airflow.sdk.definitions.mappedoperator import MappedOperator

    comparar = dag.get_task("comparar")
    assert isinstance(comparar, MappedOperator)
    assert comparar.trigger_rule == "all_done" and comparar.retries == 0
    assert comparar.partial_kwargs.get("max_active_tis_per_dagrun") == 1  # um horizonte por vez
    assert comparar.partial_kwargs.get("python") == VENV_ML  # mapeada: os kwargs ficam no partial
    assert "treinar_na_nuvem" in comparar.upstream_task_ids
    algum = dag.get_task("algum_resultado")
    assert algum.trigger_rule == "all_done" and algum.upstream_task_ids == {"comparar"}
    exportar = dag.get_task("exportar")
    assert (
        exportar.trigger_dag_id == "process_forecast_export_atlas" and exportar.wait_for_completion is False
    )
    assert exportar.trigger_rule == "all_success" and exportar.retries == 0
    # em hml, as versões da execução viram @hml antes da exportação (que publica o alias)
    promover = dag.get_task("promover")
    assert promover.upstream_task_ids == {"algum_resultado"} and promover.python == VENV_ML
    assert exportar.upstream_task_ids == {"promover"}


def test_forecast_argumentos_do_job_de_treino():
    _dagbag()  # põe a pasta das DAGs no sys.path, como o Airflow
    import atlas_dengue_forecast_br as orq

    cfg = {"window": 12, "seed": 42, "fonte": ""}
    inicio = {"data_version": "t@1", "notebook_sha": "abc"}
    args = orq.argumentos_do_treino("manual__x", [1, 3], cfg, inicio, "gs://b/forecast/notebooks/hml")
    assert args == [
        "treinar-todos",
        "--pipeline-run",
        "manual__x",
        "--horizontes",
        "1,3",
        "--janela",
        "12",
        "--semente",
        "42",
        "--data-version",
        "t@1",
        "--notebook-sha",
        "abc",
        "--saida-gcs",
        "gs://b/forecast/notebooks/hml",
    ]
    com_fonte = orq.argumentos_do_treino("p", [1], {**cfg, "fonte": "p.d.t"}, inicio, "gs://b/x")
    assert com_fonte[-2:] == ["--fonte", "p.d.t"]


def test_forecast_sem_treino_dentro_do_airflow():
    inicio = _forecast().get_task("iniciar_execucao")
    assert inicio.python == VENV_ML
    with open(os.path.join(DAGS_FOLDER, "atlas_ingest", "forecast_modelo.py"), encoding="utf-8") as f:
        modulo = f.read()
    assert "run_model_notebook" not in modulo and "criar_dag_modelo" not in modulo
    assert not [n for n in os.listdir(DAGS_FOLDER) if n.startswith("atlas_forecast_")]
    with open(os.path.join(DAGS_FOLDER, "atlas_dengue_forecast_br.py"), encoding="utf-8") as f:
        fonte = f.read()
    assert "run_model_notebook" not in fonte and "run_step" not in fonte


def test_forecast_parametros_e_ambiente():
    dag = _forecast()
    assert dag.params["window"] == 12 and dag.params["seed"] == 42
    assert dag.params["horizons"] == [1, 2, 3, 4]
    assert "horizon" not in dag.params  # substituído por horizons
    # o disparo da etl_brasil com fonte "" chega como None: precisa ser aceito (gold inteira)
    fonte = dag.params.get_param("fonte")
    assert fonte.resolve(None) is None and fonte.resolve("") == ""
    # tudo em Python, sem scripts de shell
    for t in dag.tasks:
        assert type(t).__name__ != "BashOperator", t.task_id


def test_exportacao_das_previsoes():
    from airflow.sdk.definitions.mappedoperator import MappedOperator

    dag = _dagbag().dags["process_forecast_export_atlas"]
    assert dag.schedule is None or str(dag.timetable.summary) in ("None", "Never"), "não pode ter agendamento"
    assert dag.max_active_runs == 1
    assert set(dag.task_ids) == {
        "configuracao",
        "listar_versoes",
        "entradas",
        "montar",
        "consolidar",
        "publicar_figuras",
        "carregar_bigquery",
        "atualizar_visoes",
    }
    for t in dag.tasks:
        assert type(t).__name__ != "BashOperator", t.task_id  # DAG em Python, sem scripts de shell
    assert isinstance(dag.get_task("montar"), MappedOperator)  # um por modelo e horizonte
    assert (
        dag.get_task("listar_versoes").python == "/opt/atlas-ml/bin/python"
    )  # MLflow só no venv do atlas_ml
    # a visão vigente só muda na última tarefa, depois da carga e das figuras
    assert dag.get_task("carregar_bigquery").upstream_task_ids >= {"consolidar", "publicar_figuras"}
    assert "carregar_bigquery" in dag.get_task("atualizar_visoes").upstream_task_ids
    assert dag.get_task("atualizar_visoes").downstream_task_ids == set()
    treino = dag.dag_id == "process_forecast_export_atlas" and _forecast().get_task("exportar")
    assert treino.trigger_dag_id == dag.dag_id  # a DAG de treino dispara esta


def test_projeto_dbt_ignorado():
    bag = _dagbag()
    assert not any("utfpr_dengue" in path for path in bag.file_last_changed), "o DagBag varreu o projeto dbt"
    assert all("utfpr_dengue" not in (dag.fileloc or "") for dag in bag.dags.values())


if __name__ == "__main__":
    failures = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"ok   {name}")
            except Exception as exc:  # noqa: BLE001
                failures += 1
                print(f"FAIL {name}: {exc}")
    sys.exit(1 if failures else 0)
