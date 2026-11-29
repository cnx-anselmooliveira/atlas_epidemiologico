# Design

## Context

A motivação está em proposal.md (Why). Estado atual, observado em 2026-11-28:

- **Treino.** A tarefa `treinar` de `airflow/dags/atlas_ingest/forecast_modelo.py` é um `@task.external_python` no venv `/opt/atlas-ml`, dentro do scheduler. Ela chama `run_model_notebook(model, params, out_dir, name, notebook_sha)` (`ml/src/atlas_ml/forecast/notebook.py`), que roda o papermill, confere a versão do notebook e anexa o notebook executado à run. A run é aberta pelo próprio notebook (`atlas_run`, com as tags `atlas.*`), e a tarefa recebe de volta `run_id`, `model_version` e `metrics`.
- **Notebooks.** Vêm do git-sync (`ATLAS_NOTEBOOKS_DIR`). A versão (`notebook_sha`) é o commit da árvore do git-sync. Sem link, vale `local`, e a imagem guarda uma cópia em `/opt/atlas/notebooks`.
- **Ensemble e comparação.** Ambos localizam as runs no MLflow pelas tags `atlas.pipeline_run`, `atlas.forecast_model`, `atlas.horizon` e `atlas.data_version`.
- **Recursos.** O pool `atlas_treino` (2 vagas, criado por `airflow/config/init.sh`) limita os treinos. Os modelos pesados ocupam 2 vagas.
- **Imagens.** `ml/Dockerfile` tem os alvos `runtime` (leve, sem o extra `models`) e `notebook` (com JupyterLab). O `ml.yml` publica `ml` e `ml-notebook` no Docker Hub por `_image.yml`, com a tag pela origem e o deploy por webhook do Portainer. O repositório é público (`cnx-anselmooliveira/atlas_epidemiologico`).
- **GCP.** O Airflow já fala com o GCP pela Connection `google_cloud_default`, com a chave do secret `training_sa`, e o provider Google está instalado. O MLflow guarda artefatos em `gs://<bucket>/mlflow/<ambiente>` e os serve pelo próprio servidor (`--serve-artifacts`).
- **Allowlist compartilhada.** No `docker-compose.yml`, o roteador do MLflow usa o middleware `atlas-${ATLAS_ENV}-admin`, o mesmo do Airflow, com `sourcerange=${ADMIN_ALLOWED_CIDRS:-127.0.0.1/32}`. Deixar a variável vazia não abre o acesso: ela cai no padrão `127.0.0.1/32` e fecha os dois.

## Goals / Non-Goals

**Goals:**
- Tirar da VPS a carga do treino em hml (e depois em prod) sem mudar notebooks, tags, ensemble, comparação ou exportação.
- Uma imagem e um comando reproduzíveis: o mesmo container treina na nuvem e, com Docker, numa máquina qualquer.
- Configuração do GCP reproduzível, por script `gcloud` idempotente no repositório e não por cliques no console.

**Non-Goals:**
- GPU, Vertex AI e Batch. O PyTorch continua só com CPU.
- Terraform. O projeto não tem, e um script `gcloud` basta para 4 Jobs e 3 SAs.
- Mover o MLflow ou o Airflow para o GCP.
- Paralelizar os modelos dentro de um horizonte (eles rodam em sequência, porque o ensemble depende das bases).

## Decisions

1. **Imagem `ml-train` como alvo novo do `ml/Dockerfile`.** O alvo `train` parte de `base`, com o build feito com `ATLAS_ML_EXTRAS=models`, e copia `notebooks/` para `/opt/atlas/notebooks` como reserva da versão `local`. Ele roda como `atlas`, com `ENTRYPOINT ["atlas-ml"]` e `CMD ["treinar-modelo", "--help"]`. O `ml.yml` ganha o job `image-train` (`needs: image`, `testes: false`, `target: train`, `build_args: ATLAS_ML_EXTRAS=models`), seguindo o mesmo padrão da `ml-notebook`.
   - Alternativa descartada: usar a `ml-notebook`. Ela carrega o JupyterLab e um `CMD` de servidor, e misturaria a imagem de exploração com a de produção.

