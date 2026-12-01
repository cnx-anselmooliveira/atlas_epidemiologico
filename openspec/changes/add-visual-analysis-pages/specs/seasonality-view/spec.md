# Spec Delta

## Purpose

Mostrar quando a dengue chega a cada região do país e como cada temporada se compara às outras, para quem quer entender o ciclo anual da doença.

## ADDED Requirements

### Requirement: Mapa de calor região × semana
A tela de sazonalidade SHALL mostrar, para o país e o ano epidemiológico escolhidos, a incidência de cada região em cada semana epidemiológica, com cor por faixa de incidência e as regiões em linhas. Sem ano na URL, SHALL valer o último ano com dados.

#### Scenario: Ano escolhido
- **WHEN** a pessoa abre a sazonalidade do Brasil em 2024
- **THEN** vê as 27 UFs nas linhas e as semanas de 2024 nas colunas, com a cor de cada célula pela incidência daquela UF na semana

#### Scenario: Célula consultada
- **WHEN** a pessoa passa o cursor, toca ou foca uma célula
- **THEN** vê a região, a semana, os casos e a incidência daquela célula

### Requirement: Ordem das regiões pelo pico
As regiões do mapa de calor SHALL poder ser ordenadas pelo nome ou pela semana do pico de incidência no ano, para mostrar a ordem em que a doença chega. A ordem padrão SHALL ser a do pico.

#### Scenario: Ordem pelo pico
- **WHEN** a pessoa abre o mapa de calor sem escolher a ordem
- **THEN** a região com o pico mais cedo fica em cima e a com o pico mais tarde fica embaixo

### Requirement: Cristas por temporada
A tela SHALL mostrar uma curva de casos por semana epidemiológica para cada ano do país ou da região escolhida, empilhadas com o mesmo eixo de semanas, e o ano escolhido destacado.

#### Scenario: Comparar temporadas
- **WHEN** a pessoa abre as cristas do Brasil
- **THEN** vê uma curva por ano desde o primeiro ano com dados, com o ano escolhido destacado e o pico de cada ano identificável

### Requirement: Equivalente em tabela e sem JavaScript
Cada gráfico da tela SHALL ter uma tabela com os mesmos números, acessível por leitor de tela, e a escolha de país, ano, região e ordem SHALL funcionar por links ou formulário comum, sem JavaScript.

#### Scenario: Sem JavaScript
- **WHEN** a página é aberta com o JavaScript desligado
- **THEN** o ano e a ordem podem ser trocados, e as tabelas mostram os valores dos gráficos

### Requirement: Sazonalidade por país
A tela SHALL aceitar o país na URL, usar as regiões e a coluna de casos daquele país, e citar a fonte e a definição de caso dele.

#### Scenario: Argentina
- **WHEN** a pessoa abre a sazonalidade com a Argentina disponível e selecionada
- **THEN** o mapa de calor lista as 24 províncias, e o texto cita os casos confirmados do Ministério da Saúde da Argentina
