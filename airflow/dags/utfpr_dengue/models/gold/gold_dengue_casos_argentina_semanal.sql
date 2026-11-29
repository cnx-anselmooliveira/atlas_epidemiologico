-- Total da Argentina por semana epidemiológica: os casos de todas as jurisdições mais os de
-- província desconhecida, com a população do país (soma da projeção das 24 jurisdições) e a
-- incidência por 100 mil habitantes. Mesmo período da gold por jurisdição.
{{ config(materialized='table', tags=['argentina']) }}

with por_provincia as (
    select
        week_start,
        any_value(epi_year) as epi_year,
        any_value(epi_week) as epi_week,
        sum(confirmed_cases) as cases_known_province,
        sum(pregnancy_cases) as pregnancy_known_province,
        sum(population) as population,
        any_value(population_year) as population_year,
        any_value(population_origin) as population_origin
    from {{ ref('gold_dengue_casos_provincia_semanal_argentina') }}
    group by 1
),

desconhecida as (
    select week_start, sum(cases) as cases, sum(pregnancy_cases) as pregnancy_cases
    from {{ ref('silver_dengue_casos_provincia_semana_argentina') }}
    where uf is null
    group by 1
)

select
    p.week_start,
    p.epi_year,
    p.epi_week,
    p.cases_known_province + coalesce(d.cases, 0) as confirmed_cases,
    coalesce(d.cases, 0) as unknown_province_cases,
    p.pregnancy_known_province + coalesce(d.pregnancy_cases, 0) as pregnancy_cases,
    p.population,
    p.population_year,
    p.population_origin,
    (p.cases_known_province + coalesce(d.cases, 0)) / p.population * 100000 as incidence,
    current_timestamp() as gold_generated_at
from por_provincia as p
left join desconhecida as d
    on d.week_start = p.week_start
