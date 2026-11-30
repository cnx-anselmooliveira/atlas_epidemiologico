"""Dengue da Argentina (Ministério da Saúde): sync dos arquivos de vigilância com o landing e a bronze.

Origem (pública, CC BY 4.0): dataset "Vigilancia de las enfermedades por virus del Dengue y Zika"
    https://datos.salud.gob.ar/dataset/vigilancia-de-dengue-y-zika  (CKAN: package_show)
Landing: gs://<bucket>/landing/<ambiente>/argentina/dengue/
    originais/<recurso>.<ext>            arquivo como publicado (estado na metadata)
    normalizado/<recurso>/<ano>.csv      um CSV por ano, no esquema único da bronze
Bronze: bronze[_<amb>].bronze_dengue_argentina_arquivos, uma partição por ano epidemiológico.

Cada arquivo publicado é um "recurso" do CKAN, com versão = `last_modified`. A fonte publica
arquivos que se sobrepõem (2024, "2024 actualización" e "2024-2025"; 2025 e "2025-2026"): para
cada ano vale só o recurso de publicação mais recente que o cobre ("arquivo vigente"), e a partição
do ano é substituída inteira por ele. Somar arquivos dobraria os anos repetidos.

O estado fica na metadata do original no landing:
    origem_last_modified, formato, encoding, anos, totais  ← gravados no download
    bronze_<ano>                                         ← versão carregada e validada daquele ano

Os esquemas da fonte mudaram com o tempo (até 2022: `provincia_id`, `semanas_epidemiologicas`,
`año`; desde 2023: `id_prov_indec_residencia`, `sepi_min`, `anio_min`) e há arquivos em CSV
(latin1 ou UTF-8 com BOM) e em XLSX. A normalização acontece aqui, na carga: a bronze tem um
esquema único e tipado, e o dbt não precisa conhecer as variantes.

As funções de plano e de normalização são puras (testáveis sem rede); as de I/O recebem clientes.
"""

from __future__ import annotations

import io
import json
import logging
import os
import tempfile
import time
import unicodedata
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from pathlib import Path

from atlas_ingest import ambiente
from atlas_ingest.sinan import _job_resumo, fmt_bytes, fmt_delta, fmt_int, formatar_tabela

log = logging.getLogger(__name__)

CKAN_URL = "https://datos.salud.gob.ar/api/3/action/package_show"
DATASET_ID = "vigilancia-de-dengue-y-zika"
TABELA_BRONZE = ambiente.TABELA_BRONZE_ARGENTINA
# .xls (Excel 97) não é lido: o único publicado (2018) tem um CSV do mesmo período.
FORMATOS = {"csv": "csv", "xlsx": "xlsx"}
PRIMEIRO_ANO, ULTIMO_ANO_VALIDO = 2010, 2100

# Esquema da bronze (e dos CSVs normalizados), na ordem.
COLUNAS = (
    "department_code",
    "department_name",
    "province_code",
    "province_name",
    "epi_year",
    "epi_week",
    "event_name",
    "age_group_code",
    "age_group_desc",
    "case_count",
)
COLUNAS_INTEIRAS = ("epi_year", "epi_week", "case_count")
COLUNAS_LINHAGEM = ("recurso_id", "recurso_versao", "arquivo_uri", "carregado_em")
OBRIGATORIAS = ("province_code", "epi_year", "epi_week", "case_count")
CODIGO_DESCONHECIDA = "99"  # província de residência desconhecida, como a fonte publica

# Variantes de nome na fonte → coluna padronizada. As chaves estão normalizadas por _chave()
# (minúsculas, sem acento nem BOM): "año" e "ano" viram a mesma chave.
VARIANTES = {
    "department_code": ("id_depto_indec_residencia", "departamento_id"),
    "department_name": ("departamento_residencia", "departamento_nombre"),
    "province_code": ("id_prov_indec_residencia", "provincia_id"),
    "province_name": ("provincia_residencia", "provincia_nombre"),
    "epi_year": ("anio_min", "ano", "anio"),
    "epi_week": ("sepi_min", "semanas_epidemiologicas", "semana_epidemiologica"),
    "event_name": ("evento", "evento_nombre"),
    "age_group_code": ("id_grupo_etario", "grupo_edad_id"),
    "age_group_desc": ("grupo_etario", "grupo_edad_desc"),
    "case_count": ("cantidad", "cantidad_casos"),
}
# Artefatos de planilha que não são valor de negócio (mesmas regras da macro clean_spreadsheet_text).
_VAZIOS = {
    "",
    "(en blanco)",
    "(blank)",
    "(vazio)",
    "(vacío)",
    "(vacio)",
    "-",
    "nan",
    "none",
    "*sin dato*",
    "sin dato",
}


