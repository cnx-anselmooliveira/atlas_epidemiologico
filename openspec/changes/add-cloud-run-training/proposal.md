# Proposal

## Why

O treino dos seis modelos roda dentro do `airflow-scheduler` da VPS, limitado a 3 CPUs e 3,5 GB. O pool `atlas_treino` deixa passar um modelo pesado por vez (LSTM, bayesiano ou Chronos), e cada treino pode levar até 3 h. Por isso a execução completa (6 modelos × 4 horizontes) leva horas e disputa memória com o site, a API e o próprio Airflow. Os dados são abertos, e o projeto GCP (`ppgcc-dengue-project`) já guarda a gold no BigQuery e os artefatos do MLflow no GCS. Assim, o treino pode sair da VPS para o Google Cloud Run Jobs: a máquina é dimensionada por treino e só é cobrada enquanto o treino roda. O Airflow continua orquestrando, e o container grava direto no MLflow, como o notebook já faz hoje.

## What Changes

- **Imagem de treino nova (`atlas-epidemiologia-ml-train`).** É um alvo novo do `ml/Dockerfile`, com o extra `models` (CatBoost, PyTorch CPU, PyMC, Chronos, papermill), sem JupyterLab. O ponto de entrada executa o notebook de um modelo num horizonte e grava a run no MLflow. A imagem é publicada pelo `ml.yml` no Docker Hub, com as mesmas tags e regras das outras imagens.
- **Comando `atlas-ml treinar-modelo`.** É o mesmo `run_model_notebook` que o Airflow usa hoje, recebendo modelo, horizonte, janela, semente, fonte, `pipeline_run`, versão da gold e versão dos notebooks. O notebook é baixado do repositório público no commit da versão dos notebooks. Assim, um PR só de notebook continua sem exigir imagem nova.
- **Um Cloud Run Job por ambiente com todos os modelos** (`atlas-treino-<ambiente>-tudo`, comando `atlas-ml treinar-todos`): uma tarefa por horizonte, os seis modelos em sequência em cada uma. Roda com uma service account própria, sem chave (BigQuery por IAM), e as credenciais do MLflow vêm do Secret Manager. O CI atualiza a imagem do Job depois de publicar, autenticado por Workload Identity Federation (sem chave do GCP no GitHub).
- **O orquestrador dispara o Cloud Run.** A `atlas_dengue_forecast_br` deixa de disparar as DAGs de modelo e executa o Job uma vez, esperando sem ocupar vaga de worker (adiável); depois compara e exporta como antes. As DAGs de modelo continuam para treino manual na VPS.
- **Notebooks executados no bucket.** Cada notebook executado pelo papermill vai para `gs://<bucket>/forecast/notebooks/<ambiente>/<execução>/h<h>/<modelo>.ipynb`, com um resumo por horizonte, além do artefato da run no MLflow.
- **MLflow aberto à internet com autenticação.** O roteador do MLflow ganha uma lista de IPs própria (`MLFLOW_ALLOWED_CIDRS`). Vazia, ela libera qualquer origem, e o basic auth continua obrigatório. A lista do Airflow (`ADMIN_ALLOWED_CIDRS`) não muda. Hoje as duas usam o mesmo middleware, e um valor vazio nele vira `127.0.0.1/32`, o que bloquearia tudo.
- **Usuário do MLflow para o treino na nuvem** (`treino-cloudrun-<ambiente>`), com permissão `EDIT` no experimento de previsão e nos modelos registrados do ambiente. As credenciais de admin não saem da VPS.
- **Guia de configuração do GCP** com os comandos `gcloud`: APIs, Artifact Registry (repositório remoto do Docker Hub), service accounts, IAM, Secret Manager, Jobs e Workload Identity Federation.

## Capabilities

### New Capabilities
- `cloud-run-training`: o treino dos modelos de previsão num Cloud Run Job, que inclui a imagem de treino e os comandos dela, a origem do notebook pela versão, o Job por ambiente, o disparo e a espera pelo orquestrador, as runs gravadas direto no MLflow, os notebooks executados no bucket, as DAGs de modelo como treino manual na VPS e a atualização da imagem do Job pelo CI.

### Modified Capabilities
- `ml-experiment-tracking`: entra o acesso ao MLflow pela internet, sem lista de IPs e com autenticação obrigatória, separado da lista de IPs do Airflow, além de um usuário próprio para o treino na nuvem. Essa capacidade vem da `add-ml-platform`, ainda não arquivada.

## Impact

- **ML:** `ml/Dockerfile` (alvo `train`), `ml/src/atlas_ml/cli.py` (comando `treinar-modelo`), `ml/src/atlas_ml/forecast/notebook.py` (baixar os notebooks de uma versão) e os testes em `ml/tests/`.
- **DAGs:** `airflow/dags/atlas_dengue_forecast_br.py` (disparo do Job) e `airflow/tests/test_dags.py`.
- **Stack:** `docker-compose.yml` (middleware próprio do MLflow; variáveis `ATLAS_TREINO_JOB`, `CLOUD_RUN_REGION` e `ATLAS_NOTEBOOKS_GCS` no Airflow).
- **CI:** `.github/workflows/ml.yml` (imagem `ml-train` e atualização dos Jobs), com um Environment do GitHub por ambiente guardando os dados do WIF.
- **GCP (fora do repositório, configurado com o usuário via `gcloud`):** APIs Cloud Run, Artifact Registry, Secret Manager e IAM Credentials; o repositório remoto do Artifact Registry; as SAs `atlas-treino-<ambiente>` (runtime) e `atlas-ci-deploy` (CI); o papel de execução de Jobs para a SA que o Airflow já usa; os secrets do MLflow; os quatro Jobs (hml e prod × leve e pesado).
- **Docs:** `deploy/README.md` (guia do GCP e variáveis novas), `airflow/README.md`, `ml/README.md`, `infra/mlflow/README.md`, `CHANGELOG.md`.
- **Custos:** cobrança por vCPU-segundo e GiB-segundo enquanto o treino roda, no projeto GCP (cerca de US$ 2 por execução completa, medido em 28/11/2026). A concorrência fica limitada pelo orquestrador (uma execução por vez, até 4 tarefas).
- **Dependência:** parte das DAGs de modelo da `add-forecast-model-dags` (fábrica `criar_dag_modelo`), ainda em andamento.
- **Fora do escopo:** GPU, treino de prod antes de validar em hml, mudanças nos notebooks, na comparação, na exportação e na `etl_brasil`, e apagar as DAGs de modelo (ficam para treino manual na VPS).
