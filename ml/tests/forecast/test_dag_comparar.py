"""Tarefa de comparação do orquestrador (`atlas_dengue_forecast_br`), que roda no venv do atlas_ml.

O treino roda no Cloud Run (`atlas-ml treinar-todos`, testado em test_treinar_todos.py).

O Airflow copia o corpo de cada `@task.external_python` para o venv do atlas_ml, então o corpo é
autocontido. Aqui as funções são extraídas do arquivo da DAG (sem importar o Airflow) e executadas
com MLflow em arquivo, para testar o que de fato roda lá.
"""

import ast
from pathlib import Path

import mlflow
import pytest

from atlas_ml.config import load_settings
from atlas_ml.tracking import atlas_run

DAGS = Path(__file__).resolve().parents[3] / "airflow" / "dags"
ORQUESTRADOR = DAGS / "atlas_dengue_forecast_br.py"
EXPERIMENTO = "dengue-forecast-br"


def tarefa(nome, arquivo=ORQUESTRADOR):
    """A função de uma tarefa da DAG sem o decorador (como o Airflow a copia para o venv)."""
    DAG = arquivo
    modulo = ast.parse(DAG.read_text(encoding="utf-8"))
    no = next(n for n in modulo.body if isinstance(n, ast.FunctionDef) and n.name == nome)
    no.decorator_list = []
    espaco = {}
    exec(compile(ast.Module(body=[no], type_ignores=[]), str(DAG), "exec"), espaco)  # noqa: S102
    return espaco[nome]


def run_de_modelo(modelo, horizonte, execucao, nrmse, versao="gold@2026-11-20", status="FINISHED"):
    with atlas_run(
        load_settings(),
        EXPERIMENTO,
        data_version=versao,
        run_name=modelo,
        extra_tags={
            "atlas.pipeline_run": execucao,
            "atlas.horizon": str(horizonte),
            "atlas.forecast_model": modelo,
            "atlas.model_family": "x",
        },
    ) as run:
        if nrmse is not None:
            mlflow.log_metrics({"test_nrmse_mean": nrmse, "test_mae_mean": nrmse * 10})
        if status == "FAILED":
            mlflow.end_run(status="FAILED")
    return run.info.run_id


def test_comparar_junta_as_runs_do_horizonte_e_lista_os_ausentes(tracking_uri):
    run_de_modelo("catboost", 2, "exec1", 0.10)
    run_de_modelo("svr", 2, "exec1", 0.20)
    run_de_modelo("lstm", 2, "exec1", 0.05, status="FAILED")  # falhou: conta como ausente
    run_de_modelo("catboost", 3, "exec1", 0.01)  # outro horizonte: fora
    run_de_modelo("catboost", 2, "exec2", 0.02)  # outra execução: fora

    run_id = tarefa("comparar")(2, "exec1")

    run = mlflow.get_run(run_id)
    tags = run.data.tags
    assert tags["atlas.model_family"] == "compare" and tags["atlas.horizon"] == "2"
    assert tags["atlas.pipeline_run"] == "exec1" and tags["atlas.best_model"] == "catboost"
    assert set(tags["atlas.missing_models"].split(",")) == {"baseline_bayes", "lstm", "chronos", "ensemble"}
    assert tags["atlas.data_version"] == "gold@2026-11-20"
    assert run.data.metrics == {"catboost.test_nrmse_mean": 0.10, "svr.test_nrmse_mean": 0.20}
    assert run.data.params == {"models_ok": "2", "models_missing": "4"}
    import pandas as pd

    tabela = pd.read_csv(mlflow.artifacts.download_artifacts(f"runs:/{run_id}/comparison.csv"))
    assert list(tabela["model"][:2]) == ["catboost", "svr"] and len(tabela) == 6


def test_comparar_sem_nenhuma_run_da_execucao_falha(tracking_uri):
    run_de_modelo("catboost", 1, "exec1", 0.1)
    with pytest.raises(ValueError, match="Nenhuma run com atlas.pipeline_run=outra e horizonte 1"):
        tarefa("comparar")(1, "outra")


def test_comparar_respeita_o_experimento_configurado(tracking_uri, monkeypatch):
    monkeypatch.setenv("ATLAS_FORECAST_EXPERIMENT", "sandbox")
    with pytest.raises(ValueError, match="Experimento atlas/sandbox não existe"):
        tarefa("comparar")(1, "exec1")


def _registrar(run_id, nome):
    import contextlib

    from mlflow import MlflowClient

    c = MlflowClient()
    with contextlib.suppress(Exception):  # já existe
        c.create_registered_model(nome)
    return str(c.create_model_version(nome, f"runs:/{run_id}/model", run_id=run_id).version)


@pytest.mark.parametrize("ambiente", ["hml", "prod"])
def test_promover_move_o_alias_do_ambiente_para_as_versoes_da_execucao(tracking_uri, monkeypatch, ambiente):
    from mlflow import MlflowClient

    monkeypatch.setenv("ATLAS_ENV", ambiente)
    r1 = run_de_modelo("catboost", 1, "exec1", 0.1)
    r2 = run_de_modelo("svr", 1, "exec1", 0.2)
    outra = run_de_modelo("svr", 1, "exec0", 0.3)
    _registrar(outra, "atlas-br-svr-h1")
    v1 = _registrar(r1, "atlas-br-catboost-h1")
    v2 = _registrar(r2, "atlas-br-svr-h1")
    out = tarefa("promover")("exec1", ambiente)
    c = MlflowClient()
    assert out == {"promovidas": 2}
    assert str(c.get_registered_model("atlas-br-catboost-h1").aliases[ambiente]) == v1
    assert str(c.get_registered_model("atlas-br-svr-h1").aliases[ambiente]) == v2
    assert c.get_model_version("atlas-br-svr-h1", v2).tags[f"atlas.{ambiente}_at"]
    # segunda execução da mesma tarefa: nada muda
    assert tarefa("promover")("exec1", ambiente) == {"promovidas": 0}


def test_promover_recusa_versao_treinada_em_outro_ambiente(tracking_uri, monkeypatch):
    monkeypatch.setenv("ATLAS_ENV", "hml")
    _registrar(run_de_modelo("catboost", 1, "exec1", 0.1), "atlas-br-catboost-h1")
    with pytest.raises(ValueError, match="treinada em 'hml', não em 'prod'"):
        tarefa("promover")("exec1", "prod")


def test_promover_nao_faz_nada_em_dev(tracking_uri):
    assert tarefa("promover")("exec1", "dev") == {"promovidas": 0}
