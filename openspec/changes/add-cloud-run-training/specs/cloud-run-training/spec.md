# Spec Delta

## Purpose

Treinar os modelos de previsão de dengue fora da VPS, num Cloud Run Job disparado pelas DAGs de modelo do Airflow, com o container gravando a run e o modelo direto no MLflow do ambiente.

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

### Requirement: Notebook da versão pedida
O container SHALL executar o notebook do modelo na versão dos notebooks recebida (o commit do repositório), e não a cópia da imagem. Sem versão (`local`), SHALL usar a cópia da imagem. Se não conseguir obter a versão pedida, SHALL falhar sem treinar.

#### Scenario: Notebook mudou depois da imagem
- **WHEN** a versão recebida é um commit posterior ao da imagem, que só alterou o notebook do CatBoost
- **THEN** o treino usa o notebook desse commit, e a run leva `atlas.notebook_sha` igual a ele

#### Scenario: Versão inexistente
- **WHEN** a versão recebida não existe no repositório
- **THEN** o container falha antes de treinar, informando a versão que não encontrou

### Requirement: Jobs por ambiente e classe de recurso
Cada ambiente com treino na nuvem SHALL ter dois Cloud Run Jobs, um leve e um pesado. Os modelos pesados (LSTM, bayesiano e Chronos) SHALL usar o Job pesado, e os demais, o leve. Os Jobs SHALL rodar com uma identidade própria do ambiente, sem arquivo de chave, e SHALL receber as credenciais do MLflow de um cofre de segredos, nunca da imagem nem do repositório.

#### Scenario: Treino do LSTM em hml
- **WHEN** a DAG do LSTM de hml treina o horizonte 2 na nuvem
- **THEN** a execução acontece no Job pesado de hml, com a identidade de treino de hml

#### Scenario: Ambientes isolados
- **WHEN** o Job de hml tenta gravar na gold ou no dataset de previsões de prod
- **THEN** a identidade de hml não tem permissão para isso

### Requirement: Executor do treino selecionável
O Airflow SHALL escolher, por variável do ambiente, onde as DAGs de modelo treinam: `local` (no próprio Airflow, como antes) ou `cloudrun`. O padrão SHALL ser `local`. Trocar o executor SHALL NOT mudar os parâmetros, as tags das runs nem o contrato com o orquestrador, a comparação e a exportação.

#### Scenario: Dev sem GCP de treino
- **WHEN** o Airflow sobe sem a variável do executor
- **THEN** as DAGs de modelo treinam localmente, como antes desta mudança

#### Scenario: Troca de executor em hml
- **WHEN** hml passa de `local` para `cloudrun` e o orquestrador roda
- **THEN** as runs têm as mesmas tags de antes, e o ensemble, a comparação e a exportação funcionam sem mudança

### Requirement: Disparo e espera pela DAG de modelo
Com o executor `cloudrun`, cada horizonte da DAG de modelo SHALL executar o Job da classe do modelo com os parâmetros do horizonte e SHALL esperar o fim da execução sem ocupar vaga de worker. Uma execução com falha ou acima do tempo máximo de treino SHALL falhar o horizonte, sem parar os outros.

#### Scenario: Execução na nuvem falha
- **WHEN** a execução do Cloud Run do horizonte 3 do CatBoost termina com falha
- **THEN** o horizonte 3 falha com o identificador da execução e o link dos logs, os outros horizontes seguem, e a run da DAG termina com falha

#### Scenario: Espera longa
- **WHEN** um treino pesado leva 2 h no Cloud Run
- **THEN** durante a espera a tarefa fica adiada e não ocupa vaga de execução do Airflow

### Requirement: Resultado do treino visível no Airflow
Depois de cada execução na nuvem concluída, a DAG de modelo SHALL localizar no MLflow a run criada (pelo `pipeline_run`, modelo e horizonte) e SHALL mostrar no log o `run_id`, a versão registrada e as métricas de teste, como no treino local. Sem run concluída, o horizonte SHALL falhar.

#### Scenario: Run encontrada
- **WHEN** a execução do SVR no horizonte 1 termina com sucesso
- **THEN** o log da DAG mostra o `run_id` e as métricas de teste dessa run

#### Scenario: Execução sem run
- **WHEN** a execução termina com sucesso mas não há run `FINISHED` daquele modelo, horizonte e `pipeline_run`
- **THEN** o horizonte falha dizendo que o treino na nuvem não registrou a run

### Requirement: Concorrência e custo limitados
Os treinos na nuvem de um ambiente SHALL ter um limite de execuções simultâneas definido no Airflow, que conte também as tarefas adiadas. Cada execução SHALL ter tempo máximo igual ao do treino local e nenhuma nova tentativa própria do Cloud Run: as novas tentativas ficam com o Airflow.

#### Scenario: Orquestrador completo
- **WHEN** o orquestrador dispara as cinco DAGs de base com quatro horizontes cada
- **THEN** o número de execuções simultâneas no Cloud Run não passa do limite do ambiente

### Requirement: Imagem dos Jobs atualizada pelo CI
Depois de publicar a imagem de treino de um ambiente, o CI SHALL apontar os Jobs desse ambiente para ela, autenticando-se no GCP sem chave guardada no GitHub. O deploy de `hml` SHALL NOT alterar os Jobs de prod.

#### Scenario: Publicação em hml
- **WHEN** a imagem `ml-train:hml` é publicada
- **THEN** os dois Jobs de hml passam a usar essa imagem, e os de prod continuam com a anterior

#### Scenario: Sem configuração do GCP no Environment
- **WHEN** o Environment do GitHub não tem os dados de acesso ao GCP
- **THEN** a imagem é publicada, e o job de deploy avisa que os Jobs não foram atualizados, sem falhar a publicação
