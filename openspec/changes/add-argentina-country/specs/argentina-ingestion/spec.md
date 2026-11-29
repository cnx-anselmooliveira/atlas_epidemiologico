# Spec Delta

## Purpose

Manter no Atlas uma cópia atualizada dos dados de vigilância de dengue da Argentina publicados pelo Ministério da Saúde (datos.salud.gob.ar), do arquivo publicado até a bronze no BigQuery, sem passos manuais.

## ADDED Requirements

### Requirement: Detecção de arquivos novos na fonte
A ingestão SHALL comparar os arquivos publicados no dataset de vigilância de dengue e Zika da Argentina com os já guardados no landing do ambiente e SHALL baixar só os novos ou alterados. A verificação SHALL acontecer uma vez por execução, sem espera.

#### Scenario: Arquivo novo publicado
- **WHEN** a fonte publica um arquivo que não está no landing
- **THEN** o arquivo é baixado, guardado no landing com a versão de origem, e os anos que ele cobre entram no plano de carga

#### Scenario: Nada mudou
- **WHEN** todos os arquivos da fonte já estão no landing com a mesma versão
- **THEN** a execução termina com sucesso sem baixar nem carregar nada, e a próxima tentativa é a da execução seguinte

### Requirement: Arquivo vigente por ano
Quando mais de um arquivo da fonte cobrir o mesmo ano epidemiológico, a bronze SHALL usar, para aquele ano, só o arquivo publicado por último que o cobre, sem somar arquivos.

#### Scenario: Atualização de um ano já carregado
- **WHEN** a fonte publica uma atualização dos casos de 2024 depois do arquivo original de 2024
- **THEN** a partição de 2024 da bronze é substituída pelos dados da atualização, e o total de 2024 não dobra

### Requirement: Bronze por ano com esquemas variáveis
A bronze SHALL ter uma partição por ano epidemiológico, substituída inteira a cada carga, com nomes de coluna padronizados entre as variantes de esquema da fonte e com a linhagem de cada linha (arquivo de origem e momento da carga).

#### Scenario: Arquivos de épocas diferentes
- **WHEN** são carregados um arquivo antigo (colunas `provincia_id`, `semanas_epidemiologicas`) e um recente (`id_prov_indec_residencia`, `sepi_min`)
- **THEN** as duas partições têm as mesmas colunas padronizadas, e cada linha indica de qual arquivo veio

### Requirement: Validação antes de marcar o ano como carregado
Depois de carregar um ano, a ingestão SHALL conferir as contagens de linhas e de casos contra o arquivo de origem e as colunas obrigatórias. Só com a validação aprovada o ano SHALL ser marcado como carregado; com falha, o ano SHALL voltar ao plano na execução seguinte, e a carga dos outros anos SHALL seguir.

#### Scenario: Contagem divergente
- **WHEN** a soma de casos de 2025 na bronze difere da soma no arquivo de origem
- **THEN** a validação do ano falha com as duas somas no log, 2025 não é marcado como carregado, e os outros anos da execução terminam normalmente
