# Design

## Context

Motivação em proposal.md. Estado observado em 30/11/2026:

- **Site (Astro SSR, sem framework de componentes):**
  - Gráficos em ECharts 6.1, montados por `scripts/ds/echarts-theme.js` (`mountChart`, tema do design system, renderizador SVG): `TimeSeriesChart`, `ChoroplethMap` e `ForecastChart`.
  - Cada gráfico já tem a tabela equivalente e funciona sem JavaScript (a tabela aparece; o gráfico é melhoria progressiva).
  - Dados pelo servidor (`lib/server/gold.ts`): `tudo()` pagina de 1.000 em 1.000.
  - Seções no registro `data/secoes.ts`, lido pelo cabeçalho e pela página inicial: hoje são 5.
- **Países (mudança `add-argentina-country`):**
  - `data/paises.ts` (`paisDaUrl`, regiões, coluna e rótulo de casos, fonte, aviso) e o `CountrySwitcher` já existem.
  - Rotas `/gold/{pais}/casos-semanal` e `/gold/{pais}/casos-regiao-semanal` já existem.
  - A 6.3 (país nas três páginas e nos links do cabeçalho) ainda não foi feita.
- **Dados (dbt):**
  - **Brasil:** a gold `gold_dengue_casos_provaveis_uf_semanal` tem notificados, prováveis, confirmados, sinais de alarme, graves, óbitos, população e incidência por UF e semana, desde 2000 (~37 mil linhas).
  - **Demografia:** `gold_dengue_brasil_demographics` agrupa sexo × faixa etária por ano de **notificação** e conta **todas** as notificações. Ela não bate com os casos prováveis da série. A silver `silver_dengue_cases_brasil` tem sexo, faixa etária, gravidade e óbito por notificação, e a classificação de caso provável é a da macro `sinan_classificacao`.
  - **Argentina:** só casos confirmados (e gestantes) por província e semana. A bronze tem faixa etária (`age_group_code`/`age_group_desc`), mas não tem sexo nem gravidade.

## Goals / Non-Goals

**Goals:**
- Cada tela faz no máximo 3 chamadas paginadas curtas à API: um ano de regiões (~1,4 mil linhas, 2 páginas) ou a série de uma região (~1,4 mil semanas).
- Os cálculos de análise (quartis do canal, ordem pelo pico, ranking) ficam em funções puras testáveis em `src/lib/`. Eles não ficam no ECharts nem no SQL da API.
- Os componentes novos seguem o contrato dos atuais: tema do design system, tabela equivalente e melhoria progressiva.

**Non-Goals:**
- Municípios: a gold existe, mas a geometria e o volume pedem outra mudança.
- Canal endêmico por município.
- Exportar figuras.
- Comparar países no mesmo gráfico: as definições de caso diferem (ver o aviso de `paises.ts`).

## Decisions

1. **Golds anuais por região, uma por país.** São elas: `gold_dengue_casos_uf_anual` (tag `brasil`) e `gold_dengue_casos_provincia_anual_argentina` (tag `argentina`).
   - **Contrato:** `uf`, `epi_year`, os casos, `population`, `incidence` e as colunas de gravidade que existem no país.
   - **Origem:** agregam a gold semanal do país, então "anual = soma das semanas" (spec `annual-region-cases`) vale por construção, e um teste dbt confere.
   - **Por quê:** a corrida de barras e a letalidade precisam de 26 anos × 27 UFs. Pela série semanal seriam ~37 mil linhas e 37 páginas por visita.
   - **Alternativa descartada:** agregar na API com `GROUP BY` dinâmico. Isso sairia da whitelist de tabelas, que é a defesa da API contra SQL arbitrário.
2. **Perfil novo no Brasil, não a demografia atual.** A `gold_dengue_perfil_casos_brasil` sai da silver de casos com o mesmo filtro de caso provável e a mesma data (semana dos sintomas) da série semanal.
   - **Grão:** ano × UF × sexo × faixa etária, com prováveis, graves e óbitos.
   - **Argentina:** `gold_dengue_perfil_casos_argentina` sai da bronze, com ano × província × faixa etária da fonte e `sex` nulo.
   - **Demografia atual:** a `gold_dengue_brasil_demographics` fica como está, sem uso no site.
   - **Alternativa descartada:** usar a demografia atual. Ela conta notificações descartadas e usa o ano da notificação, então a pirâmide não bateria com a série.
