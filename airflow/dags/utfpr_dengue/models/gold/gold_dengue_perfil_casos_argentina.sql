-- Gold de perfil dos casos confirmados de dengue da Argentina: ano epidemiológico × província ×
-- faixa etária da fonte (SNVS). A fonte não publica sexo: `sex` fica nulo. Usa o mesmo filtro de
-- evento (só dengue, com a gestação) e a mesma semana da silver_dengue_casos_provincia_semana_argentina,
-- então a soma de um ano é igual aos casos confirmados do ano na gold nacional. Casos sem província
-- (código INDEC 99) ficam com uf nula.

{{ config(materialized='table', tags=['argentina']) }}

with eventos as (
    select
        b.province_code,
        date_add(
            date_trunc(date(b.notification_year, 1, 4), week(sunday)),
            interval (b.notification_epi_week - 1) * 7 day
        ) as week_start,
        coalesce(nullif(trim(b.age_group_code), ''), '99') as age_group_code,
        coalesce(nullif(trim(b.age_group_desc), ''), 'Sin especificar') as age_band,
        b.case_count
    from {{ ref('bronze_dengue_argentina') }} as b
    where lower(b.event_name) like '%dengue%'
)

select
    {{ epi_year('e.week_start') }} as epi_year,
    p.uf,
    cast(null as string) as sex,
    e.age_group_code,
    -- a descrição pode variar de grafia entre arquivos: uma por código
    any_value(e.age_band) as age_band,
    sum(e.case_count) as confirmed_cases,
    current_timestamp() as gold_generated_at
from eventos as e
left join {{ ref('seed_provincia_argentina') }} as p
    on p.indec_code = e.province_code
group by 1, 2, 4
