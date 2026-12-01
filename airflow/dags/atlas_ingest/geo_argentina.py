"""Geometria das províncias da Argentina: IGN (dados abertos) → silver[_<amb>].silver_geo_provincia_argentina.

Carga única por ambiente (as fronteiras não mudam com os dados de vigilância), refeita à mão:

    ATLAS_ENV=dev python -m atlas_ingest.geo_argentina                 # baixa do WFS do IGN
    ATLAS_ENV=dev python -m atlas_ingest.geo_argentina --arquivo x.json  # GeoJSON já baixado

- Fonte: camada "Provincias" (ign:provincia) do Instituto Geográfico Nacional, pelo WFS, em GeoJSON
  (WGS84). São 24 feições com o código INDEC em `in1`, o mesmo de seed_provincia_argentina.
- Recorte: só a parte continental sul-americana. A feição da Tierra del Fuego traz também a Antártida
  e as ilhas do Atlântico Sul (Malvinas, Georgias, Sandwich), que estourariam o enquadramento do mapa;
  esses polígonos saem pela caixa de cada um.
- Redução: o shape original passa de 80 MB. As coordenadas são arredondadas a 4 casas (~11 m) antes da
  carga, e o BigQuery simplifica (ST_SIMPLIFY, tolerância em metros) para a resposta da API ficar em
  dezenas de KB.
- Tabela: uf (ISO 3166-2:AR sem prefixo, como na gold), indec_code, province_name, geom (GEOGRAPHY).

A lógica de recorte e redução é testada sem rede em airflow/tests/test_geo_argentina.py.
"""

from __future__ import annotations

import csv
import json
import logging
from pathlib import Path

from atlas_ingest import ambiente

log = logging.getLogger(__name__)

WFS_URL = (
    "https://wms.ign.gob.ar/geoserver/ign/ows?service=WFS&version=1.0.0&request=GetFeature"
    "&typeName=ign:provincia&outputFormat=application/json"
)
TABELA = "silver_geo_provincia_argentina"
SEED = Path(__file__).resolve().parent.parent / "utfpr_dengue" / "seeds" / "seed_provincia_argentina.csv"
CASAS = 4  # ~11 m: muito abaixo da tolerância da simplificação
TOLERANCIA_M = 1000

# Caixas (oeste, sul, leste, norte) em graus. Um polígono fica se a caixa dele está dentro da
# continental e fora das Malvinas (que ficam dentro da caixa continental).
CONTINENTAL = (-74.0, -56.0, -53.0, -21.0)
MALVINAS = (-62.0, -53.0, -57.0, -50.5)


class GeometriaInvalida(ValueError):
    pass


def provincias_do_seed(caminho: Path = SEED) -> dict[str, dict[str, str]]:
    """Código INDEC → {uf, province_name}, do seed do dbt (a mesma lista da gold)."""
    with caminho.open(encoding="utf-8") as f:
        return {
            linha["indec_code"]: {"uf": linha["uf"], "province_name": linha["province_name"]}
            for linha in csv.DictReader(f)
        }


def _caixa(poligono: list) -> tuple[float, float, float, float]:
    xs = [p[0] for p in poligono[0]]
    ys = [p[1] for p in poligono[0]]
    return min(xs), min(ys), max(xs), max(ys)


def _dentro(caixa: tuple, limite: tuple) -> bool:
    return caixa[0] >= limite[0] and caixa[1] >= limite[1] and caixa[2] <= limite[2] and caixa[3] <= limite[3]


def continental(poligono: list) -> bool:
    """O polígono (lista de anéis) fica na parte continental sul-americana da Argentina."""
    caixa = _caixa(poligono)
    return _dentro(caixa, CONTINENTAL) and not _dentro(caixa, MALVINAS)


def reduzir_anel(anel: list, casas: int = CASAS) -> list | None:
    """Arredonda e tira os pontos repetidos em sequência; anel com menos de 4 pontos some."""
    saida: list[list[float]] = []
    for ponto in anel:
        p = [round(ponto[0], casas), round(ponto[1], casas)]
        if not saida or saida[-1] != p:
            saida.append(p)
    if saida and saida[0] != saida[-1]:
        saida.append(saida[0])
    return saida if len(saida) >= 4 else None


def recortar(geometria: dict) -> dict:
    """MultiPolygon só com os polígonos continentais, reduzidos (o anel externo precisa sobrar)."""
    tipo, coords = geometria["type"], geometria["coordinates"]
    poligonos = [coords] if tipo == "Polygon" else coords
    if tipo not in ("Polygon", "MultiPolygon"):
        raise GeometriaInvalida(f"tipo de geometria inesperado: {tipo}")
    saida = []
    for poligono in poligonos:
        if not continental(poligono):
            continue
        aneis = [reduzir_anel(a) for a in poligono]
        if aneis[0] is None:  # ilhota menor que a precisão
            continue
        saida.append([a for a in aneis if a is not None])
    return {"type": "MultiPolygon", "coordinates": saida}