# O servidor de datos.salud.gob.ar não envia o certificado intermediário da Sectigo, e nenhum cliente
# fora do Windows consegue validar a cadeia. Em vez de desligar a verificação de TLS, o intermediário
# público vai versionado (certs/) e é somado às raízes do certifi.
_INTERMEDIARIO = Path(__file__).resolve().parent / "certs" / "sectigo-public-server-dv-r36.crt"


@lru_cache(maxsize=1)
def verificacao_tls() -> str:
    """Caminho de um bundle de CAs: as do certifi (ou REQUESTS_CA_BUNDLE) + o intermediário da fonte."""
    import certifi

    base = os.environ.get("REQUESTS_CA_BUNDLE") or certifi.where()
    destino = Path(tempfile.gettempdir()) / "atlas-ca-argentina.pem"
    destino.write_bytes(Path(base).read_bytes() + b"\n" + _INTERMEDIARIO.read_bytes())
    return str(destino)


class OrigemIndisponivel(RuntimeError):
    """O CKAN não respondeu ou não devolveu o dataset: nada pode ser apagado."""


# ---------------------------------------------------------------------------------------
# Origem (CKAN)
# ---------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Recurso:
    """Um arquivo publicado no dataset (recurso do CKAN)."""

    id: str
    nome: str
    url: str
    formato: str  # csv | xlsx
    last_modified: str

    @property
    def objeto(self) -> str:
        return f"{self.id}.{self.formato}"


@dataclass
class Origem:
    recursos: dict[str, Recurso] = field(default_factory=dict)  # por id
    ignorados: list[str] = field(default_factory=list)  # formato não suportado


def formato_do_recurso(url: str, formato_ckan: str | None) -> str | None:
    """csv/xlsx pela extensão da URL (o campo `format` do CKAN diz "XLS" até para .xlsx)."""
    ext = url.rsplit("?", 1)[0].rsplit(".", 1)[-1].lower()
    return FORMATOS.get(ext) or (FORMATOS.get((formato_ckan or "").lower()) if ext not in ("xls",) else None)


def origem_do_ckan(pacote: dict) -> Origem:
    """Resposta do `package_show` → recursos suportados (puro)."""
    if not pacote.get("success") or "result" not in pacote:
        raise OrigemIndisponivel(f"resposta inesperada do CKAN: {str(pacote)[:300]}")
    origem = Origem()
    for r in pacote["result"].get("resources", []):
        formato = formato_do_recurso(r.get("url", ""), r.get("format"))
        rotulo = f"{r.get('name')} ({r.get('id', '?')[:8]})"
        if not formato:
            origem.ignorados.append(
                f"{rotulo}: formato não suportado ({r.get('url', '').rsplit('.', 1)[-1]})"
            )
            continue
        origem.recursos[r["id"]] = Recurso(
            id=r["id"],
            nome=r.get("name") or r["id"],
            url=r["url"],
            formato=formato,
            last_modified=r.get("last_modified") or r.get("created") or "",
        )
    return origem


def listar_origem(session, timeout: int = 60) -> Origem:
    try:
        r = session.get(CKAN_URL, params={"id": DATASET_ID}, timeout=timeout, verify=verificacao_tls())
        r.raise_for_status()
        origem = origem_do_ckan(r.json())
    except OrigemIndisponivel:
        raise
    except Exception as exc:  # noqa: BLE001 (rede/JSON: a origem está indisponível hoje)
        raise OrigemIndisponivel(str(exc)) from exc
    for ignorado in origem.ignorados:
        log.info("origem: ignorado - %s", ignorado)
    log.info(
        "origem (datos.salud.gob.ar, %s): %d arquivos suportados | %d ignorados",
        DATASET_ID,
        len(origem.recursos),
        len(origem.ignorados),
    )
    return origem


