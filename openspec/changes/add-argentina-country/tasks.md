# Tasks

## 1. Ingestão da Argentina

- [x] 1.1 `airflow/dags/atlas_ingest/argentina.py`: listar os recursos do CKAN (`package_show` de `vigilancia-de-dengue-y-zika`), ler CSV e XLS/XLSX (encoding detectado), padronizar as variantes de coluna num esquema único, limpar os artefatos de planilha e descobrir os anos que cada arquivo cobre. Verificar com testes sem rede em `airflow/tests/test_argentina_ingest.py`: os dois esquemas (2018 e 2025), latin1 e UTF-8 com BOM, "#¡VALOR!" virando nulo e os anos cobertos.
- [x] 1.2 Plano de sincronização com o arquivo vigente por ano (design, decisão 2): para cada ano, o recurso de `last_modified` mais recente; anos cujo recurso vigente mudou entram no plano. Verificar com testes de recursos sobrepostos ("2023-2024", "2024", "2024_actualización", "2024-2025"): 2024 vem só da atualização mais recente, a soma não dobra, e o log lista os recursos descartados.
- [x] 1.3 Landing e bronze: baixar para `gs://<bucket>/landing/<amb>/argentina/dengue/` com a metadata (versão, colunas, encoding, anos), carregar `bronze[_<amb>].bronze_dengue_argentina_arquivos` particionada por ano (substituindo a partição inteira), validar as contagens e as colunas contra o arquivo e só então marcar `bronze_versao`. Verificar com testes (bucket e BigQuery falsos) da carga, da validação que falha sem marcar o ano e da segunda execução sem mudanças.
- [x] 1.4 DAG `ingestao_argentina` (sem agendamento, `max_active_runs=1`): `detectar_diferencas` com verificação única → `baixar[arquivo]` → `carga_ano[ano]` (carregar, validar, marcar) → `resumo`, no molde da `ingestao_sinan_brasil`. Verificar com `airflow/tests/test_dags.py` (forma, sem sensor, mapeamentos) e disparando em hml: a primeira execução carrega 2018–2026 e a segunda termina com "sem dados novos" e as cargas `skipped`.
- [x] 1.5 Documentar a ingestão em `airflow/README.md` (fonte, licença CC BY 4.0, landing, regra do arquivo vigente, como forçar a recarga de um ano). Verificar que o texto bate com os testes da 1.2 e 1.3.

## 2. Gold da Argentina e geometria

- [ ] 2.1 Conferir a definição de caso e os totais da fonte contra os Boletins Epidemiológicos Nacionais (temporadas 2023/24 e 2024/25, total e 3 províncias) e registrar em `docs/referencias/argentina-fonte.md`: definição de caso, cobertura por ano, divergências. Verificar que o documento cita os boletins usados e os números comparados.
- [x] 2.2 Seeds `seed_provincia_argentina` (INDEC → ISO 3166-2:AR sem prefixo → nome, 24 linhas) e `seed_populacao_provincia_argentina` (projeções do INDEC por província e ano mais o Censo 2022, com `population_origin`). Verificar com testes dbt (`unique`, `not_null`, `accepted_values` dos códigos, 24 províncias por ano) e com a soma nacional de 2022 contra o Censo.
- [x] 2.3 `bronze_dengue_argentina` passa a ler `bronze_dengue_argentina_arquivos`, sem os COALESCE de esquema. A silver por província e semana e as golds `gold_dengue_casos_provincia_semanal_argentina` (série regular, `uf` ISO, população, incidência) e `gold_dengue_casos_argentina_semanal` (com os casos sem província) entram com a tag `argentina`, e os yml documentam cada coluna e a definição de caso da 2.1. Verificar com testes dbt (unicidade de `uf` + `week_start`, série sem buracos, 24 províncias, soma nacional = províncias + desconhecida) e com `dbt build --select tag:argentina` em dev (30/30 em 29/11/2026; em hml, na 7.1).
- [x] 2.4 Geometria: `airflow/dags/atlas_ingest/geo_argentina.py` carrega o shape "Provincias" do IGN em `silver[_<amb>].silver_geo_provincia_argentina` (24 jurisdições continentais, GEOGRAPHY simplificada, `uf` e nome). Verificar com teste do recorte e da junção (24 linhas, um código por província igual ao da gold) e com o tamanho do GeoJSON gerado abaixo de 150 KB.
- [x] 2.5 Tags `brasil` e `argentina` nos models e seeds de cada país, `dbt_brasil` selecionando `tag:brasil` e a nova `dbt_argentina` com `tag:argentina` (Cosmos), só se a bronze for mais nova que a gold ou com `forcar_dbt`. Verificar com `test_dags.py` (seleções, nenhum model da Argentina no grafo do Brasil e vice-versa) e com `dbt ls --select tag:brasil` igual ao conjunto atual mais nada.

