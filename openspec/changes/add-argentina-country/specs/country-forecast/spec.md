# Spec Delta

## Purpose

Treinar, registrar, comparar e publicar as previsões de dengue separadas por país, com os mesmos seis modelos e horizontes, sem misturar dados nem modelos de países diferentes e sem mudar o que já existe para o Brasil.

## ADDED Requirements

### Requirement: Treino por país
O treino SHALL receber o país e usar só a gold desse país: as regiões dele (UFs ou províncias), a população e a versão da gold correspondentes. Sem país informado, SHALL valer o Brasil.

#### Scenario: Execução da Argentina
- **WHEN** o orquestrador da Argentina treina os seis modelos nos quatro horizontes
- **THEN** as 24 runs usam só as 24 províncias argentinas e registram a versão da gold da Argentina

#### Scenario: Sem país
- **WHEN** um treino é disparado sem informar o país
- **THEN** ele treina com a gold do Brasil, como antes desta mudança

### Requirement: Variáveis de entrada por país
Os modelos de cada país SHALL usar só as variáveis que a fonte do país fornece. A Argentina SHALL treinar com a série de casos e incidência, sem os canais do SINAN nem o relevo; o Brasil SHALL continuar com as variáveis de antes desta mudança.

#### Scenario: Treino da Argentina sem canais
- **WHEN** um modelo da Argentina é treinado
- **THEN** as janelas de entrada têm só casos e incidência, e a run registra essa lista de variáveis

#### Scenario: Brasil inalterado
- **WHEN** um modelo do Brasil é treinado depois desta mudança
- **THEN** as variáveis de entrada são as mesmas de antes

### Requirement: Execução de treino separada por país
O treino na nuvem de cada país SHALL rodar num Job próprio, com identidade própria que lê só os dados daquele país. A execução, o custo e os logs de um país SHALL NOT se misturar com os de outro.

#### Scenario: Treino da Argentina
- **WHEN** o orquestrador da Argentina dispara o treino
- **THEN** a execução aparece só no Job da Argentina, e o Job do Brasil não tem execução nova

#### Scenario: Identidade isolada
- **WHEN** o Job da Argentina tenta ler a gold do Brasil
- **THEN** a identidade dele não tem permissão para isso

### Requirement: Experimento e modelos registrados por país
As runs de cada país SHALL ficar num experimento próprio do MLflow, e os modelos registrados SHALL levar o país no nome. Os nomes atuais do Brasil SHALL continuar os mesmos.

#### Scenario: Nomes da Argentina em hml
- **WHEN** o treino da Argentina registra o CatBoost no horizonte 2 em hml
- **THEN** a run fica no experimento da Argentina e a versão em `atlas-ar-catboost-h2_hml`, sem tocar em `atlas-br-catboost-h2_hml`

### Requirement: Comparação por país
A comparação dos modelos de um horizonte SHALL considerar só as runs da mesma execução e do mesmo país.

#### Scenario: Execuções dos dois países no mesmo dia
- **WHEN** o Brasil e a Argentina treinam no mesmo dia
- **THEN** cada `compare` lista só os modelos do próprio país

### Requirement: Exportação com o país
As tabelas e visões de previsão publicadas SHALL ter o país em cada linha. A exportação de um país SHALL substituir só as linhas vigentes desse país. As linhas do Brasil anteriores a esta mudança SHALL aparecer como Brasil.

#### Scenario: Exportação da Argentina
- **WHEN** a exportação da Argentina termina
- **THEN** as visões vigentes têm as previsões da Argentina e as do Brasil continuam iguais

#### Scenario: Dados antigos
- **WHEN** a API consulta as previsões do Brasil depois da migração
- **THEN** recebe as mesmas linhas de antes, agora com o país Brasil

### Requirement: Notebooks executados por país
Os notebooks executados de cada treino SHALL ficar no bucket num caminho que inclui o país, sem colidir com os de outro país da mesma data.

#### Scenario: Caminho no bucket
- **WHEN** o orquestrador da Argentina termina o treino
- **THEN** os notebooks ficam sob o prefixo do ambiente e da Argentina, separados dos do Brasil