# ---------------------------------------------------------------------------------------
# Leitura e normalização (puras)
# ---------------------------------------------------------------------------------------


def _chave(nome: str) -> str:
    """'\\ufeffAño ' → 'ano' (sem BOM, acento, caixa nem espaços nas pontas)."""
    sem_acento = unicodedata.normalize("NFKD", str(nome).replace("﻿", "")).encode("ascii", "ignore")
    return sem_acento.decode().strip().strip('"').lower()


def ler_tabela(conteudo: bytes, formato: str):
    """Bytes do arquivo → (DataFrame de texto, encoding). CSV: UTF-8 (com ou sem BOM) ou latin1."""
    import pandas as pd

    if formato == "xlsx":
        return pd.read_excel(io.BytesIO(conteudo), sheet_name=0, dtype=str), "xlsx"
    for encoding in ("utf-8-sig", "latin-1"):
        try:
            texto = conteudo.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    separador = ";" if texto.split("\n", 1)[0].count(";") > texto.split("\n", 1)[0].count(",") else ","
    df = pd.read_csv(io.StringIO(texto), sep=separador, dtype=str, keep_default_na=False)
    return df, "UTF-8" if encoding == "utf-8-sig" else "ISO-8859-1"


def _texto(valor) -> str | None:
    if valor is None:
        return None
    s = str(valor).strip()
    if s.lower() in _VAZIOS or s.startswith("#"):
        return None
    return s


def _inteiro(valor) -> int | None:
    s = _texto(valor)
    if s is None:
        return None
    try:
        return int(float(s.replace(",", ".")))
    except ValueError:
        return None


def _codigo(valor) -> str | None:
    """'6', '06', '6.0' → '06' (códigos INDEC com 2 dígitos); outros textos ficam como vieram."""
    n = _inteiro(valor)
    return f"{n:02d}" if n is not None else _texto(valor)


# Pares de colunas que a fonte às vezes publica trocados (o número na coluna de texto): o nome e o
# código da província (Diciembre 2021, o arquivo inteiro) e, em 2020, a partir de certa linha, a
# semana com o evento e o código com a descrição da faixa etária. (código/número, texto)
PARES_TROCAVEIS = (
    ("province_code", "province_name"),
    ("department_code", "department_name"),
    ("epi_week", "event_name"),
    ("age_group_code", "age_group_desc"),
)


def _numerico(valor) -> bool:
    return _inteiro(valor) is not None


def _desfazer_trocas(brutas: dict) -> dict[str, int]:
    """Desfaz, linha a linha e no lugar, os pares publicados trocados: a coluna que deveria ser
    número tem texto e a outra tem número. Devolve quantas linhas foram destrocadas por par."""
    contagem = {}
    for num, txt in PARES_TROCAVEIS:
        a, b = brutas[num], brutas[txt]
        trocar = ~a.map(_numerico) & b.map(_numerico) & a.map(lambda v: _texto(v) is not None)
        n = int(trocar.sum())
        if n:
            a_orig = a[trocar].copy()
            a[trocar] = b[trocar]
            b[trocar] = a_orig
            contagem[f"{num}/{txt}"] = n
    return contagem


