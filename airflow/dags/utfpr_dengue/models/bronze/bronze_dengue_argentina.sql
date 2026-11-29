-- Bronze: casos de dengue (e Zika) da Argentina por departamento × semana epidemiológica ×
-- faixa etária × evento, como publicados pelo Ministério da Saúde.
--
-- Lê a bronze carregada pela DAG ingestao_argentina (source argentina_vigilancia), que já entrega
-- um esquema único e tipado: a ingestão padroniza as variantes de coluna da fonte, desfaz as colunas
-- publicadas trocadas, limpa os artefatos de planilha e usa, para cada ano, só o arquivo publicado
-- por último que o cobre. Este model só mantém o contrato de colunas que a silver multipaís
-- (silver_dengue_weekly_cases) e as golds da Argentina usam.
{{ config(tags=['argentina']) }}

select
    to_hex(md5(concat(
        coalesce(department_code, ''), '|', coalesce(province_code, ''), '|', cast(epi_year as string), '|',
        cast(epi_week as string), '|', coalesce(age_group_code, ''), '|', coalesce(event_name, ''), '|',
        coalesce(age_group_desc, ''), '|', coalesce(department_name, '')
    )))                         as row_id,
    department_code,
    department_name,
    province_code,
    province_name,
    epi_year                    as notification_year,
    epi_week                    as notification_epi_week,
    event_name,
    age_group_code,
    age_group_desc,
    case_count,
    recurso_id                  as source_file_name
from {{ source('argentina_vigilancia', 'bronze_dengue_argentina_arquivos') }}
