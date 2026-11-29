#!/usr/bin/env bash
# Workload Identity Federation para o CI atualizar a imagem do Job de treino, sem chave do GCP no GitHub.
# Pode rodar de novo: o que já existe é mantido.
#
#   platform/gcp/ci-wif.sh [--dry-run]
#
# Aplica: o pool "github" e o provider "github" (OIDC do GitHub Actions, aceitando só este repositório), a SA
# atlas-ci-deploy com run.developer nos Jobs atlas-treino-<amb>-tudo existentes e serviceAccountUser nas SAs
# de runtime (atlas-treino-<amb>), e o vínculo que deixa o repositório agir como a SA. No fim, imprime as
# variáveis para o Environment do GitHub (hml e prod): GCP_WIF_PROVIDER, GCP_DEPLOY_SA e CLOUD_RUN_REGION.
#
# Variáveis (com padrão): GCP_PROJECT, CLOUD_RUN_REGION, ATLAS_REPO (dono/repositório no GitHub).
set -euo pipefail

SECO=0
case "${1:-}" in
  --dry-run) SECO=1 ;;
  "") ;;
  *) sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'; exit 2 ;;
esac

PROJETO="${GCP_PROJECT:-ppgcc-dengue-project}"
REGIAO="${CLOUD_RUN_REGION:-us-central1}"
REPO="${ATLAS_REPO:-cnx-anselmooliveira/atlas_epidemiologico}"
SA_NOME="atlas-ci-deploy"
SA="${SA_NOME}@${PROJETO}.iam.gserviceaccount.com"

faz() {
  echo "+ $*"
  if [ "$SECO" -eq 0 ]; then "$@"; fi
}
existe() { "$@" >/dev/null 2>&1; }

NUMERO="$(gcloud projects describe "$PROJETO" --format='value(projectNumber)')"
PROVIDER="projects/${NUMERO}/locations/global/workloadIdentityPools/github/providers/github"

echo "== APIs"
faz gcloud services enable iamcredentials.googleapis.com sts.googleapis.com --project "$PROJETO"

echo "== Pool e provider do GitHub"
if ! existe gcloud iam workload-identity-pools describe github --location global --project "$PROJETO"; then
  faz gcloud iam workload-identity-pools create github --location global --display-name "GitHub Actions" \
    --project "$PROJETO"
fi
if ! existe gcloud iam workload-identity-pools providers describe github --workload-identity-pool github \
  --location global --project "$PROJETO"; then
  # só tokens deste repositório são aceitos, qualquer branch ou tag (o Environment do GitHub filtra o resto)
  faz gcloud iam workload-identity-pools providers create-oidc github --workload-identity-pool github \
    --location global --issuer-uri "https://token.actions.githubusercontent.com" \
    --attribute-mapping "google.subject=assertion.sub,attribute.repository=assertion.repository" \
    --attribute-condition "assertion.repository == '${REPO}'" --project "$PROJETO"
fi

echo "== SA $SA"
if ! existe gcloud iam service-accounts describe "$SA" --project "$PROJETO"; then
  faz gcloud iam service-accounts create "$SA_NOME" --display-name "Atlas - deploy do CI (Cloud Run)" \
    --project "$PROJETO"
  [ "$SECO" -eq 1 ] || sleep 10
fi
faz gcloud iam service-accounts add-iam-policy-binding "$SA" --project "$PROJETO" --format=none \
  --role roles/iam.workloadIdentityUser \
  --member "principalSet://iam.googleapis.com/projects/${NUMERO}/locations/global/workloadIdentityPools/github/attribute.repository/${REPO}"

for amb in hml prod; do
  job="atlas-treino-${amb}-tudo"
  runtime="atlas-treino-${amb}@${PROJETO}.iam.gserviceaccount.com"
  if existe gcloud run jobs describe "$job" --region "$REGIAO" --project "$PROJETO"; then
    faz gcloud run jobs add-iam-policy-binding "$job" --region "$REGIAO" --project "$PROJETO" --format=none \
      --member "serviceAccount:$SA" --role roles/run.developer
    faz gcloud iam service-accounts add-iam-policy-binding "$runtime" --project "$PROJETO" --format=none \
      --member "serviceAccount:$SA" --role roles/iam.serviceAccountUser
  else
    echo "   ($job não existe: rode platform/gcp/treino-cloudrun.sh $amb e depois este script de novo)"
  fi
done

cat <<FIM

Variáveis do Environment do GitHub (Settings > Environments > hml e prod > Variables):
  GCP_WIF_PROVIDER = ${PROVIDER}
  GCP_DEPLOY_SA    = ${SA}
  CLOUD_RUN_REGION = ${REGIAO}
FIM