def normalizar(df) -> tuple[object, dict]:
    """DataFrame da fonte → (DataFrame no esquema da bronze, relatório).

    Linhas sem ano, semana ou contagem válidos são descartadas e contadas no relatório. Levanta
    ValueError se faltar alguma coluna obrigatória (arquivo com esquema desconhecido).
    """
    import pandas as pd

    por_chave = {_chave(c): c for c in df.columns}
    origem_de = {}
    for destino, variantes in VARIANTES.items():
        achada = next((por_chave[v] for v in variantes if v in por_chave), None)
        origem_de[destino] = achada
    faltando = [c for c in OBRIGATORIAS if origem_de[c] is None]
    if faltando:
        raise ValueError(
            f"colunas obrigatórias ausentes: {', '.join(faltando)} (colunas do arquivo: {list(df.columns)})"
        )
    brutas = {
        d: (df[o].astype(object) if o else pd.Series([None] * len(df), index=df.index, dtype=object))
        for d, o in origem_de.items()
    }
    trocadas = _desfazer_trocas(brutas)
    saida = pd.DataFrame(index=df.index)
    for destino in COLUNAS:
        bruto = brutas[destino]
        if destino in COLUNAS_INTEIRAS:
            saida[destino] = bruto.map(_inteiro)
        elif destino in ("province_code", "department_code", "age_group_code"):
            saida[destino] = bruto.map(_codigo)
        else:
            saida[destino] = bruto.map(_texto)
    # província sem dado ("00", "0", "*sin dato*") é a desconhecida da fonte (99)
    desconhecida = saida["province_code"].isin(["00"]) | saida["province_code"].isna()
    saida.loc[desconhecida, "province_code"] = CODIGO_DESCONHECIDA
    validas = (
        saida["epi_year"].between(PRIMEIRO_ANO, ULTIMO_ANO_VALIDO)
        & saida["epi_week"].between(1, 53)
        & saida["case_count"].notna()
        & (saida["case_count"] >= 0)
    )
    descartadas = int((~validas).sum())
    saida = saida[validas].copy()
    for c in COLUNAS_INTEIRAS:
        saida[c] = saida[c].astype("int64")
    relatorio = {
        "linhas_lidas": len(df),
        "linhas_descartadas": descartadas,
        "linhas_com_colunas_trocadas": trocadas,
        "colunas_origem": {k: v for k, v in origem_de.items() if v},
        "sem_coluna": [k for k, v in origem_de.items() if v is None],
    }
    return saida.reset_index(drop=True), relatorio


def totais_por_ano(norm) -> dict[int, dict[str, int]]:
    """{ano: {"linhas": n, "casos": soma}} do DataFrame normalizado (puro)."""
    g = norm.groupby("epi_year")["case_count"].agg(["size", "sum"])
    return {int(a): {"linhas": int(r["size"]), "casos": int(r["sum"])} for a, r in g.iterrows()}


# ---------------------------------------------------------------------------------------
# Plano (puro)
# ---------------------------------------------------------------------------------------


@dataclass
class PlanoDownload:
    baixar: list[dict] = field(default_factory=list)  # Recurso como dict (vai por XCom)
    apagar: list[str] = field(default_factory=list)  # ids no landing que saíram da origem

    def vazio(self) -> bool:
        return not (self.baixar or self.apagar)

    def as_dict(self) -> dict:
        return asdict(self)


def planejar_download(origem: Origem, landing: dict[str, dict[str, str]]) -> PlanoDownload:
    """Novos ou republicados (last_modified diferente) são baixados; os que saíram da origem, apagados.

    `landing`: id do recurso → metadata do original no landing.
    """
    plano = PlanoDownload()
    for rid, r in sorted(origem.recursos.items(), key=lambda kv: kv[1].last_modified):
        meta = landing.get(rid)
        if meta is None or meta.get("origem_last_modified") != r.last_modified:
            plano.baixar.append(asdict(r))
    plano.apagar = sorted(rid for rid in landing if rid not in origem.recursos)
    return plano


def anos_do_landing(meta: dict[str, str]) -> list[int]:
    return [int(a) for a in (meta.get("anos") or "").split(",") if a.strip()]


def vigentes_por_ano(landing: dict[str, dict[str, str]]) -> dict[int, str]:
    """Para cada ano, o recurso de publicação mais recente que o cobre (empate: o de menor id,
    para a escolha ser estável entre execuções)."""
    candidatos: dict[int, list[tuple[str, str]]] = {}
    for rid, meta in landing.items():
        for ano in anos_do_landing(meta):
            candidatos.setdefault(ano, []).append((meta.get("origem_last_modified") or "", rid))
    vigentes = {}
    for ano, c in candidatos.items():
        mais_recente = max(lm for lm, _ in c)
        vigentes[ano] = min(rid for lm, rid in c if lm == mais_recente)
    return vigentes


@dataclass
class PlanoCarga:
    carregar: list[dict] = field(default_factory=list)  # {"ano", "recurso_id", "versao"}
    remover_da_bronze: list[int] = field(default_factory=list)
    descartados: dict[int, list[str]] = field(default_factory=dict)  # ano → recursos não vigentes

    def vazio(self) -> bool:
        return not (self.carregar or self.remover_da_bronze)

    def as_dict(self) -> dict:
        d = asdict(self)
        d["descartados"] = {str(k): v for k, v in self.descartados.items()}
        return d


