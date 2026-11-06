# Desenho — Exclusão de Ofertas (botão de excluir anúncio fechado)

**Status**: Aprovado (decisões do usuário 2026-11-05 em §7)
**Origem**: pedido do usuário 2026-11-05
**Base**: `docs/DESENHO_ABA_OFERTAS.md` (schema vigente), `docs/CONTEXT.md` (glossário)
**Método**: template da skill `planning` (fases, riscos, critérios)

---

## 1. Problema

Ofertas que não existem mais continuam na aba Ofertas — identificáveis pela coluna
"Última vez" anterior a hoje. Porém há anúncios cujo `ultimo_visto` não atualiza
(a fonte não reflete mudanças), mas a oferta **continua ativa**. O usuário quer
marcar manualmente o que fechou.

**Restrição do usuário**: a exclusão **não** pode impedir a reaparição caso o
anúncio volte a aparecer (exclusão temporária, não permanente).

## 2. Decisão de arquitetura (central)

> **Exclusão é um estado do ANÚNCIO, não da Oferta.** A Oferta é fotografia
> temporal imutável (glossário); excluir apagaria história. O Anúncio é a
> identidade estável — o que o usuário percebe como "a oferta que fechou".

Fluxo de reaparição:

```
Anúncio excluído (excluido=1)
    │ scraper encontra o MESMO link normalizado
    ▼
_gravar_oferta(): excluido=0, excluido_em=NULL   ← auto-reaparição
    │
    ▼
Reaparece na tabela como anúncio comum
(DECIDIDO: dispara notificação — pode ter sido um anúncio que saiu do ar
 e o usuário quer saber que voltou; usa o fluxo B-006 padrão)
```

Isso satisfaz a restrição **por construção**: exclusão sobrevive a quantas
verificações forem, e a única coisa que a desfaz é a fonte publicar o link de novo.

## 3. Mudanças de modelo

### Schema (submódulo `Scraper/db.py`) — `SCHEMA_VERSION` 1 → 2

```sql
ALTER TABLE anuncio ADD COLUMN excluido INTEGER NOT NULL DEFAULT 0;
ALTER TABLE anuncio ADD COLUMN excluido_em TEXT;
CREATE INDEX idx_anuncio_excluido ON anuncio(excluido, ultimo_visto DESC);
```

Migração idempotente em `init_db()`: verificar `PRAGMA table_info(anuncio)`
antes de cada ALTER (colunas já existentes não re-adicionam). `schema_info`
registra a versão 2. O `ofertas.db` existente migra automaticamente no boot.

### Glossário (proposta para `CONTEXT.md`)

**Exclusão (Excluded)**: marcação manual do usuário indicando que o Anúncio
foi fechado. Estado mutável: reaparecer na fonte desfaz a exclusão
automaticamente. Diferente de Oferta removida (histórico preservado) e de Vista
(leitura). _Avoid_: deletada, apagada, bloqueada.

## 4. Comportamentos novos (padrão behavior-first do desenho vigente)

| ID | Comportamento | Regra |
|----|---------------|-------|
| **B-012** | Excluir anúncio | `POST /ofertas/{id}/exclusao {"excluido": true}` → `excluido=1, excluido_em=now`. Idempotente. 404 se anúncio não existe. |
| **B-013** | Listagem oculta excluídos | `listar_anuncios()` exclui `excluido=1` por padrão (`WHERE a.excluido = 0`). Parâmetro `excluido=true` lista só os excluídos (para desfazer). |
| **B-014** | Auto-reaparição | Em `_gravar_oferta()`, se o link existir e `excluido=1` → `UPDATE anuncio SET excluido=0, excluido_em=NULL`. Contabiliza em `registrar_verificacao()` como `reaparecidos: N` no resumo e **dispara notificação** (decisão do usuário: quer saber que voltou). |
| **B-015** | Reverter exclusão | Mesmo endpoint com `{"excluido": false}` (a partir do filtro "Excluídos"). |

**Invariante**: exclusão nunca toca em `oferta` nem `verificacao` — só no
`anuncio`. Histórico de preços e deep-links antigos continuam íntegros.

### API (`Scraper/api.py`)

- `POST /ofertas/{anuncio_id}/exclusao` — espelha o contrato de `/favorito`
  (payload `{"excluido": bool}`, 400 se não-boolean, 404 se inexistente)
- `GET /ofertas` ganha query param `excluido: Optional[bool] = None`
  (default None = só ativos; true = só excluídos)
- **Sort**: `excluido_em` entra no whitelist como campo de ordenação opcional
  (ver excluídos mais recentemente excluídos primeiro)

## 5. Frontend (`OffersTable.jsx` + CSS)

1. **Botão de exclusão na linha**: ícone 🗑/✕ na última coluna (ao lado da ★).
   Ação otimista (padrão do favorito): remove a linha da view imediatamente,
   POST em background; erro → toast/estado + rollback do item.
2. **Filtro "Mostrar excluídos"**: toggle/select na barra de filtros (ao lado
   de "Todos os sites"). Ativo → lista só excluídos, com botão "Restaurar"
   (mesmo endpoint, `excluido: false`).
3. **Badge visual**: linha excluída (no modo excluídos) exibida com opacidade
   reduzida + data `excluido_em`.
4. **Contador**: banner "N anúncios excluídos" discreto quando > 0, com link
   para o modo excluídos (descoberta, sem poluir a tela principal).
5. Colunas não mudam — exclusão não é coluna, é estado da linha.

