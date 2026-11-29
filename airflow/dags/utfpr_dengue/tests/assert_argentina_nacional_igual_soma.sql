-- Total da Argentina = soma das jurisdições + província desconhecida, semana a semana, e igual ao
-- total de casos de dengue da silver (nada se perde nem se duplica entre silver e gold).
{{ config(tags=['argentina']) }}

with provincias as (
    select week_start, sum(confirmed_cases) as casos
    from {{ ref('gold_dengue_casos_provincia_semanal_argentina') }}
    group by 1
),

silver as (
    select week_start, sum(cases) as casos
    from {{ ref('silver_dengue_casos_provincia_semana_argentina') }}
    group by 1
)

select n.week_start, n.confirmed_cases, p.casos as provincias, n.unknown_province_cases, s.casos as silver
from {{ ref('gold_dengue_casos_argentina_semanal') }} as n
left join provincias as p using (week_start)
left join silver as s using (week_start)
where n.confirmed_cases != p.casos + n.unknown_province_cases
    or n.confirmed_cases != coalesce(s.casos, 0)
