# Proposal

## Why

O treino dos seis modelos roda dentro do `airflow-scheduler` da VPS, limitado a 3 CPUs e 3,5 GB. O pool `atlas_treino` deixa passar um modelo pesado por vez (LSTM, bayesiano ou Chronos), e cada treino pode levar até 3 h. Por isso a execução completa (6 modelos × 4 horizontes) leva horas e disputa memória com o site, a API e o próprio Airflow. Os dados são abertos, e o projeto GCP (`ppgcc-dengue-project`) já guarda a gold no BigQuery e os artefatos do MLflow no GCS. Assim, o treino pode sair da VPS para o Google Cloud Run Jobs: a máquina é dimensionada por treino e só é cobrada enquanto o treino roda. O Airflow continua orquestrando, e o container grava direto no MLflow, como o notebook já faz hoje.

## What Changes

- **Imagem de treino nova (`atlas-epidemiologia-ml-train`).** É um alvo novo do `ml/Dockerfile`, com o extra `models` (CatBoost, PyTorch CPU, PyMC, Chronos, papermill), sem JupyterLab. O ponto de entrada executa o notebook de um modelo num horizonte e grava a run no MLflow. A imagem é publicada pelo `ml.yml` no Docker Hub, com as mesmas tags e regras das outras imagens.
- **Comando `atlas-ml treinar-modelo`.** É o mesmo `run_model_notebook` que o Airflow usa hoje, recebendo modelo, horizonte, janela, semente, fonte, `pipeline_run`, versão da gold e versão dos notebooks. O notebook é baixado do repositório público no commit da versão dos notebooks. Assim, um PR só de notebook continua sem exigir imagem nova.
- **Cloud Run Jobs por ambiente e classe de recurso:** `atlas-treino-<ambiente>-leve` e `atlas-treino-<ambiente>-pesado`. Eles rodam com uma service account própria, sem chave (BigQuery por IAM), e as credenciais do MLflow vêm do Secret Manager. O CI atualiza a imagem dos Jobs depois de publicar, autenticado por Workload Identity Federation (sem chave do GCP no GitHub).
- **As DAGs de modelo disparam o Cloud Run.** Com `ATLAS_TREINO_EXECUTOR=cloudrun`, a tarefa `treinar` de cada horizonte executa o Job da classe do modelo, passando os parâmetros por *overrides*. Ela espera sem ocupar vaga de worker (adiável). Uma tarefa seguinte busca no MLflow a run criada e registra no log as métricas, como hoje. Com `local` (o padrão), tudo continua como está, o que serve ao dev e ao rollback.
- **MLflow aberto à internet com autenticação.** O roteador do MLflow ganha uma lista de IPs própria (`MLFLOW_ALLOWED_CIDRS`). Vazia, ela libera qualquer origem, e o basic auth continua obrigatório. A lista do Airflow (`ADMIN_ALLOWED_CIDRS`) não muda. Hoje as duas usam o mesmo middleware, e um valor vazio nele vira `127.0.0.1/32`, o que bloquearia tudo.
- **Usuário do MLflow para o treino na nuvem** (`treino-cloudrun-<ambiente>`), com permissão `EDIT` no experimento de previsão e nos modelos registrados do ambiente. As credenciais de admin não saem da VPS.
- **Guia de configuração do GCP** com os comandos `gcloud`: APIs, Artifact Registry (repositório remoto do Docker Hub), service accounts, IAM, Secret Manager, Jobs e Workload Identity Federation.

## Capabilities

### New Capabilities
- `cloud-run-training`: o treino de um modelo de previsão num Cloud Run Job, que inclui a imagem de treino e o comando dela, a origem do notebook pela versão, os Jobs por ambiente e classe, o disparo e a espera pelas DAGs de modelo, a run gravada direto no MLflow, a seleção do executor (`local` ou `cloudrun`) e a atualização da imagem dos Jobs pelo CI.

### Modified Capabilities
- `ml-experiment-tracking`: entra o acesso ao MLflow pela internet, sem lista de IPs e com autenticação obrigatória, separado da lista de IPs do Airflow, além de um usuário próprio para o treino na nuvem. Essa capacidade vem da `add-ml-platform`, ainda não arquivada.

## Impact

- **ML:** `ml/Dockerfile` (alvo `train`), `ml/src/atlas_ml/cli.py` (comando `treinar-modelo`), `ml/src/atlas_ml/forecast/notebook.py` (baixar os notebooks de uma versão) e os testes em `ml/tests/`.
- **DAGs:** `airflow/dags/atlas_ingest/forecast_modelo.py` (executor, Job por classe, tarefa de resultado) e `airflow/tests/test_dags.py`.
- **Stack:** `docker-compose.yml` (middleware próprio do MLflow; variáveis `ATLAS_TREINO_EXECUTOR`, `CLOUD_RUN_REGION` e `MLFLOW_PUBLIC_URI` no Airflow).
- **CI:** `.github/workflows/ml.yml` (imagem `ml-train` e atualização dos Jobs), com um Environment do GitHub por ambiente guardando os dados do WIF.
- **GCP (fora do repositório, configurado com o usuário via `gcloud`):** APIs Cloud Run, Artifact Registry, Secret Manager e IAM Credentials; o repositório remoto do Artifact Registry; as SAs `atlas-treino-<ambiente>` (runtime) e `atlas-ci-deploy` (CI); o papel de execução de Jobs para a SA que o Airflow já usa; os secrets do MLflow; os quatro Jobs (hml e prod × leve e pesado).
- **Docs:** `deploy/README.md` (guia do GCP e variáveis novas), `airflow/README.md`, `ml/README.md`, `infra/mlflow/README.md`, `CHANGELOG.md`.
- **Custos:** cobrança por vCPU-segundo e GiB-segundo enquanto o treino roda, no projeto GCP. A concorrência fica limitada por um pool próprio do Airflow.
- **Dependência:** parte das DAGs de modelo da `add-forecast-model-dags` (fábrica `criar_dag_modelo`), ainda em andamento.
- **Fora do escopo:** GPU, treino de prod antes de validar em hml, mudanças nos notebooks, na comparação, na exportação e na `etl_brasil`, e tirar o treino local (ele continua como executor `local`).