Preservar intactos: debounce da busca, foco do input (padrão loading/refreshing),
banner de novidades (B-010/B-011), sort por header, deep-link `?verificacao=X`.

## 6. Implementação — fases

### Fase 1 — Backend core (mergeável)
1. **`db.py`**: colunas `excluido`/`excluido_em` + migração idempotente +
   `SCHEMA_VERSION=2` + índice. *Risco: Baixo* (ALTER ADD COLUMN é barato).
2. **`offer_store.py`**: B-012/B-013/B-015 (`alternar_exclusao()`,
   filtro `excluido` em `listar_anuncios()`, sort `excluido_em`), B-014
   (`_gravar_oferta` auto-desexclui + `reaparecidos` no resumo). *Risco: Baixo*.
3. **Testes** (`tests/test_offer_store.py`, padrão pytest vigente): excluir
   some da listagem; `excluido=true` só excluídos; reversão retorna à listagem;
   **anúncio excluído que reaparece no scrape volta visível e não-re-excluído**;
   exclusão não altera ofertas nem descobridora; idempotência; 404.

### Fase 2 — API
4. **`api.py`**: endpoint POST exclusão + query param + sort. *Risco: Baixo*
   (espelha favorito, contrato já provado).

### Fase 3 — Frontend (mergeável)
5. **`OffersTable.jsx`**: botão, filtro, badge, contador, estado otimista.
   *Risco: Médio* — interação com loading/refreshing e paginação; mitigar
   mantendo o padrão existente de toggle otimista.
6. **`App.css`**: estilos de linha excluída + botão.

### Fase 4 — Validação
7. `pytest` completo (canônico) + curl ao vivo no container (cenários B-012..B-015).
8. Commit em 2 etapas (submódulo → gitlink → front), padrão vigente.

## 7. Decisões — CONFIRMADAS pelo usuário (2026-11-05)

| # | Questão | Decisão |
|---|---------|---------|
| a | Anúncio favorito pode ser excluído? | **Sim** — exclusão serve para identificar anúncios fechados; favorito permanece gravado e volta se reaparecer |
| b | Reaparição deve notificar? | **Sim** — pode ter sido um anúncio que saiu do ar e o usuário quer saber que voltou (fluxo B-006 padrão) |

## 8. Detecção automática de fechamento — análise e backlog

Pergunta do usuário: *como identificar automaticamente que o anúncio não está
mais disponível, se há anúncios que não atualizam `ultimo_visto` mas estão de pé?*

### Por que ausência na verificação ≠ fechamento (evidência fraca)

Auditoria do fluxo de coleta (`engines/adaptive_scraper.py`, `main.py`):

1. **Página 1 apenas** — `_search_model()` faz UM request por busca, sem
   paginação. Anúncio que caiu para a página 2 (carros mais novos entraram)
   não aparece na verificação mas continua vivo. **Causa mais provável** dos
   `ultimo_visto` desatualizados observados.
2. **Falha silenciosa de site inteiro** — HTTP ≠ 200 / erro de rede →
   `return []`. Uma verificação com anti-bot do OLX deixa TODOS os anúncios
   do site "ausentes" de uma vez, sem nada ter fechado.
3. **Reordenação da fonte** — cobertura da página 1 é instável por natureza.

### Opções avaliadas

| Abordagem | Como | Custo/risco | Veredito |
|-----------|------|-------------|----------|
| A. Sonda direta | GET no link do anúncio; 404/página "removido" = fechado | 1 request por suspeito; anti-bot; padrões de "removido" por site | Confiável, caro |
| B. Suspeito | Não visto em N verificações consecutivas com site OK → marca "provavelmente fechado" | Barato; só sugere, nunca exclui sozinho | Barato, fraco sozinho |
| C. Híbrido | B aponta suspeitos → botão "Verificar links" sonda com A → confirma com 1 clique ou auto-exclui | Custo controlado (só suspeitos) | **Recomendado para fase futura** |

**Decisão**: nenhuma substitui o botão manual (este desenho). Detecção
automática = **backlog** (registrada em `docs/PLANNING.md` §6), abordagem C,
dependente de: (i) contagem confiável de verificações consecutivas com site
OK; (ii) padrões de página "removido" por site; (iii) orçamento de requests
anti-bot.

## 9. Riscos

- **Filtro de sites dropdown** (`listar_sites()`): se todos os anúncios de um
  site forem excluídos, o site some do dropdown — aceitável (dropdown reflete
  o que se vê); reavaliar se incomodar.
- **Sort por `excluido_em` NULL**: nos não-excluídos o valor é NULL — ordenar
  por ele só faz sentido no modo excluídos; restringir o sort ao filtro ativo
  ou ignorar NULL no fim (SQLite faz NULL por último em ASC).
- **Cache do container**: `offer_store.py` é montado por volume mas o uvicorn
  carrega o módulo no boot — restart do container após mudanças no submódulo
  (padrão já conhecido desta sessão).
- **Notificação de reaparição (B-014)**: exige que o resumo de
  `registrar_verificacao` carregue dados suficientes para montar o push
  (título/preço do anúncio reaparecido) — caminho igual ao das novidades.

## 10. Critérios de sucesso

- [ ] Excluir uma linha a remove da listagem (e só dela — histórico íntegro)
- [ ] Modo "Excluídos" lista os removidos com data e botão Restaurar
- [ ] Anúncio excluído que reaparece no scrape volta visível automaticamente,
      **com notificação**
- [ ] pytest verde (canônico, estendido) + curl ao vivo nos cenários
- [ ] `git status` limpo; commits em 2 etapas (submódulo + pai)
