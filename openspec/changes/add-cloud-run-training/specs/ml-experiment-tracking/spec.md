# Spec Delta

## ADDED Requirements

### Requirement: MLflow acessível pela internet com autenticação
O MLflow de cada ambiente na VPS SHALL ter uma lista de IPs própria, separada da do Airflow. Com a lista vazia, ele SHALL aceitar requisições de qualquer origem por HTTPS, sempre com autenticação obrigatória. A lista de IPs do Airflow SHALL continuar valendo do mesmo jeito.

#### Scenario: Cliente fora da VPS com credenciais
- **WHEN** um container no Cloud Run, com a lista do MLflow vazia, grava uma run com usuário e senha válidos
- **THEN** a run é criada e os artefatos chegam ao bucket pelo servidor

#### Scenario: Requisição anônima de fora
- **WHEN** uma requisição sem credenciais chega ao MLflow pela internet
- **THEN** a resposta é HTTP 401

#### Scenario: Airflow continua restrito
- **WHEN** a lista do MLflow está vazia, a do Airflow tem só o IP do administrador, e outra origem acessa o Airflow
- **THEN** o acesso ao Airflow é recusado

### Requirement: Usuário próprio do treino na nuvem
O treino na nuvem de cada ambiente SHALL usar um usuário próprio do MLflow, com permissão de escrita no experimento de previsão e nos modelos registrados daquele ambiente. As credenciais de administrador SHALL NOT ser entregues ao Cloud Run.

#### Scenario: Registro de versão nova
- **WHEN** o treino na nuvem de hml registra uma versão nova do modelo do SVR no horizonte 1
- **THEN** a versão é criada com o usuário de treino de hml

#### Scenario: Usuário de treino tenta administrar
- **WHEN** o usuário de treino tenta criar outro usuário ou mudar permissões
- **THEN** o MLflow recusa
