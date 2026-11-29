# Spec Delta

## Purpose

Treinar os modelos de previsão de dengue fora da VPS, num Cloud Run Job disparado pelo orquestrador do Airflow, com o container executando os notebooks dos modelos, gravando as runs e os modelos direto no MLflow do ambiente e guardando os notebooks executados no bucket.

## ADDED Requirements

### Requirement: Imagem de treino publicada
O CI SHALL publicar a imagem `atlas-epidemiologia-ml-train` com as dependências dos seis modelos e o executor de notebooks, sem servidor Jupyter. Ela SHALL usar as mesmas tags por origem das outras imagens (`dev`, `hml`, `X.Y`) e SHALL guardar o commit e a tag de que foi construída.

#### Scenario: Push em hml com mudança em ml/src
- **WHEN** um push em `hml` altera `ml/src/**`
- **THEN** a imagem `atlas-epidemiologia-ml-train:hml` é publicada depois dos testes, e uma run criada por ela leva `atlas.git_sha` igual ao commit do push e `atlas.image_tag` igual a `hml`

#### Scenario: Mudança só em notebook
- **WHEN** um push em `hml` altera só `ml/notebooks/**`
- **THEN** a imagem de treino não é reconstruída

### Requirement: Treino de um modelo num horizonte pela linha de comando
A imagem SHALL treinar um modelo num horizonte com um único comando, com os mesmos parâmetros que a DAG de modelo usa: modelo, horizonte, janela, semente, fonte, `pipeline_run`, versão da gold esperada, versão dos notebooks e, no ensemble, as runs de base. O comando SHALL terminar com código 0 só se a run foi registrada no MLflow com o notebook executado anexado.

#### Scenario: Treino concluído
- **WHEN** o container roda o SVR no horizonte 1 com um `pipeline_run`
- **THEN** existe no MLflow uma run `FINISHED` com `atlas.forecast_model=svr`, `atlas.horizon=1` e esse `atlas.pipeline_run`, com o artefato `notebook/`, e o container sai com código 0

#### Scenario: Notebook falha
- **WHEN** uma célula do notebook levanta erro
- **THEN** o container sai com código diferente de 0, e o log mostra a célula que falhou

#### Scenario: Modelo desconhecido
- **WHEN** o comando recebe um modelo fora dos seis
- **THEN** ele falha antes de acessar o BigQuery ou o MLflow, listando os modelos válidos

### Requirement: Treino de todos os modelos numa execução
A imagem SHALL treinar, com um único comando, os seis modelos nos horizontes pedidos: em cada horizonte, os cinco modelos de base e, por último, o ensemble com as runs de CatBoost, SVR e LSTM daquela execução e horizonte. Num Job com várias tarefas, cada tarefa SHALL treinar um horizonte.

#### Scenario: Execução completa
- **WHEN** o Job roda com quatro tarefas para os horizontes 1 a 4
- **THEN** cada tarefa treina os seis modelos de um horizonte, e o MLflow tem 24 runs com o mesmo `atlas.pipeline_run`

### Requirement: Falha de um modelo no treino de todos
No treino de todos os modelos, a falha de um modelo SHALL NOT impedir os demais, e o ensemble SHALL ser pulado só sem nenhuma base concluída. O comando SHALL sair com código diferente de 0 se algum treino não concluiu e SHALL imprimir um resumo com o estado e o tempo de cada treino.

#### Scenario: Um modelo falha
- **WHEN** o SVR do horizonte 2 falha
- **THEN** os outros modelos do horizonte 2 treinam, o ensemble usa as bases que concluíram, e a tarefa termina com falha listando o SVR h2

### Requirement: Notebooks executados guardados no bucket
Cada notebook executado no Cloud Run SHALL ser guardado, além do artefato da run no MLflow, num caminho previsível do bucket por execução: `<prefixo do ambiente>/<pipeline_run>/h<horizonte>/<modelo>.ipynb`, com um resumo por horizonte. O notebook de um treino que falhou SHALL ser guardado também, até a célula do erro. A identidade do treino SHALL poder criar objetos no bucket, mas não ler, sobrescrever nem apagar.

