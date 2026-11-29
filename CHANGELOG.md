# Changelog

Todas as mudanças relevantes do projeto são registradas aqui.

O formato segue o [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/) e o projeto usa versões `vX.Y` (tags em `main`). Cada versão publica as imagens Docker `X.Y` e uma [GitHub Release](https://github.com/cnx-anselmooliveira/atlas_epidemiologico/releases) com notas detalhadas.

## [Não lançado]

### Mudado
- **BREAKING — nomes dos datasets por ambiente:** dev passa a usar `bronze_dev`, `silver_dev`, `gold_dev` e `forecast_dev` (e o landing `landing/dev/...`), hml continua com `*_hml`, e prod usa os nomes limpos `bronze`, `silver`, `gold` e `forecast` (landing `landing/sinan/dengue/`). A regra vem do `ATLAS_ENV` no Airflow, no dbt, no `atlas_ml`, nos notebooks e no backend; `ATLAS_FORECAST_DATASET`, `BQ_DATASET_GOLD` e `BQ_DATASET_FORECAST` viram só override. Os dados de dev são migrados para `*_dev`.

## [1.0] - 2026-11-29

Primeira versão: o Atlas do Brasil (série histórica, mapa, previsão e qualidade dos dados) com o treino no Cloud Run.

### Mudado
- **Treino só no Cloud Run:** saem as DAGs `atlas_forecast_<modelo>` (treino na VPS) e o pool `atlas_treino`; um modelo isolado se treina executando o Job à mão.
- **Promoção automática em hml:** o orquestrador move o alias `@hml` para as versões da própria execução antes de exportar; prod continua com promoção manual.
- **Ingestão do SINAN sem espera:** a `ingestao_sinan_brasil` verifica o OpenDataSUS uma vez; sem dados novos, termina com sucesso sem carregar nada e tenta de novo no dia seguinte (sai o parâmetro `janela_horas`).
- **Jupyter de hml:** a cada início, repõe os notebooks que faltam no volume de trabalho, virgens e na versão da imagem, sem sobrescrever o que existe.
- **Memória da VPS de hml:** MLflow sem o executor de jobs do MLflow 3.x (de ~2 GB para ~0,5 GB) e `ATLAS_THREADS=1` no Airflow.

### Adicionado
- **Página Qualidade dos dados** (`/qualidade-dos-dados`): classificação final e preenchimento dos campos das notificações do SINAN, no Brasil e por UF, em faixas fixas, com a evolução desde 2000.
- **Treino no Cloud Run:** a `atlas_dengue_forecast_br` treina os seis modelos no Cloud Run Job `atlas-treino-<amb>-tudo` (uma tarefa por horizonte, comando `atlas-ml treinar-todos`). Imagem nova `atlas-epidemiologia-ml-train`, atualizada no Job pelo CI (WIF, sem chave). Cada notebook executado vai para `gs://ppgcc-bucket/forecast/notebooks/<amb>/`. O MLflow ganha lista de origens própria (aberto com login) e um usuário de treino por ambiente. Scripts `platform/gcp/treino-cloudrun.sh` e `ci-wif.sh`; guia em `deploy/README.md`.
- **Via rápida do CI:** PR só de DAGs, notebooks, docs ou OpenSpec pula o build das imagens, o e2e, o frontend, o backend e os testes do pacote `ml`; os testes das DAGs rodam na imagem `:hml` publicada. `platform/ci/testar-dags.sh` roda os mesmos testes localmente, em menos de 1 minuto. Notebooks deixam de disparar o build das imagens `ml` e `ml-notebook`.
- **Esteira de imagens para hml:** publicação no DockerHub de `airflow`, `mlflow` e `ml` (além de `frontend` e `backend`), disparo manual, verificação de secrets antes dos testes e deploy no Portainer por GitHub Environment (`hml` e `prod`). Passo a passo em `deploy/README.md`.
- **Plataforma de ML local** (`platform/`): Postgres, MLflow 3.18 e Airflow 3.3 em compose, com artefatos no GCS (`gs://ppgcc-bucket/mlflow/dev/`) ou em volume local, e Jupyter opcional.
- **Pacote `atlas_ml`** com o CLI `atlas-ml`:
  - configuração por ambiente;
  - tags de reprodutibilidade `atlas.*` em toda run;
  - leitura de features do BigQuery com versão dos dados;
  - experimento de exemplo;
  - promoção de modelos `@dev` → `@hml` → `@prod`.
- **Imagens:**
  - servidor MLflow com autenticação;
  - Airflow com o `atlas_ml` num ambiente isolado;
  - imagem de treino.
- **Núcleo de previsão de incidência por UF** (em andamento): painel da gold do SINAN, divisões temporais sem vazamento.
- **Documentação:** levantamento dos modelos do ESA-UNICEF Dengue Forecast Project.
- **Governança:**
  - README com badges;
  - licença MIT;
  - CONTRIBUTING;
  - código de conduta;
  - política de segurança com reporte privado;
  - modelos de issue e PR;
  - CITATION.cff;
  - publicação de releases a partir das tags.

<!-- Ao publicar uma versão: renomeie [Não lançado] para [X.Y] - AAAA-MM-DD, crie um novo [Não lançado]
     vazio acima e adicione o link da versão abaixo. -->
[Não lançado]: https://github.com/cnx-anselmooliveira/atlas_epidemiologico/compare/v1.0...dev
[1.0]: https://github.com/cnx-anselmooliveira/atlas_epidemiologico/releases/tag/v1.0
