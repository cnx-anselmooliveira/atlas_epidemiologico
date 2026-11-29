# Proposal

## Why

O Atlas cobre só o Brasil, mas o projeto já tem dados de dengue da Argentina no BigQuery. A carga dos microdados foi feita uma única vez, em 23/09/2026, e o dbt vai até uma gold por departamento. Falta o resto: atualização automática, gold por província para os modelos, treino, exportação e site. A Argentina é o primeiro país depois do Brasil, então esta mudança também cria no site e na API a dimensão de país, que os próximos países vão reaproveitar.

## What Changes

- **Ingestão automática da Argentina (`ingestao_argentina`).**
  - **Fonte:** o dataset público "Vigilancia de las enfermedades por virus del Dengue y Zika" (datos.salud.gob.ar, CKAN, CC BY 4.0), por departamento e província de residência, semana epidemiológica e faixa etária.
  - **Espelho:** os arquivos vão para o landing no bucket e daí para uma bronze por ano, no mesmo padrão do SINAN. A verificação roda uma vez por dia; sem arquivo novo, termina sem carregar nada.
  - **Arquivos que se sobrepõem** (2023–2024, 2024 e 2024–2025, por exemplo): vale o mais recente que cobre cada ano.
- **Gold por província e semana (`gold_dengue_casos_provincia_semanal_argentina`).**
  - **Série regular:** as 24 jurisdições (23 províncias e CABA) × todas as semanas, com zero nas semanas sem caso.
  - **Covariáveis:** população (INDEC) e incidência por 100 mil habitantes.
  - **Agregado nacional:** uma gold da Argentina por semana.
  - **Compatibilidade:** o esquema é compatível com a gold de UFs do Brasil, então os modelos rodam sem mudança de lógica.
- **Fluxo diário `etl_argentina`:** ingestão → dbt da Argentina → decisão de treino → orquestrador da previsão da Argentina → exportação. É o mesmo desenho da `etl_brasil`, inclusive o treino no Cloud Run.
- **Previsão por país.** O treino, o experimento no MLflow, os modelos registrados e a exportação passam a carregar o país:
  - **experimento:** `atlas/dengue-forecast-ar`;
  - **modelos registrados:** `atlas-ar-<modelo>-h<H>`;
  - **exportação:** coluna `country` nas tabelas `forecast_*`.

  O Brasil continua com os mesmos nomes (`atlas/dengue-forecast-br`, `atlas-br-*`). As linhas atuais recebem `country = 'BRA'`.
- **API por país.**
  - **Séries:** rotas de casos por país e região.
  - **Previsão:** filtro de país.
  - **Geometria:** uma rota que devolve o GeoJSON das regiões do país a partir do BigQuery, guardado no cache Redis da API. As geometrias das províncias argentinas entram no BigQuery por esta mudança: hoje só há 88 departamentos argentinos.
- **Site com seletor de país.** As páginas `/serie-historica`, `/mapa` e `/previsao` ganham um seletor com as bandeiras (SVG, alta definição), no design system atual.
  - **Clicáveis:** Brasil e Argentina.
  - **Visíveis e não clicáveis ("em breve"):** os demais países da América do Sul (Bolívia, Chile, Colômbia, Equador, Guiana, Paraguai, Peru, Suriname, Uruguai e Venezuela).
  - **Por país:** textos, fontes e regiões (UF ou província). Os números de países diferentes não são comparados entre si, porque as definições de caso diferem.

## Capabilities

### New Capabilities
- `argentina-ingestion`: espelho do dataset de vigilância de dengue da Argentina no landing e na bronze, com detecção de arquivos novos, regra para arquivos que se sobrepõem, validação e verificação única por dia.
- `argentina-gold-dataset`: gold da Argentina por província e semana, e o agregado nacional, com série regular, população, incidência e definição de caso documentada, no mesmo contrato da gold de UFs do Brasil.
- `etl-argentina-orchestration`: o fluxo diário da Argentina (ingestão, dbt, decisão de treino, treino e exportação) e as condições de cada etapa.
- `country-forecast`: treino, registro, comparação e exportação da previsão separados por país (experimento, nomes registrados, coluna `country`), mantendo o Brasil como está.
- `country-data-api`: a API servindo séries, previsões e geometrias por país, com o cache Redis para as geometrias.
- `country-selector`: o seletor de país com bandeiras e o comportamento das páginas de série histórica, mapa e previsão para cada país.

### Modified Capabilities
<!-- Nenhuma: as capabilities relacionadas (gold-data-api, forecast-page, etl-brasil-orchestration) ainda estão em changes não arquivadas, sem spec principal em openspec/specs/. -->

## Impact

- **Dados (dbt):** os models `bronze_dengue_argentina` (passa a ler a bronze carregada pela ingestão), a silver por província, as duas golds novas e os seeds de população por província e de províncias (siglas ISO 3166-2:AR). Também entra a tabela das geometrias das províncias (fonte: Instituto Geográfico Nacional).
- **Airflow:**
  - DAGs `ingestao_argentina`, `dbt_argentina`, `etl_argentina` e `atlas_dengue_forecast_ar`;
  - módulos em `airflow/dags/atlas_ingest/`;
  - exportação (`process_forecast_export_atlas`) com país;
  - testes.
- **ML:**
  - `atlas_ml.forecast` com país (tabela, experimento, prefixo de registro);
  - parâmetro `pais` nos notebooks dos modelos;
  - `atlas-ml treinar-todos --pais`.
- **BigQuery `forecast_*`:** coluna `country` nas tabelas e nas visões `forecast_current_*`, com as linhas atuais preenchidas com `BRA`.
- **Backend:** rotas por país, filtro de país na previsão e rota de geometria com cache Redis.
- **Frontend:**
  - componente do seletor e bandeiras SVG em `public/`;
  - lista de províncias;
  - páginas de série, mapa e previsão;
  - mapa com geometria pela API;
  - mock do backend e testes.
- **Dependência:** a página de qualidade dos dados, ainda sem commit, mexe em `gold.ts`, `tables.py`, `fixtures.mjs` e nos testes de páginas. Ela entra antes desta mudança.
- **Fora do escopo:**
  - os outros países sul-americanos (só aparecem não clicáveis);
  - a página de qualidade dos dados para a Argentina;
  - comparar números entre países;
  - departamentos argentinos no mapa e na previsão;
  - trocar a geometria do Brasil, que continua como arquivo do site.
