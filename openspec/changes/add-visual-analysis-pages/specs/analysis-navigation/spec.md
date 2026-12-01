# Spec Delta

## Purpose

Organizar as telas de análise do site num grupo próprio, para que o cabeçalho e a página inicial continuem fáceis de percorrer com mais seções.

## ADDED Requirements

### Requirement: Grupo Análises
As telas de sazonalidade, canal endêmico, gravidade e evolução SHALL aparecer juntas num grupo "Análises" no cabeçalho e na página inicial, separadas das seções atuais.

#### Scenario: Cabeçalho
- **WHEN** a pessoa abre o menu do cabeçalho
- **THEN** vê as seções atuais e o grupo "Análises" com as quatro telas

#### Scenario: Página inicial
- **WHEN** a pessoa abre a página inicial
- **THEN** vê os cartões das quatro telas numa seção "Análises", cada um com título, descrição e link

### Requirement: Navegação acessível e sem JavaScript
O grupo SHALL abrir e fechar sem JavaScript, ser operável por teclado, indicar a tela atual e caber em 360 px.

#### Scenario: Teclado
- **WHEN** a pessoa navega o cabeçalho só com o teclado
- **THEN** consegue abrir o grupo, chegar a cada tela e saber qual é a atual

### Requirement: País mantido entre as telas
Os links do cabeçalho e da página inicial SHALL manter o país escolhido ao ir de uma tela para outra.

#### Scenario: Da sazonalidade ao canal
- **WHEN** a pessoa está na sazonalidade da Argentina e escolhe o canal endêmico no menu
- **THEN** o canal abre na Argentina