2. **Comando `atlas-ml treinar-modelo`.** As opções são `--modelo`, `--horizonte`, `--janela`, `--semente`, `--pipeline-run`, `--data-version`, `--notebook-sha`, `--fonte` e `--base-runs` (JSON, só no ensemble). O comando:
   - obtém os notebooks da versão (decisão 3);
   - define `ATLAS_NOTEBOOKS_DIR` e `ATLAS_NOTEBOOK_SHA`;
   - chama `run_model_notebook` com os mesmos `params` que a tarefa `treinar` monta hoje, com saída em `/tmp/atlas/<pipeline_run>/<modelo>`;
   - imprime numa linha `ATLAS_RESULT=<json>` com `run_id`, `model_version` e métricas, para leitura nos logs;
   - sai com código 1 em qualquer exceção, com o mesmo texto de falha da tarefa atual (célula que falhou, tempo).

   A montagem dos `params` sai da tarefa e vai para uma função do pacote, usada pelos dois executores, para que nunca divirjam.

3. **Notebooks pela versão, baixados do GitHub.** Com um `notebook_sha` diferente de `local`, o comando baixa `https://codeload.github.com/<ATLAS_REPO>/tar.gz/<sha>`, extrai só `*/ml/notebooks/` para `/tmp/atlas-notebooks/<sha>` e usa essa pasta. `ATLAS_REPO` tem como padrão o repositório público. Erro HTTP ou SHA inexistente faz o comando falhar antes de treinar. Assim, um PR só de notebook continua chegando ao treino sem imagem nova, como no git-sync, e `check_notebook_version` segue valendo.
   - Alternativa considerada: a tarefa `iniciar` sobe os notebooks para `gs://<bucket>/treino/<ambiente>/notebooks/<sha>/`. Ela não depende do GitHub e serve se o repositório virar privado, mas acrescenta um passo e permissões de escrita. Fica como plano B. Trocar não muda a spec, só a origem do download.
   - Alternativa descartada: notebooks só na imagem, o que exigiria rebuild a cada notebook e perderia a via rápida.

4. **Registro: repositório remoto do Artifact Registry espelhando o Docker Hub.** O repositório `dockerhub` (formato docker, modo remoto, upstream Docker Hub) fica na região dos Jobs. A imagem do Job é `<região>-docker.pkg.dev/<projeto>/dockerhub/anselmomendes/atlas-epidemiologia-ml-train@<digest>`. O CI continua publicando só no Docker Hub, e o GCP puxa e guarda em cache perto dos Jobs.
   - Alternativa descartada: o CI publicar também no Artifact Registry. Isso daria credencial de escrita do GCP a todo build e duplicaria o push de vários GB.
   - Alternativa descartada: o Cloud Run puxar direto do Docker Hub, com limite de pulls anônimos e sem cache regional.

5. **Um Job por ambiente, com todos os modelos (`atlas-treino-<amb>-tudo`).** Adotado em 28/11/2026, no lugar de dois Jobs por classe (leve e pesado). A cobrança é por vCPU-segundo e GiB-segundo, sem mínimo, então separar por classe não barateia, e um Job só simplifica o Airflow (um disparo) e o deploy (uma imagem).
   - **Comando:** `atlas-ml treinar-todos` (decisão 13). Uma tarefa do Job por horizonte (`task_count` = número de horizontes), cada uma com os seis modelos em sequência.
   - **Recursos medidos (horizonte 1, 28/11/2026, 4 vCPU / 16 GiB):** bayesiano 3,3 min, Chronos 1,6, CatBoost 3,8, SVR 37,5, LSTM 21,5, ensemble 1,9; total 69,6 min. O SVR em 2 vCPU levou 59 min (ganho de só 1,6× com o dobro de CPU), então máquina maior compra tempo, não economia. Ficam 4 vCPU / 16 GiB, `ATLAS_THREADS=4`, 4 h por tarefa e nenhuma tentativa no Cloud Run (repetir é disparar o orquestrador de novo).
   - **Variáveis:** `ATLAS_ENV`, `GCP_PROJECT`, `MLFLOW_TRACKING_URI=https://<MLFLOW_HOST>`, `ATLAS_THREADS`, `ATLAS_REPO` e `ATLAS_NOTEBOOKS_GCS`; credenciais do MLflow pelo Secret Manager (`atlas-<amb>-mlflow-treino-usuario` e `-senha`).
   - **Cache do Hugging Face:** fora por enquanto. O Chronos baixa os pesos a cada execução (1,6 min no total), o que não justifica um volume montado.
   - Alternativa descartada: um Job por classe disparado por cada horizonte das DAGs de modelo (o desenho original). Mais disparos, um pool para limitar custo e o mesmo custo total.