3. **Faixas etárias de cada país, sem harmonizar.** A pirâmide usa as faixas da fonte: as do SINAN no Brasil e as do SNVS na Argentina. As faixas não são comparáveis, e o site não compara países.
4. **Canal endêmico no site, pelos quartis.** Funções em `lib/canal.ts` recebem a série semanal da região e o ano e devolvem `{semana, q1, q2, q3, valor, zona, anosRef}`.
   - **Referência:** até 10 anos completos anteriores ao exibido, todos incluídos, sem excluir anos epidêmicos. A página diz quais foram.
   - **Mínimo:** com menos de 5 anos, a região fica como "referência insuficiente".
   - **Medida:** incidência, para a variação da população não deslocar as faixas.
   - **Painel de regiões:** usa a série de todas as regiões. Ela é lida por ano (os 10 anos de referência mais o exibido, ~16 mil linhas em 16 páginas) e guardada no cache da API por geração. Fica aqui o maior volume da mudança (ver Riscos).
   - **Alternativa considerada:** quartis numa gold (`gold_..._canal_semanal`). Seria mais leve para o painel, mas fixa o método no dbt; fica para depois, se o tempo de página passar do alvo.
5. **Ordem pelo pico no mapa de calor.** A semana do pico vem da maior incidência do ano em cada região, com empate pela semana mais cedo.
6. **Componentes de gráfico novos, um por forma:** `HeatmapChart`, `RidgelineChart`, `EndemicChannelChart`, `FunnelChart`, `PyramidChart`, `TimelineMap` e `BarRaceChart`.
   - **Base:** ECharts 6.1 (`heatmap`, `line` com áreas empilhadas, `funnel`, `bar` com `realtimeSort`, `map`) e o `mountChart` do tema. A biblioteca é a mesma, só com mais módulos importados.
   - **Contrato:** cada um recebe os dados já calculados e a tabela equivalente, como o `TimeSeriesChart`.
7. **Mapa no tempo sem JavaScript.** A semana vai na URL (`?semana=`), e um formulário GET com `<input type="range">` mais um botão "ver" recarrega a página.
   - **Com JavaScript:** o componente recebe as semanas do ano já carregadas, troca a série no ECharts sem recarregar e atualiza a URL com `history.replaceState`.
   - **Escala de cores:** é a do ano inteiro, calculada no servidor, igual em todas as semanas.
   - **Movimento reduzido:** com `prefers-reduced-motion`, as transições do ECharts ficam desligadas e não há reprodução automática.
   - **Corrida de barras:** mesmo mecanismo, ano a ano, sobre a gold anual.
8. **Grupo "Análises" no registro de seções.** `Secao` ganha `grupo: 'principal' | 'analises'`.
   - **Cabeçalho:** o grupo vira um `<details>` com a lista, que abre sem JavaScript. No celular ele entra no menu atual.
   - **Página inicial:** ganha a seção "Análises" com os quatro cartões.
   - **País nos links:** usa o mesmo auxiliar de link da `add-argentina-country` 6.3.
9. **API:** `tables.py` ganha as golds anuais e de perfil no mapa de séries do país. As rotas `/gold/{pais}/casos-regiao-anual` (filtros `regiao`, `epi_year`) e `/gold/{pais}/perfil` (filtros `regiao`, `epi_year`) usam a mesma validação de país (404 sem consulta) e o mesmo cache por geração.
10. **Mock do backend:** as fixtures ganham os dados das quatro telas nos dois países, incluindo uma província com 4 anos de referência para o aviso de histórico curto.

## Risks / Trade-offs

- **[Painel do canal pesado]** ~16 páginas da API na primeira visita a cada geração → cache da API por geração; o alvo é a página em menos de 2 s com cache quente. Se não atingir, passar os quartis para uma gold (decisão 4, alternativa).
- **[Mapa de calor ilegível no celular]** São 27 linhas × 53 semanas → no celular o gráfico rola só dentro do cartão, com a primeira coluna (região) fixa, e a tabela equivalente fica disponível.
- **[Leitura errada do canal]** "Acima do esperado" é uma comparação com o próprio histórico, não um alerta oficial → a página diz isso e cita o método.
- **[Argentina rala]** Anos com dezenas de casos dão quartis zerados → o mínimo de 5 anos e o aviso de histórico curto, que o mock testa.
- **[Bundle maior]** Mais módulos do ECharts → importar só os gráficos de cada página, como hoje.
- **[Dependência da 6.3]** Sem ela, os links do cabeçalho não mantêm o país → as telas já leem `?pais=`; o requisito de navegação fecha junto com a 6.3.

## Migration Plan

1. dbt: golds anual e de perfil nos dois países e testes, com `dbt build` em dev e depois em hml pelas DAGs `dbt_brasil` e `dbt_argentina`.
2. API: rotas e testes.
3. Site: componentes e funções, depois as quatro páginas, o grupo no cabeçalho, o mock e o smoke.
4. Em hml: conferir as quatro telas no Brasil (e na Argentina quando ela estiver disponível); depois prod numa tag de versão.

**Rollback:** tirar as quatro entradas de `secoes.ts`, que some com os links. As páginas e as rotas novas não afetam as atuais.
