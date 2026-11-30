import datetime as dt

import fakeredis
import pytest
from fastapi.testclient import TestClient

from app.cache import Cache
from app.config import Settings
from app.main import create_app
from app.repository import GoldRepository


class FakeRepo(GoldRepository):
    """Repositório sem BigQuery: aplica filtros/paginação sobre linhas em memória e conta chamadas."""

    def __init__(self, linhas: dict[str, list[dict]]):
        super().__init__(client=None, project="p", dataset="gold", max_bytes_billed=1)
        self.linhas = linhas
        self.consultas = 0
        self.geracoes = {}
        self.falhar = None  # exceção a levantar em consultar/verificar

    def consultar(self, t, filtros, limit, offset):
        self.montar_consulta(t, filtros, limit, offset)  # mesma validação de filtro do real
        if self.falhar:
            raise self.falhar
        self.consultas += 1
        linhas = [
            {c: r.get(c) for c in t.columns}
            for r in self.linhas.get(t.table, [])
            if all(v is None or r.get(k) == v for k, v in filtros.items())
        ]
        linhas.sort(key=lambda r: tuple(r[c] for c in t.order_by))
        return linhas[offset : offset + limit]

    def consultar_geo(self, t):
        if self.falhar:
            raise self.falhar
        self.consultas += 1
        return [dict(r) for r in self.linhas.get(t.table, [])]

    def geracao(self, t):
        if self.falhar:
            raise self.falhar
        return self.geracoes.get(t.table, "g1")

    def verificar(self):
        if self.falhar:
            raise self.falhar


def _semana(uf, inicio, ano, semana, casos):
    return {
        "uf": uf,
        "week_start": inicio,
        "epi_year": ano,
        "epi_week": semana,
        "notified_cases": casos + 1,
        "probable_cases": casos,
        "confirmed_cases": 0,
        "alarm_cases": 0,
        "severe_cases": 0,
        "deaths": 0,
        "population": 1000,
        "incidence": casos / 1000 * 100000,
        "gold_generated_at": dt.datetime(2026, 11, 17, tzinfo=dt.UTC),
        "discarded_cases": 1,
        "inconclusive_cases": 0,
        "investigation_cases": 0,
        "other_cases": 0,
        "date_fallback_cases": 0,
        "place_fallback_cases": 0,
        "population_year": ano,
        "population_origin": "estimativa",
    }


@pytest.fixture
def repo():
    semanas = [
        (dt.date(2023, 12, 31), 2024, 1),
        (dt.date(2024, 1, 7), 2024, 2),
        (dt.date(2025, 1, 5), 2025, 1),
    ]
    ufs = [
        _semana(uf, d, a, s, i * 10 + n)
        for n, uf in enumerate(["SP", "MG"])
        for i, (d, a, s) in enumerate(semanas)
    ]
    brasil = [
        {k: v for k, v in _semana(None, d, a, s, i).items() if k != "uf"}
        for i, (d, a, s) in enumerate(semanas)
    ]
    provincias = [
        _semana_argentina(uf, nome, d, a, s, i * 10 + n)
        for n, (uf, nome) in enumerate([("N", "Misiones"), ("X", "Córdoba")])
        for i, (d, a, s) in enumerate(semanas)
    ]
    so_do_pais = {"uf", "province_name"}
    argentina = [
        {
            **{k: v for k, v in _semana_argentina(None, None, d, a, s, i).items() if k not in so_do_pais},
            "unknown_province_cases": 1,
        }
        for i, (d, a, s) in enumerate(semanas)
    ]
    return FakeRepo(
        {
            "gold_dengue_casos_provaveis_uf_semanal": ufs,
            "gold_dengue_casos_provaveis_brasil_semanal": brasil,
            "gold_dengue_casos_provincia_semanal_argentina": provincias,
            "gold_dengue_casos_argentina_semanal": argentina,
            "silver_geo_provincia_argentina": [
                {"uf": uf, "province_name": nome, "geojson": _quadrado_geojson(oeste)}
                for uf, nome, oeste in [("N", "Misiones", -55.123456), ("X", "Córdoba", -65.0)]
            ],
            "gold_dengue_casos_uf_anual": [
                {
                    "uf": uf,
                    "epi_year": ano,
                    "probable_cases": casos,
                    "deaths": obitos,
                    "incidence": casos / 10,
                }
                for uf, ano, casos, obitos in [
                    ("SP", 2024, 900, 3),
                    ("MG", 2024, 1200, 5),
                    ("SP", 2025, 50, 0),
                ]
            ],
            "gold_dengue_casos_provincia_anual_argentina": [
                {
                    "uf": "N",
                    "province_name": "Misiones",
                    "epi_year": 2024,
                    "confirmed_cases": 70,
                    "incidence": 5.0,
                }
            ],
            "gold_dengue_perfil_casos_brasil": [
                {
                    "epi_year": 2024,
                    "uf": "SP",
                    "sex": sexo,
                    "age_band": "20-49",
                    "probable_cases": n,
                    "deaths": 0,
                }
                for sexo, n in [("F", 500), ("M", 400)]
            ],
            "gold_dengue_perfil_casos_argentina": [
                {
                    "epi_year": 2024,
                    "uf": "N",
                    "sex": None,
                    "age_group_code": cod,
                    "age_band": desc,
                    "confirmed_cases": n,
                }
                for cod, desc, n in [("03", "De 15 a 24 anos", 40), ("04", "De 25 a 34 anos", 30)]
            ],
        }
    )


def _quadrado_geojson(oeste):
    import json

    anel = [[oeste, -27.0], [oeste + 1, -27.0], [oeste + 1, -26.0], [oeste, -26.0], [oeste, -27.0]]
    return json.dumps({"type": "MultiPolygon", "coordinates": [[anel]]})


def _semana_argentina(uf, nome, inicio, ano, semana, casos):
    return {
        "uf": uf,
        "province_name": nome,
        "week_start": inicio,
        "epi_year": ano,
        "epi_week": semana,
        "confirmed_cases": casos,
        "pregnancy_cases": 0,
        "population": 2000,
        "population_year": ano,
        "population_origin": "projecao_indec",
        "incidence": casos / 2000 * 100000,
        "gold_generated_at": dt.datetime(2026, 11, 29, tzinfo=dt.UTC),
    }


@pytest.fixture
def redis_fake():
    return fakeredis.FakeRedis(decode_responses=True)


@pytest.fixture
def settings():
    return Settings(redis_url=None)


@pytest.fixture
def client(repo, redis_fake, settings):
    return TestClient(create_app(repo=repo, cache=Cache(redis_fake), settings=settings))
