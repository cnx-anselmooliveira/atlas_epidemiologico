# Spec Delta

## Purpose

Dizer, semana a semana, se os casos do país ou de uma região estão dentro, acima ou abaixo do esperado para a época do ano, pelo método do canal endêmico usado na vigilância.

## ADDED Requirements

### Requirement: Faixas históricas por semana
Para cada semana epidemiológica, o canal SHALL calcular o 1º quartil, a mediana e o 3º quartil da incidência da mesma semana nos anos de referência: até 10 anos completos anteriores ao ano exibido. A página SHALL dizer quais anos formaram a referência.

#### Scenario: Referência de 2026
- **WHEN** o canal do Brasil é exibido para 2026
- **THEN** as faixas vêm dos anos 2016 a 2025, e a página informa esse período

#### Scenario: Ano sem a semana 53
- **WHEN** a semana 53 só existe em parte dos anos de referência
- **THEN** as faixas da semana 53 usam só os anos que a têm, e a semana fica marcada como de referência reduzida

### Requirement: Zonas do canal
O gráfico SHALL mostrar o ano exibido sobre quatro zonas: êxito (abaixo do 1º quartil), segurança (até a mediana), alerta (até o 3º quartil) e epidemia (acima do 3º quartil), com a zona da semana mais recente dita em texto.

#### Scenario: Semana acima do esperado
- **WHEN** a incidência da semana mais recente passa do 3º quartil da semana
- **THEN** o gráfico mostra o ponto na zona de epidemia, e o texto diz "acima do esperado"

### Requirement: Regiões acima do esperado
A tela SHALL listar as regiões do país pela zona da semana mais recente com dados, da epidemia ao êxito, com a incidência e o 3º quartil da semana. Cada região SHALL levar ao canal dela.

#### Scenario: Painel de alerta
- **WHEN** a pessoa abre o canal do Brasil
- **THEN** vê as UFs em epidemia primeiro, cada uma com o link para o seu canal

### Requirement: Histórico insuficiente
Com menos de 5 anos de referência com dados, o canal SHALL ser exibido com o aviso de histórico curto, e o painel SHALL marcar essas regiões como sem referência suficiente, sem classificá-las.

#### Scenario: Argentina com série curta
- **WHEN** o canal de uma província argentina tem 4 anos de referência com casos
- **THEN** o gráfico aparece com o aviso de histórico curto, e o painel mostra a província como "referência insuficiente"

### Requirement: Canal por país, com tabela e sem JavaScript
A tela SHALL aceitar o país e a região na URL, ter a tabela semana a semana (incidência, quartis e zona) e trocar de país, região e ano sem JavaScript.

#### Scenario: Link de uma região
- **WHEN** alguém abre o canal de Minas Gerais por um link
- **THEN** a página abre no canal de Minas Gerais, com a tabela das semanas do ano exibido
