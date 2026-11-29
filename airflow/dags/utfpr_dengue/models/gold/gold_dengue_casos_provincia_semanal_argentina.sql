-- Gold para o site e os modelos de previsão da Argentina: casos de dengue por jurisdição de
-- residência e semana epidemiológica, no mesmo contrato da gold de UFs do Brasil (coluna `uf`
-- com o código ISO 3166-2:AR sem prefixo, `confirmed_cases` com os casos da fonte argentina).
-- Série regular: 24 jurisdições × todas as semanas entre a primeira e a última com dados, com
-- zero nas semanas sem caso. População da projeção do INDEC do ano epidemiológico (ano fora da
-- projeção usa o mais próximo) e incidência por 100 mil habitantes.
{{ config(materialized='table', cluster_by=['uf'], tags=['argentina']) }}

with contagens as (
    select uf, week_start, sum(cases) as cases, sum(pregnancy_cases) as pregnancy_cases
    from {{ ref('silver_dengue_casos_provincia_semana_argentina') }}
    where uf is not null
    group by 1, 2
),

-- o período vem de todas as semanas com dados (inclusive as de província desconhecida), o mesmo da
-- série nacional
periodo as (
    select min(week_start) as inicio, max(week_start) as fim
    from {{ ref('silver_dengue_casos_provincia_semana_argentina') }}
),

calendario as (
    select p.uf, p.province_name, week_start
    from {{ ref('seed_provincia_argentina') }} as p
    cross join periodo
    cross join unnest(generate_date_array(periodo.inicio, periodo.fim, interval 7 day)) as week_start
),

serie as (
    select
        cal.uf,
        cal.province_name,
        cal.week_start,
        {{ epi_year('cal.week_start') }} as epi_year,
        {{ epi_week('cal.week_start') }} as epi_week,
        coalesce(c.cases, 0) as confirmed_cases,
        coalesce(c.pregnancy_cases, 0) as pregnancy_cases
    from calendario as cal
    left join contagens as c
        on c.uf = cal.uf and c.week_start = cal.week_start
),

anos_pop as (
    select min(year) as primeiro, max(year) as ultimo
    from {{ ref('seed_populacao_provincia_argentina') }}
)

select
    s.*,
    p.population,
    p.year as population_year,
    p.origin as population_origin,
    s.confirmed_cases / p.population * 100000 as incidence,
    current_timestamp() as gold_generated_at
from serie as s
cross join anos_pop
left join {{ ref('seed_populacao_provincia_argentina') }} as p
    on p.uf = s.uf
    and p.year = least(greatest(s.epi_year, anos_pop.primeiro), anos_pop.ultimo)
