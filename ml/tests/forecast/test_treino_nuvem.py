"""Treino de um modelo fora do Airflow (add-cloud-run-training): parâmetros, notebooks por versão e o
comando `atlas-ml treinar-modelo`. Sem rede e sem o grupo `models`."""

import io
import tarfile
import urllib.error
from pathlib import Path

import pytest

from atlas_ml.forecast.notebook import DEFAULT_NOTEBOOKS_DIR, fetch_notebooks, model_notebook_params

SHA = "0123456789abcdef0123456789abcdef01234567"


def _tarball(arquivos: dict[str, str], prefixo: str = f"atlas_epidemiologico-{SHA}/") -> io.BytesIO:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for nome, conteudo in arquivos.items():
            dados = conteudo.encode()
            info = tarfile.TarInfo(prefixo + nome)
            info.size = len(dados)
            tar.addfile(info, io.BytesIO(dados))
    buf.seek(0)
    return buf


class _Baixador:
    def __init__(self, resposta=None, erro=None):
        self.resposta, self.erro, self.urls = resposta, erro, []

    def __call__(self, url):
        self.urls.append(url)
        if self.erro:
            raise self.erro
        return self.resposta


def test_parametros_do_notebook_de_modelo():
    params = model_notebook_params("2", "12", "42", "manual__x", "t@2026-11-20", None)
    assert params == {
        "horizon": 2,
        "window": 12,
        "seed": 42,
        "pipeline_run": "manual__x",
        "data_version_esperada": "t@2026-11-20",
        "fonte": "",
    }


def test_parametros_do_ensemble_levam_as_runs_de_base():
    bases = {"catboost": "r1", "svr": "r2", "lstm": "r3"}
    params = model_notebook_params(1, 12, 42, "p", "v", "proj.ds.amostra", bases)
    assert params["base_runs"] == bases and params["base_runs"] is not bases
    assert params["fonte"] == "proj.ds.amostra"


def test_baixa_e_extrai_so_os_notebooks_da_versao(tmp_path):
    baixar = _Baixador(
        _tarball(
            {
                "ml/notebooks/svr/svr.ipynb": "{}",
                "ml/notebooks/README.md": "leia",
                "ml/src/atlas_ml/__init__.py": "fora",
                "README.md": "fora",
            }
        )
    )
    pasta = fetch_notebooks(SHA, base=tmp_path, repo="dono/repo", download=baixar)
    assert pasta == tmp_path / SHA
    assert baixar.urls == [f"https://codeload.github.com/dono/repo/tar.gz/{SHA}"]
    assert (pasta / "svr" / "svr.ipynb").read_text() == "{}"
    assert (pasta / "README.md").is_file()
    assert not (pasta / "src").exists() and not (pasta / "ml").exists()
    # já extraída: reaproveita sem baixar de novo
    assert (
        fetch_notebooks(SHA, base=tmp_path, repo="dono/repo", download=_Baixador(erro=AssertionError()))
        == pasta
    )


def test_versao_local_usa_a_copia_da_imagem(tmp_path):
    nunca = _Baixador(erro=AssertionError("não pode baixar"))
    assert fetch_notebooks("local", base=tmp_path, download=nunca) == Path(DEFAULT_NOTEBOOKS_DIR)
    assert fetch_notebooks("", base=tmp_path, download=nunca) == Path(DEFAULT_NOTEBOOKS_DIR)


def test_versao_inexistente_falha_antes_de_treinar(tmp_path):
    erro = urllib.error.HTTPError("u", 404, "Not Found", {}, None)
    with pytest.raises(RuntimeError, match=f"{SHA} não encontrada em github.com/dono/repo"):
        fetch_notebooks(SHA, base=tmp_path, repo="dono/repo", download=_Baixador(erro=erro))
    with pytest.raises(RuntimeError, match="Falha ao baixar"):
        fetch_notebooks(SHA, base=tmp_path, download=_Baixador(erro=urllib.error.URLError("sem rede")))
    assert not (tmp_path / SHA / ".completo").exists()


def test_versao_que_nao_e_sha_e_recusada(tmp_path):
    for invalida in ("main", "../etc", "abc", "0123456789ABCDEF0123"):
        with pytest.raises(ValueError, match="Versão dos notebooks inválida"):
            fetch_notebooks(invalida, base=tmp_path, download=_Baixador(erro=AssertionError()))


def test_commit_sem_notebooks_falha(tmp_path):
    baixar = _Baixador(_tarball({"README.md": "x"}))
    with pytest.raises(RuntimeError, match="não tem notebooks"):
        fetch_notebooks(SHA, base=tmp_path, download=baixar)
    assert not (tmp_path / SHA).exists()


def test_caminho_para_fora_da_pasta_e_recusado(tmp_path):
    baixar = _Baixador(_tarball({"ml/notebooks/../../../fora.txt": "x"}))
    with pytest.raises(tarfile.FilterError):
        fetch_notebooks(SHA, base=tmp_path / "cache", download=baixar)
    assert not (tmp_path / "fora.txt").exists()


