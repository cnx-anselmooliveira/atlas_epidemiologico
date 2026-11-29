"""Envio de arquivos ao Cloud Storage com a credencial padrão do ambiente (ADC).

Usado pelo treino no Cloud Run para guardar os notebooks executados de cada execução num caminho
previsível (`gs://<bucket>/<prefixo>/<execução>/h<horizonte>/<modelo>.ipynb`), além da cópia que já
vai como artefato da run no MLflow. Usa a API JSON do Storage pelo `google-auth` (que já vem com o
cliente do BigQuery), sem depender do `google-cloud-storage`.
"""

from __future__ import annotations

import mimetypes
import re
import urllib.parse
from pathlib import Path
from typing import Any

_GS = re.compile(r"^gs://(?P<bucket>[a-z0-9][a-z0-9._-]*)(?:/(?P<prefixo>.*))?$")
_UPLOAD = "https://storage.googleapis.com/upload/storage/v1/b/{bucket}/o?uploadType=media&name={nome}"


def parse_gs(uri: str) -> tuple[str, str]:
    """`gs://bucket/a/b` → ("bucket", "a/b"). Falha com mensagem clara se não for um URI gs://."""
    m = _GS.match(uri.strip())
    if not m:
        raise ValueError(f"URI do Cloud Storage inválido: {uri!r} (esperado gs://<bucket>/<prefixo>)")
    return m["bucket"], (m["prefixo"] or "").strip("/")


def join_gs(base: str, *partes: str) -> str:
    """Junta partes a um URI gs:// sem barras duplicadas."""
    bucket, prefixo = parse_gs(base)
    caminho = "/".join(p.strip("/") for p in (prefixo, *partes) if p and p.strip("/"))
    return f"gs://{bucket}/{caminho}"


def _sessao() -> Any:
    import google.auth
    from google.auth.transport.requests import AuthorizedSession

    credenciais, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/devstorage.read_write"])
    return AuthorizedSession(credenciais)


def upload(local: str | Path, destino: str, sessao: Any = None) -> str:
    """Envia o arquivo `local` para o URI `destino` (gs://bucket/objeto) e devolve o URI."""
    bucket, nome = parse_gs(destino)
    if not nome:
        raise ValueError(f"Destino sem nome de objeto: {destino!r}")
    tipo = mimetypes.guess_type(str(local))[0] or "application/octet-stream"
    url = _UPLOAD.format(bucket=bucket, nome=urllib.parse.quote(nome, safe=""))
    with open(local, "rb") as f:
        resp = (sessao or _sessao()).post(url, data=f, headers={"Content-Type": tipo}, timeout=300)
    if resp.status_code >= 300:
        raise RuntimeError(
            f"Falha ao enviar {local} para {destino}: HTTP {resp.status_code} {resp.text[:500]}"
        )
    return destino
