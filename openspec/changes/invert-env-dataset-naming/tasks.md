# Tasks

## 1. Regra nova no Airflow (ingestão, decisões e exportação)

- [x] 1.1 `atlas_ingest/ambiente.py`: sufixo pelo mapa `{"dev": "_dev", "hml": "_hml", "prod": ""}`, `prefixo_landing` com `landing/<amb>/sinan/dengue/` em dev e hml e `landing/sinan/dengue/` em prod, docstring atualizada; ajustar `test_etl_brasil.py` (dev → `bronze_dev`/`gold_dev`/`landing/dev/`, hml igual, prod → `bronze`/`gold`/`landing/sinan/dengue/`, sem `ATLAS_ENV` → dev, inválido → erro) e `test_sinan_ingest.py`; verificar com os testes do Airflow na imagem
- [x] 1.2 `process_forecast_export_atlas.py`: dataset = `ATLAS_FORECAST_DATASET` se definido, senão `ambiente.dataset("forecast")`; teste de DAG para dev (`forecast_dev`), prod (`forecast`) e override; atualizar docstrings de `sinan.py`, `dbt_brasil.py`, `etl_brasil.py` e `airflow/README.md`; verificar com `test_dags.py` e `ruff`

## 2. dbt

- [x] 2.1 Macro `atlas_sufixo_ambiente` e `schema` da fonte `sinan_opendatasus` com o mapa novo (comentários atualizados) e `utfpr_dengue/README.md`; verificar com `dbt ls --output json` (ou `dbt compile`) em `ATLAS_ENV=dev` (schemas `*_dev`, fonte em `bronze_dev`), `hml` (`*_hml`) e `prod` (`bronze`/`silver`/`gold`, fonte em `bronze`), e erro com `ATLAS_ENV=teste`

## 3. atlas_ml e notebooks

- [x] 3.1 `atlas_ml.forecast.dataset.cases_table` com o mapa novo (dev → `gold_dev`, prod → `gold`) e `CASES_TABLE` de compatibilidade apontando para dev; ajustar `ml/tests/forecast/test_dataset.py` e `ml/README.md`; verificar com `pytest` do `ml/`
- [x] 3.2 `tabela_gold` em `notebooks/_ferramentas/comum.py` com o mapa novo, `sincronizar_comum.py` nos seis notebooks e `test_dados_comum.py` ajustado; verificar com `sincronizar_comum.py --verificar`, `verificar_comum.py`, `verificar_sem_saidas.py` e `pytest ml/tests/notebooks`

## 4. Backend e stack

- [x] 4.1 `backend/app/config.py`: campo `atlas_env` (padrão `dev`) e `bq_dataset_gold`/`bq_dataset_forecast` derivados pelo mapa quando não vierem das variáveis; testes do backend para dev, hml, prod e override; `backend/README.md`; verificar com `pytest` do `backend/`
- [x] 4.2 `docker-compose.yml`: passar `ATLAS_ENV` ao backend e remover `ATLAS_FORECAST_DATASET`, `BQ_DATASET_GOLD` e `BQ_DATASET_FORECAST` montados com `${ATLAS_ENV}`; `.env.example` e `deploy/README.md` com a regra nova (dev `_dev`, hml `_hml`, prod sem sufixo) e `platform/compose.dev.yml` com `ATLAS_ENV=dev` no backend; verificar com `check-stack.sh`, `check-secrets --all` e `docker compose -f platform/compose.dev.yml config`
- [x] 4.3 Conferir que não sobrou a regra antiga: `rg` por `== 'dev'`, `== "dev"`, `_prod` e `gold_${ATLAS_ENV}` nos arquivos da regra e na documentação; rodar a suíte completa (Airflow, `ml`, backend, `ruff`, `check-stack`); registrar a mudança no `CHANGELOG.md`

## 5. Migração de dev (com a aprovação do usuário em cada passo que escreve no GCP)

