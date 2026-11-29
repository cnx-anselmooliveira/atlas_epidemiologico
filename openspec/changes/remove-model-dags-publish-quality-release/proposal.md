# Proposal

## Why

Três pontas soltas do Atlas em hml, observadas em 29/11/2026:

- **DAGs de modelo:** o processo completo de previsão treina no Cloud Run desde a `add-cloud-run-training`, mas as seis DAGs `atlas_forecast_<modelo>` continuam no Airflow, treinando dentro do scheduler da VPS. Elas não são mais usadas, confundem quem abre o Airflow e mantêm na VPS o mesmo treino que causou OOM no nó em 28/11.
- **Qualidade dos dados:** a aba aparece no menu e na página inicial, mas `/qualidade-dos-dados` dá 404 em hml. O código dela existe só no disco, sem commit.
- **Licença e release:** os badges do README mostram "license: not specified" e "release: no releases". O GitHub lê a licença e as releases da branch padrão, `main`, que só tem o commit inicial: o `LICENSE` (MIT) está em `dev` e `hml`, e nenhuma tag `vX.Y` foi criada.

## What Changes

- **BREAKING (operação):**
  - **O que sai:** as DAGs `atlas_forecast_<modelo>` e a fábrica `criar_dag_modelo`.
  - **Onde o treino passa a rodar:** só no orquestrador `atlas_dengue_forecast_br`, pelo Cloud Run. Para treinar um modelo ou horizonte isolado, executa-se o Job à mão (`gcloud run jobs execute ... --args=treinar-todos,--modelos,...`).
  - **Limpeza junto:** sai o pool `atlas_treino`.
  - **O que fica:** as funções que o orquestrador usa (lista de modelos, parâmetros e validação de horizontes).
- **Aba Qualidade dos dados no ar:**
  - **Página:** `/qualidade-dos-dados` com a classificação final das notificações e o uso das regras de substituição (data dos sintomas e UF de residência), no Brasil e por UF, no ano escolhido, e a evolução desde 2000.
  - **API:** as colunas de qualidade passam a sair nas rotas de casos.
- **Licença e primeira release:**
  - **Promoção:** promover `hml` → `main` pelo fluxo de promoção existente.
  - **Release:** criar a tag `v1.0` em `main`. O `release.yml` publica a GitHub Release v1.0 e as imagens `1.0`.
  - **README:** os badges passam a mostrar "MIT" e "v1.0"; o comentário que explica a release vazia é atualizado.

## Capabilities

### New Capabilities
- `forecast-training-entrypoint`: onde o treino dos modelos de previsão pode ser disparado no Airflow (só pelo orquestrador, no Cloud Run) e como treinar um modelo isolado.
- `data-quality-page`: a página Qualidade dos dados do site e os dados de qualidade que a API entrega para ela.
- `repository-release-visibility`: a licença e a versão do projeto reconhecidas pelo GitHub e mostradas no README.

### Modified Capabilities
<!-- Nenhuma em openspec/specs (vazio). As capabilities relacionadas estão em changes não arquivadas:
     forecast-model-dags (add-forecast-model-dags) e cloud-run-training (add-cloud-run-training), cujo
     requisito "Treino local preservado nas DAGs de modelo" esta mudança derruba; ver design.md. -->

## Impact

- **Airflow:**
  - remove `airflow/dags/atlas_forecast_*.py` e a fábrica em `airflow/dags/atlas_ingest/forecast_modelo.py`, mantendo `MODELOS`, `validar_horizontes` e `params_comuns`;
  - remove o pool `atlas_treino` do `airflow/config/init.sh`;
  - testes: `airflow/tests/test_forecast_modelo.py`, `test_dags.py`;
  - docs: `airflow/README.md`, `deploy/README.md`, `ml/README.md`.
- **OpenSpec:** `add-cloud-run-training` perde o requisito das DAGs de modelo preservadas; `add-argentina-country` não as cita mais.
- **Backend:** colunas de qualidade em `backend/app/tables.py` e cache em `service.py`, com testes (já no working tree).
- **Frontend:**
  - página, componentes e lib da qualidade, seção como "disponível", mock e testes (já no working tree);
  - smoke do Playwright.
- **Repositório:** PR `hml` → `main`, tag `v1.0`, GitHub Release v1.0, imagens `1.0` no Docker Hub e comentário do README.
- **Fora do escopo:**
  - qualidade dos dados da Argentina;
  - deploy de prod (a tag publica as imagens `1.0`; subir o stack de prod é outro passo);
  - reduzir os limites de CPU e memória do scheduler.
