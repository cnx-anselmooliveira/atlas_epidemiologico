-- Projeção do INDEC completa: as 24 jurisdições em todos os anos, sem repetição de jurisdição e ano.
-- Falha (devolve linhas) para o ano que tiver jurisdição faltando ou repetida.
{{ config(tags=['argentina']) }}

select year, count(*) as linhas, count(distinct uf) as jurisdicoes
from {{ ref('seed_populacao_provincia_argentina') }}
group by year
having count(*) != 24 or count(distinct uf) != 24
