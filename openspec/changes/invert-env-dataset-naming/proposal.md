# Proposal

## Why

O padrão de nomes do BigQuery da equipe é: dev consome `bronze_dev`, `silver_dev` e `gold_dev`; hml consome `bronze_hml`, `silver_hml` e `gold_hml`; produção usa os nomes limpos `bronze`, `silver` e `gold`. A `add-env-data-isolation` adotou a regra inversa (dev com os nomes limpos e prod com `_prod`), então hoje os datasets limpos guardam os dados de dev e produção iria para `*_prod`, fora do padrão. Nenhum `*_prod` existe ainda, então este é o momento de corrigir: antes do primeiro deploy de produção.

## What Changes

- **BREAKING — nova regra de sufixo, derivada de `ATLAS_ENV`:** `dev` → `_dev`, `hml` → `_hml`, `prod` → sem sufixo. Vale para `bronze`, `silver`, `gold` e `forecast` (o `forecast` segue a mesma regra das camadas). Os datasets de origem só de leitura (`microdados` e afins) e o `adhoc` não mudam.
- **BREAKING — landing do SINAN com a mesma regra** (decisão do usuário): dev em `landing/dev/sinan/dengue/`, hml em `landing/hml/sinan/dengue/` (como hoje), prod em `landing/sinan/dengue/`.
- **A regra fica em todos os lugares que a repetem hoje:** `atlas_ingest/ambiente.py`, a macro `generate_schema_name` e a fonte `sinan_opendatasus` do dbt, `atlas_ml.forecast.dataset.cases_table` e a função `tabela_gold` dos notebooks (`_ferramentas/comum.py` e as células sincronizadas).
- **Exportação e backend deixam de montar o nome no stack:** a exportação e o backend derivam `forecast`/`gold` do `ATLAS_ENV` (as variáveis `ATLAS_FORECAST_DATASET`, `BQ_DATASET_GOLD` e `BQ_DATASET_FORECAST` continuam como override). Hoje o `docker-compose.yml` monta `gold_${ATLAS_ENV}`, que em prod daria `gold_prod`.
- **Migração de dev, uma vez** (decisão do usuário: "esvaziar os limpos"): copiar as tabelas de `bronze`, `silver`, `gold` e `forecast` para `*_dev`, recriar as views em `*_dev`, mover o landing de dev (com a metadata de estado) para `landing/dev/sinan/dengue/` e depois apagar tabelas e views dos datasets limpos e o landing antigo, para produção começar vazia.
- **hml não muda:** mesmos datasets e mesmo landing.

## Capabilities

### New Capabilities
<!-- Nenhuma. -->

### Modified Capabilities
- `env-data-isolation`: muda o sufixo de cada ambiente (dev `_dev`, prod sem sufixo) nos datasets e no landing, o cenário de "dev intocado" vira a migração de dev, e a garantia de isolamento passa a citar os nomes novos. A capability vem da `add-env-data-isolation`, ainda não arquivada: ela precisa ser arquivada antes desta para o delta aplicar sobre `openspec/specs/env-data-isolation/`.

## Impact

- Código: `airflow/dags/atlas_ingest/ambiente.py`, `airflow/dags/atlas_ingest/sinan.py` (docstrings), `airflow/dags/process_forecast_export_atlas.py`, `airflow/dags/dbt_brasil.py` (docstring), `airflow/dags/utfpr_dengue/macros/generate_schema_name.sql`, `airflow/dags/utfpr_dengue/models/sources.yaml`, `ml/src/atlas_ml/forecast/dataset.py`, `ml/notebooks/_ferramentas/comum.py` e os seis notebooks, `backend/app/config.py`.
- Stack e config: `docker-compose.yml` (sai `gold_${ATLAS_ENV}`/`forecast_${ATLAS_ENV}`, entra `ATLAS_ENV` no backend), `.env.example`, `platform/compose.dev.yml` (backend local passa a ler `gold_dev`/`forecast_dev`).
- Testes: `airflow/tests/test_etl_brasil.py`, `airflow/tests/test_sinan_ingest.py`, `airflow/tests/test_dags.py`, `ml/tests/forecast/test_dataset.py`, `ml/tests/notebooks/test_dados_comum.py`, testes do backend.
- Docs: `airflow/README.md`, `ml/README.md`, `backend/README.md`, `deploy/README.md`, `airflow/dags/utfpr_dengue/README.md`, `CHANGELOG.md`.
- Operação: datasets novos `bronze_dev`, `silver_dev`, `gold_dev`, `forecast_dev`; cópia das tabelas (custo de armazenamento, sem custo de consulta); os datasets limpos ficam vazios até o primeiro run de prod. Quem lê os datasets limpos fora do repositório (app legado, painéis) perde os dados.
- Fora do escopo: nomes no MLflow (`atlas-br-...-h<H>_dev`, já seguem o padrão), `forecast/<ambiente>/`, `dbt_docs/<ambiente>/` e `cosmos_cache/<ambiente>/` no bucket.
