# Spec Delta

## Purpose

Atualizar todos os dias, sem intervenção, os dados e as previsões da Argentina no Atlas, rodando cada etapa só quando há algo novo, no mesmo padrão do fluxo do Brasil.

## ADDED Requirements

### Requirement: Fluxo diário da Argentina
Em hml e prod, um fluxo diário SHALL executar, em sequência, a ingestão da Argentina, a modelagem dbt da Argentina, a decisão de treino e o treino com exportação. Cada etapa SHALL começar só depois de a anterior terminar com sucesso. Em dev, o fluxo SHALL rodar só à mão.

#### Scenario: Dia com arquivo novo
- **WHEN** a fonte publicou um arquivo novo desde a última execução
- **THEN** a ingestão carrega, o dbt atualiza as golds da Argentina, o treino roda, e a exportação deixa as previsões novas disponíveis para o site

#### Scenario: Falha numa etapa
- **WHEN** a modelagem dbt falha
- **THEN** a decisão de treino e o treino não rodam, o fluxo termina com falha, e o site continua com os dados e as previsões anteriores

### Requirement: Etapas só com dados novos
A modelagem SHALL rodar só se a bronze da Argentina for mais nova que a gold, e o treino só se a versão atual da gold não for a dos modelos vigentes da Argentina, ou se faltar algum. O disparo SHALL permitir forçar cada uma das duas.

#### Scenario: Dia sem dados novos
- **WHEN** a ingestão não encontrou nada novo e a gold é a mesma dos modelos vigentes
- **THEN** o dbt e o treino são pulados, e o fluxo termina com sucesso em poucos minutos

#### Scenario: Treino forçado
- **WHEN** o fluxo é disparado pedindo para forçar o treino
- **THEN** o treino roda mesmo com a gold igual à dos modelos vigentes

### Requirement: Fluxos dos países independentes
O fluxo da Argentina SHALL NOT depender do fluxo do Brasil nem bloqueá-lo: a falha de um SHALL NOT impedir o outro de rodar e publicar.

#### Scenario: Brasil falha no mesmo dia
- **WHEN** o fluxo do Brasil falha na ingestão do SINAN
- **THEN** o fluxo da Argentina roda normalmente e atualiza as previsões da Argentina