6. **Identidades e IAM (menor privilégio).**
   - **`atlas-treino-<amb>@` (runtime, sem chave):**
     - `roles/bigquery.jobUser` e `roles/bigquery.readSessionUser` no projeto;
     - leitura (`READER`) na lista de acesso do dataset gold do ambiente (o vínculo IAM por dataset exige liberação especial no projeto);
     - `roles/storage.objectCreator` no bucket: cria os notebooks executados, sem ler, sobrescrever nem apagar. O bucket não usa acesso uniforme, então a condição por prefixo não é aceita; ligar o acesso uniforme mudaria o acesso do MLflow e fica fora desta mudança;
     - `roles/secretmanager.secretAccessor` só nos dois secrets do ambiente.
   - **SA do Airflow (a do secret `training_sa`, existente):** `roles/run.developer` no Job do ambiente (executar com *overrides*), `roles/run.viewer` no projeto (estado das execuções e operações) e `roles/iam.serviceAccountUser` na SA do Job.
   - **`atlas-ci-deploy@` (CI):**
     - `roles/run.developer` no Job;
     - `roles/iam.serviceAccountUser` na SA de runtime;
     - acesso pelo pool de Workload Identity `github`, com provider restrito a `assertion.repository == 'cnx-anselmooliveira/atlas_epidemiologico'`.

7. **O orquestrador dispara o Job.** Decisão do usuário em 28/11/2026: substituir o disparo das DAGs de modelo por um disparo do Job com todos os modelos.
   - `atlas_dengue_forecast_br`: `iniciar_execucao -> pedido_do_treino -> treinar_na_nuvem -> comparar[h] (all_done) -> algum_resultado -> exportar`.
   - `pedido_do_treino` (`@task`) monta os *overrides*: os `args` do `treinar-todos` (execução, horizontes, janela, semente, versão da gold, versão dos notebooks e prefixo do bucket), `task_count` igual ao número de horizontes e o tempo máximo por tarefa.
   - `treinar_na_nuvem`: `CloudRunExecuteJobOperator` com `deferrable=True` e `retries=0` no Job `ATLAS_TREINO_JOB` (padrão `atlas-treino-<ATLAS_ENV>-tudo`), região `CLOUD_RUN_REGION` (padrão `us-central1`). O operador põe no log os links da execução e dos logs do Cloud Run.
   - A comparação lê as runs no MLflow pelas tags, como antes; não há tarefa `resultado` por horizonte.
   - As DAGs `atlas_forecast_<modelo>` foram removidas depois (`remove-model-dags-publish-quality-release`): um modelo isolado se treina executando o Job à mão. Não há variável de executor.
   - Alternativa descartada: executor selecionável dentro das DAGs de modelo (o desenho original).

8. **Concorrência sem pool próprio.** O orquestrador tem `max_active_runs=1` e dispara uma execução do Job por run, com no máximo 4 tarefas. Isso já limita o custo e a carga no MLflow, então o pool `atlas_treino_nuvem` não é criado.

9. **Imagem do Job atualizada pelo CI, fixada por digest.** O `_image.yml` expõe o `digest` do build. No `ml.yml`, o job `deploy-train` (Environment `hml` ou `prod`) autentica com `google-github-actions/auth` (WIF) e roda `gcloud run jobs update atlas-treino-<amb>-tudo --image=<AR remoto>@<digest>`. Sem as variáveis do Environment (`GCP_WIF_PROVIDER`, `GCP_DEPLOY_SA`, `CLOUD_RUN_REGION`), avisa e sai com sucesso. A tag `dev` não atualiza Jobs. Até o WIF existir, a imagem do Job de hml vem de um build no Cloud Build (repositório `atlas` do Artifact Registry), feito à mão.

10. **MLflow aberto, com allowlist própria.** O roteador do MLflow passa a usar o middleware `atlas-${ATLAS_ENV}-mlflow-ips`, com `sourcerange=${MLFLOW_ALLOWED_CIDRS:-0.0.0.0/0,::/0}`. O Airflow continua com `atlas-${ATLAS_ENV}-admin` e `ADMIN_ALLOWED_CIDRS`, sem mudança. O basic auth do MLflow continua obrigatório (spec `ml-experiment-tracking`).

11. **Usuário do MLflow para o treino na nuvem.** O script `infra/mlflow/usuario_treino.py` roda como admin dentro do container do MLflow e:
    - cria `treino-cloudrun-<amb>`;
    - dá `EDIT` no experimento `atlas/dengue-forecast-br` e nos modelos registrados `atlas-br-*` do ambiente (sufixo `_hml` em hml; sem sufixo em prod);
    - pode ser rodado de novo sem efeito colateral.

    Modelos registrados que o próprio usuário criar ficam com ele como dono. A senha vai direto para o Secret Manager e nunca entra no stack.

