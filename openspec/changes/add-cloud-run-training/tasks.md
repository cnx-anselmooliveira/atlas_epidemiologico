# Tasks

## 1. Comando e imagem de treino

- [x] 1.1 Extrair para o pacote (`atlas_ml.forecast.notebook`) a montagem dos `params` do notebook de modelo que hoje fica na tarefa `treinar`, e usar a função nova na própria tarefa. Verificar com teste unitário (params com e sem `base_runs`, `fonte` vazia) e com `test_dags.py` na imagem local.
- [x] 1.2 Implementar o download dos notebooks de uma versão (tarball do `codeload.github.com/<ATLAS_REPO>` no SHA, extraindo só `ml/notebooks/` para `/tmp/atlas-notebooks/<sha>`; `local` usa a cópia da imagem; erro HTTP ou SHA inexistente falha antes de treinar). Verificar com testes unitários sem rede (tarball falso servido por um servidor HTTP local ou função de download injetada): extração, `local`, 404.
- [x] 1.3 Comando `atlas-ml treinar-modelo` em `cli.py`, com as opções da design (decisão 2), a linha `ATLAS_RESULT=<json>` e código 1 em falha, além da validação do modelo antes de tocar no BigQuery e no MLflow. Verificar com testes de CLI (`typer.testing`) para modelo inválido, falha do notebook e sucesso com `run_model_notebook` simulado.
- [x] 1.4 Alvo `train` no `ml/Dockerfile` (de `base`, com o extra `models`, notebooks em `/opt/atlas/notebooks`, usuário `atlas`, `ENTRYPOINT ["atlas-ml"]`, `CMD ["treinar-modelo", "--help"]`). Verificar com o build (`--target train --build-arg ATLAS_ML_EXTRAS=models`, BuildKit) e executando a imagem.
- [x] 1.5 Comando `atlas-ml treinar-todos` (decisão 13): horizontes por tarefa do Job, os seis modelos em sequência com o ensemble por último usando as bases da execução, falha de um sem parar os outros, ensemble pulado sem bases, resumo `ATLAS_RESULT` e código 1 com falha; notebooks executados e `resumo.json` enviados a `--saida-gcs` (`atlas_ml.forecast.gcs`, API JSON do Storage). Verificar com testes de CLI (ordem, bases do ensemble, falha parcial, horizonte por tarefa, entradas inválidas, upload) e executando o Job de hml com chronos e catboost no horizonte 1.
- [x] 1.6 Documentar a imagem e os dois comandos em `ml/README.md`: opções, variáveis (`MLFLOW_*`, `ATLAS_REPO`, `ATLAS_THREADS`, `ATLAS_NOTEBOOKS_GCS`), origem dos notebooks e como executar o Job à mão (`gcloud run jobs execute`, com o delimitador `^;^` quando um argumento tem vírgula). Verificar que o comando documentado é o mesmo usado na 5.4.

## 2. Publicação da imagem no CI

- [x] 2.1 `_image.yml` expõe o `digest` do build como saída do job `publish`, e o `ml.yml` ganha o job `image-train` (`needs: image`, `testes: false`, `target: train`, `ATLAS_ML_EXTRAS=models`). Verificar com `actionlint` e conferindo `docker manifest inspect anselmomendes/atlas-epidemiologia-ml-train:hml` depois do merge em `hml`.
- [ ] 2.2 Job `deploy-train` no `ml.yml`: Environment `hml` ou `prod` pela origem, sem rodar em `dev`; `google-github-actions/auth` por WIF; `gcloud run jobs update atlas-treino-<amb>-tudo --image=<AR remoto>@<digest>`; aviso sem falha quando faltarem `GCP_WIF_PROVIDER`, `GCP_DEPLOY_SA` ou `CLOUD_RUN_REGION`. Verificar com `actionlint` e com o log do push em `hml` antes do WIF: aviso e publicação concluída.
- [x] 2.3 Documentar a imagem nova e o deploy do Job em `deploy/README.md` (tabela de imagens e workflows, variáveis do Environment) e registrar no `CHANGELOG.md`. Verificar que os nomes de variáveis do texto batem com o `ml.yml`.

## 3. MLflow aberto com usuário de treino

- [x] 3.1 `docker-compose.yml`: o roteador do MLflow passa a usar o middleware `atlas-${ATLAS_ENV}-mlflow-ips` com `${MLFLOW_ALLOWED_CIDRS:-0.0.0.0/0,::/0}`, e o Airflow fica com `atlas-${ATLAS_ENV}-admin` sem mudança. Adicionar `MLFLOW_ALLOWED_CIDRS` ao `.env.example`. Verificar com `docker compose config`, com o rótulo do serviço em hml e com o 401 de uma requisição sem credenciais.
- [x] 3.2 Script `infra/mlflow/usuario_treino.py <ambiente>`: cria `treino-cloudrun-<amb>` se não existir e dá `EDIT` no experimento `atlas/dengue-forecast-br` e nos modelos `atlas-br-*` do ambiente, podendo rodar de novo sem efeito colateral; a senha vem de variável e nunca é impressa. Verificar com testes do script contra um servidor falso (criação, idempotência, senha fora da saída) e, na 5.3, contra o MLflow de hml.
- [x] 3.3 Documentar em `infra/mlflow/README.md` e `deploy/README.md` o acesso público (lista própria do MLflow, separada da do Airflow, e o padrão aberto) e o usuário de treino. Verificar o texto contra o compose e o script.

