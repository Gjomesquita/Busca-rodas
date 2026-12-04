<!--
PADRÃO DE PR DO PROJETO

Título: [MAJOR], [MINOR] ou [PATCH] + resumo curto das principais mudanças.
  Ex.: [MINOR] Dedup de oferta (schema v5), Mercado Livre com sessão logada e agenda humanizada

Apague estes comentários e as seções que não se aplicam. Em PR pequeno, basta o parecer,
o resumo e os testes.
-->

## Parecer de versão: <!-- MAJOR | MINOR | PATCH -->

<!--
Justifique em poucas linhas, seguindo o SemVer:
- MAJOR: quebra compatibilidade. API removida, renomeada ou alterada de forma incompatível,
  migração sem volta, mudança de contrato ou formato que exige ação de quem consome.
- MINOR: funcionalidade nova e compatível. Endpoints ou campos novos, comportamento novo
  opcional ou com padrão seguro.
- PATCH: só correção, refactor, docs ou infra, sem mudar o contrato.

Mudança de comportamento padrão que pede atenção no deploy vai em "Impacto no deploy",
mesmo quando o parecer é MINOR. Se o repositório ainda não tem tag, diga a referência
(ex.: "relativo à main atual, <sha>").
-->

## Resumo

<!-- Um parágrafo: as frentes principais do PR e o tamanho (commits, arquivos). -->

## Grandes mudanças

<!--
Uma subseção por mudança grande, na ordem de importância. Foque no que muda o comportamento
do sistema e no porquê, não na lista de arquivos.
-->

### 1. <!-- tema -->

- 

## Outras mudanças

<!-- Manutenção, docs, infra, correções menores. -->

- 

## Impacto no deploy

<!--
Migração de banco, variáveis de ambiente novas ou com padrão alterado, ação manual,
mudança de infra e como fazer rollback. Escreva "Nenhum" se não houver.
-->

## Testes

<!-- O que roda (com contagens), o que foi testado em ambiente real e o que ficou sem teste. -->

## Commits

<!-- Agrupados por tema, com o hash curto e o título de cada um. -->

## Riscos e pontos em aberto

<!-- O que ficou de fora de propósito, limitações conhecidas e o que acompanhar depois do deploy. -->
