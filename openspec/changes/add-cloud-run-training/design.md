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
- Paralelizar dentro de um horizonte, ou rodar vários horizontes numa execução (`task_count > 1`).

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

5. **Jobs por ambiente e classe, criados por script idempotente.** `platform/gcp/treino-cloudrun.sh <ambiente>` aplica a configuração com `gcloud run jobs deploy` (cria ou atualiza):

   | Job | Modelos | vCPU / memória (inicial) | Tempo máximo | Tentativas |
   |---|---|---|---|---|
   | `atlas-treino-<amb>-leve` | CatBoost, SVR, ensemble | 2 / 4 GiB | 3 h | 0 |
   | `atlas-treino-<amb>-pesado` | LSTM, bayesiano, Chronos | 4 / 16 GiB | 3 h | 0 |

   - **Variáveis dos Jobs:** `ATLAS_ENV`, `GCP_PROJECT`, `MLFLOW_TRACKING_URI=https://<MLFLOW_HOST>`, `ATLAS_FORECAST_EXPERIMENT`, `ATLAS_THREADS` igual ao número de vCPU, `HF_HOME=/cache/hf` e `ATLAS_REPO`.
   - **Credenciais:** `MLFLOW_TRACKING_USERNAME` e `MLFLOW_TRACKING_PASSWORD` vêm do Secret Manager (`atlas-<amb>-mlflow-treino-usuario` e `-senha`).
   - **Cache do Hugging Face:** um volume do Cloud Storage montado em `/cache/hf` (`gs://<bucket>/hf-cache/`), para o Chronos não baixar os pesos a cada execução.
   - **Recursos:** os valores de CPU e memória são o ponto de partida. A tarefa de validação mede o pico de memória e o tempo de cada modelo, e o script recebe os valores finais. As tentativas ficam com o Airflow (`retries=1`), para que a run do Airflow seja a fonte única do histórico.
   - Alternativa descartada: um Job por modelo (12 Jobs). Isso dá ajuste mais fino com o dobro de configuração; a tabela vira por modelo se a medição mostrar necessidade.
   - Alternativa descartada: um Job só. CPU e memória não podem ser trocados por *override* de execução.

6. **Identidades e IAM (menor privilégio).**
   - **`atlas-treino-<amb>@` (runtime, sem chave):**
     - `roles/bigquery.jobUser` no projeto;
     - `roles/bigquery.dataViewer` no dataset gold do ambiente;
     - `roles/storage.objectUser` no bucket, com condição de prefixo `hf-cache/`;
     - `roles/secretmanager.secretAccessor` só nos dois secrets do ambiente.
   - **SA do Airflow (a do secret `training_sa`, existente):** `roles/run.jobsExecutorWithOverrides` nos Jobs do ambiente, além do necessário para ler o estado das execuções.
   - **`atlas-ci-deploy@` (CI):**
     - `roles/run.developer` nos Jobs;
     - `roles/iam.serviceAccountUser` nas SAs de runtime;
     - acesso pelo pool de Workload Identity `github`, com provider restrito a `assertion.repository == 'cnx-anselmooliveira/atlas_epidemiologico'`.

   Antes de aplicar, a tarefa de setup confirma os papéis exatos na documentação atual (nomes de papéis predefinidos e permissões de execução com *overrides*).

7. **DAG de modelo com executor escolhido na leitura da DAG.** `ATLAS_TREINO_EXECUTOR` (`local` por padrão; `cloudrun`) é lido em `forecast_modelo.py`.
   - **Com `local`:** nada muda.
   - **Com `cloudrun`, o grupo `horizonte` fica assim:**
     ```
     [bases ->] argumentos -> treinar (CloudRunExecuteJobOperator, deferrable) -> resultado
     ```
     - `argumentos` (`@task`) monta os *overrides*: os `args` do `treinar-modelo`, `task_count=1` e o timeout.
     - `treinar` executa `atlas-treino-<ATLAS_ENV>-<classe>` na região `CLOUD_RUN_REGION`, com `overrides=argumentos`, `gcp_conn_id=google_cloud_default` e `deferrable=True`. Ele usa o pool `atlas_treino_nuvem` (1 vaga por treino) e `execution_timeout` de 3 h 15 min.
     - `resultado` (`external_python` no venv do `atlas_ml`, com o MLflow interno) busca a run `FINISHED` mais recente com `pipeline_run`, modelo e horizonte, e imprime `run_id`, versão e métricas como a tarefa atual. Sem run, ela falha com mensagem clara.
   - `max_active_tasks` sobe para 4 com `cloudrun`, para os quatro horizontes rodarem juntos, dentro do limite do pool.
   - Os `task_id`s `horizonte.treinar` continuam existindo, então `concluir`, `limpar` e o orquestrador não mudam.
   - Alternativa descartada: decidir o executor em tempo de execução (branch). Isso duplicaria tarefas no grafo das duas formas. A variável é fixa por stack, e os testes de DAG cobrem as duas formas.

8. **Pool próprio que conta tarefas adiadas.** `init.sh` cria `atlas_treino_nuvem` com `SLOTS_TREINO_NUVEM` vagas (padrão 6) e `--include-deferred`. Sem essa opção, uma tarefa adiada libera a vaga, e o pool não limitaria nem o custo nem a carga no MLflow.

