-- Gold anual por província da Argentina: casos confirmados de cada província por ano
-- epidemiológico, agregando a gold semanal da Argentina. A fonte não publica gravidade nem
-- óbitos, então só há casos confirmados e gestantes. Grão: província × ano epidemiológico.

{{ config(materialized='table', cluster_by=['uf'], tags=['argentina']) }}

select
    uf,
    any_value(province_name) as province_name,
    epi_year,
    count(*) as weeks,
    sum(confirmed_cases) as confirmed_cases,
    sum(pregnancy_cases) as pregnancy_cases,
    any_value(population) as population,
    any_value(population_year) as population_year,
    any_value(population_origin) as population_origin,
    sum(confirmed_cases) / any_value(population) * 100000 as incidence,
    current_timestamp() as gold_generated_at
from {{ ref('gold_dengue_casos_provincia_semanal_argentina') }}
group by uf, epi_year
