# Design

## Context

Motivação em proposal.md. Estado observado em 29/11/2026:

- **DAGs de modelo:** `airflow/dags/atlas_forecast_<modelo>.py` (seis arquivos) chamam `criar_dag_modelo` de `atlas_ingest/forecast_modelo.py`. O orquestrador `atlas_dengue_forecast_br` não as dispara mais desde o PR #18, mas importa do mesmo módulo `MODELOS`, `params_comuns` e `validar_horizontes`. O `init.sh` cria o pool `atlas_treino`, usado só por elas. A spec da `add-cloud-run-training` (não arquivada) tem o requisito "Treino local preservado nas DAGs de modelo", e o `deploy/README.md` cita essas DAGs como alternativa se o Cloud Run cair.
- **Qualidade dos dados:** o trabalho está sem commit no working tree:
  - **frontend:** `pages/qualidade-dos-dados.astro`, `components/QualityStrip.astro`, `lib/qualidade.ts`, `DataTable.astro`, `lib/server/gold.ts`, `data/secoes.ts` (seção marcada como disponível), `index.astro`, mock e testes;
  - **backend:** colunas de qualidade em `tables.py`, colunas na chave do cache em `service.py`, testes.

  A seção já aparece no menu de hml, porque `secoes.ts` publicado a lista; a rota não existe e dá 404. As colunas existem nas golds de hml e de dev (conferido com `bq show`), menos `population_origin` na gold do Brasil, que a whitelist só pede na gold de UFs.
- **Licença e release:** `main` tem só o commit inicial (`37895ac`) e é ancestral de `hml` (210 commits à frente). O `LICENSE` MIT está em `dev` e `hml`. A API do GitHub devolve `license: null`, não há tags, e o Environment `prod` não existe (só `hml`, sem regras). O `release.yml` publica a release e as imagens `X.Y` a partir de uma tag `vX.Y` em `main`; o deploy de prod espera o Environment `prod`.

## Goals / Non-Goals

**Goals:**
- Um único caminho de treino, o orquestrador no Cloud Run, sem código morto no Airflow.
- A aba de qualidade em hml com os testes e o smoke que as outras páginas têm.
- Licença e v1.0 visíveis no GitHub, sem implantar prod sem querer.

**Non-Goals:**
- Subir o stack de prod.
- Qualidade dos dados da Argentina.
- Mexer nos limites de CPU e memória do scheduler.

## Decisions

1. **Remover as DAGs e manter o módulo enxuto.** Saem os seis arquivos `atlas_forecast_*.py`, `criar_dag_modelo` e as tarefas dele, `dag_id_do_modelo` e `recursos`.
   - **O que fica:** `MODELOS`, `BASES`, `params_comuns` e `validar_horizontes` continuam em `atlas_ingest/forecast_modelo.py`, que o orquestrador importa (e que a futura fábrica de orquestradores por país vai usar).
   - **Testes:** os de `test_forecast_modelo.py` que testam as DAGs saem; os das funções que ficam continuam.
   - **Pool:** o `atlas_treino` sai do `init.sh`. O pool que já existe nos bancos de hml fica órfão e é apagado à mão (`airflow pools delete atlas_treino`).
   - **Histórico:** as DAGs somem da UI quando o dag-processor deixa de vê-las; as execuções antigas ficam no banco.
   - Alternativa descartada: pausar as DAGs. O código continuaria no repositório e na imagem, sem uso.
2. **Treino isolado pelo Job.** O procedimento documentado é `gcloud run jobs execute atlas-treino-<amb>-tudo --args="^;^treinar-todos;--pipeline-run;<nome>;--horizontes;1;--modelos;svr"`, que já existe no `ml/README.md` e no `deploy/README.md`. O item "Se o Cloud Run estiver fora" do `deploy/README.md` passa a dizer que o treino espera o Cloud Run voltar.
3. **Coerência com as changes em andamento.**
   - **`add-cloud-run-training`:** tira o requisito "Treino local preservado nas DAGs de modelo" da spec `cloud-run-training`, e o design e as tarefas param de citar as DAGs como alternativa.
   - **`add-argentina-country`:** tira a menção a elas.
   - **`add-forecast-model-dags`:** continua no histórico, sem arquivar a capability que esta mudança derruba. Fica registrado no follow-up.
4. **Qualidade dos dados: entregar o que está no working tree, testado.** Antes do commit: `npm test` (frontend), `pytest` (backend), `npm run check` (tipos) e o smoke do Playwright estendido para `/qualidade-dos-dados` (200, sem rolagem horizontal em 360 px, funcionando sem JavaScript).
   - **Cache:** as colunas novas entram na chave do cache da API (`service.py`), então o deploy não serve respostas antigas sem as colunas.
   - Alternativa descartada: esconder a seção do menu até a página ficar pronta. O código já está pronto; falta publicar.
5. **v1.0: Environment `prod` primeiro, depois a promoção e a tag.**
   1. Criar o Environment `prod` no GitHub com aprovação obrigatória (o próprio usuário como revisor) e restrição a tags `v*`. Sem isso, a tag implantaria prod sem aprovação assim que o webhook existisse.
   2. Promover pelo fluxo existente: PR `hml` → `main` com commit de merge (nunca squash), CI verde (`ci-ok`, exigido na proteção da `main`).
   3. Criar a tag `v1.0` no commit de merge da `main` e enviar. O `release.yml` confere a tag em `main`, roda os testes, publica as imagens `1.0` e cria a GitHub Release com notas automáticas.
   4. O job de deploy de prod para na aprovação do Environment `prod`. Como o stack de prod não existe, a aprovação é **recusada** (ou o job sai com aviso, sem o webhook de prod).
   - **README:** o comentário "a release fica vazia até a primeira tag" vira a regra de versionamento. Os badges não mudam: passam a mostrar "MIT" e "v1.0" sozinhos, porque leem a API do GitHub.

## Risks / Trade-offs

- **[Sem alternativa se o Cloud Run cair]** → O treino espera o Cloud Run voltar; o site continua com as previsões vigentes. Se for preciso, um treino local é possível com a imagem `ml-train` e Docker (`ml/README.md`).
- **[Tag `v1.0` dispara deploy de prod]** → Environment `prod` criado antes, com aprovação, e a aprovação recusada nesta mudança. A tag é imutável: as imagens `1.0` ficam publicadas.
- **[210 commits de uma vez na main]** → A `main` não tem nada além do commit inicial e ninguém lê dela hoje. O CI completo roda no PR.
- **[Página de qualidade com números ruins]** → Os indicadores são descritivos e já usam as golds publicadas; a conferência de 2 anos contra o BigQuery fica nas tarefas.

## Migration Plan

1. PR `dev` → `hml` com a remoção das DAGs e a página de qualidade; conferir em hml (lista de DAGs e `/qualidade-dos-dados`).
2. Environment `prod` no GitHub.
3. PR `hml` → `main`, merge, tag `v1.0`, Release; recusar o deploy de prod.

**Rollback:**
- **DAGs:** reverter o commit (as DAGs voltam no próximo parse).
- **Página:** marcar a seção como "em breve" em `secoes.ts`.
- **Release:** a release pode ser editada; a tag e as imagens `1.0` não devem ser apagadas.