def planejar_carga(landing: dict[str, dict[str, str]], anos_na_bronze: set[int]) -> PlanoCarga:
    """Anos cujo arquivo vigente ainda não está na bronze (o vigente mudou ou a carga falhou) e
    anos na bronze que nenhum arquivo cobre mais."""
    plano = PlanoCarga()
    vigentes = vigentes_por_ano(landing)
    for ano, rid in sorted(vigentes.items()):
        meta = landing[rid]
        versao = meta.get("origem_last_modified") or ""
        if meta.get(f"bronze_{ano}") != versao:
            plano.carregar.append({"ano": ano, "recurso_id": rid, "versao": versao})
        outros = sorted(r for r, m in landing.items() if ano in anos_do_landing(m) and r != rid)
        if outros:
            plano.descartados[ano] = outros
    plano.remover_da_bronze = sorted(a for a in anos_na_bronze if a not in vigentes)
    return plano


def tabela_plano(origem: Origem, landing: dict[str, dict[str, str]], plano: PlanoDownload) -> str:
    """Texto do log com a decisão por arquivo."""
    baixar = {d["id"] for d in plano.baixar}
    linhas = []
    for rid in sorted(set(origem.recursos) | set(landing)):
        r = origem.recursos.get(rid)
        meta = landing.get(rid) or {}
        if rid in baixar:
            acao = "baixar" if not meta else "baixar de novo"
            motivo = (
                "novo na origem"
                if not meta
                else f"republicado: {meta.get('origem_last_modified')} → {r.last_modified}"
            )
        elif rid in plano.apagar:
            acao, motivo = "apagar", "saiu da origem"
        else:
            acao, motivo = "nada", "mesma versão na origem e no landing"
        linhas.append(
            [
                rid[:8],
                (r.nome if r else meta.get("nome", "?"))[:48],
                r.last_modified[:19] if r else meta.get("origem_last_modified", "-")[:19],
                meta.get("anos") or "-",
                acao,
                motivo,
            ]
        )
    corpo = formatar_tabela(
        ["recurso", "nome", "publicado em", "anos no landing", "ação", "motivo"],
        linhas,
        titulo="Decisão por arquivo (datos.salud.gob.ar × landing):",
    )
    return corpo + f"\nPlano: baixar {len(plano.baixar)} | apagar {len(plano.apagar)}"


def explicar_carga(landing: dict[str, dict[str, str]], plano: PlanoCarga) -> str:
    """Texto do log com o arquivo vigente de cada ano e os descartados."""
    vigentes = vigentes_por_ano(landing)
    carregar = {d["ano"] for d in plano.carregar}
    linhas = []
    for ano, rid in sorted(vigentes.items()):
        meta = landing[rid]
        totais = json.loads(meta.get("totais") or "{}").get(str(ano), {})
        linhas.append(
            [
                ano,
                f"{rid[:8]} ({meta.get('nome', '?')[:40]})",
                meta.get("origem_last_modified", "-")[:19],
                fmt_int(totais.get("casos")),
                ", ".join(r[:8] for r in plano.descartados.get(ano, [])) or "-",
                "carregar" if ano in carregar else "em dia",
            ]
        )
    corpo = formatar_tabela(
        ["ano", "arquivo vigente", "publicado em", "casos", "descartados (mais antigos)", "ação"],
        linhas,
        titulo="Arquivo vigente por ano (vale o publicado por último que cobre o ano):",
    )
    return (
        corpo
        + f"\nCarga: {[d['ano'] for d in plano.carregar]} | remover da bronze: {plano.remover_da_bronze}"
    )


# ---------------------------------------------------------------------------------------
# Landing (GCS)
# ---------------------------------------------------------------------------------------


def blob_original(bucket, objeto: str):
    return bucket.blob(f"{ambiente.prefixo_landing_argentina()}originais/{objeto}")


def blob_normalizado(bucket, recurso_id: str, ano: int):
    return bucket.blob(f"{ambiente.prefixo_landing_argentina()}normalizado/{recurso_id}/{ano}.csv")


