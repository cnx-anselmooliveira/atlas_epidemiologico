"""Geometria das províncias da Argentina (sem rede): recorte continental, redução e carga falsa.

    docker run --rm --entrypoint python atlas-epidemiologia-airflow:local \
        /opt/atlas/tests/test_geo_argentina.py

Também é compatível com pytest (funções test_*).
"""

import json
import os
import sys

DAGS_FOLDER = os.environ.get("ATLAS_DAGS_FOLDER", "/opt/airflow/dags")
sys.path.insert(0, DAGS_FOLDER)
os.environ.setdefault("ATLAS_ENV", "hml")

from atlas_ingest import geo_argentina as geo  # noqa: E402


def _quadrado(oeste, sul, lado=1.0):
    return [
        [[oeste, sul], [oeste + lado, sul], [oeste + lado, sul + lado], [oeste, sul + lado], [oeste, sul]]
    ]


def _colecao(seed, extras=None):
    """Uma feição quadrada por província do seed, em lugares diferentes do continente."""
    feicoes = []
    for i, codigo in enumerate(sorted(seed)):
        feicoes.append(
            {
                "properties": {"in1": codigo, "nam": seed[codigo]["province_name"]},
                "geometry": {"type": "MultiPolygon", "coordinates": [_quadrado(-70 + (i % 6) * 2, -50 + i)]},
            }
        )
    for codigo, poligonos in (extras or {}).items():
        alvo = next(f for f in feicoes if f["properties"]["in1"] == codigo)
        alvo["geometry"]["coordinates"].extend(poligonos)
    return {"type": "FeatureCollection", "features": feicoes}


def test_seed_tem_as_24_jurisdicoes():
    seed = geo.provincias_do_seed()
    assert len(seed) == 24 and len({p["uf"] for p in seed.values()}) == 24
    assert seed["54"] == {"uf": "N", "province_name": "Misiones"}
    assert seed["02"]["uf"] == "C" and seed["06"]["uf"] == "B"


def test_recorte_tira_malvinas_antartida_e_ilhas_do_atlantico_sul():
    assert geo.continental(_quadrado(-68.5, -55.0))  # Tierra del Fuego
    assert geo.continental(_quadrado(-64.5, -55.0, 0.5))  # Isla de los Estados
    assert not geo.continental(_quadrado(-60.0, -52.5))  # Malvinas
    assert not geo.continental(_quadrado(-60.0, -75.0))  # Antártida
    assert not geo.continental(_quadrado(-37.5, -54.8))  # Georgias del Sur
    assert not geo.continental(_quadrado(-27.0, -58.0))  # Sandwich del Sur


def test_reducao_arredonda_tira_repetidos_e_aneis_degenerados():
    anel = [[-58.123456, -34.5], [-58.123458, -34.5], [-58.0, -34.5], [-58.0, -34.0], [-58.123456, -34.5]]
    assert geo.reduzir_anel(anel) == [[-58.1235, -34.5], [-58.0, -34.5], [-58.0, -34.0], [-58.1235, -34.5]]
    # ilhota menor que a precisão vira um ponto só e some
    assert geo.reduzir_anel([[-58.00001, -34.0], [-58.00002, -34.0], [-58.00001, -34.00001]]) is None
    geom = geo.recortar({"type": "Polygon", "coordinates": _quadrado(-65, -30)})
    assert geom["type"] == "MultiPolygon" and len(geom["coordinates"]) == 1


def test_preparar_uma_linha_por_provincia_com_o_codigo_da_gold():
    seed = geo.provincias_do_seed()
    fora = [_quadrado(-60.0, -52.5), _quadrado(-60.0, -75.0), _quadrado(-37.5, -54.8)]
    linhas = geo.preparar(_colecao(seed, extras={"94": fora}), seed)
    assert len(linhas) == 24
    assert {linha["uf"] for linha in linhas} == {p["uf"] for p in seed.values()}
    assert [linha["uf"] for linha in linhas] == sorted(linha["uf"] for linha in linhas)
    tdf = next(linha for linha in linhas if linha["indec_code"] == "94")
    assert tdf["uf"] == "V"
    assert len(json.loads(tdf["geojson"])["coordinates"]) == 1  # só o polígono continental