## 3. Previsão por país

- [ ] 3.1 Registro de países em `atlas_ml.forecast.paises` (gold por região, gold nacional, experimento, prefixo de registro, total nacional, features: Brasil com canais e relevo, Argentina só casos), com as funções de dataset, registro e comparação recebendo o país (padrão `br`). Verificar com testes do pacote: padrão `br` igual ao atual (nomes, tabela, experimento) e `ar` com `atlas-ar-…` e `dengue-forecast-ar`.
- [ ] 3.2 Parâmetro `pais` nos seis notebooks (padrão `br`), lido pelo código comum, e `atlas-ml treinar-modelo`/`treinar-todos --pais`, com os notebooks no bucket em `<prefixo>/<pais>/<execução>/`. Verificar com as verificações de notebook do CI (`verificar_comum.py`, `verificar_sem_saidas.py`) e com os testes do CLI (país repassado, caminho no bucket por país).
- [ ] 3.3 Fábrica `criar_orquestrador(pais)` em `atlas_ingest/forecast_orquestrador.py`: a `atlas_dengue_forecast_br` com o mesmo `dag_id`, as mesmas tarefas e o mesmo Job (`atlas-treino-<amb>-tudo`); e a nova `atlas_dengue_forecast_ar` disparando o Job próprio da Argentina (`ATLAS_TREINO_JOB_AR`, padrão `atlas-treino-<amb>-ar`) com `--pais ar` e a comparação no experimento da Argentina. Verificar com `test_dags.py` (as duas DAGs, um Job por país, argumentos por país, a do Brasil idêntica à atual).
- [ ] 3.4a Job da Argentina: `platform/gcp/treino-cloudrun.sh <amb> --pais ar` cria o `atlas-treino-<amb>-ar` com a SA `atlas-treino-<amb>-ar` (leitura só das golds da Argentina, criação de objetos no bucket, secrets do MLflow), e o `deploy-train` do `ml.yml` atualiza os Jobs dos dois países. Verificar com `--dry-run` (comandos do Job e da SA da Argentina, sem tocar no do Brasil), `shellcheck`/`actionlint` no CI e `gcloud run jobs describe atlas-treino-hml-ar` depois de aplicar em hml.
- [ ] 3.4 DDL de `forecast_*` com `country` (`ALTER TABLE ADD COLUMN` + `UPDATE … 'BRA'`, idempotente), visões `forecast_current_*` por país, e a exportação recebendo o país, gravando `country` e as figuras em `forecast/<pais>/…`. Verificar com testes do DDL e da exportação (duas exportações de países diferentes não se sobrepõem; rodar o DDL duas vezes não muda nada) e, em hml, contagens do Brasil iguais antes e depois da migração.
- [ ] 3.5 Imagem `ml-train` nova nos Jobs de hml e execução do orquestrador da Argentina em hml. Verificar a execução só no `atlas-treino-hml-ar`, 24 runs no experimento `atlas/dengue-forecast-ar`, 4 `compare` só com modelos argentinos, a exportação com `country = 'ARG'` e os notebooks em `…/hml/ar/<execução>/`. Registrar tempos e NRMSE em `docs/referencias/resultados-forecast-ar.md`.
- [ ] 3.6 Documentar a previsão por país em `ml/README.md` e `airflow/README.md` (parâmetro `pais`, nomes por país, orquestradores). Verificar que os nomes no texto batem com os testes da 3.1 e 3.3.

## 4. Fluxo diário da Argentina