def preparar(colecao: dict, seed: dict[str, dict[str, str]] | None = None) -> list[dict]:
    """Uma linha por província do seed: uf, indec_code, province_name e o GeoJSON recortado."""
    seed = seed if seed is not None else provincias_do_seed()
    linhas: dict[str, dict] = {}
    for feicao in colecao.get("features", []):
        codigo = str((feicao.get("properties") or {}).get("in1") or "").strip().zfill(2)
        if codigo not in seed:
            log.warning("feição fora do seed, ignorada: in1=%r", codigo)
            continue
        if codigo in linhas:
            raise GeometriaInvalida(f"província repetida na fonte: {codigo}")
        geom = recortar(feicao["geometry"])
        if not geom["coordinates"]:
            raise GeometriaInvalida(f"província {codigo} sem polígono continental")
        linhas[codigo] = {
            "uf": seed[codigo]["uf"],
            "indec_code": codigo,
            "province_name": seed[codigo]["province_name"],
            "geojson": json.dumps(geom, separators=(",", ":")),
        }
        log.info(
            "%s %s: %d polígono(s), %d pontos",
            seed[codigo]["uf"],
            seed[codigo]["province_name"],
            len(geom["coordinates"]),
            sum(len(a) for p in geom["coordinates"] for a in p),
        )
    faltando = sorted(set(seed) - set(linhas))
    if faltando:
        raise GeometriaInvalida(f"províncias do seed sem geometria na fonte: {faltando}")
    return sorted(linhas.values(), key=lambda linha: linha["uf"])


def sql_tabela(projeto: str, dataset: str, staging: str, tolerancia_m: int = TOLERANCIA_M) -> str:
    descricao = (
        "Fronteiras das 24 jurisdições da Argentina (parte continental), do IGN, "
        f"simplificadas ({tolerancia_m} m). Carga: atlas_ingest/geo_argentina.py"
    )
    return f"""
CREATE OR REPLACE TABLE `{projeto}.{dataset}.{TABELA}`
OPTIONS(description="{descricao}")
AS
SELECT
  uf,
  indec_code,
  province_name,
  -- a simplificação reduz ilhotas a pontos e linhas: só as partes poligonais ficam (ST_DUMP dimensão 2)
  (
    SELECT ST_UNION_AGG(parte)
    FROM UNNEST(
      ST_DUMP(ST_SIMPLIFY(ST_GEOGFROMGEOJSON(geojson, make_valid => TRUE), {int(tolerancia_m)}), 2)
    ) AS parte
  ) AS geom,
  'IGN Argentina, capa Provincias (ign:provincia)' AS source_name,
  CURRENT_TIMESTAMP() AS loaded_at
FROM `{staging}`
""".strip()


def carregar(bq, linhas: list[dict], projeto: str, tolerancia_m: int = TOLERANCIA_M) -> dict:
    """Staging com o GeoJSON em texto → tabela com GEOGRAPHY simplificada; devolve as contagens."""
    from google.cloud import bigquery

    dataset = ambiente.dataset("silver")
    staging = f"{projeto}.{dataset}._stg_geo_provincia_argentina"
    bq.query(f'CREATE SCHEMA IF NOT EXISTS `{projeto}.{dataset}` OPTIONS(location="US")').result()
    config = bigquery.LoadJobConfig(
        write_disposition="WRITE_TRUNCATE",
        schema=[
            bigquery.SchemaField("uf", "STRING"),
            bigquery.SchemaField("indec_code", "STRING"),
            bigquery.SchemaField("province_name", "STRING"),
            bigquery.SchemaField("geojson", "STRING"),
        ],
    )
    bq.load_table_from_json(linhas, staging, job_config=config).result()
    try:
        bq.query(sql_tabela(projeto, dataset, staging, tolerancia_m)).result()
    finally:
        bq.query(f"DROP TABLE IF EXISTS `{staging}`").result()
    resumo = next(
        iter(
            bq.query(
                f"SELECT COUNT(*) AS n, COUNT(DISTINCT uf) AS ufs, "
                f"COUNTIF(geom IS NULL OR ST_ISEMPTY(geom) OR ST_DIMENSION(geom) != 2 "
                f"OR ST_GEOMETRYTYPE(geom) NOT IN ('ST_Polygon', 'ST_MultiPolygon')) AS vazias, "
                f"SUM(LENGTH(ST_ASGEOJSON(geom))) AS bytes_geojson, SUM(ST_NUMPOINTS(geom)) AS pontos "
                f"FROM `{projeto}.{dataset}.{TABELA}`"
            ).result()
        )
    )
    obtido = {k: int(resumo[k] or 0) for k in ("n", "ufs", "vazias", "bytes_geojson", "pontos")}
    if obtido["n"] != len(linhas) or obtido["ufs"] != len(linhas) or obtido["vazias"]:
        raise GeometriaInvalida(f"tabela inconsistente depois da carga: {obtido}")
    log.info("%s.%s: %s", dataset, TABELA, obtido)
    return {"tabela": f"{dataset}.{TABELA}", **obtido}


def baixar(session, timeout: int = 1800) -> dict:
    resposta = session.get(WFS_URL, timeout=timeout, headers={"User-Agent": "Mozilla/5.0 (atlas-etl)"})
    resposta.raise_for_status()
    return resposta.json()


def main(argv: list[str] | None = None) -> None:
    import argparse

    from google.cloud import bigquery

    from atlas_ingest import gcp

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--arquivo", help="GeoJSON da camada já baixado (senão baixa do WFS do IGN)")
    parser.add_argument("--tolerancia", type=int, default=TOLERANCIA_M, help="simplificação, em metros")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    log.info(ambiente.descrever())
    if args.arquivo:
        colecao = json.loads(Path(args.arquivo).read_text(encoding="utf-8"))
    else:
        import requests

        colecao = baixar(requests.Session())
    linhas = preparar(colecao)
    print(carregar(bigquery.Client(project=gcp.PROJETO), linhas, gcp.PROJETO, args.tolerancia))


if __name__ == "__main__":
    main()
