"""`atlas-ml treinar-todos` (todos os modelos num Cloud Run Job) e o envio ao Cloud Storage."""

import json
from pathlib import Path

import pytest

from atlas_ml.cli import horizontes_da_tarefa
from atlas_ml.forecast import gcs


@pytest.fixture
def todos(monkeypatch, tmp_path):
    from typer.testing import CliRunner

    from atlas_ml import cli as modulo
    from atlas_ml.forecast import notebook as nb

    monkeypatch.setenv("MLFLOW_TRACKING_URI", (tmp_path / "mlruns").as_uri())
    monkeypatch.setenv("ATLAS_GIT_SHA", "abc1234")
    monkeypatch.setenv("ATLAS_ENV", "hml")
    monkeypatch.setenv("ATLAS_PIPELINE_DIR", str(tmp_path / "execucoes"))
    for var in ("ATLAS_NOTEBOOK_SHA", "ATLAS_NOTEBOOKS_DIR", "CLOUD_RUN_TASK_INDEX", "CLOUD_RUN_TASK_COUNT"):
        monkeypatch.setenv(var, "")
        monkeypatch.delenv(var)
    estado = {"treinos": [], "enviados": [], "falhar": set()}

    def run(model, params, out_dir, name, expected_sha=None):
        estado["treinos"].append((model, params["horizon"], params.get("base_runs")))
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / f"{name}.ipynb").write_text("{}", encoding="utf-8")  # o papermill grava mesmo na falha
        if model in estado["falhar"]:
            raise RuntimeError("PapermillExecutionError: célula 9 falhou")
        return {
            "run_id": f"{model}-h{params['horizon']}",
            "model_version": "1",
            "metrics": {"test_nrmse_mean": 0.2},
        }

    def upload(local, destino, sessao=None):
        estado["enviados"].append((destino, Path(local).read_text(encoding="utf-8")))
        return destino

    monkeypatch.setattr(nb, "fetch_notebooks", lambda sha: tmp_path / "nbs")
    monkeypatch.setattr(nb, "run_model_notebook", run)
    monkeypatch.setattr(gcs, "upload", upload)
    runner = CliRunner()

    def invocar(*args, env=None):
        return runner.invoke(modulo.app, ["treinar-todos", *args], env=env)

    invocar.estado = estado
    return invocar


def _resumo(saida):
    ultima = [linha for linha in saida.splitlines() if linha.startswith("ATLAS_RESULT=")][-1]
    return json.loads(ultima.removeprefix("ATLAS_RESULT="))


def test_treina_os_seis_por_horizonte_com_o_ensemble_por_ultimo_e_as_bases_da_execucao(todos):
    r = todos("--pipeline-run", "manual__x", "--horizontes", "2,1", "--saida-gcs", "gs://b/forecast/hml")
    assert r.exit_code == 0, r.output
    treinos = todos.estado["treinos"]
    assert [(m, h) for m, h, _ in treinos[:6]] == [
        ("baseline_bayes", 1),
        ("chronos", 1),
        ("catboost", 1),
        ("svr", 1),
        ("lstm", 1),
        ("ensemble", 1),
    ]
    assert treinos[5][2] == {"catboost": "catboost-h1", "svr": "svr-h1", "lstm": "lstm-h1"}
    assert treinos[11][2] == {"catboost": "catboost-h2", "svr": "svr-h2", "lstm": "lstm-h2"}
    destinos = [d for d, _ in todos.estado["enviados"]]
    assert "gs://b/forecast/hml/manual__x/h1/svr.ipynb" in destinos
    assert "gs://b/forecast/hml/manual__x/h2/resumo.json" in destinos
    resumo = _resumo(r.output)
    assert resumo["pipeline_run"] == "manual__x" and len(resumo["treinos"]) == 12
    assert all(t["status"] == "ok" for t in resumo["treinos"])


