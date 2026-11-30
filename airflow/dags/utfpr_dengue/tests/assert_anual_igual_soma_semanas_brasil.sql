-- A gold anual por UF é a soma das semanas da gold semanal: mesmos pares UF × ano e mesmos
-- casos prováveis e óbitos. Retorna os pares que divergem (deve voltar vazio).
with semanas as (
    select uf, epi_year, sum(probable_cases) as probable_cases, sum(deaths) as deaths
    from {{ ref('gold_dengue_casos_provaveis_uf_semanal') }}
    group by uf, epi_year
)

select
    coalesce(a.uf, s.uf) as uf,
    coalesce(a.epi_year, s.epi_year) as epi_year,
    a.probable_cases as anual,
    s.probable_cases as semanas
from {{ ref('gold_dengue_casos_uf_anual') }} as a
full outer join semanas as s on s.uf = a.uf and s.epi_year = a.epi_year
where a.uf is null
    or s.uf is null
    or a.probable_cases != s.probable_cases
    or a.deaths != s.deaths
