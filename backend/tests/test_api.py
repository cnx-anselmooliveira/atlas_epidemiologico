import redis
from fastapi.testclient import TestClient
from google.api_core import exceptions as google_exceptions

from app.cache import Cache
from app.main import create_app

CAMPOS = {
    "week_start",
    "epi_year",
    "epi_week",
    "probable_cases",
    "population",
    "incidence",
    "gold_generated_at",
}


def test_uf_filtrada_e_ordenada(client):
    r = client.get("/gold/casos-provaveis-uf-semanal", params={"uf": "SP", "limit": 1000})
    assert r.status_code == 200
    linhas = r.json()
    assert {x["uf"] for x in linhas} == {"SP"}
    assert [x["week_start"] for x in linhas] == ["2023-12-31", "2024-01-07", "2025-01-05"]
    assert CAMPOS | {"uf"} <= set(linhas[0])


def test_ano_para_o_mapa(client):
    linhas = client.get("/gold/casos-provaveis-uf-semanal", params={"epi_year": 2024}).json()
    assert {x["uf"] for x in linhas} == {"SP", "MG"}
    assert {x["epi_year"] for x in linhas} == {2024}
    # ordem: semana, depois UF
    assert [(x["week_start"], x["uf"]) for x in linhas][:2] == [("2023-12-31", "MG"), ("2023-12-31", "SP")]


def test_brasil(client):
    linhas = client.get("/gold/casos-provaveis-brasil-semanal").json()
    assert len(linhas) == 3 and "uf" not in linhas[0]
    assert set(linhas[0]) >= CAMPOS
    assert linhas[0]["gold_generated_at"].startswith("2026-11-17T00:00:00")


QUALIDADE = {
    "discarded_cases",
    "inconclusive_cases",
    "investigation_cases",
    "other_cases",
    "date_fallback_cases",
    "place_fallback_cases",
    "population_year",
}


def test_colunas_de_qualidade(client):
    uf = client.get("/gold/casos-provaveis-uf-semanal", params={"uf": "SP"}).json()[0]
    assert QUALIDADE | {"population_origin"} <= set(uf)
    assert uf["population_origin"] == "estimativa"
    brasil = client.get("/gold/casos-provaveis-brasil-semanal").json()[0]
    assert set(brasil) >= QUALIDADE and "population_origin" not in brasil


def test_filtro_malicioso_devolve_vazio(client):
    r = client.get("/gold/casos-provaveis-uf-semanal", params={"uf": "' OR 1=1 --"})
    assert r.status_code == 200 and r.json() == []


def test_paginacao(client):
    r = client.get("/gold/casos-provaveis-uf-semanal", params={"limit": 2, "offset": 4})
    assert len(r.json()) == 2
    assert client.get("/gold/casos-provaveis-uf-semanal", params={"limit": 5000}).status_code == 422
    assert client.get("/gold/casos-provaveis-uf-semanal", params={"offset": -1}).status_code == 422
    assert client.get("/gold/casos-provaveis-uf-semanal", params={"epi_year": "abc"}).status_code == 422


def test_requisicao_repetida_vem_do_cache(client, repo):
    a = client.get("/gold/casos-provaveis-uf-semanal", params={"uf": "MG"})
    b = client.get("/gold/casos-provaveis-uf-semanal", params={"uf": "MG"})
    assert a.content == b.content
    assert repo.consultas == 1


def test_nova_geracao_invalida_o_cache(client, repo, redis_fake):
    client.get("/gold/casos-provaveis-brasil-semanal")
    # dbt reconstruiu a tabela e a geração guardada expirou
    repo.geracoes["gold_dengue_casos_provaveis_brasil_semanal"] = "g2"
    redis_fake.delete("atlas:gen:gold_dengue_casos_provaveis_brasil_semanal")
    client.get("/gold/casos-provaveis-brasil-semanal")
    assert repo.consultas == 2
    # outra tabela continua no cache
    client.get("/gold/casos-provaveis-uf-semanal")
    client.get("/gold/casos-provaveis-uf-semanal")
    assert repo.consultas == 3


class RedisFora:
    def __getattr__(self, name):
        def falha(*args, **kwargs):
            raise redis.ConnectionError("fora do ar")

        return falha


def test_sem_redis_continua_respondendo(repo, settings):
    client = TestClient(create_app(repo=repo, cache=Cache(RedisFora()), settings=settings))
    r = client.get("/gold/casos-provaveis-uf-semanal", params={"uf": "SP"})
    assert r.status_code == 200 and len(r.json()) == 3
    assert client.get("/health").json() == {"bigquery": "ok", "cache": "indisponivel"}


