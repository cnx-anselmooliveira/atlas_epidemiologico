"""Gera seeds/seed_populacao_provincia_argentina.csv: população por província argentina e ano, 2010–2040.

Fonte: INDEC, "Proyecciones de población por sexo y grupo de edad 2010-2040 para cada provincia"
(cuadro 2), https://www.indec.gob.ar/ftp/cuadros/poblacion/c2_proyecciones_prov_2010_2040.xls.
Uma folha por jurisdição ("02-CABA", "06-BUENOS AIRES", ...), com blocos de anos; o valor usado é a
linha "Total", coluna "Ambos sexos". O código da folha é o código INDEC; a saída usa o código
ISO 3166-2:AR sem prefixo (o mesmo de seed_provincia_argentina).

Uso (só para atualizar o CSV versionado, que é a fonte da verdade do dbt):
    uv run --no-project --with pandas --with xlrd \
        python airflow/dags/utfpr_dengue/scripts/gerar_seed_populacao_provincia_argentina.py
O script confere que há 24 jurisdições e 31 anos e que a soma bate com o total do país da mesma
planilha; com qualquer divergência termina com erro sem tocar no CSV.
"""

from __future__ import annotations

import csv
import io
import sys
import urllib.request
from pathlib import Path

URL = "https://www.indec.gob.ar/ftp/cuadros/poblacion/c2_proyecciones_prov_2010_2040.xls"
FONTE = "INDEC, Proyecciones de población 2010-2040 por provincia (cuadro 2)"
SEEDS = Path(__file__).resolve().parents[1] / "seeds"


def iso_por_indec() -> dict[str, str]:
    with open(SEEDS / "seed_provincia_argentina.csv", encoding="utf-8", newline="") as f:
        return {linha["indec_code"]: linha["uf"] for linha in csv.DictReader(f)}


def totais_da_folha(df) -> dict[int, int]:
    """Blocos "Edad | <ano> ... | <ano> ..." seguidos de "Total": {ano: ambos os sexos}."""
    anos: dict[int, int] = {}
    cabecalho = None
    for _, linha in df.iterrows():
        rotulo = str(linha.iloc[0]).strip()
        if rotulo == "Edad":
            cabecalho = linha
        elif rotulo == "Total" and cabecalho is not None:
            for col, valor in cabecalho.items():
                try:
                    ano = int(float(valor))
                except (TypeError, ValueError):
                    continue
                if 2000 <= ano <= 2100:
                    anos[ano] = int(float(linha[col]))  # "Ambos sexos" é a 1ª coluna do bloco
            cabecalho = None
    return anos


def main() -> int:
    import pandas as pd

    req = urllib.request.Request(URL, headers={"User-Agent": "atlas-seed"})
    conteudo = urllib.request.urlopen(req, timeout=120).read()  # noqa: S310 (URL fixa do INDEC)
    xl = pd.ExcelFile(io.BytesIO(conteudo))
    iso = iso_por_indec()
    linhas, pais = [], {}
    for folha in xl.sheet_names:
        codigo = folha.split("-", 1)[0].strip()
        if not codigo.isdigit():
            continue
        totais = totais_da_folha(pd.read_excel(xl, sheet_name=folha, header=None))
        if codigo == "01":  # total do país, só para a conferência
            pais = totais
            continue
        if codigo not in iso:
            print(f"erro: folha {folha!r} sem código ISO em seed_provincia_argentina.csv", file=sys.stderr)
            return 1
        linhas += [
            {"uf": iso[codigo], "year": ano, "population": pop, "origin": "projecao", "source": FONTE}
            for ano, pop in sorted(totais.items())
        ]
    provincias = {linha["uf"] for linha in linhas}
    anos = {linha["year"] for linha in linhas}
    if len(provincias) != 24 or len(anos) != 31:
        print(
            f"erro: esperado 24 jurisdições × 31 anos; veio {len(provincias)} × {len(anos)}", file=sys.stderr
        )
        return 1
    for ano in sorted(anos):
        soma = sum(linha["population"] for linha in linhas if linha["year"] == ano)
        if pais and abs(soma - pais.get(ano, soma)) > 24:  # arredondamento por jurisdição
            print(f"erro: {ano}: soma das províncias {soma} ≠ total do país {pais[ano]}", file=sys.stderr)
            return 1
    destino = SEEDS / "seed_populacao_provincia_argentina.csv"
    with open(destino, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["uf", "year", "population", "origin", "source"])
        w.writeheader()
        w.writerows(sorted(linhas, key=lambda x: (x["uf"], x["year"])))
    print(f"{destino.name}: {len(linhas)} linhas ({len(provincias)} jurisdições, {min(anos)}–{max(anos)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
