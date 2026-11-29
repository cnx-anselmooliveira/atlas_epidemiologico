"""Ingestão da Argentina (sem rede): leitura, normalização, plano e carga com clientes falsos.

    docker run --rm --entrypoint python atlas-epidemiologia-airflow:local \
        /opt/atlas/tests/test_argentina_ingest.py

Também é compatível com pytest (funções test_*).
"""

import io
import json
import os
import sys
from types import SimpleNamespace

DAGS_FOLDER = os.environ.get("ATLAS_DAGS_FOLDER", "/opt/airflow/dags")
sys.path.insert(0, DAGS_FOLDER)
os.environ.setdefault("ATLAS_ENV", "hml")

from atlas_ingest import argentina as ar  # noqa: E402

# Os dois esquemas reais da fonte (cabeçalhos copiados dos arquivos de 2018 e 2025)
CSV_2018 = (
    "﻿departamento_id,departamento_nombre,provincia_id,provincia_nombre,ano,semanas_epidemiologicas,"
    "evento_nombre,grupo_edad_id,grupo_edad_desc,cantidad_casos\n"
    "6,La Plata,6,Buenos Aires,2018,15,Dengue,5,De 15 a 24 anos,3\n"
    "#¡VALOR!,(en blanco),14,Córdoba,2018,16,Dengue,5,De 15 a 24 anos,2\n"
    "1,X,6,Buenos Aires,,16,Dengue,5,De 15 a 24 anos,9\n"  # sem ano: descartada
).encode()
CSV_2025 = (
    "id_depto_indec_residencia,departamento_residencia,id_prov_indec_residencia,provincia_residencia,"
    "anio_min,evento,id_grupo_etario,grupo_etario,sepi_min,cantidad\n"
    "999,desconocido,99,desconocida,2025,Dengue,2,Posneonato,10,4\n"
    "28,Posadas,54,Misiones,2025,Dengue durante la gestación,8,De 20 a 24 años,12,1\n"
    "28,Posadas,54,Misiones,2026,Dengue,8,De 20 a 24 años,39,5\n"
).encode("latin-1")


def _norm(conteudo, formato="csv"):
    df, encoding = ar.ler_tabela(conteudo, formato)
    norm, rel = ar.normalizar(df)
    return norm, rel, encoding


# ---------------------------------------------------------------- 1.1 leitura e normalização


def test_os_dois_esquemas_viram_o_mesmo():
    a, rel_a, enc_a = _norm(CSV_2018)
    b, rel_b, enc_b = _norm(CSV_2025)
    assert list(a.columns) == list(b.columns) == list(ar.COLUNAS)
    assert enc_a == "UTF-8" and enc_b == "ISO-8859-1"
    assert rel_a["colunas_origem"]["epi_year"] == "ano" and rel_b["colunas_origem"]["epi_year"] == "anio_min"
    assert a["province_code"].tolist() == ["06", "14"] and b["province_code"].tolist()[0] == "99"
    assert b["event_name"].tolist()[1] == "Dengue durante la gestación"  # latin1 lido certo


def test_artefatos_de_planilha_viram_nulo_e_linhas_invalidas_sao_descartadas():
    import pandas as pd

    a, rel, _ = _norm(CSV_2018)
    assert rel["linhas_lidas"] == 3 and rel["linhas_descartadas"] == 1
    cordoba = a[a["province_code"] == "14"].iloc[0]
    assert pd.isna(cordoba["department_code"]) and pd.isna(cordoba["department_name"])


CABECALHO_ANTIGO = (
    "departamento_id,departamento_nombre,provincia_id,provincia_nombre,ano,semanas_epidemiologicas,"
    "evento_nombre,grupo_edad_id,grupo_edad_desc,cantidad_casos\n"
)


