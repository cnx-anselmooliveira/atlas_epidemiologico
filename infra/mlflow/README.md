# Servidor MLflow (`atlas-epidemiologia-mlflow`)

Imagem do servidor de rastreamento. Os metadados ficam no Postgres. Os artefatos ficam no GCS e passam pelo próprio servidor (`--serve-artifacts`), então os clientes não precisam de credencial do bucket. Na VPS, a imagem roda com autenticação (`basic-auth`).

## Variáveis

| Variável | Obrigatória | Descrição |
|---|---|---|
| `MLFLOW_BACKEND_STORE_URI` | sim | `postgresql://mlflow:<senha>@postgres:5432/mlflow` |
| `MLFLOW_ARTIFACTS_BUCKET` | sim* | Bucket GCS. Os artefatos vão para `gs://<bucket>/mlflow/<instalação>/` |
| `MLFLOW_INSTALLATION` | sim* | `dev` (compose local) ou `vps` |
| `MLFLOW_ARTIFACTS_DESTINATION` | — | Usado quando não há bucket (ex.: `/home/mlflow/mlartifacts`, o volume local do dev). Com bucket definido, o GCS tem precedência |
| `GOOGLE_APPLICATION_CREDENTIALS` | com GCS | Caminho da chave da SA do MLflow (só acesso ao bucket) |
| `MLFLOW_AUTH` | — | `true` liga a autenticação (exigido na VPS) |
| `MLFLOW_AUTH_DATABASE_URI` | com auth | Banco de usuários/permissões (`…/mlflow_auth`) |
| `MLFLOW_ADMIN_USERNAME` / `MLFLOW_ADMIN_PASSWORD` | com auth | Admin criado no primeiro boot |
| `MLFLOW_FLASK_SERVER_SECRET_KEY` | com auth | Chave fixa do CSRF; tem de ser a mesma entre reinícios |
| `MLFLOW_ALLOWED_HOSTS` | na VPS | Ex.: `mlflow.dengue.contovisual.com.br` (proteção contra DNS rebinding) |
| `MLFLOW_WORKERS` | — | Processos do servidor (padrão 2) |
| `MLFLOW_SERVER_ENABLE_JOB_EXECUTION` | — | Variável do próprio MLflow 3.x. Ligada por padrão, sobe um executor de jobs com ~9 processos (~2 GB). O stack a desliga (`false`) |

\* Ou `MLFLOW_ARTIFACTS_DESTINATION`.

Se faltar alguma variável obrigatória, o entrypoint para com uma mensagem que diz qual é. A senha do admin não aparece no comando do processo: ela vai para um `basic_auth.ini` com permissão 600, gerado a partir de `basic_auth.ini.tmpl`.

## Usuários do Airflow (VPS)

Cada Airflow (hml e prod) usa um usuário próprio no MLflow. Crie-os uma vez, como admin:

```sh
docker exec -it <container-mlflow> sh -c '
  MLFLOW_TRACKING_USERNAME=$MLFLOW_ADMIN_USERNAME MLFLOW_TRACKING_PASSWORD=$MLFLOW_ADMIN_PASSWORD python -c "
from mlflow.server import get_app_client
c = get_app_client(\"basic-auth\", tracking_uri=\"http://127.0.0.1:5000\")
c.create_user(username=\"airflow-hml\", password=\"<senha-hml>\")
c.create_user(username=\"airflow-prod\", password=\"<senha-prod>\")
"'
```

- **Permissões:** o padrão (`default_permission = READ`) deixa todo usuário autenticado ler. Quem cria um experimento ou um modelo registrado vira dono dele (`MANAGE`).
- **Experimentos compartilhados:** se hml e prod gravam no mesmo experimento (ex.: `atlas/example`), dê `EDIT` ao outro usuário. Faça o mesmo no modelo registrado:
  ```python
  c.create_experiment_permission(experiment_id="<id>", username="airflow-prod", permission="EDIT")
  c.create_registered_model_permission(name="atlas-example", username="airflow-prod", permission="EDIT")
  ```
- **Credenciais nas stacks:** guarde-as como `MLFLOW_TRACKING_USERNAME` / `MLFLOW_TRACKING_PASSWORD` nas variáveis de cada stack do Airflow no Portainer.

## Acesso pela internet

O Traefik dá ao MLflow uma lista de origens própria (`MLFLOW_ALLOWED_CIDRS`), separada da do Airflow (`ADMIN_ALLOWED_CIDRS`). Vazia, aceita qualquer origem: o treino no Cloud Run sai por IPs variáveis. Quem protege é o login: sem credenciais, a API responde 401. Para fechar, preencha `MLFLOW_ALLOWED_CIDRS` com as faixas permitidas e faça o redeploy (o Airflow não muda).

## Usuário do treino na nuvem

O Cloud Run Job de cada ambiente grava com o usuário `treino-cloudrun-<ambiente>`, nunca com o admin. `usuario_treino.py` cria o usuário e dá `EDIT` no experimento `atlas/dengue-forecast-br` e nos modelos `atlas-br-*` do ambiente (em hml, os de sufixo `_hml`; em prod, os sem sufixo). Ele roda de qualquer máquina com acesso ao MLflow, como admin, e pode rodar de novo sem efeito colateral (só regrava a senha):

```sh
MLFLOW_TRACKING_URI=https://<MLFLOW_HOST> MLFLOW_ADMIN_USERNAME=... MLFLOW_ADMIN_PASSWORD=... \
TREINO_SENHA="$(python -c 'import secrets; print(secrets.token_urlsafe(24))')" \
python infra/mlflow/usuario_treino.py hml
```

A senha não é impressa. Grave a mesma no Secret Manager (`atlas-<ambiente>-mlflow-treino-senha`, e o nome do usuário em `-usuario`); o passo a passo está no guia do GCP em `deploy/README.md`. Um modelo que o próprio usuário registrar fica com ele como dono.

## Build e teste local

```sh
docker build -t atlas-epidemiologia-mlflow:local --build-arg ATLAS_GIT_SHA=$(git rev-parse HEAD) infra/mlflow/
```

Verificado: `/health` → 200; API sem credenciais ou com senha errada → 401; admin → 200; `airflow-hml` criado lê e cria experimentos.