def listar_landing(bucket) -> dict[str, dict[str, str]]:
    """Originais no landing → {id do recurso: metadata}."""
    out = {}
    prefixo = f"{ambiente.prefixo_landing_argentina()}originais/"
    for blob in bucket.list_blobs(prefix=prefixo):
        nome = blob.name.rsplit("/", 1)[-1]
        rid = nome.rsplit(".", 1)[0]
        meta = dict(blob.metadata or {})
        meta.setdefault("objeto", nome)
        out[rid] = meta
    log.info(
        "landing (gs://%s/%s): %d arquivos | anos cobertos %s",
        getattr(bucket, "name", "?"),
        prefixo,
        len(out),
        sorted({a for m in out.values() for a in anos_do_landing(m)}),
    )
    return out


def baixar_para_landing(session, bucket, recurso: dict, timeout: int = 600) -> dict:
    """Baixa o arquivo, normaliza e grava no landing: um CSV normalizado por ano e, por último, o
    original com a metadata (o estado só muda quando os normalizados já estão no lugar)."""
    r = Recurso(**recurso)
    t0 = time.perf_counter()
    resp = session.get(r.url, timeout=timeout, verify=verificacao_tls())
    resp.raise_for_status()
    conteudo = resp.content
    df, encoding = ler_tabela(conteudo, r.formato)
    norm, rel = normalizar(df)
    totais = totais_por_ano(norm)
    log.info(
        "%s (%s): %s baixado em %.1f s | %s linhas lidas, %s descartadas (sem ano, semana ou casos) | "
        "encoding %s | anos %s",
        r.nome,
        r.id[:8],
        fmt_bytes(len(conteudo)),
        time.perf_counter() - t0,
        fmt_int(rel["linhas_lidas"]),
        fmt_int(rel["linhas_descartadas"]),
        encoding,
        sorted(totais),
    )
    log.info("%s: colunas da origem -> bronze: %s", r.id[:8], rel["colunas_origem"])
    if rel["linhas_com_colunas_trocadas"]:
        log.warning(
            "%s: linhas publicadas com colunas trocadas e destrocadas na carga: %s",
            r.id[:8],
            rel["linhas_com_colunas_trocadas"],
        )
    if rel["sem_coluna"]:
        log.info(
            "%s: colunas sem correspondente neste arquivo (ficam nulas): %s", r.id[:8], rel["sem_coluna"]
        )
    for ano, t in sorted(totais.items()):
        buffer = io.StringIO()
        norm[norm["epi_year"] == ano].to_csv(buffer, index=False, columns=list(COLUNAS))
        blob_normalizado(bucket, r.id, ano).upload_from_string(buffer.getvalue(), content_type="text/csv")
        linhas, casos = fmt_int(t["linhas"]), fmt_int(t["casos"])
        log.info("%s: ano %s -> %s linhas, %s casos", r.id[:8], ano, linhas, casos)
    original = blob_original(bucket, r.objeto)
    original.metadata = {
        "nome": r.nome[:200],
        "origem_last_modified": r.last_modified,
        "formato": r.formato,
        "encoding": encoding,
        "anos": ",".join(str(a) for a in sorted(totais)),
        "totais": json.dumps({str(a): t for a, t in totais.items()}),
        "linhas_descartadas": str(rel["linhas_descartadas"]),
    }
    original.upload_from_string(conteudo, timeout=timeout)
    return {"id": r.id, "nome": r.nome, "anos": sorted(totais), "totais": totais}


def apagar_do_landing(bucket, recurso_id: str, meta: dict[str, str]) -> list[str]:
    """Remove o original e os normalizados de um recurso que saiu da origem."""
    apagados = []
    alvos = [blob_original(bucket, meta.get("objeto") or f"{recurso_id}.csv")]
    alvos += [blob_normalizado(bucket, recurso_id, a) for a in anos_do_landing(meta)]
    for blob in alvos:
        if blob.exists():
            blob.delete()
            apagados.append(blob.name)
    log.info("%s: saiu da origem; apagados do landing: %s", recurso_id[:8], apagados or "nada")
    return apagados


# ---------------------------------------------------------------------------------------
# Bronze (BigQuery)
# ---------------------------------------------------------------------------------------

