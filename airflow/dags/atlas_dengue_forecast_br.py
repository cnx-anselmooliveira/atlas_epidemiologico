"""Previsão de dengue por UF (Brasil): treina os seis modelos em 4 horizontes no Cloud Run, compara e exporta.

Sem agendamento: disparada pela etl_brasil (só quando a gold muda) ou à mão. Os treinos rodam fora da
VPS, num Cloud Run Job (`ATLAS_TREINO_JOB`, padrão atlas-treino-<ambiente>-tudo) que executa os
notebooks dos modelos com papermill (`atlas-ml treinar-todos`). Esta DAG fixa as versões, dispara o Job
uma vez, compara os modelos e dispara a exportação para o BigQuery (process_forecast_export_atlas), de
onde o site lê.

    configuracao ─► lista_de_horizontes ─► iniciar_execucao ─► pedido_do_treino ─► treinar_na_nuvem
        ─► comparar por horizonte (all_done) ─► algum_resultado ─► promover ─► exportar

- iniciar_execucao: registra a versão dos notebooks (SHA do git-sync) e a da gold. As duas vão para o
  Job: ele baixa os notebooks desse commit do GitHub, e um notebook que começar depois de a gold mudar
  falha em vez de misturar versões.
- treinar_na_nuvem: CloudRunExecuteJobOperator adiável (a espera fica no triggerer, sem vaga de
  worker). Uma tarefa do Job por horizonte, em paralelo; em cada uma, os seis modelos em sequência, com
  o ensemble por último usando as runs de CatBoost, SVR e LSTM desta execução. Todas as runs levam a
  tag atlas.pipeline_run = run_id desta execução. A falha de um modelo não para os outros, mas faz a
  tarefa terminar com falha (a comparação roda mesmo assim, com o que concluiu).
- Notebooks executados: no MLflow (artefato `notebook/` de cada run) e no bucket, em
  `ATLAS_NOTEBOOKS_GCS/<run_id>/h<horizonte>/<modelo>.ipynb`, com um `resumo.json` por horizonte.
- comparar[h]: junta as runs do horizonte nesta execução (tag atlas.pipeline_run) e registra a run
  `compare`, listando os modelos que faltaram. É código desta DAG, não notebook.
- promover: em hml e em prod, move o alias do ambiente (@hml, @prod) para as versões desta execução
  (a exportação publica o alias); em dev o @dev vem do registro.
- algum_resultado / exportar: a exportação só é disparada se algum horizonte teve modelo comparado;
  sem nenhum, a execução termina com falha.
- Não há treino dentro do Airflow: as DAGs atlas_forecast_<modelo> foram removidas. Um modelo isolado
  se treina executando o Job à mão (airflow/README.md, "Treinar um modelo isolado").

Onde ler o que aconteceu (logs de cada tarefa na UI do Airflow):
- configuracao / lista_de_horizontes: os parâmetros efetivos do disparo (janela, semente, fonte, horizontes);
- iniciar_execucao: ambiente, versão do notebook (SHA do git-sync), versão da gold, MLflow e os notebooks;
- pedido_do_treino: o Job, os argumentos e onde ficam os notebooks executados;
- treinar_na_nuvem: os links da execução e dos logs no Cloud Run (o log de cada modelo fica lá);
- comparar[h]: ranking dos modelos do horizonte por NRMSE, o melhor e os que faltaram.

As tarefas external_python rodam o corpo da função em outro Python (o venv do atlas_ml), então
o log delas é por print(flush=True), que o Airflow captura do subprocesso; nas demais, logging.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta

from airflow.providers.google.cloud.operators.cloud_run import CloudRunExecuteJobOperator
from airflow.providers.standard.operators.trigger_dagrun import TriggerDagRunOperator
from airflow.sdk import DAG, get_current_context, task
from atlas_ingest.forecast_modelo import MODELOS, params_comuns, validar_horizontes

log = logging.getLogger(__name__)

AMBIENTE = os.environ.get("ATLAS_ENV", "dev")
GCP_PROJETO = os.environ.get("GCP_PROJECT", "ppgcc-dengue-project")
# região dos Jobs: a mesma dos dados (datasets do BigQuery em US)
CLOUD_RUN_REGIAO = os.environ.get("CLOUD_RUN_REGION") or "us-central1"
TREINO_JOB = os.environ.get("ATLAS_TREINO_JOB") or f"atlas-treino-{AMBIENTE}-tudo"
NOTEBOOKS_GCS = os.environ.get("ATLAS_NOTEBOOKS_GCS") or f"gs://ppgcc-bucket/forecast/notebooks/{AMBIENTE}"
# por tarefa do Job (um horizonte): os seis modelos em sequência levaram ~70 min em 4 vCPU (28/11/2026)
TEMPO_MAX_TAREFA = timedelta(hours=4)
TEMPO_MAX_TREINO = TEMPO_MAX_TAREFA + timedelta(minutes=30)  # espera do Airflow: o teto do Job e a fila


# ---------------------------------------------------------------------------------------
# 1) Parâmetros e versões da execução
# ---------------------------------------------------------------------------------------
@task(multiple_outputs=True)
def configuracao() -> dict:
    """Janela e semente desta execução (parâmetros do disparo), como números e não como texto."""
    ctx = get_current_context()
    params = ctx["params"]
    cfg = {"window": int(params["window"]), "seed": int(params["seed"]), "fonte": str(params["fonte"] or "")}
    log.info(
        "execução %s (tipo %s): janela=%d semanas de histórico | semente=%d | dados=%s",
        ctx["dag_run"].run_id,
        ctx["dag_run"].run_type,
        cfg["window"],
        cfg["seed"],
        cfg["fonte"] or "gold do ambiente (inteira)",
    )
    if ctx["dag_run"].conf:
        log.info("conf recebida no disparo: %s", dict(ctx["dag_run"].conf))
    return cfg


@task
def lista_de_horizontes() -> list[int]:
    """Horizontes desta execução (parâmetro `horizons`), de 1 a 4 semanas, sem repetição."""
    horizontes = validar_horizontes(get_current_context()["params"]["horizons"])
    log.info(
        "horizontes: %s semana(s) à frente | %d modelos × %d horizonte(s) = %d treinos no Cloud Run",
        horizontes,
        len(MODELOS),
        len(horizontes),
        len(horizontes) * len(MODELOS),
    )
    return horizontes


# Tarefas de ML no venv do atlas_ml (o ambiente do Airflow não tem MLflow, CatBoost nem PyTorch).
# O decorador fica literal em cada função: o Airflow remove esse texto ao copiar a função para o venv.
# Pelo mesmo motivo o corpo é autocontido: nada de constantes ou funções deste arquivo lá dentro.


@task.external_python(python="/opt/atlas-ml/bin/python", expect_airflow=False, multiple_outputs=True)
def iniciar_execucao(pipeline_run, fonte="") -> dict:
    """Versões de partida desta execução: dos notebooks e da gold (passadas ao Job de treino)."""
    import os

    from atlas_ml.forecast.notebook import MODEL_NOTEBOOKS, gold_version, notebook_sha, notebooks_dir

    env = os.environ.get("ATLAS_ENV", "dev")
    sha = notebook_sha()
    versao_gold = gold_version(env, fonte or "")
    print(f"ambiente: {env} | execução (atlas.pipeline_run): {pipeline_run}", flush=True)
    print(
        f"versão do notebook: {sha}"
        + (" (cópia da imagem, não do git-sync)" if sha == "local" else " (commit do clone do git-sync)"),
        flush=True,
    )
    # tabela@última modificação: se a gold mudar no meio, os notebooks falham em vez de misturar dados
    print(f"versão dos dados: {versao_gold}", flush=True)
    print(
        f"MLflow: {os.environ.get('MLFLOW_TRACKING_URI', '-')} | experimento "
        f"atlas/{os.environ.get('ATLAS_FORECAST_EXPERIMENT', 'dengue-forecast-br')}",
        flush=True,
    )
    # Conferir os notebooks agora adianta o erro: sem isso, um notebook faltando só apareceria
    # quando a vaga do pool chegasse para aquele modelo, talvez horas depois.
    raiz = notebooks_dir()
    faltando = []
    for modelo in MODEL_NOTEBOOKS:
        nb = raiz / modelo / f"{modelo}.ipynb"
        if nb.is_file():
            print(f"  notebook {modelo}: {nb} ({nb.stat().st_size / 1024:.0f} KB)", flush=True)
        else:
            faltando.append(modelo)
            print(f"  AVISO notebook {modelo}: não encontrado em {nb}", flush=True)
    if faltando:
        print(
            f"AVISO: os treinos de {', '.join(faltando)} vão falhar (ATLAS_NOTEBOOKS_DIR={raiz})", flush=True
        )
    return {"notebook_sha": sha, "data_version": versao_gold}


def argumentos_do_treino(
    pipeline_run: str, horizontes: list[int], cfg: dict, inicio: dict, saida_gcs: str
) -> list[str]:
    """Argumentos do `atlas-ml treinar-todos` no Job: a mesma execução, parâmetros e versões."""
    args = [
        "treinar-todos",
        "--pipeline-run",
        pipeline_run,
        "--horizontes",
        ",".join(str(int(h)) for h in horizontes),
        "--janela",
        str(int(cfg["window"])),
        "--semente",
        str(int(cfg["seed"])),
        "--data-version",
        inicio["data_version"],
        "--notebook-sha",
        inicio["notebook_sha"],
        "--saida-gcs",
        saida_gcs,
    ]
    if cfg.get("fonte"):
        args += ["--fonte", cfg["fonte"]]
    return args


@task
def pedido_do_treino(cfg: dict, horizontes: list[int], inicio: dict) -> dict:
    """O que o Cloud Run Job recebe: os argumentos e uma tarefa (em paralelo) por horizonte."""
    run_id = get_current_context()["dag_run"].run_id
    args = argumentos_do_treino(run_id, horizontes, cfg, inicio, NOTEBOOKS_GCS)
    overrides = {
        "container_overrides": [{"args": args}],
        "task_count": len(horizontes),
        "timeout": f"{int(TEMPO_MAX_TAREFA.total_seconds())}s",
    }
    log.info(
        "Cloud Run Job %s (projeto %s, região %s): %d tarefa(s), uma por horizonte %s",
        TREINO_JOB,
        GCP_PROJETO,
        CLOUD_RUN_REGIAO,
        len(horizontes),
        list(horizontes),
    )
    log.info("argumentos: %s", " ".join(args))
    log.info("notebooks executados em: %s/<execução>/h<horizonte>/<modelo>.ipynb", NOTEBOOKS_GCS)
    return overrides


# ---------------------------------------------------------------------------------------
# 2) Comparação dos modelos de um horizonte
# ---------------------------------------------------------------------------------------
# um horizonte por vez: cada instância sobe o Python do ML (~0,5 GB) e hml e prod dividem a VPS
@task.external_python(
    python="/opt/atlas-ml/bin/python",
    expect_airflow=False,
    retries=0,
    trigger_rule="all_done",
    max_active_tis_per_dagrun=1,
)
def comparar(horizon, pipeline_run, _depende_de=None):
    """Compara as runs de um horizonte nesta execução e registra a run `compare`.

    Roda mesmo com modelos faltando (aparecem em `atlas.missing_models`). É código da DAG, não
    notebook, e o corpo é autocontido porque roda no venv do atlas_ml como `external_python`.
    """
    import os
    import tempfile
    from pathlib import Path

    import mlflow
    import pandas as pd

    from atlas_ml.config import load_settings
    from atlas_ml.tracking import atlas_run

    modelos = ("baseline_bayes", "catboost", "svr", "lstm", "chronos", "ensemble")
    colunas = ["test_nrmse_mean", "test_mae_mean", "test_rmse_mean", "test_r2_mean", "test_interval_coverage"]
    experimento = os.environ.get("ATLAS_FORECAST_EXPERIMENT", "dengue-forecast-br")
    settings = load_settings()
    mlflow.set_tracking_uri(settings.mlflow_tracking_uri)
    exp = mlflow.get_experiment_by_name(f"atlas/{experimento}")
    if exp is None:
        raise ValueError(f"Experimento atlas/{experimento} não existe.")
    # as runs desta execução neste horizonte (a tag atlas.pipeline_run é o run_id da DAG)
    filtro = f"tags.`atlas.pipeline_run` = '{pipeline_run}' and tags.`atlas.horizon` = '{int(horizon)}'"
    runs = mlflow.search_runs([exp.experiment_id], filter_string=filtro, output_format="list")
    print(f"=== horizonte {horizon}: {len(runs)} run(s) no MLflow para {pipeline_run}", flush=True)
    data_version, linhas = None, []
    for run in runs:
        tags = run.data.tags
        data_version = data_version or tags.get("atlas.data_version")
        nome = tags.get("atlas.forecast_model")
        if not nome or run.info.status != "FINISHED":
            # run de um treino que falhou ou ainda aberto: não entra no ranking
            print(
                f"  ignorada: run {run.info.run_id} ({nome or 'sem modelo'}, status {run.info.status})",
                flush=True,
            )
            continue
        metricas = {c: run.data.metrics.get(c) for c in colunas}
        linhas.append({"model": nome, "run_id": run.info.run_id, **metricas})
    if data_version is None:
        raise ValueError(f"Nenhuma run com atlas.pipeline_run={pipeline_run} e horizonte {horizon}.")
    tabela = pd.DataFrame(linhas, columns=["model", "run_id", *colunas])
    # se um modelo rodou mais de uma vez na mesma execução (retentativa), fica a última
    # (search_runs devolve da mais recente para a mais antiga)
    repetidos = tabela["model"][tabela["model"].duplicated()].unique().tolist()
    if repetidos:
        print(f"  modelos com mais de uma run (retentativa; vale a mais recente): {repetidos}", flush=True)
    # reset_index: sem ele, o índice fica com buracos e o `loc[len(tabela)]` abaixo sobrescreve
    # uma linha existente (um modelo concluído sumia do ranking quando havia retentativa)
    tabela = tabela.drop_duplicates("model", keep="first").reset_index(drop=True)
    for m in [m for m in modelos if m not in set(tabela["model"])]:
        tabela.loc[len(tabela)] = {"model": m, "run_id": None}
    # menor NRMSE médio no teste = melhor
    tabela = tabela.sort_values("test_nrmse_mean", na_position="last").reset_index(drop=True)
    ordenados = tabela.dropna(subset=["test_nrmse_mean"])
    ausentes = tabela.loc[tabela["test_nrmse_mean"].isna(), "model"].tolist()

    # ranking legível no log (a mesma tabela vai como comparison.csv para a run compare)
    exibir = tabela.copy()
    exibir[colunas] = exibir[colunas].apply(pd.to_numeric)  # None → NaN, para aparecer como "-"
    exibir.insert(
        0, "pos", [str(i + 1) if pd.notna(v) else "-" for i, v in enumerate(exibir["test_nrmse_mean"])]
    )
    exibir.columns = [c.replace("test_", "").replace("_mean", "") for c in exibir.columns]
    print(
        f"ranking do horizonte {horizon} (dados {data_version}):\n"
        + exibir.to_string(index=False, na_rep="-", float_format=lambda v: f"{v:.4f}"),
        flush=True,
    )
    if len(ordenados) > 1:
        melhor, segundo = ordenados.iloc[0], ordenados.iloc[1]
        print(
            f"melhor: {melhor['model']} (NRMSE {melhor['test_nrmse_mean']:.4f}), "
            f"{(segundo['test_nrmse_mean'] / melhor['test_nrmse_mean'] - 1) * 100:.1f}% à frente de "
            f"{segundo['model']} ({segundo['test_nrmse_mean']:.4f})",
            flush=True,
        )
    elif len(ordenados) == 1:
        print(f"só um modelo concluiu: {ordenados.iloc[0]['model']}", flush=True)
    if ausentes:
        print(f"AVISO: modelos sem resultado neste horizonte: {', '.join(ausentes)}", flush=True)

    tags = {
        "atlas.pipeline_run": pipeline_run,
        "atlas.model_family": "compare",
        "atlas.horizon": str(int(horizon)),
        "atlas.missing_models": ",".join(ausentes) or "-",
    }
    if len(ordenados):
        tags["atlas.best_model"] = ordenados.iloc[0]["model"]
    with (
        atlas_run(
            settings, experimento, data_version=data_version, run_name="compare", extra_tags=tags
        ) as run,
        tempfile.TemporaryDirectory() as tmp,
    ):
        caminho = Path(tmp) / "comparison.csv"
        tabela.to_csv(caminho, index=False)
        mlflow.log_artifact(str(caminho))
        mlflow.log_metrics(
            {f"{r.model}.test_nrmse_mean": float(r.test_nrmse_mean) for r in ordenados.itertuples()}
        )
        mlflow.log_params({"models_ok": len(ordenados), "models_missing": len(ausentes)})
    print(
        f"run compare registrada: {run.info.run_id} "
        f"({len(ordenados)} modelo(s) ok, {len(ausentes)} faltando)",
        flush=True,
    )
    return run.info.run_id


@task.external_python(python="/opt/atlas-ml/bin/python", expect_airflow=False, retries=1)
def promover(pipeline_run, ambiente, _depende_de=None) -> dict:
    """Move o alias do ambiente (@hml em hml, @prod em prod) para as versões registradas por esta
    execução, que a exportação publica. Em dev o alias @dev já é posto no registro.

    Cada stack tem o próprio MLflow, então em prod a versão nunca passou por @hml naquele servidor: a
    garantia de revisão vem do código (só chega à main o que passou por hml, com PR, CI e tag aprovada).
    A regra aqui é a versão ter sido treinada no próprio ambiente (tag atlas.env da run). Em hml vale a
    função do registry; em prod, a mesma marcação (alias e tags atlas.prod_at/by), sem a exigência de
    @hml. Decisão do usuário em 29/11/2026. Corpo autocontido (roda no venv do atlas_ml)."""
    import os
    from datetime import UTC, datetime

    import mlflow
    from mlflow import MlflowClient

    from atlas_ml.registry import promote

    if ambiente not in ("hml", "prod"):
        print(f"ambiente {ambiente}: sem promoção (dev usa @dev no registro)", flush=True)
        return {"promovidas": 0}
    mlflow.set_tracking_uri(os.environ["MLFLOW_TRACKING_URI"])
    c = MlflowClient()
    experimento = os.environ.get("ATLAS_FORECAST_EXPERIMENT", "dengue-forecast-br")
    exp = c.get_experiment_by_name(f"atlas/{experimento}")
    filtro = f"tags.`atlas.pipeline_run` = '{pipeline_run}' and attributes.status = 'FINISHED'"
    ator = f"orquestrador {pipeline_run}"
    promovidas, mantidas = [], []
    for run in c.search_runs([exp.experiment_id], filtro, max_results=500):
        if not run.data.tags.get("atlas.forecast_model"):
            continue  # run compare: não registra modelo
        treinada_em = run.data.tags.get("atlas.env")
        if treinada_em != ambiente:
            raise ValueError(f"run {run.info.run_id} foi treinada em {treinada_em!r}, não em {ambiente!r}")
        for mv in c.search_model_versions(f"run_id = '{run.info.run_id}'"):
            antes = (c.get_registered_model(mv.name).aliases or {}).get(ambiente)
            if str(antes) == str(mv.version):
                mantidas.append(mv.name)
                continue
            if ambiente == "hml":
                promote(mv.name, mv.version, "hml", actor=ator, client=c)
            else:
                agora = datetime.now(UTC).isoformat(timespec="seconds")
                c.set_registered_model_alias(mv.name, "prod", mv.version)
                c.set_model_version_tag(mv.name, mv.version, "atlas.prod_at", agora)
                c.set_model_version_tag(mv.name, mv.version, "atlas.prod_by", ator)
            promovidas.append(f"{mv.name}: v{antes or '-'} → v{mv.version}")
    for linha in promovidas:
        print(f"@{ambiente} {linha}", flush=True)
    print(
        f"{len(promovidas)} versão(ões) promovida(s) para @{ambiente}; {len(mantidas)} já estavam", flush=True
    )
    return {"promovidas": len(promovidas)}


@task(trigger_rule="all_done", retries=0)
def algum_resultado(compares=None) -> list[str]:
    """Falha se nenhum horizonte teve modelo comparado: aí não há o que exportar."""
    ok = [c for c in (compares or []) if c]
    if not ok:
        raise ValueError("Nenhum horizonte teve modelo concluído: a exportação não será disparada.")
    log.info("%d horizonte(s) com comparação registrada: %s", len(ok), ok)
    return ok


with DAG(
    dag_id="atlas_dengue_forecast_br",
    description="Treina os seis modelos em 4 horizontes no Cloud Run, compara e exporta.",
    doc_md=__doc__,
    schedule=None,  # só por disparo: etl_brasil (quando a gold muda) ou à mão
    start_date=datetime(2026, 1, 1),
    catchup=False,
    max_active_runs=1,
    # o treino espera no triggerer; a comparação roda um horizonte por tarefa
    max_active_tasks=8,
    dagrun_timeout=timedelta(hours=12),
    tags=["atlas", "ml", "forecast"],
    # Todos opcionais: disparar sem configuração usa janela 12, horizontes 1 a 4 e semente 42
    params=params_comuns(),
    default_args={"owner": "atlas", "retries": 1, "retry_delay": timedelta(minutes=2)},
) as dag:
    pipeline_run = "{{ run_id }}"  # vira a tag atlas.pipeline_run de todas as runs desta execução
    cfg = configuracao()
    horizontes = lista_de_horizontes()
    inicio = iniciar_execucao(pipeline_run, cfg["fonte"])
    pedido = pedido_do_treino(cfg, horizontes, inicio)

    # os seis modelos de cada horizonte no Cloud Run Job; a espera fica no triggerer
    treino = CloudRunExecuteJobOperator(
        task_id="treinar_na_nuvem",
        project_id=GCP_PROJETO,
        region=CLOUD_RUN_REGIAO,
        job_name=TREINO_JOB,
        overrides=pedido,
        deferrable=True,
        polling_period_seconds=60,
        timeout_seconds=TEMPO_MAX_TREINO.total_seconds(),
        execution_timeout=TEMPO_MAX_TREINO,
        retries=0,  # repetir é disparar a DAG de novo: o Job treinaria tudo outra vez
    )

    # all_done: compara o que deu certo mesmo se algum modelo falhou no Job
    compares = comparar.partial(pipeline_run=pipeline_run).expand(horizon=horizontes)
    treino >> compares

    exportar = TriggerDagRunOperator(
        task_id="exportar",
        trigger_dag_id="process_forecast_export_atlas",
        wait_for_completion=False,
        retries=0,
    )
    # em hml, as versões desta execução viram @hml antes da exportação (que publica o alias)
    ok = algum_resultado(compares)
    ok >> promover(pipeline_run, AMBIENTE) >> exportar
