"""infra/mlflow/usuario_treino.py: usuário do treino na nuvem e permissões, contra um MLflow falso."""

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "infra" / "mlflow" / "usuario_treino.py"
SENHA = "s3nha-longa-de-teste-123"


def modulo():
    spec = importlib.util.spec_from_file_location("usuario_treino", SCRIPT)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class MLflowFalso:
    """Só as rotas de autenticação e busca que o script usa, com estado em memória."""

    def __init__(self, modelos):
        self.usuarios = {}
        self.permissoes = {}  # (tipo, recurso, usuário) -> permissão
        self.modelos = list(modelos)
        self.escritas = []
        self.tem_experimento = True
        self.padrao = "READ"  # permissão padrão do servidor, sem concessão explícita

    def __call__(self, metodo, caminho, corpo=None):
        corpo = dict(corpo or {})
        if metodo != "GET":
            self.escritas.append((metodo, caminho))
        if caminho.endswith("/users/get"):
            u = corpo["username"]
            return (
                (200, {"user": {"username": u}}) if u in self.usuarios else (404, {"error_code": "NOT_FOUND"})
            )
        if caminho.endswith("/users/create"):
            self.usuarios[corpo["username"]] = corpo["password"]
            return 200, {}
        if caminho.endswith("/users/update-password"):
            self.usuarios[corpo["username"]] = corpo["password"]
            return 200, {}
        if caminho.endswith("/experiments/get-by-name"):
            if not self.tem_experimento:
                return 404, {"error_code": "RESOURCE_DOES_NOT_EXIST"}
            return 200, {"experiment": {"experiment_id": "7", "name": corpo["experiment_name"]}}
        if caminho.endswith("/experiments/create"):
            self.tem_experimento = True
            return 200, {"experiment_id": "7"}
        if caminho.endswith("/registered-models/search"):
            return 200, {"registered_models": [{"name": n} for n in self.modelos]}
        base = "/api/3.0/mlflow/users/permissions/"
        if caminho.startswith(base):
            # MLflow 3.18+: uma API para todos os recursos; o get devolve a permissão efetiva
            assert corpo["resource_type"] in ("experiment", "registered_model")
            k = (corpo["resource_type"], corpo["resource_id"], corpo["username"])
            acao = caminho.removeprefix(base)
            if acao == "get":
                return 200, {"permission": self.permissoes.get(k, self.padrao)}
            if acao == "grant":
                if k in self.permissoes:
                    return 400, {"error_code": "RESOURCE_ALREADY_EXISTS"}
                self.permissoes[k] = corpo["permission"]
                return 200, {}
            if acao == "revoke":
                self.permissoes.pop(k)
                return 200, {}
        raise AssertionError(f"rota inesperada {metodo} {caminho}")


MODELOS = [
    "atlas-br-svr-h1_hml",
    "atlas-br-lstm-h4_hml",
    "atlas-br-catboost-h1",
    "atlas-br-svr-h1_dev",
    "outro",
]


def test_cria_o_usuario_com_edit_no_experimento_e_nos_modelos_do_ambiente():
    falso, saidas = MLflowFalso(MODELOS), []
    resumo = modulo().aplicar(falso, "hml", SENHA, saidas.append)
    assert falso.usuarios == {"treino-cloudrun-hml": SENHA}
    assert falso.permissoes == {
        ("experiment", "7", "treino-cloudrun-hml"): "EDIT",
        ("registered_model", "atlas-br-svr-h1_hml", "treino-cloudrun-hml"): "EDIT",
        ("registered_model", "atlas-br-lstm-h4_hml", "treino-cloudrun-hml"): "EDIT",
    }
    assert resumo["estado"] == "criado" and set(resumo["modelos"]) == {
        "atlas-br-svr-h1_hml",
        "atlas-br-lstm-h4_hml",
    }
    assert all(SENHA not in s for s in saidas) and SENHA not in str(resumo)


def test_segunda_execucao_nao_muda_permissoes():
    falso = MLflowFalso(MODELOS)
    m = modulo()
    m.aplicar(falso, "hml", SENHA, lambda _: None)
    falso.escritas.clear()
    resumo = m.aplicar(falso, "hml", SENHA, lambda _: None)
    # só a senha é regravada (vem da variável); nenhuma permissão é criada ou alterada
    assert [c for _, c in falso.escritas] == ["/api/2.0/mlflow/users/update-password"]
    assert resumo["experimento"] == "já tinha" and set(resumo["modelos"].values()) == {"já tinha"}


def test_permissao_menor_sobe_para_edit():
    falso = MLflowFalso(MODELOS)
    falso.permissoes[("registered_model", "atlas-br-svr-h1_hml", "treino-cloudrun-hml")] = "READ"
    resumo = modulo().aplicar(falso, "hml", SENHA, lambda _: None)
    assert resumo["modelos"]["atlas-br-svr-h1_hml"] == "READ -> EDIT"


def test_modelos_de_prod_sao_os_sem_sufixo():
    m = modulo()
    assert m.modelo_do_ambiente("atlas-br-svr-h1", "prod")
    assert not m.modelo_do_ambiente("atlas-br-svr-h1_hml", "prod")
    assert not m.modelo_do_ambiente("atlas-br-svr-h1", "hml")
    assert not m.modelo_do_ambiente("atlas-example", "prod")


def test_entradas_invalidas_falham_antes_de_escrever():
    falso, m = MLflowFalso(MODELOS), modulo()
    with pytest.raises(ValueError, match="ambiente"):
        m.aplicar(falso, "qa", SENHA, lambda _: None)
    with pytest.raises(ValueError, match="16 caracteres"):
        m.aplicar(falso, "hml", "curta", lambda _: None)
    assert falso.escritas == []


def test_main_exige_as_variaveis_sem_imprimir_a_senha(monkeypatch, capsys):
    m = modulo()
    for v in ("MLFLOW_TRACKING_URI", "MLFLOW_ADMIN_USERNAME", "MLFLOW_ADMIN_PASSWORD", "TREINO_SENHA"):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setenv("TREINO_SENHA", SENHA)
    assert m.main(["x", "hml"]) == 2
    err = capsys.readouterr().err
    assert "MLFLOW_TRACKING_URI" in err and SENHA not in err


def test_mlflow_novo_cria_o_experimento_e_da_edit():
    falso = MLflowFalso([])
    falso.tem_experimento = False
    saidas = []
    modulo().aplicar(falso, "prod", SENHA, saidas.append)
    assert ("POST", "/api/2.0/mlflow/experiments/create") in falso.escritas
    assert falso.permissoes[("experiment", "7", "treino-cloudrun-prod")] == "EDIT"
    assert any("criado" in s for s in saidas)
