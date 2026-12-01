"""Rota /geo/{pais}: GeoJSON das regiões, cache por geração e indisponibilidade do banco."""

from fastapi.testclient import TestClient
from google.api_core import exceptions as google_exceptions

from app.cache import Cache
from app.main import create_app

TABELA = "silver_geo_provincia_argentina"


def test_geojson_no_formato_do_mapa_com_o_codigo_das_series(client):
    r = client.get("/geo/ar")
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/geo+json")
    corpo = r.json()
    assert corpo["type"] == "FeatureCollection"
    assert [f["properties"] for f in corpo["features"]] == [
        {"name": "N", "fullName": "Misiones"},
        {"name": "X", "fullName": "Córdoba"},
    ]
    # cada província da série por região tem exatamente uma feição com o mesmo código
    serie = {x["uf"] for x in client.get("/gold/ar/casos-regiao-semanal").json()}
    assert sorted(f["properties"]["name"] for f in corpo["features"]) == sorted(serie)
    # coordenadas arredondadas (resposta pequena)
    assert corpo["features"][0]["geometry"]["coordinates"][0][0][0] == [-55.123, -27.0]


def test_colecao_com_pontos_e_linhas_vira_so_poligonos():
    import json

    from app.routers.geo import montar_geojson

    anel = [[-60.0, -30.0], [-59.0, -30.0], [-59.0, -29.0], [-60.0, -30.0]]
    colecao = {
        "type": "GeometryCollection",
        "geometries": [
            {"type": "Point", "coordinates": [-58.0, -34.0]},
            {"type": "LineString", "coordinates": [[-58.0, -34.0], [-58.1, -34.1]]},
            {"type": "Polygon", "coordinates": [anel]},
        ],
    }
    corpo = json.loads(
        montar_geojson([{"uf": "B", "n": "Buenos Aires", "geojson": json.dumps(colecao)}], "n")
    )
    assert corpo["features"][0]["geometry"] == {"type": "MultiPolygon", "coordinates": [[anel]]}


def test_primeiro_pedido_grava_e_o_segundo_vem_do_cache(client, repo, redis_fake):
    a = client.get("/geo/ar")
    b = client.get("/geo/ar")
    assert a.content == b.content and repo.consultas == 1
    assert redis_fake.get(f"atlas:geo:{TABELA}:g1") == a.text


def test_geracao_nova_invalida(client, repo, redis_fake):
    client.get("/geo/ar")
    repo.geracoes[TABELA] = "g2"
    redis_fake.delete(f"atlas:gen:{TABELA}")
    client.get("/geo/ar")
    assert repo.consultas == 2


def test_pais_sem_geometria_404_sem_consulta(client, repo):
    for pais in ("py", "br", "AR"):
        r = client.get(f"/geo/{pais}")
        assert r.status_code == 404 and "não disponível" in r.json()["detail"], pais
    assert repo.consultas == 0


def test_banco_fora_sem_cache_503_generico(client, repo):
    repo.falhar = google_exceptions.Forbidden("credencial inválida sa@projeto.iam")
    r = client.get("/geo/ar")
    assert r.status_code == 503
    assert r.json() == {"detail": "dados temporariamente indisponíveis"}
    assert "sa@projeto" not in r.text


def test_banco_fora_com_a_ultima_resposta_guardada(client, repo, redis_fake):
    ok = client.get("/geo/ar")
    redis_fake.delete(f"atlas:gen:{TABELA}")  # a geração guardada expirou
    repo.falhar = google_exceptions.ServiceUnavailable("fora")
    r = client.get("/geo/ar")
    assert r.status_code == 200 and r.content == ok.content


def test_sem_redis_consulta_sempre(repo, settings):
    client = TestClient(create_app(repo=repo, cache=Cache(None), settings=settings))
    assert client.get("/geo/ar").status_code == 200
    client.get("/geo/ar")
    assert repo.consultas == 2
