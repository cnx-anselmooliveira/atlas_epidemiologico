# Spec Delta

## Purpose

Fazer o GitHub reconhecer a licença e a versão publicada do Atlas, para que quem chega ao repositório veja de imediato sob que termos pode usar o código e qual é a versão atual.

## ADDED Requirements

### Requirement: Licença reconhecida pelo GitHub
A branch padrão do repositório SHALL conter o arquivo de licença MIT, para o GitHub identificar a licença do projeto e o badge do README mostrar "MIT".

#### Scenario: Página do repositório
- **WHEN** alguém abre a página do repositório no GitHub
- **THEN** a barra lateral mostra a licença MIT e o badge de licença do README mostra "MIT"

### Requirement: Versão publicada
O projeto SHALL ter uma GitHub Release para cada versão `vX.Y` criada em `main`, com as imagens da versão publicadas. A primeira versão SHALL ser a v1.0.

#### Scenario: Release v1.0
- **WHEN** a tag `v1.0` é criada num commit de `main`
- **THEN** existe a GitHub Release v1.0 com notas, as imagens com a tag `1.0` existem no Docker Hub, e o badge de release do README mostra "v1.0"

#### Scenario: Tag fora de main
- **WHEN** uma tag `v1.1` é criada num commit que não está em `main`
- **THEN** nenhuma release nem imagem `1.1` é publicada