_DESCRICAO_TABELA = (
    "Casos de dengue da Argentina (Ministério da Saúde, vigilância de dengue e Zika, datos.salud.gob.ar, "
    "CC BY 4.0) por departamento e província de residência, semana epidemiológica, evento e faixa "
    "etária, no esquema único da bronze. Uma partição por ano, vinda só do arquivo vigente do ano "
    "(o publicado por último que o cobre). Carregada pela ingestao_argentina."
)


def ddl_tabela_bronze(projeto: str, dataset: str | None = None, tabela: str = TABELA_BRONZE) -> str:
    dataset = dataset or ambiente.dataset("bronze")
    return f"""
CREATE TABLE IF NOT EXISTS `{projeto}.{dataset}.{tabela}` (
  department_code STRING OPTIONS(description="Código INDEC do departamento de residência"),
  department_name STRING OPTIONS(description="Departamento de residência"),
  province_code STRING OPTIONS(description="Código INDEC da província (2 dígitos; 99 = desconhecida)"),
  province_name STRING OPTIONS(description="Província de residência, como publicada"),
  epi_year INT64 NOT NULL OPTIONS(description="Ano epidemiológico"),
  epi_week INT64 OPTIONS(description="Semana epidemiológica (1 a 53)"),
  event_name STRING OPTIONS(description="Evento notificado (ex.: Dengue, Dengue durante la gestación)"),
  age_group_code STRING OPTIONS(description="Código da faixa etária"),
  age_group_desc STRING OPTIONS(description="Faixa etária"),
  case_count INT64 OPTIONS(description="Casos (definição da fonte; ver docs/referencias/argentina-fonte.md)"),
  recurso_id STRING OPTIONS(description="Id do arquivo (recurso do CKAN) de origem"),
  recurso_versao STRING OPTIONS(description="Data de publicação (last_modified) do arquivo de origem"),
  arquivo_uri STRING OPTIONS(description="CSV normalizado no landing que gerou a partição"),
  carregado_em TIMESTAMP OPTIONS(description="Momento da carga da partição")
)
PARTITION BY RANGE_BUCKET(epi_year, GENERATE_ARRAY({PRIMEIRO_ANO}, 2101, 1))
CLUSTER BY province_code
OPTIONS(description="{_DESCRICAO_TABELA}")
""".strip()


def anos_na_bronze(bq, projeto: str) -> set[int]:
    """Anos com partição na bronze (vazio se a tabela ainda não existe)."""
    from google.api_core.exceptions import NotFound

    destino = f"{projeto}.{ambiente.bronze_argentina()}"
    try:
        return {int(r.epi_year) for r in bq.query(f"SELECT DISTINCT epi_year FROM `{destino}`").result()}
    except NotFound:
        return set()


def validar_contagens(ano: int, esperado: dict, obtido: dict) -> None:
    """Levanta ValueError se a partição não bate com o arquivo (linhas e soma de casos)."""
    problemas = [
        f"{chave}: arquivo={fmt_int(esperado.get(chave))} partição={fmt_int(obtido.get(chave))}"
        for chave in ("linhas", "casos")
        if int(esperado.get(chave, -1)) != int(obtido.get(chave, -2))
    ]
    if problemas:
        log.error("ano %s: validação REPROVADA - %s", ano, "; ".join(problemas))
        raise ValueError(f"Ano {ano}: " + "; ".join(problemas))
    log.info(
        "ano %s: validação aprovada - %s linhas e %s casos, iguais ao arquivo",
        ano,
        fmt_int(obtido["linhas"]),
        fmt_int(obtido["casos"]),
    )


