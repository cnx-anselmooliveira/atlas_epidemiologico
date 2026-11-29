-- Gold da Argentina por jurisdição: 24 jurisdições em cada semana, uma linha por jurisdição e semana,
-- e nenhuma semana faltando entre a primeira e a última. Devolve as semanas com problema.
{{ config(tags=['argentina']) }}

with por_semana as (
    select week_start, count(*) as linhas, count(distinct uf) as jurisdicoes
    from {{ ref('gold_dengue_casos_provincia_semanal_argentina') }}
    group by 1
),

esperadas as (
    select week_start
    from (select min(week_start) as inicio, max(week_start) as fim from por_semana),
        unnest(generate_date_array(inicio, fim, interval 7 day)) as week_start
)

select e.week_start, coalesce(p.linhas, 0) as linhas, coalesce(p.jurisdicoes, 0) as jurisdicoes
from esperadas as e
left join por_semana as p using (week_start)
where coalesce(p.linhas, 0) != 24 or coalesce(p.jurisdicoes, 0) != 24