def test_preparar_falha_sem_uma_provincia_ou_com_repetida():
    seed = geo.provincias_do_seed()
    colecao = _colecao(seed)
    sem_uma = {"features": [f for f in colecao["features"] if f["properties"]["in1"] != "54"]}
    for entrada, trecho in ((sem_uma, "sem geometria"), ({"features": colecao["features"] * 2}, "repetida")):
        try:
            geo.preparar(entrada, seed)
        except geo.GeometriaInvalida as exc:
            assert trecho in str(exc), exc
        else:
            raise AssertionError(f"aceitou a entrada inválida ({trecho})")
    # província só com polígonos fora do continente também falha
    so_ilhas = _colecao(seed)
    next(f for f in so_ilhas["features"] if f["properties"]["in1"] == "94")["geometry"]["coordinates"] = [
        _quadrado(-60.0, -52.5)
    ]
    try:
        geo.preparar(so_ilhas, seed)
    except geo.GeometriaInvalida as exc:
        assert "sem polígono continental" in str(exc)
    else:
        raise AssertionError("aceitou província sem polígono continental")


class _Job:
    def __init__(self, linhas=()):
        self._linhas = list(linhas)

    def result(self):
        return self._linhas


class _BqFalso:
    def __init__(self, resumo):
        self.consultas, self.cargas, self.resumo = [], [], resumo

    def query(self, sql):
        self.consultas.append(sql)
        return _Job([self.resumo] if sql.lstrip().startswith("SELECT COUNT") else [])

    def load_table_from_json(self, linhas, destino, job_config=None):
        self.cargas.append((destino, len(linhas)))
        return _Job()


def test_carga_no_dataset_do_ambiente_com_simplificacao_e_staging_removido():
    seed = geo.provincias_do_seed()
    linhas = geo.preparar(_colecao(seed), seed)
    bq = _BqFalso({"n": 24, "ufs": 24, "vazias": 0, "bytes_geojson": 90_000, "pontos": 3000})
    resultado = geo.carregar(bq, linhas, "p", tolerancia_m=800)
    assert resultado["tabela"] == "silver_hml.silver_geo_provincia_argentina" and resultado["n"] == 24
    assert bq.cargas == [("p.silver_hml._stg_geo_provincia_argentina", 24)]
    criar = next(s for s in bq.consultas if "CREATE OR REPLACE TABLE" in s)
    assert "`p.silver_hml.silver_geo_provincia_argentina`" in criar
    assert "ST_SIMPLIFY(ST_GEOGFROMGEOJSON(geojson, make_valid => TRUE), 800), 2)" in criar
    assert "ST_DUMP(" in criar and "ST_UNION_AGG(parte)" in criar  # só as partes poligonais
    resumo = next(s for s in bq.consultas if s.startswith("SELECT COUNT"))
    assert "ST_GEOMETRYTYPE(geom) NOT IN ('ST_Polygon', 'ST_MultiPolygon')" in resumo
    assert any(s.startswith("DROP TABLE IF EXISTS `p.silver_hml._stg_geo") for s in bq.consultas)


def test_carga_inconsistente_falha_e_remove_o_staging():
    seed = geo.provincias_do_seed()
    linhas = geo.preparar(_colecao(seed), seed)
    bq = _BqFalso({"n": 23, "ufs": 23, "vazias": 0, "bytes_geojson": 1, "pontos": 1})
    try:
        geo.carregar(bq, linhas, "p")
    except geo.GeometriaInvalida as exc:
        assert "inconsistente" in str(exc)
    else:
        raise AssertionError("aceitou a tabela com 23 províncias")
    assert any(s.startswith("DROP TABLE IF EXISTS") for s in bq.consultas)


if __name__ == "__main__":
    failures = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"ok   {name}")
            except Exception as exc:  # noqa: BLE001
                failures += 1
                print(f"FAIL {name}: {exc}")
    sys.exit(1 if failures else 0)