def test_colunas_publicadas_trocadas_sao_destrocadas():
    import pandas as pd

    conteudo = (
        CABECALHO_ANTIGO
        # Diciembre 2021: nome da província na coluna do código e vice-versa
        + "6648,Presidente Perón,Buenos Aires,6,2021,12,Dengue,7,De 15 a 19 anos,1\n"
        # 2020, a partir da linha 9.919: semana ↔ evento e código ↔ descrição da faixa etária
        + "66007,Anta,66,Salta,2020,Dengue,4,De 10 a 14 anos,5,3\n"
        # linha normal, que não pode ser mexida
        + "14014,Capital,14,Córdoba,2020,10,Dengue,8,De 25 a 34 anos,2\n"
    ).encode()
    norm, rel, _ = _norm(conteudo)
    assert rel["linhas_descartadas"] == 0 and int(norm["case_count"].sum()) == 6
    assert rel["linhas_com_colunas_trocadas"] == {
        "province_code/province_name": 1,
        "epi_week/event_name": 1,
        "age_group_code/age_group_desc": 1,
    }
    ba, anta, cordoba = norm.to_dict("records")
    assert ba["province_code"] == "06" and ba["province_name"] == "Buenos Aires"
    assert anta["epi_week"] == 4 and anta["event_name"] == "Dengue"
    assert anta["age_group_code"] == "05" and anta["age_group_desc"] == "De 10 a 14 anos"
    assert (
        cordoba["epi_week"] == 10
        and cordoba["age_group_code"] == "08"
        and not pd.isna(cordoba["province_name"])
    )


def test_provincia_sem_dado_vira_a_desconhecida():
    conteudo = (
        CABECALHO_ANTIGO
        + "00,*sin dato*,0,*sin dato*,2020,10,Dengue,8,De 25 a 34 anos,1\n"
        + "00,(en blanco),00,(en blanco),2020,6,Dengue,-,Sin Especificar,1\n"
    ).encode()
    norm, rel, _ = _norm(conteudo)
    assert norm["province_code"].tolist() == ["99", "99"] and rel["linhas_descartadas"] == 0


def test_ano_com_n_e_bom_no_cabecalho():
    assert ar._chave("﻿Año ") == "ano" and ar._chave('"anio_min"') == "anio_min"


def test_totais_e_anos_cobertos():
    b, _, _ = _norm(CSV_2025)
    assert ar.totais_por_ano(b) == {2025: {"linhas": 2, "casos": 5}, 2026: {"linhas": 1, "casos": 5}}


def test_esquema_desconhecido_falha_com_as_colunas_do_arquivo():
    df, _ = ar.ler_tabela(b"a,b\n1,2\n", "csv")
    try:
        ar.normalizar(df)
    except ValueError as e:
        assert "province_code" in str(e) and "['a', 'b']" in str(e)
    else:
        raise AssertionError("esperava ValueError")


def test_xlsx():
    try:
        import openpyxl  # noqa: F401
    except ImportError:
        print("     (openpyxl ausente nesta imagem: teste de XLSX pulado)")
        return
    import pandas as pd

    df, _ = ar.ler_tabela(CSV_2018, "csv")
    buffer = io.BytesIO()
    df.rename(columns={"ano": "año"}).to_excel(buffer, index=False)
    norm, rel = ar.normalizar(ar.ler_tabela(buffer.getvalue(), "xlsx")[0])
    assert rel["colunas_origem"]["epi_year"] == "año" and len(norm) == 2
    assert isinstance(pd.__version__, str)


def test_bundle_tls_inclui_o_intermediario_que_a_fonte_nao_envia():
    with open(ar.verificacao_tls(), encoding="utf-8", errors="replace") as f:
        conteudo = f.read()
    assert "BEGIN CERTIFICATE" in conteudo
    intermediario = ar._INTERMEDIARIO.read_text(encoding="utf-8").split("-----BEGIN CERTIFICATE-----")[1]
    assert intermediario.strip()[:60] in conteudo


def test_formato_pela_extensao():
    assert ar.formato_do_recurso("https://x/a.xlsx", "XLS") == "xlsx"
    assert ar.formato_do_recurso("https://x/a.csv", "CSV") == "csv"
    assert ar.formato_do_recurso("https://x/a.xls", "XLS") is None


