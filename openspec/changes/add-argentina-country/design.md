# Design

## Context

Motivação em proposal.md. Estado observado em 29/11/2026:

- **Dados da Argentina no BigQuery:**
  - **microdados:** `microdados.raw_uftpr_microdados_argentina` tem 71 mil linhas, todas STRING, de uma carga única de 23/09/2026 que juntou arquivos de esquemas diferentes.
  - **dbt:** `bronze_dengue_argentina` é uma view que padroniza as variantes de coluna com COALESCE. `gold_dengue_departamento_epi_curve_weekly_argentina` tem 16,7 mil linhas, só com as semanas que tiveram caso. A população vem de `seed_populacao_departamento_argentina` (491 departamentos, Censo 2022 provisório, ano único). `seed_dim_provincia_argentina` lista 24 jurisdições por código INDEC.
  - **cobertura:** de 2018 a 2026, com muitas lacunas. Em 2021 e 2022 há só 11 a 18 províncias com caso; em 2024, 552 mil casos; em 2025, 17 mil.
- **Fonte:** CKAN de datos.salud.gob.ar, dataset `vigilancia-de-dengue-y-zika`, CC BY 4.0.
  - **Arquivos:** 13 recursos (CSV e XLS/XLSX), alguns cobrindo o mesmo período. Por exemplo: "2023-2024", "2024", "2024_actualización" e "2024-2025". O mais recente é "SE 1 2025 – SE 42 2026", publicado em 02/11/2026.
  - **Colunas:** variam por época (`provincia_id`/`semanas_epidemiologicas` até 2018; `id_prov_indec_residencia`/`sepi_min` depois). A codificação também varia (latin1 nos recentes, UTF-8 com BOM nos antigos).
- **Geometria:**
  - **Argentina:** `microdados.raw_uftpr_geospatial_copernicus_dem_regions` (GEOGRAPHY) tem só 88 departamentos argentinos (CABA, AMBA, Misiones e outros), sem as províncias. Não há shape de província no BigQuery, no bucket nem no repositório.
  - **Brasil:** o mapa usa o arquivo estático `frontend/src/assets/geo/brasil-uf.json`.
- **Brasil hoje (Brasil fixo em todas as camadas):**
  - **dbt e Airflow:** `etl_brasil` → `ingestao_sinan_brasil` → `dbt_brasil` → `atlas_dengue_forecast_br` (Cloud Run Job `atlas-treino-<amb>-tudo`) → `process_forecast_export_atlas`.
  - **ML:** `CASES_TABLE_NAME`, `EXPERIMENT = "dengue-forecast-br"` e `REGISTERED_PREFIX = "atlas-br-"` são constantes de `atlas_ml.forecast`; a coluna de região se chama `uf` em todo o pipeline.
  - **API:** rotas `/gold/casos-provaveis-{brasil,uf}-semanal` e `/forecast/*` sem país; cache Redis de respostas por geração da tabela (`atlas:gold:*`, `atlas:gen:*`).
  - **Site:** `data/ufs.ts`, o `'BR'` fixo na previsão e os textos de SINAN e IBGE nas páginas.

## Goals / Non-Goals

**Goals:**
- O país vira um parâmetro em cada camada, com o Brasil como padrão. Os nomes e endereços atuais do Brasil não mudam.
- Os módulos do Brasil (ingestão, decisão de treino, exportação, comparação) são reaproveitados com o país como parâmetro, sem uma segunda cópia.
- O próximo país custa uma ingestão, os models dbt e uma entrada na lista de países disponíveis.

**Non-Goals:**
- Migrar a geometria do Brasil para a API.
- Departamentos argentinos.
- Qualidade dos dados da Argentina.
- Páginas em espanhol.

## Decisions

1. **Ingestão pela API do CKAN, no molde da do SINAN.** `atlas_ingest/argentina.py` lista os recursos com `package_show` e usa `last_modified` e `id` de cada recurso como versão (no lugar do `ETag` do SINAN).
   - **Landing:** `gs://<bucket>/landing/<amb>/argentina/dengue/`, com o arquivo original e a metadata (versão, colunas, encoding, anos cobertos, `bronze_versao`).
   - **Carga:** os XLS/XLSX são lidos com pandas (`openpyxl`/`xlrd`, já no venv do Airflow ou acrescentados a ele) e carregados como CSV normalizado. O schema é padronizado no Python, não por COALESCE no SQL: renomear as variantes para um esquema único na carga tira a ambiguidade `año`/`ano` do dbt.
   - **Bronze:** `bronze[_<amb>].bronze_dengue_argentina_arquivos` vira uma tabela particionada por ano epidemiológico, como a do SINAN.
   - Alternativa descartada: continuar com a carga única em `microdados`. Sem atualização, o fluxo diário não teria o que detectar.