- [ ] 4.1 DAG `etl_argentina` (04h00 de Brasília em hml e prod; manual em dev): `ingestao_argentina` → `dbt_argentina` → `decidir_treino` (gold da Argentina × modelos `atlas-ar-*` vigentes) → `atlas_dengue_forecast_ar`, com `forcar_dbt` e `forcar_treino`, reaproveitando os helpers de `atlas_ingest/etl_brasil.py` com o país. Verificar com `test_dags.py` e `test_etl_brasil.py` estendido (decisão por país) e disparando em hml num dia sem dados novos: termina em minutos, com dbt e treino pulados.
- [ ] 4.2 Documentar o fluxo em `deploy/README.md` (fluxo diário da Argentina, horário, como forçar). Verificar que o horário e os parâmetros do texto batem com a DAG.

## 5. API por país

- [x] 5.1 `tables.py` e as rotas `/gold/{pais}/casos-semanal` e `/gold/{pais}/casos-regiao-semanal` (filtros `regiao`, `epi_year`), com `pais` em `br` ou `ar` (404 sem consulta para os outros) e as rotas atuais do Brasil como aliases. Verificar com `backend/tests/test_api.py`: Argentina por província e ano, 404 do Paraguai sem chamar o repositório, e as rotas antigas com a mesma resposta.
- [ ] 5.2 `?pais=` nas rotas `/forecast/*` (padrão `br`), filtrando por `country`. Verificar com testes: sem país = Brasil, com `ar` só linhas argentinas, figuras no caminho do país.
- [ ] 5.3 Rota `/geo/{pais}`: GeoJSON das províncias a partir de `silver_geo_provincia_argentina`, com cache Redis por geração da tabela e 503 genérico sem cache e sem banco. Verificar com testes (primeiro pedido grava, segundo vem do cache, geração nova invalida, 503 sem detalhes) e com `curl` em hml.
- [ ] 5.4 Documentar as rotas em `backend/README.md`. Verificar com `curl` de cada rota documentada em hml.

## 6. Site com seletor de país

- [x] 6.1 Bandeiras: SVG 4:3 dos 12 países sul-americanos de `flag-icons` em `frontend/public/flags/` com a licença MIT, e o registro `data/paises.ts` (código, nome, bandeira, disponível, regiões, fonte, aviso), com `data/provincias-ar.ts`. Verificar com teste de que cada país tem um SVG com `viewBox` e que só Brasil e Argentina estão disponíveis.
- [x] 6.2 `CountrySwitcher.astro`: links com `aria-current`, `aria-disabled` e "em breve" nos indisponíveis, mantendo os outros parâmetros da URL, estilo `.ds-segmented` com tokens do design system e sem JavaScript. Verificar com testes de componente (atributos, links preservando parâmetros, indisponível sem `href`).
- [ ] 6.3 `/serie-historica`, `/mapa` e `/previsao` com `?pais=` (padrão `br`): regiões, totais, textos de fonte e aviso de definição de caso por país; mapa recebendo a URL da geometria (asset do Brasil, `/geo/ar` da Argentina); previsão com `pais` em todas as chamadas; links do cabeçalho mantendo o país. O mock do backend ganha dados da Argentina. Verificar com `frontend/tests/paginas.test.ts` (as três páginas nos dois países, endereços atuais = Brasil, país mantido na navegação).
- [ ] 6.4 Smoke do Playwright: troca de país nas três páginas, 360 px sem rolagem horizontal da página, bandeira indisponível sem efeito, páginas sem JavaScript com o seletor funcionando. Verificar com o smoke verde no CI.
- [ ] 6.5 Documentar o seletor e o registro de países em `frontend/README.md` (como tornar um país disponível). Verificar que os passos do texto batem com `data/paises.ts`.

## 7. Integração em hml

- [ ] 7.1 Com o usuário: ingestão, dbt, geometria e o orquestrador da Argentina em hml, depois `disponivel: true` para a Argentina, publicação do site e conferência nas três páginas. Verificar os números de 2 províncias e do total contra o BigQuery, o mapa com as 24 províncias, a previsão com as métricas da 3.5 e o Brasil igual a antes.
- [ ] 7.2 Ligar a agenda da `etl_argentina` em hml e acompanhar uma execução agendada. Verificar no Airflow a execução das 04h00 terminando com sucesso.

## Workflow follow-up

- Entregar e commitar antes a página de qualidade dos dados, que mexe em `gold.ts`, `tables.py`, `fixtures.mjs` e nos testes de páginas.
- Prod: repetir a 7.1 e a 7.2 em prod numa tag de versão, depois da validação em hml.
- Arquivar esta change depois da revisão.
