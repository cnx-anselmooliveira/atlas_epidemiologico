-- O perfil da Argentina somado em todas as províncias (com a desconhecida) e faixas etárias é igual
-- aos casos confirmados de cada ano na gold nacional. Retorna os anos que divergem (deve voltar vazio).
{{ config(tags=['argentina']) }}

with perfil as (
    select epi_year, sum(confirmed_cases) as confirmed_cases
    from {{ ref('gold_dengue_perfil_casos_argentina') }}
    group by epi_year
),

nacional as (
    select epi_year, sum(confirmed_cases) as confirmed_cases
    from {{ ref('gold_dengue_casos_argentina_semanal') }}
    group by epi_year
)

select
    coalesce(p.epi_year, n.epi_year) as epi_year,
    p.confirmed_cases as perfil,
    n.confirmed_cases as nacional
from perfil as p
full outer join nacional as n on n.epi_year = p.epi_year
where p.epi_year is null
    or n.epi_year is null
    or p.confirmed_cases != n.confirmed_cases