2. **Arquivo vigente por ano.** Cada recurso tem os anos que cobre, lidos do próprio arquivo. Para cada ano, vale o recurso de `last_modified` mais recente que o cobre; a partição do ano é substituída inteira por ele.
   - Somar arquivos dobraria os anos repetidos, já que "2024" e "2024-2025" se sobrepõem.
   - O plano registra no log, ano a ano, o recurso escolhido e os descartados.
3. **Códigos das províncias: ISO 3166-2:AR sem prefixo.** Uma letra por jurisdição: `C` para CABA, `B` para Buenos Aires, `X` para Córdoba, e assim por diante. Um seed `seed_provincia_argentina` (código INDEC → ISO → nome) substitui o `seed_dim_provincia_argentina`.
   - **Sem colisão:** as letras não colidem com as siglas de 2 letras das UFs nem com os códigos de país `BR` e `AR` usados como total nacional.
   - **Mesma coluna:** a gold e as previsões usam a coluna `uf` também para a Argentina, para os modelos e a exportação rodarem sem mudar de lógica. O nome é herança; na API e no site, ela aparece como "região".
4. **Gold por província: `gold_dengue_casos_provincia_semanal_argentina`.** Mesmo contrato da gold de UFs: `uf`, `week_start`, `epi_year`, `epi_week`, casos, `population`, `population_year`, `population_origin`, `incidence` e `gold_generated_at`.
   - **Série regular:** calendário × 24 províncias, com zero onde não há caso.
   - **Data da semana:** `week_start` vem do ano e da semana epidemiológica da fonte, pela regra do CDC/OPAS que a Argentina usa (a mesma do Brasil).
   - **Agregado nacional:** `gold_dengue_casos_argentina_semanal`. Os casos de província "desconocida" (código 99) entram só nele.
   - **Casos:** a fonte argentina publica **casos confirmados** (descrição do dataset: "Casos confirmados de Dengue y Zika ... Sistema Nacional de Vigilancia de la Salud 2.0"), não casos prováveis como o Brasil. A coluna se chama `confirmed_cases`, e o registro de países do ML (decisão 7) diz qual coluna de casos cada país usa (`probable_cases` no Brasil). Eventos de Zika ficam de fora; "Dengue durante la gestación" entra nos casos e também em `pregnancy_cases`.
5. **População por província e ano.** Seed `seed_populacao_provincia_argentina` com as projeções do INDEC por província e ano (2010–2040), mais o Censo 2022, com `population_origin` (`projecao_indec` ou `censo_2022`).
   - Ano fora da tabela usa o mais próximo, como pede a spec.
   - Alternativa descartada: só o Censo 2022 para todos os anos. Daria incidência errada em 2018–2021 e uma população plana para os modelos.
6. **Geometria das províncias: IGN no BigQuery, servida pela API com Redis.**
   - **Origem:** o shape oficial "Provincias" do Instituto Geográfico Nacional (IGN, dados abertos) entra uma vez em `silver[_<amb>].silver_geo_provincia_argentina` (GEOGRAPHY + `uf` ISO), por um script versionado em `airflow/dags/atlas_ingest/geo_argentina.py`.
   - **Simplificação:** feita no BigQuery (`ST_SIMPLIFY`, tolerância de ~1 km) para o GeoJSON ficar em dezenas de KB.
   - **Rota:** `/geo/{pais}` monta um FeatureCollection com `properties.name` = código da região e `properties.fullName` = nome, o mesmo formato de `brasil-uf.json`. O cache usa a mesma chave por geração da tabela que as golds.
   - **Brasil:** fica no arquivo estático. O componente do mapa passa a receber a URL da geometria: o asset para o Brasil, a API para a Argentina.
   - Alternativa descartada: dissolver os 88 departamentos que já existem, porque a cobertura é parcial.
   - Alternativa descartada: um GeoJSON estático da Argentina no site, porque o usuário pediu a geometria no banco com cache.
