"""Cria o usuário do MLflow do treino na nuvem e dá a ele escrita na previsão do ambiente.

    MLFLOW_TRACKING_URI=https://mlflow-atlas-hml.contovisual.com.br \
    MLFLOW_ADMIN_USERNAME=admin MLFLOW_ADMIN_PASSWORD=... TREINO_SENHA=... \
    python infra/mlflow/usuario_treino.py hml

- Usuário `treino-cloudrun-<ambiente>`, criado se não existir (a senha vem de TREINO_SENHA e nunca é
  impressa; numa segunda execução, a senha é atualizada para o valor de TREINO_SENHA).
- `EDIT` no experimento `atlas/dengue-forecast-br` (cria runs e artefatos) e nos modelos registrados
  `atlas-br-*` do ambiente (versões novas): em hml os de sufixo `_hml`, em prod os sem sufixo. Um modelo
  que o próprio usuário registrar fica com ele como dono.
- Não é admin: não cria usuários nem muda permissões de outros.

Roda de novo sem efeito colateral: o que já está igual não muda. Só biblioteca padrão, para rodar em
qualquer máquina com acesso ao MLflow (ou dentro do container dele).
"""

from __future__ import annotations

import base64
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from typing import Any

EXPERIMENTO = "atlas/dengue-forecast-br"
PERMISSAO = "EDIT"
AMBIENTES = ("dev", "hml", "prod")

Requisicao = Callable[[str, str, dict | None], tuple[int, dict]]


def usuario_do_ambiente(ambiente: str) -> str:
    return f"treino-cloudrun-{ambiente}"


def modelo_do_ambiente(nome: str, ambiente: str) -> bool:
    """Modelos de previsão do ambiente: `atlas-br-*` com o sufixo dele (prod não tem sufixo)."""
    if not nome.startswith("atlas-br-"):
        return False
    if ambiente == "prod":
        return not any(nome.endswith(f"_{a}") for a in AMBIENTES if a != "prod")
    return nome.endswith(f"_{ambiente}")


def cliente_http(base: str, usuario: str, senha: str) -> Requisicao:
    cabecalhos = {
        "Authorization": "Basic " + base64.b64encode(f"{usuario}:{senha}".encode()).decode(),
        "Content-Type": "application/json",
        "User-Agent": "atlas-usuario-treino",
    }

    def req(metodo: str, caminho: str, corpo: dict | None = None) -> tuple[int, dict]:
        url = base.rstrip("/") + caminho
        dados = None
        if metodo == "GET" and corpo:
            url += "?" + urllib.parse.urlencode(corpo)
        elif corpo is not None:
            dados = json.dumps(corpo).encode()
        pedido = urllib.request.Request(url, data=dados, headers=cabecalhos, method=metodo)
        try:
            with urllib.request.urlopen(pedido, timeout=60) as r:  # noqa: S310 (URL do MLflow configurado)
                texto = r.read().decode() or "{}"
                return r.status, json.loads(texto)
        except urllib.error.HTTPError as e:
            texto = e.read().decode(errors="replace") or "{}"
            try:
                return e.code, json.loads(texto)
            except json.JSONDecodeError:
                return e.code, {"message": texto[:300]}

    return req


def _ok(status: int, corpo: dict, acao: str) -> None:
    if status >= 300:
        raise RuntimeError(
            f"{acao}: HTTP {status} {corpo.get('message') or corpo.get('error_code') or corpo}"
        )


def garantir_usuario(req: Requisicao, usuario: str, senha: str) -> str:
    status, corpo = req("GET", "/api/2.0/mlflow/users/get", {"username": usuario})
    if status == 200:
        st, cp = req(
            "PATCH", "/api/2.0/mlflow/users/update-password", {"username": usuario, "password": senha}
        )
        _ok(st, cp, f"atualizar a senha de {usuario}")
        return "existente (senha atualizada)"
    if status != 404:
        _ok(status, corpo, f"consultar {usuario}")
    st, cp = req("POST", "/api/2.0/mlflow/users/create", {"username": usuario, "password": senha})
    _ok(st, cp, f"criar {usuario}")
    return "criado"