12. **Região.** `CLOUD_RUN_REGION` segue a localização dos datasets, lida com `bq show`: todos estão em `US`, então o Job fica em `us-central1`, sem saída entre regiões na leitura do BigQuery.

13. **Comando `atlas-ml treinar-todos` e notebooks no bucket.** Opções: `--pipeline-run`, `--horizontes`, `--modelos`, `--janela`, `--semente`, `--data-version`, `--notebook-sha`, `--fonte` e `--saida-gcs` (ou `ATLAS_NOTEBOOKS_GCS`). Com `CLOUD_RUN_TASK_COUNT` > 1, cada tarefa pega o horizonte de posição `CLOUD_RUN_TASK_INDEX`. Em cada horizonte, os modelos rodam em sequência, com o ensemble por último usando as bases da execução; a falha de um não para os outros. Cada notebook executado (o que falhou também) vai para `<saida-gcs>/<pipeline_run>/h<h>/<modelo>.ipynb`, com um `resumo.json` por horizonte, pela API JSON do Storage com o `google-auth` (sem dependência nova). Padrão do prefixo: `gs://ppgcc-bucket/forecast/notebooks/<ambiente>`.

## Risks / Trade-offs

- **[MLflow exposto à internet]** → O basic auth continua obrigatório, as senhas são longas e distintas por usuário, e o usuário de treino não é admin. O valor padrão `READ` deixa só autenticados lerem. Se for preciso, `MLFLOW_ALLOWED_CIDRS` volta a restringir sem tocar no Airflow.
- **[Upload de artefatos pela VPS]** Os artefatos sobem pelo servidor, então passam pelo Traefik e pela banda da VPS, e o servidor tem 1 worker → O pool `atlas_treino_nuvem` limita a concorrência. A validação mede o tempo de upload; se for gargalo, `MLFLOW_WORKERS=2`. O tempo de leitura do Traefik é conferido com o maior artefato (o notebook executado e o modelo).
- **[Imagem grande, início lento]** Com PyTorch, PyMC e Chronos, a imagem passa de alguns GB → O cache regional do Artifact Registry e o digest fixo ajudam. Alguns minutos de início sobre um treino de até 3 h são aceitos.
- **[GitHub fora do ar no início do treino]** → O horizonte falha com mensagem clara e o Airflow tenta de novo (`retries=1`). O plano B (decisão 3) troca a origem para o GCS.
- **[Custo sem teto]** → O pool limita a concorrência, cada execução tem tempo máximo de 3 h e nenhuma tentativa no Cloud Run, e um alerta de orçamento no projeto entra no guia de setup.
- **[Diferença de ambiente local × nuvem]** Threads e memória diferentes podem mudar resultados numéricos marginalmente → A semente é a mesma e as tags `atlas.image_tag` e `atlas.git_sha` registram a origem. A comparação entre execuções usa `atlas.data_version`, como hoje.
- **[Papéis do IAM com nome ou escopo diferentes do esperado]** → O setup confirma na documentação antes de aplicar, e o script falha cedo se um papel não existir.

## Migration Plan

1. Feito em 28/11/2026 em hml, com o usuário: APIs, repositório `atlas` do Artifact Registry, SA `atlas-treino-hml` e IAM, secrets, Job, imagem pelo Cloud Build, MLflow com lista própria (PR #17) e orquestrador no Cloud Run (PR #18).
2. Usuário de treino no MLflow de hml, trocando o valor dos secrets (hoje com o admin).
3. Scripts reproduzíveis do GCP (`treino-cloudrun.sh`, `ci-wif.sh`) e o guia; WIF e Environment `hml` no GitHub; o `deploy-train` passa a atualizar o Job.
4. Validação completa em hml (24 runs, `compare`, exportação e notebooks no bucket) e remoção dos Jobs `-leve` e `-pesado` criados no teste.
5. Prod: repetir 2 a 4 com `prod`, numa tag de versão.

**Rollback:** reverter o orquestrador por PR (as DAGs de modelo foram removidas em `remove-model-dags-publish-quality-release`). Para fechar o MLflow, preencha `MLFLOW_ALLOWED_CIDRS`.

## Open Questions

- Memória do Job: 16 GiB é o ponto de partida; o pico medido no Cloud Monitoring pode permitir 8 GiB (memória é ~30% do preço).
- Espaço de busca do SVR: os kernels `poly` e `sigmoid` nunca venceram e respondem pela maior parte dos 37 min; reduzir é decisão metodológica do usuário, fora desta mudança.
