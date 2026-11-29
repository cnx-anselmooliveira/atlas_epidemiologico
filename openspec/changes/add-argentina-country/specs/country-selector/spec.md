# Spec Delta

## Purpose

Deixar quem visita o Atlas escolher o país nas páginas de série histórica, mapa e previsão, mostrando com bandeiras quais países têm dados e quais ainda virão.

## ADDED Requirements

### Requirement: Seletor de país com bandeiras
As páginas de série histórica, mapa e previsão SHALL mostrar um seletor de país com a bandeira e o nome de cada país da América do Sul: Brasil e Argentina selecionáveis, e Bolívia, Chile, Colômbia, Equador, Guiana, Paraguai, Peru, Suriname, Uruguai e Venezuela visíveis e não selecionáveis, indicados como "em breve". O país em uso SHALL ficar destacado.

#### Scenario: País não disponível
- **WHEN** a pessoa clica ou toca na bandeira do Peru
- **THEN** nada muda na página, e o seletor indica que o Peru virá em breve

#### Scenario: Troca de país
- **WHEN** a pessoa está no mapa do Brasil e escolhe a Argentina
- **THEN** a página passa a mostrar o mapa da Argentina, com a Argentina destacada no seletor

### Requirement: Bandeiras nítidas em qualquer tela
As bandeiras SHALL ser vetoriais, nítidas em telas de alta densidade e em qualquer zoom, com proporção correta e texto alternativo com o nome do país.

#### Scenario: Tela de alta densidade
- **WHEN** o seletor é exibido numa tela de densidade 3x com zoom de 200%
- **THEN** as bandeiras aparecem sem serrilhado nem borrão

### Requirement: País na URL e entre páginas
O país escolhido SHALL ficar na URL de cada página e SHALL ser mantido ao navegar entre série histórica, mapa e previsão. Sem país na URL, SHALL valer o Brasil, e os endereços atuais SHALL continuar mostrando o Brasil.

#### Scenario: Link compartilhado
- **WHEN** alguém abre um link da previsão da Argentina
- **THEN** a página abre com a Argentina selecionada

#### Scenario: Navegação
- **WHEN** a pessoa está na série histórica da Argentina e vai para o mapa pelo menu
- **THEN** o mapa abre na Argentina

### Requirement: Conteúdo de cada país
Com um país selecionado, as três páginas SHALL usar as regiões, a geometria do mapa, os totais nacionais, os modelos de previsão e os textos de fonte e de definição de caso desse país. A página SHALL avisar que os números de países diferentes não são comparáveis.

#### Scenario: Série histórica da Argentina
- **WHEN** a pessoa abre a série histórica com a Argentina
- **THEN** o filtro lista as 24 províncias argentinas, o total é o da Argentina, e a fonte citada é o Ministério da Saúde da Argentina, com o aviso de definição de caso

#### Scenario: Previsão da Argentina
- **WHEN** a pessoa abre a previsão com a Argentina
- **THEN** os modelos, as métricas e as previsões são os treinados com os dados da Argentina

### Requirement: Funciona sem JavaScript e no celular
O seletor SHALL funcionar sem JavaScript (links comuns), ser acessível por teclado e leitor de tela, e caber em 360 px de largura sem rolagem horizontal da página.

#### Scenario: Celular
- **WHEN** a página é aberta numa tela de 360 px
- **THEN** o seletor mostra todos os países sem rolagem horizontal da página

#### Scenario: Leitor de tela
- **WHEN** um leitor de tela percorre o seletor
- **THEN** ele anuncia cada país, qual está selecionado e quais estão indisponíveis
