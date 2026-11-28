# Design

## Context

Veja proposal.md (Why). Estado observado em 2026-11-28:

- A regra "sufixo vazio em dev, `_<ambiente>` em hml e prod" está escrita em cinco lugares: `airflow/dags/atlas_ingest/ambiente.py` (`sufixo`, `prefixo_landing`), a macro `atlas_sufixo_ambiente` em `utfpr_dengue/macros/generate_schema_name.sql`, o Jinja do `schema` da fonte `sinan_opendatasus` em `models/sources.yaml`, `atlas_ml.forecast.dataset.cases_table` e `tabela_gold` em `ml/notebooks/_ferramentas/comum.py` (copiada nas células `comum` dos seis notebooks por `sincronizar_comum.py`).
- O MLflow já usa a regra que a equipe quer: `REGISTERED_SUFFIXES = {"dev": "_dev", "hml": "_hml", "prod": ""}` (`atlas_ml.forecast.base`, `etl_brasil.SUFIXOS_REGISTRO`, `comum.SUFIXOS_REGISTRO`).
- A exportação lê `ATLAS_FORECAST_DATASET` (padrão `forecast`) e o backend lê `BQ_DATASET_GOLD`/`BQ_DATASET_FORECAST` (padrões `gold`/`forecast`). O `docker-compose.yml` monta `forecast_${ATLAS_ENV}` e `gold_${ATLAS_ENV}`; o `platform/compose.dev.yml` não define nada, então o backend local lê `gold`/`forecast`.
- Datasets no projeto: `bronze`, `silver`, `gold`, `forecast` (dados de dev), `bronze_hml`, `silver_hml`, `gold_hml`, `forecast_hml`, `microdados`, `adhoc`. Nenhum `*_prod`, nenhum `*_dev`.
- Os datasets limpos têm tabelas e views: `bronze` tem 9 views sobre `microdados` e 6 tabelas (5 seeds e `sinan_dengue_opendatasus`, agrupada por `SG_UF_NOT`); `silver` tem 6 tabelas e 1 view (`silver_populacao_uf_anual`); `gold` tem 17 tabelas; `forecast` tem 6 tabelas (5 particionadas por `exported_at`) e 6 views `forecast_current_*` que citam o dataset pelo nome.
- O estado do sync do SINAN fica na metadata customizada de cada `.csv.zip` do landing.

## Goals / Non-Goals

**Goals:**
- Uma regra só, igual à do MLflow: `dev` → `_dev`, `hml` → `_hml`, `prod` → sem sufixo, para datasets e landing.
- Sem `ATLAS_ENV`, cair em dev (`*_dev`), nunca nos nomes de prod.
- Dev não perde histórico nem paga uma recarga completa.

**Non-Goals:**
- Mexer em hml (nomes e dados ficam iguais).
- Criar o stack de prod ou fazer a primeira carga de prod.
- Renomear `forecast/<ambiente>/`, `dbt_docs/<ambiente>/`, `cosmos_cache/<ambiente>/` ou nomes do MLflow.
- Unificar as cinco cópias da regra num pacote compartilhado (o dbt, as DAGs, o `atlas_ml` e os notebooks autocontidos não têm um lugar comum hoje).

## Decisions

1. **Sufixo como tabela explícita, não como "vazio em X".** Nos cinco lugares a regra vira o mapa `{"dev": "_dev", "hml": "_hml", "prod": ""}` (em Jinja, um dict). É o mesmo formato do `REGISTERED_SUFFIXES`, então quem lê um reconhece o outro, e qualquer ambiente fora do mapa continua sendo erro. Alternativa descartada: `"" if amb == "prod" else f"_{amb}"`, que repete a forma da regra antiga e esconde qual ambiente é a exceção.

2. **Landing pela mesma regra:** `landing/{amb}/sinan/dengue/` para dev e hml e `landing/sinan/dengue/` para prod. Os prefixos não se sobrepõem (`landing/sinan/` não é prefixo de `landing/dev/` nem de `landing/hml/`), então a listagem de prod nunca vê objetos de outro ambiente.

3. **Exportação e backend derivam do `ATLAS_ENV`; as variáveis viram override.** A exportação usa `ATLAS_FORECAST_DATASET` se definida, senão `ambiente.dataset("forecast")`. O backend ganha `atlas_env` (padrão `dev`) e calcula `gold`/`forecast` pela mesma regra quando `BQ_DATASET_GOLD`/`BQ_DATASET_FORECAST` não vierem. O `docker-compose.yml` passa `ATLAS_ENV` ao backend e deixa de definir as três variáveis. Alternativa descartada: manter no compose e escrever `gold${SUFIXO}` com uma variável `SUFIXO` por stack, porque seria um segundo valor a manter coerente com `ATLAS_ENV` (o problema que a `add-env-data-isolation` evitou). A regra fica duplicada no backend, mas é um mapa de três linhas com teste.

