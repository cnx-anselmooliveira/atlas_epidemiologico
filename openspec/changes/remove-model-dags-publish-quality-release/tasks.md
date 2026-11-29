# Tasks

## 1. Remover as DAGs de modelo

- [x] 1.1 Apagar `airflow/dags/atlas_forecast_*.py` e, em `atlas_ingest/forecast_modelo.py`, a fábrica `criar_dag_modelo`, as tarefas dela, `dag_id_do_modelo` e `recursos`, mantendo `MODELOS`, `BASES`, `params_comuns` e `validar_horizontes` (docstring atualizada). Tirar o pool `atlas_treino` do `airflow/config/init.sh`. Verificar com `ruff` e com `test_dags.py` (nenhuma DAG `atlas_forecast_*`, o orquestrador igual) e `test_forecast_modelo.py` reduzido às funções que ficam, rodando em `platform/ci/testar-dags.sh`.
- [x] 1.2 Atualizar `airflow/README.md` (tabela de DAGs, seção das DAGs de modelo, pool), `deploy/README.md` ("Se o Cloud Run estiver fora", recursos na VPS) e `ml/README.md` (treino isolado só pelo Job). Verificar com `grep -rn "atlas_forecast_" airflow deploy ml docs` sem menções a DAGs existentes.
- [x] 1.3 Coerência das changes em andamento: tirar o requisito "Treino local preservado nas DAGs de modelo" da spec `cloud-run-training` e as menções no design e nas tarefas da `add-cloud-run-training`, e as menções da `add-argentina-country`. Verificar com `openspec validate --strict` nas três changes.

## 2. Página Qualidade dos dados

- [x] 2.1 Rodar e corrigir os testes do trabalho no working tree: `npm test` e `npm run check` em `frontend/`, `uv run pytest` em `backend/`. Verificar todos verdes.
- [ ] 2.2 Estender o smoke do Playwright para `/qualidade-dos-dados`: 200, indicadores e tabela por UF, troca de ano, 360 px sem rolagem horizontal da página e página funcionando sem JavaScript. Verificar com o smoke verde localmente (mock do backend) e no CI.
- [ ] 2.3 Commitar frontend e backend, PR `dev` → `hml` (junto com o grupo 1), e conferir em hml: `/qualidade-dos-dados` com 200, os indicadores de 2024 do Brasil batendo com uma consulta à gold de hml (sem classificação, data substituída e UF ausente) e a resposta da API com as colunas novas. Registrar a conferência no PR.

## 3. Licença e release v1.0

- [ ] 3.1 Com o usuário: criar o Environment `prod` no GitHub (Settings › Environments) com aprovação obrigatória do usuário e implantação restrita a tags `v*`. Verificar com `gh api repos/<repo>/environments` mostrando `prod` com a regra `required_reviewers`.
- [x] 3.2 Atualizar o comentário dos badges no `README.md` (regra de versionamento no lugar de "release vazia até a primeira tag") e registrar a v1.0 no `CHANGELOG.md` (a seção "Não lançado" vira `[1.0] - <data>`). Verificar que o `CHANGELOG.md` segue o formato do arquivo e que o README renderiza os badges.
- [ ] 3.3 Com o usuário: PR `hml` → `main` com commit de merge e CI verde; depois do merge, tag `v1.0` no commit de merge da `main`. Verificar a GitHub Release v1.0 criada pelo `release.yml`, as imagens `1.0` no Docker Hub (`docker manifest inspect anselmomendes/atlas-epidemiologia-frontend:1.0`), a licença MIT na página do repositório (`gh repo view --json licenseInfo`) e os badges do README com "MIT" e "v1.0". O deploy de prod fica parado na aprovação e é recusado.

## Workflow follow-up

- Apagar à mão o pool órfão `atlas_treino` no Airflow de hml depois do deploy do grupo 1.
- Arquivar esta change depois da revisão; `add-forecast-model-dags` não deve ser arquivada como está (a capability dela sai aqui).
