# Spec Delta

## MODIFIED Requirements

### Requirement: Landing por ambiente
O landing do SINAN SHALL ficar em `gs://ppgcc-bucket/landing/dev/sinan/dengue/` em dev, em `gs://ppgcc-bucket/landing/hml/sinan/dengue/` em hml e em `gs://ppgcc-bucket/landing/sinan/dengue/` em prod.

#### Scenario: Ingestão em hml
- **WHEN** a `ingestao_sinan_brasil` roda em hml
- **THEN** ela compara o OpenDataSUS com `landing/hml/sinan/dengue/` e só escreve nesse prefixo

#### Scenario: Ingestão em dev depois da migração
- **WHEN** a ingestão roda em dev depois que o landing de dev foi movido para `landing/dev/sinan/dengue/` com a metadata de estado
- **THEN** ela lê e escreve só em `landing/dev/sinan/dengue/` e não baixa de novo os anos que não mudaram na origem

#### Scenario: Ingestão em prod
- **WHEN** a `ingestao_sinan_brasil` roda em prod
- **THEN** ela compara o OpenDataSUS com `landing/sinan/dengue/` e não lista nem escreve objetos em `landing/dev/` ou `landing/hml/`

### Requirement: Datasets do BigQuery por ambiente
As camadas escritas pelo Atlas SHALL usar o sufixo do ambiente: `bronze_dev`, `silver_dev`, `gold_dev` e `forecast_dev` em dev; `bronze_hml`, `silver_hml`, `gold_hml` e `forecast_hml` em hml; `bronze`, `silver`, `gold` e `forecast`, sem sufixo, em prod. Os datasets de origem só de leitura SHALL continuar compartilhados. Os datasets novos SHALL ter location `US`.

#### Scenario: dbt em hml
- **WHEN** a `dbt_brasil` roda em hml
- **THEN** seeds e models são escritos em `bronze_hml`, `silver_hml` e `gold_hml`, e a fonte do SINAN é lida de `bronze_hml`

#### Scenario: dbt em dev
- **WHEN** o dbt roda com `ATLAS_ENV=dev`
- **THEN** seeds e models são escritos em `bronze_dev`, `silver_dev` e `gold_dev`, e a fonte do SINAN é lida de `bronze_dev`

#### Scenario: dbt em prod
- **WHEN** o dbt roda com `ATLAS_ENV=prod`
- **THEN** seeds e models são escritos em `bronze`, `silver` e `gold`, e a fonte do SINAN é lida de `bronze`

#### Scenario: Treino e site de hml
- **WHEN** o treino e o backend rodam em hml
- **THEN** o treino lê `gold_hml.gold_dengue_casos_provaveis_uf_semanal`, a exportação escreve em `forecast_hml` e o backend lê `gold_hml` e `forecast_hml`

#### Scenario: Treino e site de prod
- **WHEN** o treino, a exportação e o backend rodam em prod sem variáveis de dataset definidas no stack
- **THEN** o treino lê `gold.gold_dengue_casos_provaveis_uf_semanal`, a exportação escreve em `forecast` e o backend lê `gold` e `forecast`

#### Scenario: Sem ATLAS_ENV
- **WHEN** um componente roda sem `ATLAS_ENV` definido
- **THEN** ele usa os dados de dev (`*_dev` e `landing/dev/`), nunca os datasets sem sufixo de prod

### Requirement: Um ambiente não escreve nos dados de outro
Nenhuma execução em um ambiente SHALL escrever nos caminhos ou datasets de outro ambiente.

#### Scenario: ETL completa em hml
- **WHEN** a `etl_brasil` roda em hml do começo ao fim
- **THEN** a última modificação dos datasets de dev (`*_dev`), dos de prod (sem sufixo) e dos landings de dev e prod não muda

#### Scenario: ETL completa em dev
- **WHEN** a `etl_brasil` roda em dev do começo ao fim
- **THEN** a última modificação de `bronze`, `silver`, `gold`, `forecast`, dos datasets `*_hml` e de `landing/sinan/dengue/` e `landing/hml/` não muda

## ADDED Requirements

### Requirement: Migração dos dados de dev para os nomes novos
Os dados de dev que estavam nos datasets sem sufixo e em `landing/sinan/dengue/` SHALL ser levados para `*_dev` e `landing/dev/sinan/dengue/`, e os datasets sem sufixo e o landing de prod SHALL ficar vazios antes do primeiro run de produção.

#### Scenario: Dev depois da migração
- **WHEN** a migração termina
- **THEN** `bronze_dev`, `silver_dev`, `gold_dev` e `forecast_dev` têm as mesmas tabelas e views que os datasets sem sufixo tinham, com as mesmas contagens de linhas nas tabelas, e o site e o treino de dev funcionam com eles

#### Scenario: Prod começa vazio
- **WHEN** a migração termina
- **THEN** `bronze`, `silver`, `gold` e `forecast` existem sem tabelas nem views e `landing/sinan/dengue/` não tem objetos