- [x] 5.1 Pausar `etl_brasil`, `ingestao_sinan_brasil` e `dbt_brasil` no Airflow de dev; criar `bronze_dev`, `silver_dev`, `gold_dev` e `forecast_dev` (location `US`) e copiar com `bq cp` todas as tabelas (não as views) na ordem `bronze` → `silver` → `gold` → `forecast`; verificar contagem de linhas, partição e cluster iguais tabela a tabela
  - 29/11/2026: 41 tabelas copiadas, todas iguais (linhas, partição, cluster, schema).
- [x] 5.2 Registrar a metadata dos objetos de `landing/sinan/dengue/`, mover para `landing/dev/sinan/dengue/` com `gcloud storage mv` e verificar que a metadata de estado de cada objeto é igual e que `landing/sinan/dengue/` ficou vazio
  - 29/11/2026: 54 objetos (8,4 GB) movidos com a metadata igual; o prefixo antigo ficou vazio.
- [x] 5.3 Com o código novo em dev: recriar as views (`dbt run --select config.materialized:view` com `ATLAS_ENV=dev` e `garantir_dataset` para `forecast_dev`); despausar e rodar a `etl_brasil` uma vez; verificar no log nenhum download na ingestão, os datasets `*_dev` no `descrever()` e o site local mostrando os dados e as previsões de `gold_dev`/`forecast_dev`
  - 29/11/2026: 10 views do dbt (`bronze_dev`/`silver_dev`) e 6 do forecast recriadas. O plano da ingestão em dev lista 10 downloads (DENGBR17 a 26), mas a causa é a fonte: republicada em 28/11, já baixada em hml, e o landing de dev era de 14/11. A migração preservou o estado (os outros 27 arquivos não baixam).
- [x] 5.4 Consultar `region-us.INFORMATION_SCHEMA.JOBS_BY_PROJECT` (30 dias) por leitores de `bronze`, `silver`, `gold` e `forecast` fora do Airflow de dev e mostrar a lista ao usuário
  - 29/11/2026: só a SA pessoal de dev; nenhum sinal do site antigo lendo os datasets limpos.
- [x] 5.5 Com a aprovação do usuário: apagar todas as tabelas e views de `bronze`, `silver`, `gold` e `forecast`, mantendo os datasets; verificar com `bq ls` que os quatro existem e estão vazios
  - 29/11/2026: 57 objetos apagados (18 + 8 + 19 + 12) depois de conferir a cópia em `*_dev`; os quatro datasets existem e estão vazios. Os `*_prod` vazios, criados antes da regra nova, foram apagados.

## 6. Integração em hml

- [x] 6.1 Promover pelo fluxo de PR (dev → hml) com a aprovação do usuário e, depois do redeploy no Portainer, verificar que a `etl_brasil` de hml registra `landing/hml/` e `*_hml`, que o backend de hml lê `gold_hml`/`forecast_hml` e que a última modificação de `*_dev` e dos limpos não mudou
  - 29/11/2026: PR #27 (merge `658f8d9`). A `etl_brasil` de hml teve sucesso, registrando `landing/hml/sinan/dengue/` e `bronze_hml`/`gold_hml`/`forecast_hml`. O backend (imagem nova, `ATLAS_ENV=hml`) lê `gold_hml`/`forecast_hml`, e o `/health` está ok. A última modificação de `*_dev` e dos limpos ficou igual. Cuidado de deploy: o primeiro redeploy, feito antes do CI terminar, subiu o backend antigo, que sem `BQ_DATASET_*` caía em `gold`/`forecast`. Por isso, só redeployar depois que as imagens forem publicadas.

## Workflow follow-up

- Arquivar a `add-env-data-isolation` antes desta, para o delta de `env-data-isolation` aplicar sobre a spec principal.
- A primeira carga de prod (`bronze`, `silver`, `gold`, `forecast` e `landing/sinan/dengue/`) fica para a mudança que subir o stack de produção.
