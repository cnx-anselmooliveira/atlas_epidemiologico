#!/usr/bin/env bash
# Configura o treino dos modelos no Cloud Run para um ambiente (hml ou prod). Pode rodar de novo: o que já
# existe é mantido ou atualizado, nada é apagado.
#
#   platform/gcp/treino-cloudrun.sh hml [--dry-run] [--imagem <imagem@digest>]
#
# Aplica (add-cloud-run-training, design, decisões 4 a 6):
#   - APIs: Cloud Run, Artifact Registry, Cloud Build, Secret Manager e IAM Credentials;
#   - Artifact Registry: "atlas" (imagens do Cloud Build) e "dockerhub" (remoto, espelha o Docker Hub);
#   - SA atlas-treino-<amb>: BigQuery (jobUser, readSessionUser), leitura da gold do ambiente pela lista de
#     acesso do dataset, criação de objetos no bucket (notebooks executados) e leitura dos dois secrets;
#   - secrets atlas-<amb>-mlflow-treino-{usuario,senha}: só cria (o valor vem de infra/mlflow/usuario_treino.py);
#   - SA do Airflow (training_sa): executar o Job, ler o estado das execuções e agir como a SA do Job;
#   - Job atlas-treino-<amb>-tudo: 4 vCPU / 16 GiB, 4 h por tarefa, sem novas tentativas.
#
# Variáveis (com padrão): GCP_PROJECT, CLOUD_RUN_REGION (região dos datasets: US -> us-central1), ATLAS_BUCKET,
# AIRFLOW_SA (a do secret training_sa), MLFLOW_HOST (padrão mlflow-atlas-<amb>.contovisual.com.br).
# Sem --imagem, o Job é criado com a imagem ml-train:<amb> do repositório remoto (a primeira vez) ou mantém a atual.
set -euo pipefail

uso() { sed -n '2,20p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }

AMBIENTE="${1:-}"
[[ "$AMBIENTE" =~ ^(hml|prod)$ ]] || uso
shift
SECO=0
IMAGEM=""
while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) SECO=1 ;;
    --imagem) IMAGEM="${2:?--imagem pede um valor}"; shift ;;
    *) uso ;;
  esac
  shift
done

PROJETO="${GCP_PROJECT:-ppgcc-dengue-project}"
REGIAO="${CLOUD_RUN_REGION:-us-central1}"
BUCKET="${ATLAS_BUCKET:-ppgcc-bucket}"
AIRFLOW_SA="${AIRFLOW_SA:-anselmo-oliveira@${PROJETO}.iam.gserviceaccount.com}"
if [ "$AMBIENTE" = prod ]; then MLFLOW_PADRAO="mlflow-atlas.contovisual.com.br"; else MLFLOW_PADRAO="mlflow-atlas-${AMBIENTE}.contovisual.com.br"; fi
MLFLOW_HOST="${MLFLOW_HOST:-$MLFLOW_PADRAO}"
SA_NOME="atlas-treino-${AMBIENTE}"
SA="${SA_NOME}@${PROJETO}.iam.gserviceaccount.com"
JOB="atlas-treino-${AMBIENTE}-tudo"
# gold do ambiente: gold_hml em hml e gold em prod (mesmo mapa de atlas_ingest/ambiente.py e da macro do dbt)
if [ "$AMBIENTE" = prod ]; then GOLD="gold"; else GOLD="gold_${AMBIENTE}"; fi
SECRET_USUARIO="atlas-${AMBIENTE}-mlflow-treino-usuario"
SECRET_SENHA="atlas-${AMBIENTE}-mlflow-treino-senha"
IMAGEM_PADRAO="${REGIAO}-docker.pkg.dev/${PROJETO}/dockerhub/anselmomendes/atlas-epidemiologia-ml-train:${AMBIENTE}"

# Executa, ou só mostra com --dry-run. Os comandos que só leem rodam sempre (decidem o que fazer).
faz() {
  echo "+ $*"
  if [ "$SECO" -eq 0 ]; then "$@"; fi
}
existe() { "$@" >/dev/null 2>&1; }

if [ "$SECO" -eq 0 ]; then
  conta="$(gcloud config get-value account 2>/dev/null || true)"
  [ -n "$conta" ] || { echo "erro: gcloud sem conta autenticada (gcloud auth login)" >&2; exit 1; }
  echo "conta: $conta | projeto: $PROJETO | região: $REGIAO | ambiente: $AMBIENTE"
fi

echo "== APIs"
faz gcloud services enable run.googleapis.com artifactregistry.googleapis.com cloudbuild.googleapis.com \
  secretmanager.googleapis.com iamcredentials.googleapis.com --project "$PROJETO"

echo "== Artifact Registry"
if ! existe gcloud artifacts repositories describe atlas --location "$REGIAO" --project "$PROJETO"; then
  faz gcloud artifacts repositories create atlas --repository-format=docker --location "$REGIAO" \
    --description="Imagens do Atlas (treino no Cloud Run)" --project "$PROJETO"
