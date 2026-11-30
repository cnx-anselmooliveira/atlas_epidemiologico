-- O perfil do Brasil somado em todas as UFs, sexos e faixas etárias é igual aos casos prováveis
-- (e aos óbitos) de cada ano na gold semanal. Retorna os anos que divergem (deve voltar vazio).
with perfil as (
    select epi_year, sum(probable_cases) as probable_cases, sum(deaths) as deaths
    from {{ ref('gold_dengue_perfil_casos_brasil') }}
    group by epi_year
),

semanal as (
    select epi_year, sum(probable_cases) as probable_cases, sum(deaths) as deaths
    from {{ ref('gold_dengue_casos_provaveis_uf_semanal') }}
    group by epi_year
)

select
    coalesce(p.epi_year, s.epi_year) as epi_year,
    p.probable_cases as perfil,
    s.probable_cases as semanal,
    p.deaths as perfil_obitos,
    s.deaths as semanal_obitos
from perfil as p
full outer join semanal as s on s.epi_year = p.epi_year
where p.epi_year is null
    or s.epi_year is null
    or p.probable_cases != s.probable_cases
    or p.deaths != s.deaths