def carregar_ano_na_bronze(bq, bucket, item: dict, landing_meta: dict[str, str], projeto: str) -> dict:
    """CSV normalizado do arquivo vigente → staging → partição do ano (atômico) → contagens."""
    from google.cloud import bigquery

    ano, rid, versao = int(item["ano"]), item["recurso_id"], item["versao"]
    dataset = ambiente.dataset("bronze")
    destino = f"{projeto}.{dataset}.{TABELA_BRONZE}"
    staging = f"{projeto}.{dataset}._stg_argentina_{ano}"
    csv_blob = blob_normalizado(bucket, rid, ano)
    uri = f"gs://{bucket.name}/{csv_blob.name}"
    esperado = json.loads(landing_meta.get("totais") or "{}").get(str(ano), {})
    bq.query(f'CREATE SCHEMA IF NOT EXISTS `{projeto}.{dataset}` OPTIONS(location="US")').result()
    bq.query(ddl_tabela_bronze(projeto, dataset)).result()
    antes = {
        r.recurso_id: (int(r.n), int(r.casos or 0))
        for r in bq.query(
            f"SELECT recurso_id, COUNT(*) n, SUM(case_count) casos FROM `{destino}` "
            f"WHERE epi_year = {ano} GROUP BY 1"
        ).result()
    }
    tipos = {c: ("INT64" if c in COLUNAS_INTEIRAS else "STRING") for c in COLUNAS}
    load = bq.load_table_from_uri(
        uri,
        staging,
        job_config=bigquery.LoadJobConfig(
            source_format=bigquery.SourceFormat.CSV,
            schema=[bigquery.SchemaField(c, t) for c, t in tipos.items()],
            skip_leading_rows=1,
            allow_quoted_newlines=True,
            write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
        ),
    )
    load.result()
    try:
        sql = (
            "SELECT "
            + ", ".join(f"`{c}`" for c in COLUNAS)
            + ", @rid AS recurso_id, @versao AS recurso_versao, @uri AS arquivo_uri, "
            + f"CURRENT_TIMESTAMP() AS carregado_em FROM `{staging}`"
        )
        job = bq.query(
            sql,
            job_config=bigquery.QueryJobConfig(
                destination=f"{destino}${ano}",
                write_disposition=bigquery.WriteDisposition.WRITE_TRUNCATE,
                query_parameters=[
                    bigquery.ScalarQueryParameter("rid", "STRING", rid),
                    bigquery.ScalarQueryParameter("versao", "STRING", versao),
                    bigquery.ScalarQueryParameter("uri", "STRING", uri),
                ],
            ),
        )
        job.result()
        log.info("ano %s: partição %s$%s substituída (%s)", ano, destino, ano, _job_resumo(job))
    finally:
        bq.delete_table(staging, not_found_ok=True)
    depois = next(
        iter(
            bq.query(
                f"SELECT COUNT(*) linhas, COALESCE(SUM(case_count), 0) casos "
                f"FROM `{destino}` WHERE epi_year = {ano}"
            ).result()
        )
    )
    obtido = {"linhas": int(depois.linhas), "casos": int(depois.casos)}
    casos_antes = sum(c for _, c in antes.values()) if antes else None
    log.info(
        "ano %s: arquivo vigente %s (publicado em %s) | casos na bronze %s -> %s (%s) | antes vinha de %s",
        ano,
        rid[:8],
        versao[:19],
        fmt_int(casos_antes),
        fmt_int(obtido["casos"]),
        fmt_delta(casos_antes, obtido["casos"]),
        ", ".join(r[:8] for r in antes) or "(partição nova)",
    )
    return {
        "ano": ano,
        "recurso_id": rid,
        "versao": versao,
        "esperado": esperado,
        "obtido": obtido,
        "antes_casos": casos_antes,
    }


def marcar_carregado(bucket, ano: int, recurso_id: str, versao: str, objeto: str) -> None:
    """Grava bronze_<ano> = versão na metadata do original: o ano sai do plano até mudar o vigente."""
    blob = blob_original(bucket, objeto)
    blob.reload()
    meta = dict(blob.metadata or {})
    if meta.get("origem_last_modified") != versao:
        raise ValueError(
            f"{blob.name}: o arquivo mudou durante a carga ({meta.get('origem_last_modified')} != {versao})"
        )
    meta[f"bronze_{ano}"] = versao
    blob.metadata = meta
    blob.patch()
    log.info("ano %s: marcado como carregado a partir de %s (versão %s)", ano, recurso_id[:8], versao[:19])


def remover_ano_da_bronze(bq, ano: int, projeto: str) -> int:
    destino = f"{projeto}.{ambiente.bronze_argentina()}"
    job = bq.query(f"DELETE FROM `{destino}` WHERE epi_year = {int(ano)}")
    job.result()
    removidas = int(job.num_dml_affected_rows or 0)
    log.info(
        "ano %s: nenhum arquivo cobre mais o ano; %s linhas removidas da bronze", ano, fmt_int(removidas)
    )
    return removidas
