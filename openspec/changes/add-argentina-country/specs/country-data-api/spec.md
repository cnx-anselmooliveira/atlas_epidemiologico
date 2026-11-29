# Spec Delta

## Purpose

Servir ao site, por país, as séries de casos, as previsões e as geometrias das regiões, com o mesmo contrato e cache para todos os países disponíveis.

## ADDED Requirements

### Requirement: Países disponíveis
A API SHALL aceitar como país só os que têm dados publicados (Brasil e Argentina). Um país não disponível SHALL receber resposta de erro clara, sem consulta ao banco.

#### Scenario: País sem dados
- **WHEN** o site pede a série semanal do Paraguai
- **THEN** a API responde 404 dizendo que o país não está disponível, sem consultar o BigQuery

### Requirement: Séries de casos por país
Para cada país disponível, a API SHALL servir a série semanal do país inteiro e a série semanal por região, filtrável por região e por ano epidemiológico, com casos, população, incidência e o ano de referência da população. As rotas atuais do Brasil SHALL continuar respondendo como antes.

#### Scenario: Província argentina
- **WHEN** o site pede a série da província de Misiones em 2024
- **THEN** recebe as semanas de 2024 de Misiones com casos, população e incidência

#### Scenario: Rota antiga do Brasil
- **WHEN** um cliente chama a rota atual de UFs do Brasil
- **THEN** recebe a mesma resposta de antes desta mudança

### Requirement: Previsões por país
As rotas de previsão SHALL aceitar o país e devolver só os modelos, métricas, previsões e figuras daquele país. Sem país, SHALL valer o Brasil.

#### Scenario: Métricas da Argentina
- **WHEN** o site pede as métricas por região do horizonte 1 da Argentina
- **THEN** recebe só as províncias argentinas e o total da Argentina

### Requirement: Geometria das regiões
A API SHALL servir as fronteiras das regiões de cada país disponível em GeoJSON, com o código da região em cada feição, igual ao das séries. A resposta SHALL vir do cache depois do primeiro pedido e SHALL ser renovada quando as geometrias no banco mudarem.

#### Scenario: Primeiro e segundo pedido
- **WHEN** o mapa da Argentina é pedido duas vezes seguidas
- **THEN** o primeiro pedido consulta o banco e grava no cache, e o segundo vem do cache com o mesmo conteúdo

#### Scenario: Correspondência com as séries
- **WHEN** o site cruza as feições da Argentina com a série por província
- **THEN** cada uma das 24 províncias da série tem exatamente uma feição com o mesmo código

### Requirement: Indisponibilidade do banco
Se o banco não responder e não houver cache, a API SHALL responder com erro de indisponibilidade sem expor detalhes internos nem credenciais.

#### Scenario: BigQuery fora
- **WHEN** o BigQuery não responde e a geometria da Argentina não está no cache
- **THEN** a API responde 503 com uma mensagem genérica
