# Spec Delta

## Purpose

Definir onde o treino dos modelos de previsão pode ser disparado no Atlas: só pelo orquestrador, no Cloud Run, sem treino dentro do Airflow da VPS.

## ADDED Requirements

### Requirement: Treino só pelo orquestrador no Cloud Run
O Airflow SHALL disparar o treino dos modelos de previsão só pelo orquestrador, que executa o Cloud Run Job de treino. Nenhuma DAG SHALL treinar modelos de previsão dentro dos componentes do Airflow.

#### Scenario: Lista de DAGs
- **WHEN** alguém abre a lista de DAGs do Airflow de hml
- **THEN** não existe DAG `atlas_forecast_<modelo>`, e a única DAG que treina modelos de previsão é o orquestrador

#### Scenario: Recursos da VPS
- **WHEN** o orquestrador treina os seis modelos
- **THEN** o scheduler da VPS não executa nenhum treino, só espera o Job do Cloud Run

### Requirement: Treino isolado de um modelo
SHALL ser possível treinar um modelo ou horizonte isolado executando o Job de treino à mão, com os mesmos parâmetros do orquestrador, e o procedimento SHALL estar documentado.

#### Scenario: Depurar o SVR no horizonte 1
- **WHEN** alguém segue a documentação para treinar só o SVR no horizonte 1
- **THEN** o Job roda só esse treino e registra a run no MLflow do ambiente

### Requirement: Orquestrador inalterado
A remoção das DAGs de modelo SHALL NOT mudar os parâmetros, as tarefas nem o resultado do orquestrador.

#### Scenario: Execução depois da remoção
- **WHEN** o orquestrador de hml roda depois da remoção
- **THEN** ele treina, compara, promove e exporta como antes