4. **Migração de dev por cópia, não por recarga.** Tabelas com `bq cp` (mesma location `US`, sem custo de consulta, mantém partição e cluster); views recriadas no dataset novo, porque uma view copiada continuaria apontando para o dataset antigo: as do dbt com `dbt run --select config.materialized:view` em `ATLAS_ENV=dev`, as do `forecast` com `forecast_ddl.garantir_dataset` para `forecast_dev`. Ordem de cópia `bronze` → `silver` → `gold` → `forecast`, para a última modificação da gold ficar depois da bronze e a `decidir_dbt` da `etl_brasil` não rodar o dbt sem necessidade. Alternativa descartada: rodar a `etl_brasil` em dev do zero (download de alguns GB, ~9 GiB de dbt e horas de treino) por nada.

5. **Landing de dev movido com a metadata.** `gcloud storage mv gs://ppgcc-bucket/landing/sinan/dengue/* gs://ppgcc-bucket/landing/dev/sinan/dengue/` (cópia dentro do bucket preserva a metadata customizada). Conferência: a metadata `origem_etag`/`origem_last_modified` de cada objeto igual antes e depois, e uma execução da ingestão em dev sem nenhum download.

6. **Esvaziar os limpos depois que dev funciona nos nomes novos.** Apagar tabelas e views de `bronze`, `silver`, `gold` e `forecast`, mantendo os datasets (e as permissões deles) para prod. Só depois da conferência de dev e de uma checagem de quem mais lê esses datasets.

## Risks / Trade-offs

- [Alguém de fora do repositório lê os datasets limpos (app legado da VPS, painéis, consultas salvas)] → Antes de apagar, consultar `region-us.INFORMATION_SCHEMA.JOBS_BY_PROJECT` dos últimos 30 dias por jobs que citam `bronze`, `silver`, `gold` ou `forecast` e listar os principais; mostrar ao usuário e só apagar com a aprovação dele.
- [Código novo rodando em dev antes da cópia: a ingestão veria o landing de dev vazio e baixaria tudo; o dbt criaria `*_dev` do zero] → Pausar a `etl_brasil`, a `ingestao_sinan_brasil` e a `dbt_brasil` no Airflow local durante a migração; migrar os dados antes de subir a imagem nova em dev.
- [Uma cópia da regra esquecida (por exemplo uma célula de notebook)] → Testes de cada cópia para os três ambientes, `sincronizar_comum.py --verificar` no CI e um `rg` final por `if env == "dev"`/`amb == 'dev'` nos lugares da regra.
- [Apagar os limpos é irreversível] → Só depois da conferência de contagens em `*_dev`; a time travel do BigQuery (7 dias) ainda permite restaurar uma tabela apagada por engano.
- [Custo de armazenamento duplicado até esvaziar] → Curto; os limpos são esvaziados no fim da mesma migração.
- [Testes da `add-env-data-isolation` assumem dev sem sufixo] → Atualizados nesta mudança; nenhum teste antigo fica valendo a regra velha.

## Migration Plan

1. Implementar e testar a regra nova em todos os lugares (sem deploy).
2. Pausar as DAGs de dados no Airflow de dev.
3. Criar `bronze_dev`, `silver_dev`, `gold_dev`, `forecast_dev` (location `US`), copiar as tabelas na ordem da decisão 4 e conferir as contagens.
4. Mover o landing de dev e conferir a metadata.
5. Subir o código novo em dev, recriar as views em `*_dev`, despausar e rodar a `etl_brasil` uma vez (esperado: nada a baixar, dbt e treino pulados ou rápidos); conferir o site local lendo `gold_dev`/`forecast_dev`.
6. Checar leitores externos dos datasets limpos e, com a aprovação do usuário, apagar as tabelas e views deles.
7. Promover para hml pelo fluxo de PR e conferir que hml continua lendo e escrevendo `*_hml`.

Rollback antes do passo 6: voltar o código e mover o landing de volta; os limpos continuam intactos. Depois do passo 6: restaurar pela time travel (até 7 dias) ou recopiar de `*_dev`.

Ordem com a `add-env-data-isolation`: arquivar aquela mudança antes de arquivar esta, para o delta de `env-data-isolation` aplicar sobre a spec principal.
