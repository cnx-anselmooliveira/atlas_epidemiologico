# Tasks

## 1. Dados anuais e de perfil (dbt)

- [x] 1.1 `gold_dengue_casos_uf_anual` (tag `brasil`) e `gold_dengue_casos_provincia_anual_argentina` (tag `argentina`), agregando a gold semanal de cada país: `uf`, `epi_year`, casos, população, incidência e as colunas de gravidade do país, com o yml documentando cada coluna. Verificar com testes dbt (unicidade de `uf` + `epi_year`, soma anual = soma das semanas) e `dbt build --select` dos dois models em dev.
- [x] 1.2 `gold_dengue_perfil_casos_brasil` a partir de `silver_dengue_cases_brasil`, com o filtro de caso provável e a semana dos sintomas da série semanal (ano × UF × sexo × faixa etária: prováveis, graves, óbitos), e `gold_dengue_perfil_casos_argentina` a partir da bronze (ano × província × faixa etária da fonte, `sex` nulo). Verificar com testes dbt (perfil do Brasil somado = casos prováveis do ano na gold semanal; unicidade do grão) e `dbt build` em dev.
- [x] 1.3 Conferir as tags: as golds novas entram só na DAG do seu país. Verificar com `test_dags.py` (cada nó numa DAG só) e `dbt ls --select tag:brasil` / `tag:argentina`.

## 2. API

- [x] 2.1 `tables.py`: golds anual e de perfil dos dois países no mapa de séries por país; rotas `/gold/{pais}/casos-regiao-anual` e `/gold/{pais}/perfil` (filtros `regiao`, `epi_year`), com 404 sem consulta para país indisponível. Verificar com `backend/tests/test_api.py` (ranking de um ano, perfil da Argentina com sexo nulo, 404 do Paraguai sem chamar o repositório, cache por geração).
- [x] 2.2 Documentar as rotas em `backend/README.md`. Verificar que os filtros e as colunas citados batem com `tables.py`.

## 3. Funções de análise e componentes

- [x] 3.1 `lib/canal.ts`: quartis por semana (até 10 anos completos anteriores, semana 53 com referência reduzida), zonas e o mínimo de 5 anos; `lib/sazonalidade.ts`: semana do pico e ordem das regiões; `lib/ranking.ts`: ranking anual. Verificar com testes do vitest dos casos das specs (referência 2016–2025 para 2026, semana 53, histórico curto, empate de pico).
- [x] 3.2 `HeatmapChart` e `RidgelineChart` sobre o ECharts e o `mountChart` do tema, com a tabela equivalente e rolagem só dentro do cartão no celular. Verificar com testes de componente (tabela com os mesmos números, rótulos, ordem das linhas).
- [x] 3.3 `EndemicChannelChart` (quatro zonas, ponto da semana mais recente, zona em texto). Verificar com teste de componente (zonas e texto "acima do esperado").
- [x] 3.4 `FunnelChart` e `PyramidChart` (com e sem sexo). Verificar com testes de componente (proporções sobre a etapa anterior, pirâmide sem sexo com o aviso).
- [x] 3.5 `TimelineMap` (escala do ano, formulário GET com a semana, reprodução e pausa com JavaScript, sem transição com `prefers-reduced-motion`) e `BarRaceChart` (ranking ano a ano com a tabela de cada ano). Verificar com testes de componente (formulário funcionando sem script, escala igual em todas as semanas) e um teste de lógica da reprodução.

## 4. Páginas

- [x] 4.1 `/sazonalidade` com `?pais=`, `?ano=`, `?ordem=` e `?uf=` (cristas da região). Verificar com `frontend/tests/paginas.test.ts` (Brasil e Argentina no mock, ano padrão = último com dados, ordem pelo pico).
- [x] 4.2 `/canal-endemico` com país, região e ano, e o painel das regiões (link para o canal de cada uma, "referência insuficiente"). Verificar com testes de página (período de referência dito na página, região em epidemia primeiro, província com 4 anos).
- [x] 4.3 `/gravidade` (funil, letalidade com base pequena, pirâmide). Verificar com testes de página (Brasil com as cinco etapas; Argentina só com confirmados e os avisos do que a fonte não publica).
- [x] 4.4 `/evolucao` (mapa por semana e corrida do ranking), com `?semana=` e `?ano=`. Verificar com testes de página (semana da URL no mapa, ranking de 2024).
- [x] 4.5 Mock do backend com as rotas anual e de perfil e os dados das quatro telas nos dois países. Verificar com `mock-backend/server.test.ts`.

## 5. Navegação

- [ ] 5.1 `grupo` em `data/secoes.ts`, o `<details>` "Análises" no `SiteHeader` (teclado, tela atual, celular) e a seção "Análises" na página inicial, com os links mantendo o país. Verificar com `secoes.test.ts` e `layout.test.ts` (quatro telas no grupo, `aria-current`, país mantido nos links).
- [ ] 5.2 Documentar as telas em `frontend/README.md` (o que cada uma mostra, parâmetros da URL, método do canal). Verificar que os parâmetros citados batem com as páginas.

## 6. Integração

- [ ] 6.1 Smoke do Playwright nas quatro telas: Brasil e Argentina (com a Argentina disponível no mock), 360 px sem rolagem horizontal da página, sem JavaScript (troca de ano e de semana pelo formulário), reprodução do mapa. Verificar com o smoke verde no CI.
- [ ] 6.2 Com o usuário, em hml: as quatro telas com os dados reais do Brasil, os totais anuais e do perfil batendo com a série semanal no BigQuery, e o tempo do canal endêmico com o cache quente abaixo de 2 s. Verificar registrando os números conferidos no PR.

## Workflow follow-up

- Depende da `add-argentina-country` 6.3 para os links do cabeçalho manterem o país, e da 7.1 para a Argentina aparecer em hml e prod.
- Prod numa tag de versão depois da validação em hml.
- Arquivar esta change depois da revisão.