9. **Imagem dos Jobs atualizada pelo CI, fixada por digest.** O `_image.yml` passa a expor o `digest` do build. No `ml.yml`, o job `deploy-train` (Environment `hml` ou `prod`, como o deploy atual) faz:
   1. autentica com `google-github-actions/auth` (WIF);
   2. roda `gcloud run jobs update atlas-treino-<amb>-{leve,pesado} --image=<AR remoto>@<digest>`.

   Sem as variáveis do Environment (`GCP_WIF_PROVIDER`, `GCP_DEPLOY_SA`, `CLOUD_RUN_REGION`), o job avisa e sai com sucesso, no mesmo padrão do webhook do Portainer. Com o digest fixado, duas execuções do mesmo `pipeline_run` usam sempre a mesma imagem, mesmo que a tag `hml` mude no meio. A tag `dev` não atualiza Jobs.

10. **MLflow aberto, com allowlist própria.** O roteador do MLflow passa a usar o middleware `atlas-${ATLAS_ENV}-mlflow-ips`, com `sourcerange=${MLFLOW_ALLOWED_CIDRS:-0.0.0.0/0,::/0}`. O Airflow continua com `atlas-${ATLAS_ENV}-admin` e `ADMIN_ALLOWED_CIDRS`, sem mudança. O basic auth do MLflow continua obrigatório (spec `ml-experiment-tracking`).

11. **Usuário do MLflow para o treino na nuvem.** O script `infra/mlflow/usuario_treino.py` roda como admin dentro do container do MLflow e:
    - cria `treino-cloudrun-<amb>`;
    - dá `EDIT` no experimento `atlas/dengue-forecast-br` e nos modelos registrados `atlas-br-*` do ambiente (sufixo `_hml` em hml; sem sufixo em prod);
    - pode ser rodado de novo sem efeito colateral.

    Modelos registrados que o próprio usuário criar ficam com ele como dono. A senha vai direto para o Secret Manager e nunca entra no stack.

12. **Região.** `CLOUD_RUN_REGION` é a região do dataset gold, lida no setup com `bq show`, para não pagar saída entre regiões na leitura do BigQuery. O valor fica nas variáveis do stack e do Environment.

## Risks / Trade-offs

- **[MLflow exposto à internet]** → O basic auth continua obrigatório, as senhas são longas e distintas por usuário, e o usuário de treino não é admin. O valor padrão `READ` deixa só autenticados lerem. Se for preciso, `MLFLOW_ALLOWED_CIDRS` volta a restringir sem tocar no Airflow.
- **[Upload de artefatos pela VPS]** Os artefatos sobem pelo servidor, então passam pelo Traefik e pela banda da VPS, e o servidor tem 1 worker → O pool `atlas_treino_nuvem` limita a concorrência. A validação mede o tempo de upload; se for gargalo, `MLFLOW_WORKERS=2`. O tempo de leitura do Traefik é conferido com o maior artefato (o notebook executado e o modelo).
- **[Imagem grande, início lento]** Com PyTorch, PyMC e Chronos, a imagem passa de alguns GB → O cache regional do Artifact Registry e o digest fixo ajudam. Alguns minutos de início sobre um treino de até 3 h são aceitos.
- **[GitHub fora do ar no início do treino]** → O horizonte falha com mensagem clara e o Airflow tenta de novo (`retries=1`). O plano B (decisão 3) troca a origem para o GCS.
- **[Custo sem teto]** → O pool limita a concorrência, cada execução tem tempo máximo de 3 h e nenhuma tentativa no Cloud Run, e um alerta de orçamento no projeto entra no guia de setup.
- **[Diferença de ambiente local × nuvem]** Threads e memória diferentes podem mudar resultados numéricos marginalmente → A semente é a mesma e as tags `atlas.image_tag` e `atlas.git_sha` registram a origem. A comparação entre execuções usa `atlas.data_version`, como hoje.
- **[Papéis do IAM com nome ou escopo diferentes do esperado]** → O setup confirma na documentação antes de aplicar, e o script falha cedo se um papel não existir.

## Migration Plan

1. Implementar a imagem, o comando, a DAG com os dois executores, o pool, o middleware do MLflow, o script dos Jobs e o do usuário do MLflow. Testar localmente: `treinar-modelo` contra o MLflow de dev com Docker, e os testes de DAG nas duas formas.
2. Setup do GCP em hml, com o usuário, via `gcloud`:
   1. APIs;
   2. Artifact Registry remoto;
   3. SAs e IAM;
   4. secrets;
   5. WIF;
   6. Environment `hml` no GitHub;
   7. `treino-cloudrun.sh hml`.
3. No Portainer (hml), com a aprovação do usuário: `MLFLOW_ALLOWED_CIDRS` vazio, criar o usuário de treino e guardar a senha no Secret Manager. Depois, executar o Job do SVR h1 à mão (`gcloud run jobs execute ... --args=...`) e conferir a run no MLflow.
4. PR `dev` → `hml`. Com o executor ainda `local`, conferir que nada muda.
5. Em hml, trocar para `ATLAS_TREINO_EXECUTOR=cloudrun` e `CLOUD_RUN_REGION`, disparar `atlas_forecast_svr` sozinha e depois o orquestrador completo. Medir tempo, memória e custo, e ajustar a tabela da decisão 5.
6. Prod: repetir os passos 2, 3 e 5 com `prod` depois da validação em hml, numa tag de versão.

**Rollback:** `ATLAS_TREINO_EXECUTOR=local` no stack. O treino volta ao scheduler no próximo parse das DAGs, sem reverter código. As runs já gravadas não mudam. Para fechar o MLflow, preencha `MLFLOW_ALLOWED_CIDRS`.

## Open Questions

- Valores finais de CPU e memória por classe: definidos pela medição em hml (passo 5). Mudam só os argumentos do script.
- Limite do pool `atlas_treino_nuvem` em prod: definido depois da medição de custo em hml.