## 4. Orquestrador no Cloud Run

- [x] 4.1 `atlas_dengue_forecast_br`: troca o disparo das DAGs de modelo por `pedido_do_treino` e `treinar_na_nuvem` (`CloudRunExecuteJobOperator` adiável, `retries=0`, Job `ATLAS_TREINO_JOB`, região `CLOUD_RUN_REGION`, uma tarefa por horizonte), mantendo `comparar`, `algum_resultado` e `exportar`; as DAGs de modelo ficaram para uso manual (removidas depois em `remove-model-dags-publish-quality-release`). Variáveis `ATLAS_TREINO_JOB`, `CLOUD_RUN_REGION` e `ATLAS_NOTEBOOKS_GCS` no stack e no `.env.example`. Verificar com `test_dags.py` (forma da DAG, operador, argumentos do Job) no CI e com a DAG lida em hml sem erro de importação.
- [x] 4.2 Documentar em `airflow/README.md` o treino no Cloud Run (grafo, Job, versões, notebooks no bucket, credencial, logs, como repetir) e as DAGs de modelo como treino manual na VPS. Verificar que o texto bate com os testes de DAG.

## 5. Configuração do GCP (com o usuário, via `gcloud`)

- [ ] 5.1 Script `platform/gcp/treino-cloudrun.sh <ambiente>`, que pode rodar de novo sem efeito colateral: APIs, repositórios `atlas` e `dockerhub` (remoto) do Artifact Registry, SA `atlas-treino-<amb>` e o IAM da design (decisão 6), secrets `atlas-<amb>-mlflow-treino-{usuario,senha}` (só cria, sem valor), permissões da SA do Airflow e o Job `atlas-treino-<amb>-tudo` (`gcloud run jobs deploy` com recursos, tempo, tentativas 0, variáveis e secrets). Falha cedo sem `gcloud` autenticado. Verificar com `shellcheck` e com `--dry-run` imprimindo os comandos, comparando com o que foi aplicado em hml (`gcloud run jobs describe`).
- [ ] 5.2 Script `platform/gcp/ci-wif.sh`: pool e provider de Workload Identity restritos ao repositório, a SA `atlas-ci-deploy` com `run.developer` no Job e `serviceAccountUser` na SA de runtime. Imprime os valores para o Environment do GitHub. Verificar com `shellcheck` e `--dry-run`.
- [ ] 5.3 Com a aprovação do usuário: criar o usuário de treino no MLflow de hml (3.2), gravar a senha nos secrets de hml no lugar das credenciais de admin e executar o Job com chronos no horizonte 1. Verificar a run `FINISHED` criada pelo usuário `treino-cloudrun-hml` e o 403 dele ao tentar criar usuário.
- [x] 5.4 Guia em `deploy/README.md`: instalar e autenticar o `gcloud`, região pelos datasets (`bq show`), rodar os dois scripts, preencher os secrets, configurar o Environment no GitHub, construir a primeira imagem (Cloud Build) e criar o alerta de orçamento. Verificar seguindo o guia em prod, no follow-up.

## 6. Validação em hml (com o usuário)

- [ ] 6.1 Execução completa do orquestrador em hml: Job com 4 tarefas, 24 runs `FINISHED` com o `run_id` como `atlas.pipeline_run` e `atlas.notebook_sha` do git-sync, ensemble com as bases desse `pipeline_run`, 4 runs `compare`, exportação disparada e concluída no `forecast_hml`, 24 notebooks e 4 `resumo.json` no bucket, e o scheduler da VPS sem pico de memória durante o treino.
- [ ] 6.2 Medir na 6.1 o tempo por modelo e o pico de memória (Cloud Monitoring) e estimar o custo por execução. Ajustar a memória do Job no script se couber e registrar os números em `docs/referencias/resultados-forecast-br.md`. Verificar com `gcloud run jobs describe`.
- [ ] 6.3 Com a aprovação do usuário: remover os Jobs de teste `atlas-treino-hml-leve` e `atlas-treino-hml-pesado`. Verificar com `gcloud run jobs list`.

## Workflow follow-up

- Arquivar `add-forecast-model-dags` e `add-ml-platform` antes desta, para os deltas aplicarem sobre as specs principais.
- Prod: repetir 5.1 a 5.4 e 6.1 com `prod` numa tag de versão, depois da validação em hml.
- Opcional: reduzir o espaço de busca do SVR (`poly` e `sigmoid` nunca venceram); decisão metodológica do usuário.