def test_origem_do_ckan_ignora_xls():
    pacote = {
        "success": True,
        "result": {
            "resources": [
                {
                    "id": "a1",
                    "name": "2018 xls",
                    "url": "https://x/a.xls",
                    "format": "XLS",
                    "last_modified": "1",
                },
                {"id": "b2", "name": "2018", "url": "https://x/b.csv", "format": "CSV", "last_modified": "2"},
            ]
        },
    }
    o = ar.origem_do_ckan(pacote)
    assert list(o.recursos) == ["b2"] and len(o.ignorados) == 1
    try:
        ar.origem_do_ckan({"success": False})
    except ar.OrigemIndisponivel:
        pass
    else:
        raise AssertionError("esperava OrigemIndisponivel")


# ---------------------------------------------------------------- 1.2 plano


def _meta(lm, anos, **bronze):
    m = {"origem_last_modified": lm, "anos": ",".join(map(str, anos)), "nome": "x", "objeto": "x.csv"}
    m["totais"] = json.dumps({str(a): {"linhas": 1, "casos": 10} for a in anos})
    m.update({f"bronze_{a}": v for a, v in bronze.items()})
    return m


def test_download_so_do_novo_ou_republicado():
    origem = ar.Origem(
        recursos={
            "novo": ar.Recurso("novo", "n", "u", "csv", "2026-11-02"),
            "igual": ar.Recurso("igual", "i", "u", "csv", "2025-01-06"),
            "mudou": ar.Recurso("mudou", "m", "u", "csv", "2025-05-05"),
        }
    )
    landing = {
        "igual": _meta("2025-01-06", [2024]),
        "mudou": _meta("2025-01-01", [2024]),
        "sumiu": _meta("1", [2019]),
    }
    p = ar.planejar_download(origem, landing)
    assert [d["id"] for d in p.baixar] == ["mudou", "novo"] and p.apagar == ["sumiu"]
    assert ar.planejar_download(
        ar.Origem(recursos={"igual": origem.recursos["igual"]}), {"igual": landing["igual"]}
    ).vazio()


def test_arquivos_sobrepostos_vale_o_mais_recente_por_ano():
    # os quatro arquivos reais que cobrem 2023 e 2024, mais os dois de 2025
    landing = {
        "19075374": _meta("2024-06-10", [2023]),
        "1b18a1ff": _meta("2025-01-06", [2024]),
        "6ab1d526": _meta("2025-01-15", [2024]),
        "e57edd84": _meta("2025-05-05", [2024]),
        "937f34bc": _meta("2026-01-12", [2025]),
        "33e12e9f": _meta("2026-11-02", [2025, 2026]),
    }
    assert ar.vigentes_por_ano(landing) == {
        2023: "19075374",
        2024: "e57edd84",
        2025: "33e12e9f",
        2026: "33e12e9f",
    }
    p = ar.planejar_carga(landing, anos_na_bronze=set())
    assert [d["ano"] for d in p.carregar] == [2023, 2024, 2025, 2026]
    assert {d["ano"]: d["recurso_id"] for d in p.carregar}[2024] == "e57edd84"
    assert p.descartados[2024] == ["1b18a1ff", "6ab1d526"]  # não somados
    texto = ar.explicar_carga(landing, p)
    assert "e57edd84" in texto and "1b18a1ff, 6ab1d526" in texto


def test_ano_ja_carregado_sai_do_plano_e_ano_sem_arquivo_sai_da_bronze():
    landing = {"a": _meta("2025-05-05", [2024], **{"2024": "2025-05-05"}), "b": _meta("2026-11-02", [2025])}
    p = ar.planejar_carga(landing, anos_na_bronze={2019, 2024})
    assert [d["ano"] for d in p.carregar] == [2025] and p.remover_da_bronze == [2019]