def test_sem_redis_configurado(repo, settings):
    client = TestClient(create_app(repo=repo, cache=Cache(None), settings=settings))
    client.get("/gold/casos-provaveis-brasil-semanal")
    client.get("/gold/casos-provaveis-brasil-semanal")
    assert repo.consultas == 2
    assert client.get("/health").json()["cache"] == "desligado"


def test_health_ok(client):
    r = client.get("/health")
    assert r.status_code == 200 and r.json() == {"bigquery": "ok", "cache": "ok"}


def test_bigquery_fora(client, repo):
    repo.falhar = google_exceptions.Forbidden("credencial inválida")
    assert client.get("/health").status_code == 503
    r = client.get("/gold/casos-provaveis-brasil-semanal")
    assert r.status_code == 503 and "indisponíveis" in r.json()["detail"]


def test_argentina_por_provincia_e_ano(client):
    r = client.get("/gold/ar/casos-regiao-semanal", params={"regiao": "N", "epi_year": 2024})
    assert r.status_code == 200
    linhas = r.json()
    assert [(x["uf"], x["province_name"], x["epi_year"]) for x in linhas] == [("N", "Misiones", 2024)] * 2
    assert {"confirmed_cases", "population", "incidence", "population_year"} <= set(linhas[0])
    assert "probable_cases" not in linhas[0]  # a Argentina publica confirmados


def test_argentina_inteira_com_casos_sem_provincia(client):
    linhas = client.get("/gold/ar/casos-semanal").json()
    assert len(linhas) == 3 and "uf" not in linhas[0]
    assert linhas[0]["unknown_province_cases"] == 1


def test_pais_indisponivel_404_sem_consulta(client, repo):
    for caminho in ("/gold/py/casos-semanal", "/gold/py/casos-regiao-semanal", "/gold/BR/casos-semanal"):
        r = client.get(caminho)
        assert r.status_code == 404 and "não disponível" in r.json()["detail"], caminho
    assert repo.consultas == 0


def test_rotas_antigas_do_brasil_iguais_as_novas(client):
    pares = [
        ("/gold/casos-provaveis-brasil-semanal", "/gold/br/casos-semanal", {"epi_year": 2024}),
        ("/gold/casos-provaveis-uf-semanal", "/gold/br/casos-regiao-semanal", {"epi_year": 2024}),
    ]
    for antiga, nova, params in pares:
        assert client.get(antiga, params=params).content == client.get(nova, params=params).content
    antiga = client.get("/gold/casos-provaveis-uf-semanal", params={"uf": "SP"}).content
    assert antiga == client.get("/gold/br/casos-regiao-semanal", params={"regiao": "SP"}).content


def test_ranking_anual_de_um_ano(client):
    linhas = client.get("/gold/br/casos-regiao-anual", params={"epi_year": 2024}).json()
    assert [(x["uf"], x["probable_cases"], x["deaths"]) for x in linhas] == [("MG", 1200, 5), ("SP", 900, 3)]
    assert {"case_fatality_pct", "incidence", "population"} <= set(linhas[0])
    ar = client.get("/gold/ar/casos-regiao-anual", params={"regiao": "N"}).json()
    assert ar[0]["province_name"] == "Misiones" and "deaths" not in ar[0]  # a fonte não publica óbitos


def test_perfil_com_e_sem_sexo(client):
    br = client.get("/gold/br/perfil", params={"epi_year": 2024, "regiao": "SP"}).json()
    assert {x["sex"] for x in br} == {"F", "M"} and sum(x["probable_cases"] for x in br) == 900
    ar = client.get("/gold/ar/perfil", params={"epi_year": 2024}).json()
    assert [x["age_group_code"] for x in ar] == ["03", "04"]
    assert {x["sex"] for x in ar} == {None}


def test_anual_e_perfil_de_pais_indisponivel_sem_consulta(client, repo):
    for caminho in ("/gold/py/casos-regiao-anual", "/gold/py/perfil"):
        assert client.get(caminho).status_code == 404, caminho
    assert repo.consultas == 0


def test_anual_e_perfil_no_cache_por_geracao(client, repo, redis_fake):
    for _ in range(2):
        client.get("/gold/br/perfil", params={"epi_year": 2024})
        client.get("/gold/br/casos-regiao-anual", params={"epi_year": 2024})
    assert repo.consultas == 2
    repo.geracoes["gold_dengue_perfil_casos_brasil"] = "g2"
    redis_fake.delete("atlas:gen:gold_dengue_perfil_casos_brasil")
    client.get("/gold/br/perfil", params={"epi_year": 2024})
    assert repo.consultas == 3


def test_so_get(client):
    assert client.post("/gold/casos-provaveis-brasil-semanal").status_code == 405
