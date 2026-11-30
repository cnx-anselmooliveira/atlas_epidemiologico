"""Rotas dos casos de dengue por país: o país inteiro e por região, por semana epidemiológica.

    /gold/{pais}/casos-semanal          ?epi_year=
    /gold/{pais}/casos-regiao-semanal   ?regiao=&epi_year=
    /gold/{pais}/casos-regiao-anual     ?regiao=&epi_year=
    /gold/{pais}/perfil                 ?regiao=&epi_year=

`pais` é o código ISO 3166-1 alfa-2 em minúsculas (br, ar). Um país sem dados publicados recebe
404 antes de qualquer consulta. A região vem na coluna `uf` (UF no Brasil, província ISO 3166-2:AR
sem prefixo na Argentina). As colunas de casos seguem a fonte de cada país: `probable_cases` no
Brasil (SINAN) e `confirmed_cases` na Argentina. As rotas antigas do Brasil
(/gold/casos-provaveis-*) continuam em casos_provaveis.py com a mesma resposta.
"""

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from app.cache import Cache
from app.config import Settings, get_settings
from app.deps import get_cache, get_repo
from app.repository import GoldRepository
from app.routers.casos_provaveis import DEFAULT_LIMIT, MAX_LIMIT
from app.service import consultar_json
from app.tables import PAISES, SeriesPais

router = APIRouter(prefix="/gold", tags=["casos-por-pais"])


def series_do_pais(pais: str) -> SeriesPais:
    series = PAISES.get(pais)
    if series is None:
        raise HTTPException(status_code=404, detail=f"país não disponível: {pais}")
    return series


def _json(corpo: str) -> Response:
    return Response(content=corpo, media_type="application/json")


@router.get("/{pais}/casos-semanal")
def casos_semanal(
    series: SeriesPais = Depends(series_do_pais),
    epi_year: int | None = None,
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    offset: int = Query(0, ge=0),
    repo: GoldRepository = Depends(get_repo),
    cache: Cache = Depends(get_cache),
    settings: Settings = Depends(get_settings),
):
    """O país inteiro por semana epidemiológica, da mais antiga para a mais recente."""
    filtros = {"epi_year": epi_year}
    return _json(consultar_json(series.nacional, filtros, limit, offset, repo, cache, settings))


@router.get("/{pais}/casos-regiao-semanal")
def casos_regiao_semanal(
    series: SeriesPais = Depends(series_do_pais),
    regiao: str | None = None,
    epi_year: int | None = None,
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    offset: int = Query(0, ge=0),
    repo: GoldRepository = Depends(get_repo),
    cache: Cache = Depends(get_cache),
    settings: Settings = Depends(get_settings),
):
    """Região × semana epidemiológica, ordenado por semana e região (código na coluna `uf`)."""
    filtros = {"uf": regiao, "epi_year": epi_year}
    return _json(consultar_json(series.regiao, filtros, limit, offset, repo, cache, settings))


@router.get("/{pais}/casos-regiao-anual")
def casos_regiao_anual(
    series: SeriesPais = Depends(series_do_pais),
    regiao: str | None = None,
    epi_year: int | None = None,
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    offset: int = Query(0, ge=0),
    repo: GoldRepository = Depends(get_repo),
    cache: Cache = Depends(get_cache),
    settings: Settings = Depends(get_settings),
):
    """Região × ano epidemiológico (soma das semanas), com as colunas de gravidade que o país publica."""
    filtros = {"uf": regiao, "epi_year": epi_year}
    return _json(consultar_json(series.anual, filtros, limit, offset, repo, cache, settings))


@router.get("/{pais}/perfil")
def perfil(
    series: SeriesPais = Depends(series_do_pais),
    regiao: str | None = None,
    epi_year: int | None = None,
    limit: int = Query(DEFAULT_LIMIT, ge=1, le=MAX_LIMIT),
    offset: int = Query(0, ge=0),
    repo: GoldRepository = Depends(get_repo),
    cache: Cache = Depends(get_cache),
    settings: Settings = Depends(get_settings),
):
    """Casos do ano por região, faixa etária e sexo (`sex` nulo quando a fonte não publica o sexo)."""
    filtros = {"uf": regiao, "epi_year": epi_year}
    return _json(consultar_json(series.perfil, filtros, limit, offset, repo, cache, settings))
