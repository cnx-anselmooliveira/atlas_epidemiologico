{#
  Override do macro padrão do dbt. Por default, dbt concatena
  "{{ target.schema }}_{{ custom_schema }}" (ex.: "ppgcc-dengue-dataset_bronze"),
  o que quebra no BigQuery porque o dataset default do profile
  (ppgcc-dengue-dataset) tem hífen, e dataset ID do BigQuery só aceita
  letras/números/underscore. Aqui, quando o model define `+schema` (bronze/
  silver/gold), o dataset final é esse nome mais o sufixo do ambiente.

  Ambiente (mudança invert-env-dataset-naming): dev escreve em <camada>_dev,
  hml em <camada>_hml e prod nos nomes limpos (bronze, silver, gold). Mesmo
  mapa de airflow/dags/atlas_ingest/ambiente.py, de atlas_ml (cases_table) e
  do backend. As fontes sinan_opendatasus e argentina_vigilancia
  (models/sources.yaml) repetem o mapa em Jinja, porque o YAML não enxerga
  macros do projeto.
#}
{% macro atlas_sufixo_ambiente() -%}
    {%- set amb = env_var('ATLAS_ENV', 'dev') | trim | lower -%}
    {%- set sufixos = {'dev': '_dev', 'hml': '_hml', 'prod': ''} -%}
    {%- if amb not in sufixos -%}
        {{ exceptions.raise_compiler_error("ATLAS_ENV inválido: '" ~ amb ~ "' (use dev, hml ou prod)") }}
    {%- endif -%}
    {{- sufixos[amb] -}}
{%- endmacro %}

{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}
        {{ target.schema }}
    {%- else -%}
        {{ custom_schema_name | trim }}{{ atlas_sufixo_ambiente() }}
    {%- endif -%}
{%- endmacro %}