7. **País no ML: um registro de países em `atlas_ml.forecast.paises`.** Cada país tem gold por região, gold nacional, experimento (`dengue-forecast-br`/`-ar`), prefixo de registro (`atlas-br-`/`atlas-ar-`), código do total nacional (`BR`/`AR`) e **as features**.
   - **Features por país (decisão do usuário, 29/11/2026):** o Brasil continua com os 8 canais do SINAN e o relevo da UF. A Argentina treina só com a série de casos e incidência: a fonte não tem os canais (só a contagem por evento e faixa etária), e o banco não tem relevo das províncias. A gold da Argentina não traz colunas de canal nem de relevo, e a consulta, as janelas e os notebooks usam a lista de features do país. As funções que hoje leem as constantes recebem o país, com `br` como padrão.
   - **Notebooks:** ganham o parâmetro `pais` (padrão `br`). A célula de dados e a de registro leem do registro; as verificações do CI de notebooks garantem o mesmo código comum nos seis.
   - **`treinar-todos`:** ganha `--pais`, e o caminho dos notebooks no bucket vira `<prefixo>/<pais>/<execução>/…`.
   - **Compatibilidade:** o padrão `br` deixa o orquestrador do Brasil e os notebooks já executados sem mudança.
8. **Orquestrador da Argentina como DAG irmã, da mesma fábrica, com um Job próprio.** A `atlas_dengue_forecast_br` vira uma fábrica `criar_orquestrador(pais)` em `atlas_ingest/forecast_orquestrador.py`, que monta a `_br` (mesmo `dag_id`, mesmas tarefas) e a nova `atlas_dengue_forecast_ar`.
   - **Job (decisão do usuário, 29/11/2026): um Cloud Run Job por país.** A Argentina ganha o `atlas-treino-<amb>-ar`, criado pelo `platform/gcp/treino-cloudrun.sh <amb> --pais ar`. Ele tem a própria SA de execução (`atlas-treino-<amb>-ar@`), que lê só as golds da Argentina, e grava os notebooks só sob o prefixo da Argentina. O Brasil continua no `atlas-treino-<amb>-tudo`, sem mudança. A variável do Job vai por país (`ATLAS_TREINO_JOB_AR`, padrão `atlas-treino-<amb>-ar`), e o `deploy-train` do CI atualiza os Jobs dos dois países.
   - **Por quê:** histórico, custo e logs de execução separados por país no console, falha de um sem afetar a execução do outro, e permissões mínimas por país.
   - Alternativa descartada: o mesmo Job com `--pais`, que misturaria execuções, custo e permissões dos dois países.
   - **Comparação:** filtra também por país, usando o experimento.
   - **Exportação:** recebe o país na conf.
   - Alternativa descartada: um orquestrador com os dois países. Uma falha de um país atrasaria o outro, contra a spec de fluxos independentes.
9. **`etl_argentina` e `dbt_argentina`.**
   - **`etl_argentina`:** é o `etl_brasil` com os alvos trocados. A decisão de treino reaproveita `treino_precisa_rodar` com os nomes registrados da Argentina.
   - **Agenda:** 04h00 de Brasília, uma hora depois do Brasil, para o treino dos dois países não disputar o MLflow ao mesmo tempo.
   - **`dbt_brasil`:** passa a selecionar `tag:brasil`.
   - **`dbt_argentina`:** usa o mesmo Cosmos com `tag:argentina`. Os models da Argentina ganham a tag, e os comuns (seeds de calendário, macros) ficam fora das duas.
10. **Exportação e tabelas `forecast_*` com `country`.**
    - **Coluna:** as tabelas ganham `country STRING` (`BRA`/`ARG`, ISO 3166-1 alfa-3, como `silver_dim_country`). As visões `forecast_current_*` passam a escolher a exportação vigente por país.
    - **Migração:** um `ALTER TABLE ADD COLUMN` + `UPDATE … SET country = 'BRA' WHERE country IS NULL`, idempotente, no `forecast_ddl.py`. A exportação grava o país e substitui só as linhas vigentes dele.
    - **Figuras:** vão para `forecast/<pais>/…` no bucket. As do Brasil ficam onde estão, com o caminho antigo lido como Brasil.
11. **API: país no caminho, Brasil como padrão.**
    - **Novas rotas:** `/gold/{pais}/casos-semanal`, `/gold/{pais}/casos-regiao-semanal` (filtros `regiao`, `epi_year`) e `/geo/{pais}`. `pais` aceita `br` e `ar`; outro valor dá 404 antes de qualquer consulta.
    - **Previsão:** as rotas `/forecast/*` ganham `?pais=` (padrão `br`).
    - **Rotas antigas:** as do Brasil continuam como aliases.
    - **Whitelist:** `tables.py` ganha as `GoldTable` da Argentina e o mapa país → tabelas.