def test_vigente_novo_recarrega_o_ano():
    landing = {
        "antigo": _meta("2026-01-12", [2025], **{"2025": "2026-01-12"}),
        "novo": _meta("2026-11-02", [2025, 2026]),
    }
    p = ar.planejar_carga(landing, anos_na_bronze={2025})
    assert {d["ano"]: d["recurso_id"] for d in p.carregar} == {2025: "novo", 2026: "novo"}


def test_empate_de_publicacao_e_estavel():
    landing = {"b": _meta("2020-01-01", [2018]), "a": _meta("2020-01-01", [2018])}
    assert ar.vigentes_por_ano(landing) == {2018: "a"}


# ---------------------------------------------------------------- 1.3 landing e bronze (falsos)


class BlobFalso:
    def __init__(self, bucket, nome):
        self.bucket, self.name, self.metadata = bucket, nome, None

    def upload_from_string(self, conteudo, content_type=None, timeout=None):
        self.bucket.objetos[self.name] = (conteudo, dict(self.metadata or {}))

    def exists(self):
        return self.name in self.bucket.objetos

    def reload(self):
        self.metadata = dict(self.bucket.objetos[self.name][1])

    def patch(self):
        conteudo, _ = self.bucket.objetos[self.name]
        self.bucket.objetos[self.name] = (conteudo, dict(self.metadata))

    def delete(self):
        del self.bucket.objetos[self.name]


class BucketFalso:
    name = "bucket-teste"

    def __init__(self):
        self.objetos = {}

    def blob(self, nome):
        b = BlobFalso(self, nome)
        if nome in self.objetos:
            b.metadata = dict(self.objetos[nome][1])
        return b

    def list_blobs(self, prefix):
        return [self.blob(n) for n in sorted(self.objetos) if n.startswith(prefix)]


class SessaoFalsa:
    def __init__(self, conteudo):
        self.conteudo = conteudo

    def get(self, url, **kw):
        return SimpleNamespace(content=self.conteudo, raise_for_status=lambda: None)


def test_download_grava_normalizados_por_ano_e_o_original_com_estado():
    bucket = BucketFalso()
    rec = {
        "id": "33e12e9f",
        "nome": "SE 1 2025 - SE 42 2026",
        "url": "u",
        "formato": "csv",
        "last_modified": "2026-11-02",
    }
    out = ar.baixar_para_landing(SessaoFalsa(CSV_2025), bucket, rec)
    assert out["anos"] == [2025, 2026]
    pre = "landing/hml/argentina/dengue/"
    assert f"{pre}normalizado/33e12e9f/2025.csv" in bucket.objetos
    meta = ar.listar_landing(bucket)["33e12e9f"]
    assert meta["anos"] == "2025,2026" and meta["origem_last_modified"] == "2026-11-02"
    assert json.loads(meta["totais"])["2025"] == {"linhas": 2, "casos": 5}
    assert not any(k.startswith("bronze_") for k in meta)  # ainda não carregado


def test_marcar_so_com_a_mesma_versao_e_apagar_do_landing():
    bucket = BucketFalso()
    rec = {"id": "r1", "nome": "n", "url": "u", "formato": "csv", "last_modified": "2026-11-02"}
    ar.baixar_para_landing(SessaoFalsa(CSV_2025), bucket, rec)
    ar.marcar_carregado(bucket, 2025, "r1", "2026-11-02", "r1.csv")
    assert ar.listar_landing(bucket)["r1"]["bronze_2025"] == "2026-11-02"
    try:
        ar.marcar_carregado(bucket, 2026, "r1", "2026-01-01", "r1.csv")
    except ValueError:
        pass
    else:
        raise AssertionError("esperava ValueError: versão mudou durante a carga")
    apagados = ar.apagar_do_landing(bucket, "r1", ar.listar_landing(bucket)["r1"])
    assert len(apagados) == 3 and not bucket.objetos


def test_validacao_reprova_contagem_divergente_e_aprova_igual():
    ar.validar_contagens(2025, {"linhas": 2, "casos": 5}, {"linhas": 2, "casos": 5})
    try:
        ar.validar_contagens(2025, {"linhas": 2, "casos": 5}, {"linhas": 2, "casos": 4})
    except ValueError as e:
        assert "casos" in str(e)
    else:
        raise AssertionError("esperava ValueError")


