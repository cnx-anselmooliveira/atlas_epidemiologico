"""Modelagem dbt do Brasil pelo Cosmos (seed → bronze → silver → gold), só com dados novos.

Sem agendamento: disparada pela etl_brasil depois da ingestão do SINAN, ou à mão (Airflow).

    decidir_dbt ──► [seed] ──► [bronze] ──► [silver] ──► [gold] ──► gerar_docs

Seleciona só os nós com a tag `brasil` do projeto `utfpr_dengue/` (inclui os legados multi-país);
os da Argentina ficam na dbt_argentina. decidir_dbt roda o dbt se a bronze do SINAN foi modificada
depois da gold de casos prováveis por UF, ou com `forcar_dbt=true` (por exemplo, mudança só na
modelagem). Para refazer só parte da modelagem: clear da tarefa ou do grupo.
Os datasets seguem o ambiente (ATLAS_ENV): *_dev em dev, *_hml em hml e os nomes limpos
(bronze/silver/gold) em prod. A montagem está em atlas_ingest/dbt_pais.py.
"""

from atlas_ingest.dbt_pais import criar_dag_dbt

dag = criar_dag_dbt("br")
