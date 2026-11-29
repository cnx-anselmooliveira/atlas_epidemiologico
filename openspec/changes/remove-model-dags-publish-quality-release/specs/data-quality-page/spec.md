# Spec Delta

## Purpose

Mostrar no site a qualidade das notificações de dengue do SINAN usadas pelo Atlas, para quem lê os números saber quanto confiar neles em cada ano e UF.

## ADDED Requirements

### Requirement: Página Qualidade dos dados publicada
O site SHALL servir a página Qualidade dos dados, acessível pelo menu e pela página inicial. Para o Brasil e para cada UF, no ano escolhido, ela SHALL mostrar: a parcela das notificações sem classificação final, encerradas como inconclusivas, com data dos sintomas substituída, sem UF de residência e com classificação fora do dicionário.

#### Scenario: Acesso pelo menu
- **WHEN** a pessoa clica em "Qualidade dos dados" no menu de hml
- **THEN** a página abre com resposta 200 e mostra os indicadores do ano mais recente

#### Scenario: Ano escolhido
- **WHEN** a pessoa escolhe o ano 2024
- **THEN** os indicadores e a tabela por UF passam a ser os de 2024

### Requirement: Faixas de qualidade por indicador
Cada indicador SHALL ser classificado em quatro faixas fixas (bom, atenção, grave e crítico), com os limites mostrados na página. Um indicador sem notificações no período SHALL aparecer como sem dado.

#### Scenario: Data dos sintomas substituída
- **WHEN** 3% das notificações de uma UF no ano tiveram a data dos sintomas substituída
- **THEN** o indicador dessa UF aparece na faixa "atenção", com os limites 2%, 5% e 10% visíveis

### Requirement: Evolução desde 2000
A página SHALL mostrar a evolução anual dos indicadores do Brasil desde 2000, com o ano em andamento identificado como parcial.

#### Scenario: Ano em andamento
- **WHEN** a página é aberta em novembro
- **THEN** o ano corrente aparece na evolução marcado como parcial

### Requirement: Dados de qualidade na API
A API SHALL entregar, nas séries semanais de casos do Brasil e por UF, as contagens que os indicadores usam e o ano e a origem da população. Uma mudança na lista de colunas SHALL NOT servir respostas antigas do cache.

#### Scenario: Colunas novas depois do deploy
- **WHEN** a API é implantada com as colunas de qualidade e o cache ainda tem respostas antigas
- **THEN** a primeira consulta devolve as colunas novas, sem a resposta antiga do cache