fi
if ! existe gcloud artifacts repositories describe dockerhub --location "$REGIAO" --project "$PROJETO"; then
  faz gcloud artifacts repositories create dockerhub --repository-format=docker --location "$REGIAO" \
    --mode=remote-repository --remote-docker-repo=DOCKER-HUB \
    --description="Espelho do Docker Hub (imagem ml-train publicada pelo CI)" --project "$PROJETO"
fi

echo "== Service account $SA"
if ! existe gcloud iam service-accounts describe "$SA" --project "$PROJETO"; then
  faz gcloud iam service-accounts create "$SA_NOME" --display-name="Atlas - treino no Cloud Run (${AMBIENTE})" \
    --project "$PROJETO"
  [ "$SECO" -eq 1 ] || sleep 10  # a SA nova leva alguns segundos para aceitar vínculos de IAM
fi
for papel in roles/bigquery.jobUser roles/bigquery.readSessionUser; do
  faz gcloud projects add-iam-policy-binding "$PROJETO" --member="serviceAccount:$SA" --role="$papel" \
    --condition=None --format=none
done
# leitura da gold pela lista de acesso do dataset (o vínculo IAM por dataset exige liberação especial)
if [ "$SECO" -eq 0 ]; then
  acesso="$(mktemp)"
  bq show --format=prettyjson "${PROJETO}:${GOLD}" | python3 -c '
import json, sys
d, sa = json.load(sys.stdin), sys.argv[1]
if not any(a.get("userByEmail") == sa for a in d["access"]):
    d["access"].append({"role": "READER", "userByEmail": sa})
json.dump({"access": d["access"]}, sys.stdout)' "$SA" >"$acesso"
  bq update --source "$acesso" "${PROJETO}:${GOLD}" >/dev/null
  rm -f "$acesso"
  echo "+ ${GOLD}: READER para $SA"
else
  echo "+ bq update --source <acesso de ${GOLD} + READER $SA> ${PROJETO}:${GOLD}"
fi
# cria os notebooks executados; sem ler, sobrescrever nem apagar (o bucket não aceita condição por prefixo)
faz gcloud storage buckets add-iam-policy-binding "gs://${BUCKET}" --member="serviceAccount:$SA" \
  --role=roles/storage.objectCreator --format=none

echo "== Secrets do MLflow"
for s in "$SECRET_USUARIO" "$SECRET_SENHA"; do
  if ! existe gcloud secrets describe "$s" --project "$PROJETO"; then
    faz gcloud secrets create "$s" --replication-policy=automatic --project "$PROJETO" --format=none
    echo "   (sem valor: grave com 'gcloud secrets versions add $s --data-file=-')"
  fi
  faz gcloud secrets add-iam-policy-binding "$s" --member="serviceAccount:$SA" \
    --role=roles/secretmanager.secretAccessor --project "$PROJETO" --format=none
done

echo "== Job $JOB"
args=(
  --project "$PROJETO" --region "$REGIAO" --service-account "$SA"
  --cpu 4 --memory 16Gi --task-timeout 4h --max-retries 0 --tasks 1
  --command atlas-ml --args="treinar-todos,--help"
  --set-env-vars "ATLAS_ENV=${AMBIENTE},GCP_PROJECT=${PROJETO},MLFLOW_TRACKING_URI=https://${MLFLOW_HOST},ATLAS_REPO=cnx-anselmooliveira/atlas_epidemiologico,ATLAS_THREADS=4,ATLAS_NOTEBOOKS_GCS=gs://${BUCKET}/forecast/notebooks/${AMBIENTE}"
  --set-secrets "MLFLOW_TRACKING_USERNAME=${SECRET_USUARIO}:latest,MLFLOW_TRACKING_PASSWORD=${SECRET_SENHA}:latest"
  --labels "atlas-env=${AMBIENTE},atlas-classe=tudo"
)
if existe gcloud run jobs describe "$JOB" --region "$REGIAO" --project "$PROJETO"; then
  # mantém a imagem atual (quem a troca é o deploy-train do CI), a não ser que --imagem seja passado
  if [ -n "$IMAGEM" ]; then args+=(--image "$IMAGEM"); fi
  faz gcloud run jobs update "$JOB" "${args[@]}"
else
  faz gcloud run jobs create "$JOB" --image "${IMAGEM:-$IMAGEM_PADRAO}" "${args[@]}"
fi

echo "== SA do Airflow ($AIRFLOW_SA)"
faz gcloud run jobs add-iam-policy-binding "$JOB" --region "$REGIAO" --project "$PROJETO" \
  --member="serviceAccount:$AIRFLOW_SA" --role=roles/run.developer --format=none
faz gcloud projects add-iam-policy-binding "$PROJETO" --member="serviceAccount:$AIRFLOW_SA" \
  --role=roles/run.viewer --condition=None --format=none
faz gcloud iam service-accounts add-iam-policy-binding "$SA" --member="serviceAccount:$AIRFLOW_SA" \
  --role=roles/iam.serviceAccountUser --project "$PROJETO" --format=none

echo "pronto: $JOB em $REGIAO (confira com: gcloud run jobs describe $JOB --region $REGIAO)"
