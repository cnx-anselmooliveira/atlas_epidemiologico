"""Modelagem dbt da Argentina pelo Cosmos (seed → bronze → silver → gold), só com dados novos.

Sem agendamento: disparada pela etl_argentina depois da ingestao_argentina, ou à mão (Airflow).

    decidir_dbt ──► [seed] ──► [bronze] ──► [silver] ──► [gold] ──► gerar_docs

Seleciona só os nós com a tag `argentina` do projeto `utfpr_dengue/`. decidir_dbt roda o dbt se a
bronze dos arquivos da Argentina (bronze_dengue_argentina_arquivos) foi modificada depois da gold
por província (gold_dengue_casos_provincia_semanal_argentina), ou com `forcar_dbt=true`.
A montagem está em atlas_ingest/dbt_pais.py, a mesma da dbt_brasil.
"""

from atlas_ingest.dbt_pais import criar_dag_dbt

dag = criar_dag_dbt("ar")
