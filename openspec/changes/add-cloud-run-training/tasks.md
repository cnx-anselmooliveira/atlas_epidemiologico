# Tasks

## 1. Comando e imagem de treino

- [x] 1.1 Extrair para o pacote (`atlas_ml.forecast.notebook`) a montagem dos `params` do notebook de modelo que hoje fica na tarefa `treinar`, e usar a função nova na própria tarefa. Verificar com teste unitário (params com e sem `base_runs`, `fonte` vazia) e com `test_dags.py` na imagem local.
- [x] 1.2 Implementar o download dos notebooks de uma versão (tarball do `codeload.github.com/<ATLAS_REPO>` no SHA, extraindo só `ml/notebooks/` para `/tmp/atlas-notebooks/<sha>`; `local` usa a cópia da imagem; erro HTTP ou SHA inexistente falha antes de treinar). Verificar com testes unitários sem rede (tarball falso servido por um servidor HTTP local ou função de download injetada): extração, `local`, 404.
- [ ] 1.3 Comando `atlas-ml treinar-modelo` em `cli.py`, com as opções da design (decisão 2), a linha `ATLAS_RESULT=<json>` e código 1 em falha, além da validação do modelo antes de tocar no BigQuery e no MLflow. Verificar com testes de CLI (`typer.testing`) para modelo inválido, falha do notebook e sucesso com `run_model_notebook` simulado.
- [ ] 1.4 Alvo `train` no `ml/Dockerfile` (de `base`, com o extra `models`, notebooks em `/opt/atlas/notebooks`, usuário `atlas`, `ENTRYPOINT ["atlas-ml"]`, `CMD ["treinar-modelo", "--help"]`). Verificar com `docker build --target train --build-arg ATLAS_ML_EXTRAS=models` e `docker run ... treinar-modelo --help`.
- [ ] 1.5 Teste local de ponta a ponta. Rodar a imagem `train` contra o MLflow do compose de dev (`--modelo svr --horizonte 1`, `--notebook-sha` de um commit publicado e uma fonte de amostra) e conferir no MLflow a run `FINISHED` com as tags `atlas.*`, `atlas.notebook_sha` igual ao SHA e o artefato `notebook/`. Registrar o comando usado em `ml/README.md`.
- [ ] 1.6 Documentar a imagem e o comando em `ml/README.md`: opções, variáveis (`MLFLOW_*`, `ATLAS_REPO`, `HF_HOME`, `ATLAS_THREADS`) e origem dos notebooks. Verificar que o comando documentado é o mesmo da 1.5.

## 2. Publicação da imagem no CI

- [ ] 2.1 `_image.yml` expõe o `digest` do build como saída do job `publish`, e o `ml.yml` ganha o job `image-train` (`needs: image`, `testes: false`, `target: train`, `ATLAS_ML_EXTRAS=models`). Verificar com `actionlint` e, depois do merge em `dev`, conferir `docker manifest inspect anselmomendes/atlas-epidemiologia-ml-train:dev`.
- [ ] 2.2 Job `deploy-train` no `ml.yml`: Environment `hml` ou `prod` pela origem, sem rodar em `dev`; `google-github-actions/auth` por WIF; `gcloud run jobs update` dos dois Jobs do ambiente com `--image=<AR remoto>@<digest>`; aviso sem falha quando faltarem `GCP_WIF_PROVIDER`, `GCP_DEPLOY_SA` ou `CLOUD_RUN_REGION`. Verificar com `actionlint` e com um push em `hml` antes do setup do GCP: aviso no log e publicação concluída.
- [ ] 2.3 Documentar a imagem nova e o deploy dos Jobs em `deploy/README.md` (tabela de imagens e workflows, variáveis do Environment) e registrar no `CHANGELOG.md`. Verificar que os nomes de variáveis do texto batem com o `ml.yml`.

## 3. MLflow aberto com usuário de treino

- [ ] 3.1 `docker-compose.yml`: o roteador do MLflow passa a usar o middleware `atlas-${ATLAS_ENV}-mlflow-ips` com `${MLFLOW_ALLOWED_CIDRS:-0.0.0.0/0,::/0}`, e o Airflow fica com `atlas-${ATLAS_ENV}-admin` sem mudança. Adicionar `MLFLOW_ALLOWED_CIDRS` ao `.env.example`. Verificar com `docker compose config` e com o teste de stack do CI (labels dos dois roteadores).
- [ ] 3.2 Script `infra/mlflow/usuario_treino.py <ambiente>`: cria `treino-cloudrun-<amb>` se não existir e dá `EDIT` no experimento `atlas/dengue-forecast-br` e nos modelos `atlas-br-*` do ambiente, podendo rodar de novo sem efeito colateral; a senha vem de variável e nunca é impressa. Verificar contra o MLflow de dev com autenticação ligada: o usuário cria run e versão de modelo, recebe 403 ao criar usuário, e a segunda execução não muda nada.
- [ ] 3.3 Documentar em `infra/mlflow/README.md` e `deploy/README.md` o acesso público (lista própria do MLflow, separada da do Airflow, e o padrão aberto) e o usuário de treino. Verificar o texto contra o compose e o script.

## 4. DAGs de modelo com executor Cloud Run