# --- comando `atlas-ml treinar-modelo` ------------------------------------------------------------


@pytest.fixture
def cli(monkeypatch, tmp_path):
    from typer.testing import CliRunner

    from atlas_ml import cli as modulo
    from atlas_ml.forecast import notebook as nb

    monkeypatch.setenv("MLFLOW_TRACKING_URI", (tmp_path / "mlruns").as_uri())
    monkeypatch.setenv("ATLAS_GIT_SHA", "abc1234")
    monkeypatch.setenv("ATLAS_ENV", "hml")
    monkeypatch.setenv("ATLAS_PIPELINE_DIR", str(tmp_path / "execucoes"))
    # o comando grava estas duas em os.environ: setenv antes registra o estado original para restaurar
    for var in ("ATLAS_NOTEBOOK_SHA", "ATLAS_NOTEBOOKS_DIR"):
        monkeypatch.setenv(var, "")
        monkeypatch.delenv(var)
    chamadas = {}

    def fetch(sha):
        chamadas["sha"] = sha
        return tmp_path / "nbs"

    def run(model, params, out_dir, name, expected_sha=None):
        import os

        chamadas.update(
            model=model,
            params=params,
            out_dir=out_dir,
            name=name,
            expected=expected_sha,
            env_sha=os.environ.get("ATLAS_NOTEBOOK_SHA"),
            env_dir=os.environ.get("ATLAS_NOTEBOOKS_DIR"),
        )
        if chamadas.get("falhar"):
            raise RuntimeError("PapermillExecutionError: célula 7 falhou")
        return {"run_id": "r123", "model_version": "4", "metrics": {"test_nrmse": 0.1}}

    monkeypatch.setattr(nb, "fetch_notebooks", fetch)
    monkeypatch.setattr(nb, "run_model_notebook", run)
    runner = CliRunner()

    def invocar(*args):
        return runner.invoke(modulo.app, ["treinar-modelo", *args])

    invocar.chamadas = chamadas
    return invocar


def test_treinar_modelo_executa_o_notebook_da_versao_e_imprime_o_resultado(cli, tmp_path):
    r = cli(
        "--modelo",
        "svr",
        "--horizonte",
        "1",
        "--pipeline-run",
        "manual__x",
        "--notebook-sha",
        SHA,
        "--data-version",
        "t@1",
    )
    assert r.exit_code == 0, r.output
    c = cli.chamadas
    assert c["sha"] == SHA and c["expected"] == SHA and c["env_sha"] == SHA
    assert c["env_dir"] == str(tmp_path / "nbs")
    assert c["model"] == "svr" and c["name"] == "train-svr-h1"
    assert c["out_dir"] == tmp_path / "execucoes" / "manual__x" / "svr"
    assert c["params"] == model_notebook_params(1, 12, 42, "manual__x", "t@1", "")
    ultima = r.output.strip().splitlines()[-1]
    assert ultima.startswith("ATLAS_RESULT=")
    import json

    assert json.loads(ultima.removeprefix("ATLAS_RESULT=")) == {
        "run_id": "r123",
        "model_version": "4",
        "metrics": {"test_nrmse": 0.1},
    }


def test_treinar_modelo_ensemble_recebe_as_bases(cli):
    bases = '{"catboost": "a", "svr": "b", "lstm": "c"}'
    r = cli("--modelo", "ensemble", "--horizonte", "2", "--pipeline-run", "p", "--base-runs", bases)
    assert r.exit_code == 0, r.output
    assert cli.chamadas["params"]["base_runs"] == {"catboost": "a", "svr": "b", "lstm": "c"}
    assert cli.chamadas["env_sha"] is None  # versão local: sem tag de notebook


def test_treinar_modelo_falha_do_notebook_sai_com_codigo_1(cli):
    cli.chamadas["falhar"] = True
    r = cli("--modelo", "catboost", "--horizonte", "3", "--pipeline-run", "p")
    assert r.exit_code == 1
    assert "FALHOU catboost h3" in r.output and "célula 7" in r.output
    assert "ATLAS_RESULT=" not in r.output


def test_treinar_modelo_recusa_entradas_invalidas_antes_de_tocar_em_nada(cli):
    r = cli("--modelo", "prophet", "--horizonte", "1", "--pipeline-run", "p")
    assert r.exit_code == 1 and "modelo desconhecido 'prophet'" in r.output and "catboost" in r.output
    r = cli("--modelo", "svr", "--horizonte", "5", "--pipeline-run", "p")
    assert r.exit_code == 1 and "horizonte deve ser de 1 a 4" in r.output
    r = cli("--modelo", "ensemble", "--horizonte", "1", "--pipeline-run", "p", "--base-runs", "[1]")
    assert r.exit_code == 1 and "objeto JSON" in r.output
    assert "sha" not in cli.chamadas and "model" not in cli.chamadas
