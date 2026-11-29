-- Casos de dengue da Argentina por jurisdição de residência e semana epidemiológica (só eventos de
-- dengue: "Dengue" e "Dengue durante la gestación"; os de Zika ficam de fora). Casos sem
-- província conhecida (código INDEC 99) ficam com uf nula: entram só no total do país.
--
-- week_start é o domingo que inicia a semana epidemiológica (ano, semana) da fonte, pela mesma
-- regra do Brasil (semana 1 = a que contém 4 de janeiro), que é a que a Argentina usa. Ano e
-- semana são recalculados a partir do week_start: uma "semana 53" publicada num ano que só tem 52
-- cai na semana 1 do ano seguinte e é somada a ela, em vez de virar uma linha duplicada.
{{ config(tags=['argentina']) }}

with eventos as (
    select
        b.province_code,
        date_add(
            date_trunc(date(b.notification_year, 1, 4), week(sunday)),
            interval (b.notification_epi_week - 1) * 7 day
        ) as week_start,
        b.case_count,
        lower(b.event_name) like '%gestaci%' as na_gestacao
    from {{ ref('bronze_dengue_argentina') }} as b
    where lower(b.event_name) like '%dengue%'
),

por_semana as (
    select
        province_code,
        week_start,
        sum(case_count) as cases,
        sum(if(na_gestacao, case_count, 0)) as pregnancy_cases
    from eventos
    group by 1, 2
)

select
    p.uf,
    s.province_code as indec_code,
    s.week_start,
    {{ epi_year('s.week_start') }} as epi_year,
    {{ epi_week('s.week_start') }} as epi_week,
    s.cases,
    s.pregnancy_cases
from por_semana as s
left join {{ ref('seed_provincia_argentina') }} as p
    on p.indec_code = s.province_code