def test_falha_de_um_modelo_nao_para_os_outros_e_sai_com_codigo_1(todos):
    todos.estado["falhar"] = {"svr"}
    r = todos("--pipeline-run", "p", "--horizontes", "1", "--saida-gcs", "gs://b/x")
    assert r.exit_code == 1
    assert "FALHOU svr h1" in r.output and "célula 9" in r.output
    # o ensemble roda com as bases que concluíram
    assert todos.estado["treinos"][-1] == ("ensemble", 1, {"catboost": "catboost-h1", "lstm": "lstm-h1"})
    # o notebook que falhou também vai ao bucket (com a célula do erro)
    assert "gs://b/x/p/h1/svr.ipynb" in [d for d, _ in todos.estado["enviados"]]
    status = {t["modelo"]: t["status"] for t in _resumo(r.output)["treinos"]}
    assert status["svr"] == "falhou" and status["ensemble"] == "ok"


def test_ensemble_pulado_sem_nenhuma_base(todos):
    todos.estado["falhar"] = {"catboost", "svr", "lstm"}
    r = todos("--pipeline-run", "p", "--horizontes", "1")
    assert r.exit_code == 1
    assert "ensemble" not in [m for m, _, _ in todos.estado["treinos"]]
    assert {t["modelo"]: t["status"] for t in _resumo(r.output)["treinos"]}["ensemble"] == "pulado"
    assert todos.estado["enviados"] == []  # sem --saida-gcs, nada vai ao bucket


def test_cada_tarefa_do_job_treina_um_horizonte(todos):
    env = {"CLOUD_RUN_TASK_INDEX": "2", "CLOUD_RUN_TASK_COUNT": "4"}
    r = todos("--pipeline-run", "p", "--horizontes", "1,2,3,4", "--modelos", "svr", env=env)
    assert r.exit_code == 0, r.output
    assert todos.estado["treinos"] == [("svr", 3, None)]


def test_entradas_invalidas_falham_antes_de_treinar(todos):
    assert todos("--pipeline-run", "p", "--horizontes", "0,5").exit_code == 1
    r = todos("--pipeline-run", "p", "--modelos", "prophet")
    assert r.exit_code == 1 and "prophet" in r.output
    r = todos("--pipeline-run", "p", "--saida-gcs", "s3://x")
    assert r.exit_code == 1 and "gs://" in r.output
    assert todos.estado["treinos"] == []


def test_horizontes_da_tarefa():
    assert horizontes_da_tarefa([1, 2, 3, 4], None, None) == [1, 2, 3, 4]
    assert horizontes_da_tarefa([1, 2, 3, 4], "0", "1") == [1, 2, 3, 4]
    assert horizontes_da_tarefa([2, 4], "1", "4") == [4]
    assert horizontes_da_tarefa([2, 4], "3", "4") == []


def test_uris_do_cloud_storage():
    assert gcs.parse_gs("gs://ppgcc-bucket/forecast/hml/") == ("ppgcc-bucket", "forecast/hml")
    assert gcs.join_gs("gs://b/a/", "/c/", "d.ipynb") == "gs://b/a/c/d.ipynb"
    assert gcs.join_gs("gs://b", "x") == "gs://b/x"
    with pytest.raises(ValueError, match="gs://"):
        gcs.parse_gs("/tmp/x")


def test_upload_envia_para_a_api_do_storage(tmp_path):
    arq = tmp_path / "svr.ipynb"
    arq.write_text("{}", encoding="utf-8")
    chamadas = []

    class Sessao:
        def post(self, url, data, headers, timeout):
            chamadas.append((url, data.read(), headers))

            class R:
                status_code = 200
                text = ""

            return R()

    assert gcs.upload(arq, "gs://b/forecast/p/h1/svr.ipynb", Sessao()) == "gs://b/forecast/p/h1/svr.ipynb"
    url, corpo, _ = chamadas[0]
    assert url.startswith("https://storage.googleapis.com/upload/storage/v1/b/b/o?uploadType=media")
    assert "name=forecast%2Fp%2Fh1%2Fsvr.ipynb" in url and corpo == b"{}"
