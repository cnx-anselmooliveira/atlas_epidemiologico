-- Gold de perfil dos casos prováveis do Brasil: ano epidemiológico × UF × sexo × faixa etária,
-- com casos prováveis, sinais de alarme, graves e óbitos. Usa as mesmas regras de
-- silver_dengue_casos_uf_semana_brasil (data dos sintomas com a queda para a notificação, UF de
-- residência com a queda para a de notificação, classificação pela macro sinan_classificacao) e o
-- mesmo primeiro ano da gold semanal, para a soma do perfil ser igual aos casos prováveis do ano
-- (teste assert_perfil_igual_casos_provaveis_brasil). Substitui, nas telas, a
-- gold_dengue_brasil_demographics, que conta todas as notificações pelo ano da notificação.

{{ config(materialized='table', cluster_by=['uf']) }}

with casos as (
    select
        notification_date,
        symptom_onset_date,
        coalesce(patient_state_residence, notification_state) as uf,
        patient_sex,
        patient_age_band,
        is_death,
        {{ sinan_classificacao('case_classification') }} as classificacao,
        (
            symptom_onset_date is null
            or symptom_onset_date > notification_date
            or date_diff(notification_date, symptom_onset_date, day) > 60
        ) as fallback_data
    from {{ ref('silver_dengue_cases_brasil') }}
    where notification_date is not null
      and coalesce(patient_state_residence, notification_state) is not null
),

provaveis as (
    select
        uf,
        {{ epi_year(epi_week_start('if(fallback_data, notification_date, symptom_onset_date)')) }} as epi_year,
        case upper(trim(patient_sex)) when 'M' then 'M' when 'F' then 'F' else 'I' end as sex,
        coalesce(patient_age_band, 'ignorada') as age_band,
        classificacao,
        is_death
    from casos
    where classificacao != 'descartado'
)

select
    epi_year,
    uf,
    sex,
    age_band,
    count(*) as probable_cases,
    countif(classificacao in ('sinais_alarme', 'confirmado_complicado')) as alarm_cases,
    countif(classificacao = 'confirmado_grave') as severe_cases,
    countif(is_death) as deaths,
    current_timestamp() as gold_generated_at
from provaveis
where epi_year >= {{ var('gold_first_epi_year', 2000) }}
group by epi_year, uf, sex, age_band
