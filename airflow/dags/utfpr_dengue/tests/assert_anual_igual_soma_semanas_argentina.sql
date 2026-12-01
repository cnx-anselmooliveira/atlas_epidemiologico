-- A gold anual por província é a soma das semanas da gold semanal da Argentina: mesmos pares
-- província × ano e mesmos casos confirmados. Retorna os pares que divergem (deve voltar vazio).
{{ config(tags=['argentina']) }}

with semanas as (
    select uf, epi_year, sum(confirmed_cases) as confirmed_cases
    from {{ ref('gold_dengue_casos_provincia_semanal_argentina') }}
    group by uf, epi_year
)

select
    coalesce(a.uf, s.uf) as uf,
    coalesce(a.epi_year, s.epi_year) as epi_year,
    a.confirmed_cases as anual,
    s.confirmed_cases as semanas
from {{ ref('gold_dengue_casos_provincia_anual_argentina') }} as a
full outer join semanas as s on s.uf = a.uf and s.epi_year = a.epi_year
where a.uf is null
    or s.uf is null
    or a.confirmed_cases != s.confirmed_cases