12. **Site: componente `CountrySwitcher.astro` no slot `acoes` do `PageHeader`.**
    - **Base:** segue o padrão do `ModelSwitcher` (links com `aria-current`, `aria-disabled` nos indisponíveis, mantendo os outros parâmetros da URL) e o estilo `.ds-segmented` do design system, com tokens e sem cores novas.
    - **Bandeiras:** SVG 4:3 do `flag-icons` (MIT), copiados para `public/flags/<iso2>.svg` com a licença. São vetoriais, então ficam nítidas em qualquer densidade.
    - **No celular:** a fileira vira rolagem horizontal só do próprio seletor, com os indisponíveis depois dos disponíveis.
    - **Estado:** `?pais=ar` (padrão `br`), mantido pelos links do cabeçalho entre as três páginas.
    - **Dados por país:** um registro `data/paises.ts` (código, nome, bandeira, disponível, regiões, fonte, aviso de definição) substitui o `'BR'` fixo e os textos de SINAN e IBGE. Isso inclui `data/provincias-ar.ts`.
13. **Ordem de entrega.** Primeiro dados e ingestão, depois o ML, depois a API e o site. Cada bloco vai em PR próprio para `hml`. O site só mostra a Argentina como disponível depois de a API ter dados, controlado pelo campo `disponivel` em `data/paises.ts`.

## Risks / Trade-offs

- **[Série curta e esparsa]** A Argentina tem 9 anos, com anos quase sem casos e um pico isolado em 2024. Os modelos podem ir mal ou até falhar em províncias sem variação → A comparação mostra o NRMSE real. O site exibe as métricas, e a falha de um modelo não impede os outros (`treinar-todos`). A tarefa de validação registra os números antes de abrir a Argentina no site.
- **[Definição de caso e totais da fonte]** 2025 tem 17 mil casos na fonte, contra centenas de milhares nos boletins da temporada 2023/24. Pode ser só confirmados, ou uma base parcial → A tarefa 2.1 confere contra os Boletins Epidemiológicos Nacionais antes do dbt, e o site traz o aviso de definição de caso.
- **[Arquivos sobrepostos com revisões]** Escolher o arquivo errado distorce um ano inteiro → A regra do recurso mais recente é determinística, registrada no log e testada com recursos falsos que se sobrepõem.
- **[XLS antigos com artefatos de planilha]** Valores como "#¡VALOR!" e "(en blanco)" → A limpeza continua no Python (as mesmas regras do `clean_spreadsheet_text`), e a validação de colunas obrigatórias barra o ano.
- **[Migração das tabelas `forecast_*`]** Uma coluna nova nas visões que a API lê → O DDL é idempotente e roda antes da primeira exportação com país. As visões tratam `country` nulo como `BRA` até o `UPDATE`. A API do Brasil é testada contra os dados migrados.
- **[Mais um treino diário no Cloud Run]** O custo dobra nos dias com dados novos dos dois países (~US$ 2 cada) → O treino só roda com gold nova, e os horários são escalonados.
- **[Shape do IGN]** O arquivo é grande, com o Atlântico Sul e as Malvinas → Recortar para as 24 jurisdições continentais e simplificar no BigQuery. O tamanho da resposta é conferido num teste.

## Migration Plan

1. Entregar antes a página de qualidade dos dados (sem commit), que mexe nos mesmos arquivos do site e da API.
2. Ingestão, dbt e geometria em hml; validar a gold contra os boletins.
3. Pacote ML e notebooks com país (`br` padrão), e o orquestrador da Argentina. Rodar o orquestrador da Argentina em hml e registrar as métricas.
4. DDL e exportação com país. Conferir que a API do Brasil responde igual antes e depois.
5. API e site com a Argentina indisponível; depois, `disponivel: true` e o smoke do Playwright.
6. Ligar a agenda da `etl_argentina` em hml. Prod numa tag de versão.

**Rollback:** marcar a Argentina como indisponível em `data/paises.ts` (o site volta a só Brasil), pausar a `etl_argentina`. As colunas `country` e as linhas da Argentina podem ficar: as visões filtram por país.

## Open Questions

- Tolerância exata da simplificação do shape: definida pelo tamanho medido da resposta (alvo abaixo de 150 KB, como o do Brasil).
