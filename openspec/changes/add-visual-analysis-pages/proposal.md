# Proposal

## Why

O site mostra hoje quatro leituras dos dados: a série semanal, o mapa de um ano, a previsão e a qualidade dos dados. A gold já tem 26 anos de semanas por UF, com gravidade (sinais de alarme, graves, óbitos), mas o site ainda não mostra três coisas que a vigilância usa todo dia:
- **quando** a dengue chega a cada lugar (sazonalidade);
- **se** a semana atual está acima do esperado (canal endêmico);
- **quão grave** ela é, e em quem (gravidade e perfil).

Quatro telas de análise visual mostram isso, com o seletor de país que a `add-argentina-country` trouxe.

## What Changes

- **Nova tela Sazonalidade** (`/sazonalidade`):
  - mapa de calor região × semana epidemiológica de um ano, mostrando a onda atravessando o país;
  - gráfico de cristas (*ridgeline*) com uma curva por temporada, para comparar o pico de cada ano.
- **Nova tela Canal endêmico** (`/canal-endemico`):
  - o ano atual, semana a semana, contra as faixas históricas (quartis dos anos anteriores) do país ou de uma região;
  - um painel com as regiões acima do esperado na semana mais recente.
- **Nova tela Gravidade e perfil** (`/gravidade`):
  - funil notificados → prováveis → sinais de alarme → graves → óbitos;
  - letalidade por região;
  - pirâmide etária por sexo.
  - Cada país mostra só o que a fonte dele publica.
- **Nova tela Evolução** (`/evolucao`):
  - mapa coroplético semana a semana, com controle de semana (sem JavaScript) e botão de reprodução (com JavaScript);
  - corrida de barras (*bar chart race*) do ranking de incidência das regiões ano a ano.
- **Dados:**
  - golds anuais por região e por país;
  - gold de perfil (ano × região × sexo × faixa etária) só de casos prováveis, no lugar da leitura de todas as notificações da `gold_dengue_brasil_demographics`;
  - rotas da API `/gold/{pais}/casos-regiao-anual` e `/gold/{pais}/perfil`.
- **Navegação:** as quatro telas entram no registro de seções num grupo "Análises", e o cabeçalho não passa a ter nove links soltos.
- Todas as telas aceitam `?pais=` (Brasil padrão), têm tabela equivalente a cada gráfico e cabem em 360 px.

## Capabilities

### New Capabilities
- `seasonality-view`: tela de sazonalidade (mapa de calor região × semana e cristas por temporada) por país.
- `endemic-channel`: canal endêmico do país ou de uma região e painel das regiões acima do esperado.
- `severity-profile`: funil de gravidade, letalidade por região e pirâmide etária por sexo, com o que cada país publica.
- `map-timeline`: mapa semana a semana com controle de semana e reprodução, e corrida do ranking anual de incidência.
- `annual-region-cases`: séries anuais por região e perfil dos casos por país, nas golds e na API.
- `analysis-navigation`: grupo "Análises" no registro de seções, no cabeçalho e na página inicial.

### Modified Capabilities
(nenhuma: as specs atuais do site e da API ainda estão em mudanças em andamento, não em `openspec/specs/`)

## Impact

- **dbt (`utfpr_dengue`):**
  - golds `gold_dengue_casos_uf_anual` (tag `brasil`), `gold_dengue_casos_provincia_anual_argentina` (tag `argentina`) e `gold_dengue_perfil_casos_brasil` (tag `brasil`);
  - perfil da Argentina só por faixa etária, porque a fonte não publica sexo.
- **API:** `tables.py` e as rotas por país (`/gold/{pais}/casos-regiao-anual`, `/gold/{pais}/perfil`), no molde da `add-argentina-country` 5.1.
- **Site:**
  - quatro páginas;
  - componentes de gráfico novos sobre o ECharts 6.1 já usado: mapa de calor, cristas, canal, funil, pirâmide, mapa com linha do tempo, corrida de barras;
  - funções de cálculo puras em `src/lib/` (quartis do canal, faixas etárias, ranking);
  - entradas em `data/secoes.ts`, o grupo no `SiteHeader` e os dados no mock do backend.
- **Depende da `add-argentina-country`:** `paisDaUrl` e o `CountrySwitcher` (6.1 e 6.2, já feitos); o país mantido nos links do cabeçalho (6.3); e, para a Argentina aparecer, ela disponível (7.1). Sem a 7.1, as telas funcionam só com o Brasil.
- **Testes:** dbt (unicidade, soma anual = soma semanal), API, componentes, páginas e o smoke do Playwright.
