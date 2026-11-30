"""Geometria das regiões de um país em GeoJSON, para o mapa do site.

    /geo/{pais}

FeatureCollection no formato do brasil-uf.json do site: `properties.name` é o código da região (o mesmo
da coluna `uf` das séries) e `properties.fullName` é o nome. Hoje só a Argentina (`ar`): o Brasil
continua no arquivo estático do site, então `/geo/br` é 404, como qualquer país sem geometria.

Cache no Redis pela geração da tabela (atlas:geo:{tabela}:{geração}), como as golds. A última resposta
montada também fica guardada sem geração: se o BigQuery cair, ela continua sendo servida; sem ela, a
resposta é o 503 genérico do backend.
"""

from __future__ import annotations

import json
import logging

from fastapi import APIRouter, Depends, HTTPException, Response
from google.api_core import exceptions as google_exceptions

from app.cache import PREFIXO, Cache
from app.config import Settings, get_settings
from app.deps import get_cache, get_repo
from app.repository import GoldRepository
from app.tables import GEO, GoldTable

log = logging.getLogger(__name__)
router = APIRouter(prefix="/geo", tags=["geometria"])

CASAS = 3  # ~110 m: abaixo da simplificação de 1 km feita na carga
TTL_ULTIMA = 30 * 24 * 3600


def _arredondar(coords):
    """Arredonda as coordenadas e tira os pontos que ficaram repetidos em sequência."""
    if coords and isinstance(coords[0], (int, float)):
        return [round(coords[0], CASAS), round(coords[1], CASAS)]
    itens = [_arredondar(c) for c in coords]
    if itens and itens[0] and isinstance(itens[0][0], (int, float)):
        sem_repetidos = [p for i, p in enumerate(itens) if i == 0 or p != itens[i - 1]]
        return sem_repetidos if len(sem_repetidos) >= 4 else itens
    return itens


def _so_poligonos(geometria: dict) -> dict:
    """MultiPolygon com as partes poligonais (uma GeometryCollection pode trazer pontos e linhas)."""
    partes = geometria.get("geometries", [geometria])
    poligonos = []
    for parte in partes:
        if parte.get("type") == "Polygon":
            poligonos.append(parte["coordinates"])
        elif parte.get("type") == "MultiPolygon":
            poligonos.extend(parte["coordinates"])
    return {"type": "MultiPolygon", "coordinates": poligonos}


def montar_geojson(linhas: list[dict], coluna_nome: str) -> str:
    feicoes = []
    for linha in linhas:
        geometria = _so_poligonos(json.loads(linha["geojson"]))
        geometria["coordinates"] = _arredondar(geometria["coordinates"])
        feicoes.append(
            {
                "type": "Feature",
                "properties": {"name": linha["uf"], "fullName": linha[coluna_nome]},
                "geometry": geometria,
            }
        )
    return json.dumps(
        {"type": "FeatureCollection", "features": feicoes}, ensure_ascii=False, separators=(",", ":")
    )


def geojson_do_pais(
    t: GoldTable, coluna_nome: str, repo: GoldRepository, cache: Cache, settings: Settings
) -> str:
    ultima = f"{PREFIXO}geo:{t.table}:ultima"
    try:
        chave = None
        if cache.ativo:
            chave_gen = f"{PREFIXO}gen:{t.table}"
            geracao = cache.get(chave_gen)
            if geracao is None:
                geracao = repo.geracao(t)
                cache.set(chave_gen, geracao, settings.generation_ttl_seconds)
            chave = f"{PREFIXO}geo:{t.table}:{geracao}"
            corpo = cache.get(chave)
            if corpo is not None:
                return corpo
        corpo = montar_geojson(repo.consultar_geo(t), coluna_nome)
    except google_exceptions.GoogleAPIError:
        # banco fora: serve a última resposta montada, se houver; senão o 503 genérico
        guardada = cache.get(ultima)
        if guardada is None:
            raise
        log.warning("BigQuery fora; servindo a última geometria guardada de %s", t.table)
        return guardada
    if chave:
        cache.set(chave, corpo, settings.cache_ttl_seconds)
        cache.set(ultima, corpo, TTL_ULTIMA)
    return corpo


@router.get("/{pais}")
def geometria(
    pais: str,
    repo: GoldRepository = Depends(get_repo),
    cache: Cache = Depends(get_cache),
    settings: Settings = Depends(get_settings),
):
    """Fronteiras das regiões do país (GeoJSON), com o código da região em `properties.name`."""
    if pais not in GEO:
        raise HTTPException(status_code=404, detail=f"geometria não disponível para o país: {pais}")
    tabela, coluna_nome = GEO[pais]
    corpo = geojson_do_pais(tabela, coluna_nome, repo, cache, settings)
    return Response(content=corpo, media_type="application/geo+json")