#### Scenario: Execução do orquestrador
- **WHEN** o orquestrador de hml termina o treino de uma execução
- **THEN** o bucket tem um notebook por modelo e horizonte e um `resumo.json` por horizonte sob o prefixo de hml e o `run_id` da execução

### Requirement: Notebook da versão pedida
O container SHALL executar o notebook do modelo na versão dos notebooks recebida (o commit do repositório), e não a cópia da imagem. Sem versão (`local`), SHALL usar a cópia da imagem. Se não conseguir obter a versão pedida, SHALL falhar sem treinar.

#### Scenario: Notebook mudou depois da imagem
- **WHEN** a versão recebida é um commit posterior ao da imagem, que só alterou o notebook do CatBoost
- **THEN** o treino usa o notebook desse commit, e a run leva `atlas.notebook_sha` igual a ele

#### Scenario: Versão inexistente
- **WHEN** a versão recebida não existe no repositório
- **THEN** o container falha antes de treinar, informando a versão que não encontrou

### Requirement: Job de treino por ambiente
Cada ambiente com treino na nuvem SHALL ter um Cloud Run Job de treino, na região dos dados, com uma identidade própria do ambiente, sem arquivo de chave, que lê só a gold do ambiente. O Job SHALL receber as credenciais do MLflow de um cofre de segredos, nunca da imagem nem do repositório, e SHALL ter tempo máximo por tarefa e nenhuma nova tentativa própria.

#### Scenario: Ambientes isolados
- **WHEN** o Job de hml tenta ler a gold ou gravar no dataset de previsões de prod
- **THEN** a identidade de hml não tem permissão para isso

### Requirement: Orquestrador treina no Cloud Run
O orquestrador da previsão SHALL treinar os seis modelos disparando o Job de treino do ambiente uma vez por execução, com uma tarefa por horizonte, a versão dos notebooks do git-sync e a versão da gold fixadas no início, e SHALL esperar o fim sem ocupar vaga de worker. Depois, com o treino concluído ou com falha parcial, SHALL comparar os modelos de cada horizonte e exportar como antes. O orquestrador SHALL NOT disparar as DAGs de modelo.

#### Scenario: Execução completa em hml
- **WHEN** o orquestrador de hml roda com os padrões
- **THEN** o Job executa com quatro tarefas, as runs têm o `run_id` do orquestrador como `atlas.pipeline_run`, há uma run `compare` por horizonte e a exportação é disparada

#### Scenario: Reinício do Airflow durante o treino
- **WHEN** o Airflow reinicia enquanto o Job está rodando
- **THEN** o treino continua no Cloud Run, e a tarefa de espera é retomada sem disparar o Job de novo

#### Scenario: Espera longa
- **WHEN** o treino leva mais de uma hora no Cloud Run
- **THEN** durante a espera a tarefa fica adiada e não ocupa vaga de execução do Airflow

### Requirement: Treino local preservado nas DAGs de modelo
As DAGs de modelo SHALL continuar disponíveis para disparo manual, treinando na VPS como antes desta mudança, para depuração e como alternativa se o Cloud Run estiver indisponível.

#### Scenario: Depuração de um modelo
- **WHEN** a DAG do SVR é disparada à mão com `horizons=[1]`
- **THEN** o treino roda no Airflow da VPS e registra a run no MLflow, sem comparar nem exportar

### Requirement: Imagem dos Jobs atualizada pelo CI
Depois de publicar a imagem de treino de um ambiente, o CI SHALL apontar o Job desse ambiente para ela, fixada pelo digest, autenticando-se no GCP sem chave guardada no GitHub. O deploy de `hml` SHALL NOT alterar o Job de prod.

#### Scenario: Publicação em hml
- **WHEN** a imagem `ml-train:hml` é publicada
- **THEN** o Job de hml passa a usar essa imagem pelo digest, e o de prod continua com a anterior

#### Scenario: Sem configuração do GCP no Environment
- **WHEN** o Environment do GitHub não tem os dados de acesso ao GCP
- **THEN** a imagem é publicada, e o job de deploy avisa que o Job não foi atualizado, sem falhar a publicação
