# Spec Delta

## Purpose

Publicar, para cada país disponível, os totais anuais de casos por região e o perfil dos casos por faixa etária e sexo, de que as telas de análise precisam sem somar séries semanais inteiras.

## ADDED Requirements

### Requirement: Série anual por região
Para cada país disponível, a API SHALL servir os casos, a população e a incidência de cada região por ano epidemiológico, filtráveis por região e por ano, com as colunas de gravidade que a fonte do país publica.

#### Scenario: Ranking de um ano
- **WHEN** o site pede a série anual das UFs do Brasil de 2024
- **THEN** recebe as 27 UFs de 2024 com casos prováveis, população, incidência, sinais de alarme, graves e óbitos

### Requirement: Anual igual à soma das semanas
Os casos de cada região e ano na série anual SHALL ser iguais à soma das semanas daquela região e ano na série semanal do mesmo país.

#### Scenario: Conferência
- **WHEN** a série anual e a semanal são geradas na mesma execução
- **THEN** a soma das semanas de cada região e ano é igual ao total anual

### Requirement: Perfil dos casos
Para cada país disponível, a API SHALL servir os casos do ano por região, faixa etária e sexo, com o sexo nulo quando a fonte não o publica. No Brasil, o perfil SHALL contar só os casos prováveis, com a mesma definição da série semanal.

#### Scenario: Perfil do Brasil igual à série
- **WHEN** o perfil do Brasil de 2024 é somado em todas as faixas e sexos
- **THEN** o total é igual aos casos prováveis de 2024 da série semanal do Brasil

#### Scenario: País indisponível
- **WHEN** o site pede o perfil do Paraguai
- **THEN** a API responde 404 sem consultar o banco