def _garantir_permissao(req: Requisicao, tipo: str, chave: str, valor: str, usuario: str) -> str:
    base = f"/api/2.0/mlflow/{tipo}/permissions"
    status, corpo = req("GET", f"{base}/get", {chave: valor, "username": usuario})
    if status == 200:
        atual = (corpo.get(f"{tipo[:-1].replace('-', '_')}_permission") or {}).get("permission")
        if atual == PERMISSAO:
            return "já tinha"
        st, cp = req("PATCH", f"{base}/update", {chave: valor, "username": usuario, "permission": PERMISSAO})
        _ok(st, cp, f"atualizar a permissão em {valor}")
        return f"{atual} -> {PERMISSAO}"
    st, cp = req("POST", f"{base}/create", {chave: valor, "username": usuario, "permission": PERMISSAO})
    _ok(st, cp, f"dar {PERMISSAO} em {valor}")
    return "concedida"


def modelos_registrados(req: Requisicao) -> list[str]:
    nomes, token = [], None
    while True:
        params: dict[str, Any] = {"max_results": 200}
        if token:
            params["page_token"] = token
        status, corpo = req("GET", "/api/2.0/mlflow/registered-models/search", params)
        _ok(status, corpo, "listar os modelos registrados")
        nomes += [m["name"] for m in corpo.get("registered_models", [])]
        token = corpo.get("next_page_token")
        if not token:
            return nomes


def aplicar(req: Requisicao, ambiente: str, senha: str, saida=print) -> dict:
    """Cria (ou atualiza) o usuário e as permissões. Devolve um resumo, sem a senha."""
    if ambiente not in AMBIENTES:
        raise ValueError(f"ambiente deve ser {', '.join(AMBIENTES)}; recebido {ambiente!r}")
    if len(senha) < 16:
        raise ValueError("a senha do usuário de treino deve ter ao menos 16 caracteres")
    usuario = usuario_do_ambiente(ambiente)
    resumo: dict[str, Any] = {"usuario": usuario, "estado": garantir_usuario(req, usuario, senha)}
    saida(f"usuário {usuario}: {resumo['estado']}")

    status, corpo = req("GET", "/api/2.0/mlflow/experiments/get-by-name", {"experiment_name": EXPERIMENTO})
    if status == 404:
        # MLflow novo (ex.: primeiro deploy de prod): o admin cria o experimento, e o usuário recebe EDIT
        st, cp = req("POST", "/api/2.0/mlflow/experiments/create", {"name": EXPERIMENTO})
        _ok(st, cp, f"criar o experimento {EXPERIMENTO}")
        exp_id = cp["experiment_id"]
        saida(f"experimento {EXPERIMENTO} criado ({exp_id})")
    else:
        _ok(status, corpo, f"achar o experimento {EXPERIMENTO}")
        exp_id = corpo["experiment"]["experiment_id"]
    resumo["experimento"] = _garantir_permissao(req, "experiments", "experiment_id", exp_id, usuario)
    saida(f"experimento {EXPERIMENTO} ({exp_id}): {PERMISSAO} {resumo['experimento']}")

    modelos = sorted(n for n in modelos_registrados(req) if modelo_do_ambiente(n, ambiente))
    resumo["modelos"] = {}
    for nome in modelos:
        resumo["modelos"][nome] = _garantir_permissao(req, "registered-models", "name", nome, usuario)
    novos = sum(1 for v in resumo["modelos"].values() if v != "já tinha")
    saida(f"modelos do ambiente: {len(modelos)} ({novos} com permissão nova ou alterada)")
    return resumo


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    faltam = [
        v
        for v in ("MLFLOW_TRACKING_URI", "MLFLOW_ADMIN_USERNAME", "MLFLOW_ADMIN_PASSWORD", "TREINO_SENHA")
        if not os.environ.get(v)
    ]
    if faltam:
        print(f"faltam as variáveis: {', '.join(faltam)}", file=sys.stderr)
        return 2
    req = cliente_http(
        os.environ["MLFLOW_TRACKING_URI"],
        os.environ["MLFLOW_ADMIN_USERNAME"],
        os.environ["MLFLOW_ADMIN_PASSWORD"],
    )
    try:
        aplicar(req, argv[1], os.environ["TREINO_SENHA"])
    except (RuntimeError, ValueError) as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
