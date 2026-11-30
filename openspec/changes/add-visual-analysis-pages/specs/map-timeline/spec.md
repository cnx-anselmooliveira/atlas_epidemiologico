# Spec Delta

## Purpose

Mostrar a dengue se espalhando pelo mapa ao longo das semanas de um ano e a mudança do ranking das regiões ao longo dos anos.

## ADDED Requirements

### Requirement: Mapa por semana
A tela de evolução SHALL mostrar o mapa coroplético das regiões do país pela incidência de uma semana epidemiológica do ano escolhido. As cores SHALL usar a mesma escala em todas as semanas do ano, para que a mudança de cor signifique mudança de incidência.

#### Scenario: Semana escolhida
- **WHEN** a pessoa escolhe a semana 12 de 2024 no Brasil
- **THEN** o mapa mostra a incidência de cada UF na semana 12, na escala de cores do ano de 2024

### Requirement: Controle de semana e reprodução
A semana SHALL ser escolhida por um controle que funciona sem JavaScript, com link ou formulário para a semana na URL. Com JavaScript, um botão SHALL reproduzir as semanas em sequência, e a pessoa SHALL poder pausar a reprodução.

#### Scenario: Reprodução
- **WHEN** a pessoa aperta o botão de reprodução
- **THEN** o mapa avança semana a semana até a última, mostrando a semana atual, e para quando ela pausa

#### Scenario: Sem JavaScript
- **WHEN** a página é aberta sem JavaScript
- **THEN** a pessoa troca de semana pelo controle, e a página recarrega com o mapa da semana escolhida

### Requirement: Movimento reduzido
Com a preferência de movimento reduzido do sistema, a reprodução SHALL NOT começar sozinha e SHALL trocar de semana sem transição animada.

#### Scenario: Preferência ativa
- **WHEN** a pessoa usa movimento reduzido e aperta reproduzir
- **THEN** as semanas mudam sem animação de transição

### Requirement: Corrida do ranking anual
A tela SHALL mostrar as regiões ordenadas pela incidência anual, ano a ano, com as barras mudando de posição entre os anos, e a tabela do ranking de cada ano.

#### Scenario: Ranking de um ano
- **WHEN** a pessoa vê ou escolhe o ano de 2024 na corrida
- **THEN** as regiões aparecem da maior para a menor incidência de 2024, e a tabela traz a posição, a região, a incidência e os casos

### Requirement: Evolução por país e no celular
A tela SHALL aceitar país, ano e semana na URL e caber em 360 px sem rolagem horizontal da página.

#### Scenario: Celular
- **WHEN** a tela é aberta com 360 px de largura
- **THEN** o mapa, o controle de semana e a corrida aparecem inteiros, sem rolagem horizontal da página
