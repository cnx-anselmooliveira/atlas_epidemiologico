# Spec Delta

## Purpose

Mostrar quão grave a dengue foi no ano e em quem ela pesou mais, pela gravidade dos casos, pela letalidade em cada região e pelo perfil de idade e sexo.

## ADDED Requirements

### Requirement: Funil de gravidade
Para o país, a região e o ano escolhidos, a tela SHALL mostrar o funil das etapas que a fonte publica, em ordem: notificados, prováveis, com sinais de alarme, graves e óbitos. Cada etapa SHALL mostrar o total e a proporção sobre a anterior.

#### Scenario: Funil do Brasil
- **WHEN** a pessoa abre a gravidade do Brasil em 2024
- **THEN** vê as cinco etapas com os totais de 2024 e a proporção de cada uma sobre a anterior

### Requirement: Letalidade por região
A tela SHALL mostrar a letalidade (óbitos sobre casos prováveis, em porcentagem) de cada região no ano, ordenada da maior para a menor. Uma região com menos de 100 casos SHALL aparecer marcada como de base pequena.

#### Scenario: Região com poucos casos
- **WHEN** uma UF teve 40 casos prováveis e 1 óbito no ano
- **THEN** a letalidade de 2,5% aparece marcada como base pequena

### Requirement: Pirâmide etária
A tela SHALL mostrar os casos prováveis do ano por faixa etária, separados por sexo quando a fonte publicar o sexo, e só por faixa etária quando não publicar.

#### Scenario: Pirâmide do Brasil
- **WHEN** a pessoa abre o perfil do Brasil em 2024
- **THEN** vê a pirâmide com as faixas etárias, os homens de um lado e as mulheres do outro, com o número e a porcentagem de cada faixa

#### Scenario: Argentina sem sexo
- **WHEN** a pessoa abre o perfil da Argentina
- **THEN** vê as barras por faixa etária, com o aviso de que a fonte não publica o sexo

### Requirement: Só o que a fonte publica
Uma etapa, gráfico ou recorte que a fonte do país não publica SHALL ser omitido com um aviso dizendo o que falta, em vez de aparecer zerado.

#### Scenario: Argentina sem gravidade
- **WHEN** a pessoa abre a gravidade da Argentina
- **THEN** o funil mostra só os casos confirmados, e um aviso diz que a fonte não publica sinais de alarme, casos graves nem óbitos

### Requirement: Gravidade com tabela e sem JavaScript
Cada gráfico da tela SHALL ter a tabela com os mesmos números, e a troca de país, região e ano SHALL funcionar sem JavaScript.

#### Scenario: Leitor de tela
- **WHEN** um leitor de tela percorre a pirâmide
- **THEN** encontra a tabela com cada faixa etária, o sexo, os casos e a porcentagem