- [ ] 4.1 `airflow/config/init.sh` cria o pool `atlas_treino_nuvem` (`SLOTS_TREINO_NUVEM`, padrão 6, `--include-deferred`), e o compose passa `ATLAS_TREINO_EXECUTOR` (padrão `local`), `CLOUD_RUN_REGION`, `SLOTS_TREINO_NUVEM` e `MLFLOW_PUBLIC_URI` ao Airflow. Verificar subindo o compose de dev e conferindo `airflow pools list`.
- [ ] 4.2 `forecast_modelo.py`: com `ATLAS_TREINO_EXECUTOR=cloudrun`, o grupo `horizonte` vira `[bases ->] argumentos -> treinar (CloudRunExecuteJobOperator deferrable, Job da classe do modelo, pool atlas_treino_nuvem, execution_timeout 3h15) -> resultado` e o `max_active_tasks` sobe para 4. O log mostra a execução, o link dos logs do Cloud Run e as métricas da run encontrada, e o horizonte falha sem run `FINISHED`. Com `local`, nada muda. Verificar com `ruff` e importando o módulo na imagem local nos dois modos.
- [ ] 4.3 Estender `airflow/tests/test_dags.py` para os dois executores: tarefas do grupo, Job por classe (pesados no `-pesado`), overrides com os args esperados (inclusive `--base-runs` no ensemble), pool, `deferrable` e o executor `local` idêntico ao atual. Testar também a função de `resultado` com runs simuladas (encontrada e ausente). Verificar com `platform/ci/testar-dags.sh`.
- [ ] 4.4 Documentar em `airflow/README.md` os executores, como trocar, o que aparece no log e onde ver os logs do Cloud Run, e acrescentar as variáveis novas ao `deploy/README.md`. Verificar que o texto bate com os testes de DAG.

## 5. Configuração do GCP (com o usuário, via `gcloud`)

- [ ] 5.1 Script `platform/gcp/treino-cloudrun.sh <ambiente>`, que pode rodar de novo sem efeito colateral. Ele aplica as APIs, o repositório remoto `dockerhub` do Artifact Registry, a SA `atlas-treino-<amb>` e o IAM da design (decisão 6), os secrets `atlas-<amb>-mlflow-treino-{usuario,senha}` (só cria, sem valor), o bucket do cache do Hugging Face e os Jobs `-leve` e `-pesado` (`gcloud run jobs deploy` com recursos, tempo, tentativas 0, variáveis, secrets e volume). Ele falha cedo se `gcloud` não estiver autenticado ou se a região não for informada. Antes de escrever o IAM, confirmar na documentação atual os papéis predefinidos. Verificar com `shellcheck` e com `--dry-run` imprimindo os comandos.
- [ ] 5.2 Script `platform/gcp/ci-wif.sh`: pool e provider de Workload Identity restritos ao repositório, a SA `atlas-ci-deploy` com `run.developer` nos Jobs e `serviceAccountUser` nas SAs de runtime. Ele imprime os valores para o Environment do GitHub. Verificar com `shellcheck` e `--dry-run`.
- [ ] 5.3 Guia em `deploy/README.md`: instalar e autenticar o `gcloud`, descobrir a região da gold (`bq show`), rodar os dois scripts, preencher os secrets, configurar o Environment `hml` no GitHub, dar ao SA do Airflow o papel de execução e criar o alerta de orçamento. Verificar seguindo o guia na 6.1.

## 6. Integração em hml (com o usuário)

- [ ] 6.1 Com a aprovação do usuário e o `gcloud` dele: seguir o guia da 5.3 para hml (região, scripts, secrets com a senha do usuário de treino criado pela 3.2 no MLflow de hml, Environment `hml`). Verificar com `gcloud run jobs describe` nos dois Jobs (imagem, SA, secrets) e um push em `hml` atualizando a imagem pelo `deploy-train`.
- [ ] 6.2 Com a aprovação do usuário: no Portainer de hml, `MLFLOW_ALLOWED_CIDRS` vazio e redeploy. Executar à mão o Job leve com o SVR no horizonte 1 (`gcloud run jobs execute --args=...`). Verificar a run `FINISHED` no MLflow de hml com o usuário `treino-cloudrun-hml`, o 401 anônimo de fora e o Airflow ainda restrito.
- [ ] 6.3 Com a aprovação do usuário: `ATLAS_TREINO_EXECUTOR=cloudrun` e `CLOUD_RUN_REGION` no stack de hml. Disparar `atlas_forecast_svr` com `horizons=[1]` e depois o orquestrador completo. Verificar 24 runs com o mesmo `atlas.pipeline_run`, o ensemble usando as bases desse `pipeline_run`, a `compare` por horizonte, a exportação disparada e o scheduler da VPS sem pico de CPU e memória durante o treino.
- [ ] 6.4 Medir, na execução da 6.3, tempo, pico de memória e custo por modelo (Cloud Monitoring e faturamento). Ajustar a CPU e a memória das classes no script e o limite do pool, e registrar os números em `docs/referencias/resultados-forecast-br.md`. Verificar rodando o script de novo e com `gcloud run jobs describe`.
- [ ] 6.5 Rollback de teste: com `ATLAS_TREINO_EXECUTOR=local` em hml, disparar o SVR h1 e verificar que ele treina no scheduler. Depois, voltar para `cloudrun`.

## Workflow follow-up

- Concluir a `add-forecast-model-dags` (fábrica `criar_dag_modelo`) antes do grupo 4 e arquivá-la antes desta, para os deltas aplicarem sobre as specs principais.
- Prod: repetir 5.3 e 6.1 a 6.3 com `prod` numa tag de versão, depois da validação em hml.
- Arquivar `add-ml-platform` antes desta, para o delta de `ml-experiment-tracking` ter a spec principal.
