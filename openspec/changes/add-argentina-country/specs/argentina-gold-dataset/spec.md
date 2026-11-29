# Spec Delta

## Purpose

Fornecer os casos de dengue da Argentina por província e semana epidemiológica, e o total do país, numa forma pronta para o site e para os modelos de previsão, no mesmo contrato da gold de UFs do Brasil.

## ADDED Requirements

### Requirement: Série regular por província e semana
A gold da Argentina SHALL ter uma linha para cada uma das 24 jurisdições (23 províncias e a Cidade Autônoma de Buenos Aires) em cada semana epidemiológica entre a primeira e a última semana com dados, com zero nas semanas sem caso.

#### Scenario: Semana sem notificação
- **WHEN** a fonte não tem caso de Santa Cruz na semana 30 de 2022
- **THEN** a gold tem a linha de Santa Cruz nessa semana com zero casos

#### Scenario: Sem duplicatas
- **WHEN** a gold é gerada
- **THEN** não existem duas linhas com a mesma província e a mesma semana

### Requirement: Identificação das províncias
Cada província SHALL ser identificada por um código estável que não colida com as siglas das UFs do Brasil nem com os códigos de país, além do nome por extenso. Casos sem província de residência conhecida SHALL ficar fora da série por província e SHALL ser contados no total do país.

#### Scenario: Província desconhecida
- **WHEN** a fonte traz 40 casos com província "desconocida" numa semana
- **THEN** esses casos não aparecem em nenhuma província e entram no total nacional dessa semana

### Requirement: População e incidência
Cada linha SHALL trazer a população da província no ano epidemiológico e a incidência por 100 mil habitantes, de fonte oficial argentina, com o ano de referência da população e a sua origem.

#### Scenario: Ano sem estimativa publicada
- **WHEN** não há população publicada para o ano da linha
- **THEN** a linha usa a do ano mais próximo disponível e informa esse ano e a origem

### Requirement: Total do país por semana
SHALL existir uma série semanal da Argentina inteira, com o mesmo período, os casos de todas as províncias mais os de província desconhecida, a população e a incidência nacionais.

#### Scenario: Soma nacional
- **WHEN** uma semana tem 1.000 casos nas províncias e 15 sem província
- **THEN** o total nacional dessa semana é 1.015

### Requirement: Definição de caso documentada
A documentação da gold e das suas colunas SHALL dizer qual definição de caso a fonte argentina usa e que ela difere dos casos prováveis do Brasil.

#### Scenario: Leitura da documentação
- **WHEN** alguém consulta a descrição da coluna de casos no dbt docs
- **THEN** ela informa a definição de caso da fonte argentina e a diferença para o Brasil
