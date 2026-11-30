-- Gold anual por UF: casos prováveis e gravidade de cada UF por ano epidemiológico, agregando a
-- gold semanal (mesma definição de caso e mesma semana dos sintomas). Usada pela corrida do
-- ranking e pela letalidade das telas de análise, que não precisam ler as ~37 mil semanas.
-- Grão: UF × ano epidemiológico. O ano em andamento entra com as semanas que já têm dados.

{{ config(materialized='table', cluster_by=['uf']) }}

select
    uf,
    epi_year,
    count(*) as weeks,
    sum(notified_cases) as notified_cases,
    sum(probable_cases) as probable_cases,
    sum(confirmed_cases) as confirmed_cases,
    sum(alarm_cases) as alarm_cases,
    sum(severe_cases) as severe_cases,
    sum(deaths) as deaths,
    -- a população é a do ano epidemiológico, igual em todas as semanas do ano
    any_value(population) as population,
    any_value(population_year) as population_year,
    any_value(population_origin) as population_origin,
    sum(probable_cases) / any_value(population) * 100000 as incidence,
    safe_divide(sum(deaths), sum(probable_cases)) * 100 as case_fatality_pct,
    current_timestamp() as gold_generated_at
from {{ ref('gold_dengue_casos_provaveis_uf_semanal') }}
group by uf, epi_year