class BigQueryFalso:
    """Guarda a partição de cada ano como (linhas, casos); só o que a carga usa."""

    def __init__(self, particoes=None):
        self.particoes = dict(particoes or {})  # ano → {"recurso": str, "linhas": int, "casos": int}
        self.staging = None
        self.apagadas = []

    def query(self, sql, job_config=None):
        import re

        def resultado(linhas):
            return SimpleNamespace(result=lambda: linhas, job_id="j", num_dml_affected_rows=0)

        ano = re.search(r"epi_year = (\d+)", sql)
        if sql.startswith("SELECT recurso_id"):
            p = self.particoes.get(int(ano.group(1)))
            return resultado(
                [SimpleNamespace(recurso_id=p["recurso"], n=p["linhas"], casos=p["casos"])] if p else []
            )
        if sql.startswith("SELECT COUNT(*) linhas"):
            p = self.particoes.get(int(ano.group(1)), {"linhas": 0, "casos": 0})
            return resultado([SimpleNamespace(linhas=p["linhas"], casos=p["casos"])])
        if job_config is not None and getattr(job_config, "destination", None):
            alvo = int(str(job_config.destination).rsplit("$", 1)[1])
            rid = next(q.value for q in job_config.query_parameters if q.name == "rid")
            self.particoes[alvo] = {"recurso": rid, **self.staging}
        return resultado([])

    def load_table_from_uri(self, uri, staging, job_config=None):
        conteudo = self.bucket.objetos[uri.split("/", 3)[3]][0]
        linhas = conteudo.strip().splitlines()[1:]
        self.staging = {"linhas": len(linhas), "casos": sum(int(x.rsplit(",", 1)[1]) for x in linhas)}
        return SimpleNamespace(result=lambda: None, output_rows=len(linhas))

    def delete_table(self, nome, not_found_ok=False):
        self.apagadas.append(nome)


def test_carga_substitui_a_particao_pelo_arquivo_vigente_e_valida():
    try:
        from google.cloud import bigquery  # noqa: F401
    except ImportError:
        print("     (google-cloud-bigquery ausente: teste da carga pulado)")
        return
    bucket = BucketFalso()
    rec = {"id": "novo", "nome": "n", "url": "u", "formato": "csv", "last_modified": "2026-11-02"}
    ar.baixar_para_landing(SessaoFalsa(CSV_2025), bucket, rec)
    meta = ar.listar_landing(bucket)["novo"]
    # a partição de 2025 vinha de um arquivo mais antigo, com outro total
    bq = BigQueryFalso({2025: {"recurso": "antigo", "linhas": 9, "casos": 99}})
    bq.bucket = bucket
    out = ar.carregar_ano_na_bronze(
        bq, bucket, {"ano": 2025, "recurso_id": "novo", "versao": "2026-11-02"}, meta, "p"
    )
    assert bq.particoes[2025] == {"recurso": "novo", "linhas": 2, "casos": 5}  # substituída, não somada
    assert out["esperado"] == out["obtido"] == {"linhas": 2, "casos": 5}
    ar.validar_contagens(2025, out["esperado"], out["obtido"])
    assert bq.apagadas == ["p.bronze_hml._stg_argentina_2025"]  # a staging some


def test_ddl_da_bronze_particionada_por_ano():
    ddl = ar.ddl_tabela_bronze("p", "bronze_hml")
    assert "`p.bronze_hml.bronze_dengue_argentina_arquivos`" in ddl
    assert "PARTITION BY RANGE_BUCKET(epi_year" in ddl and "recurso_versao" in ddl


if __name__ == "__main__":
    failures = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"ok   {name}")
            except Exception as exc:  # noqa: BLE001
                failures += 1
                print(f"FAIL {name}: {exc!r}")
    sys.exit(1 if failures else 0)
