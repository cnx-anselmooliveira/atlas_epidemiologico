"""Semeia o volume de trabalho do Jupyter com os notebooks do repositório (roda antes do servidor).

O usuário trabalha numa cópia, em `/home/atlas/work/notebooks`. A cada início, todo arquivo da imagem que
não existe lá é copiado: os notebooks chegam virgens (o repositório não guarda saídas nem credenciais; quem
roda configura o acesso na hora) e, depois de usados, basta apagá-los para receber uma cópia limpa da versão
da imagem no próximo início. Um arquivo que já existe nunca é sobrescrito, então o trabalho do usuário fica.
A origem é a cópia que a imagem carrega (`/opt/atlas/notebooks`): o Jupyter não tem integração com nada do
projeto, nem com o clone do git-sync.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

IMAGEM = "/opt/atlas/notebooks"
IGNORADOS = {"__pycache__", ".ipynb_checkpoints"}


def semear(destino: str | os.PathLike[str], imagem: str = IMAGEM) -> str:
    """Copia para `destino/notebooks` os arquivos da imagem que faltam. Devolve `imagem` ou `nada`."""
    origem, alvo = Path(imagem), Path(destino) / "notebooks"
    if not (origem.is_dir() and any(origem.iterdir())):
        return "nada"
    copiados = 0
    for arquivo in sorted(origem.rglob("*")):
        relativo = arquivo.relative_to(origem)
        if not arquivo.is_file() or IGNORADOS & set(relativo.parts):
            continue
        novo = alvo / relativo
        if novo.exists():
            continue
        novo.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(arquivo, novo)
        copiados += 1
    return "imagem" if copiados else "nada"


def main() -> int:
    destino = os.environ.get("JUPYTER_ROOT_DIR", "/home/atlas/work")
    origem = semear(destino, os.environ.get("ATLAS_NOTEBOOKS_IMAGE", IMAGEM))
    print(f"semear_notebooks: {destino} <- {origem}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
