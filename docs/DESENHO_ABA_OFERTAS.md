# Desenho de Implementação — Aba "Ofertas" (histórico persistente)

> Documento de design gerado pela sessão de grill (2026-10-21), seguindo o formato behavior-first.
> Fontes: decisões do grill (Rodada 1 + Rodada 2), `docs/CONTEXT.md` (glossário), `Scraper/main.py`,
> `Scraper/api.py`, `Scraper/difference_detector.py`, `web-interface/src/App.jsx`.
> Complexidade: **G-design** (persistência nova + schema de dados + ≥5 arquivos + API pública nova) → requer aprovação humana antes de implementar.

---

## 1. Contexto e fontes

**Problema**: hoje o sistema só retém o último scrape (`resultados.json` sobrescrito a cada execução)
e o `scrape_history.json` guarda apenas hashes. Não há histórico navegável, favoritos, nem deep-link
da notificação para a oferta específica.

**Objetivo**: nova aba "Ofertas" com tabela de todos os anúncios já vistos, persistida em SQLite,
com filtros/ordenação/paginação, favoritos por anúncio, e deep-link da notificação Web Push
mostrando as ofertas da verificação que a gerou.

**Fontes de decisão**:

| Decisão | Valor | Origem |
|---|---|---|
| Storage | SQLite (arquivo único, stdlib) | Q1/Q5 R1 |
| Favorito | Sobre o **Anúncio** (link estável), estrela na linha, vira filtro/ordenação | Q2 R1 + Q3 R2 |
| Anúncio fora do ar | Permanece listado com "última vez visto" | Q2 R1 |
| Retenção | Total (sem poda) | Q3 R1 |
| 1ª verificação | Só povoa a base, nada notificado como novo | Q4 R1 |
| Detecção de novidade | **Atribuída na gravação** (oferta carrega id da verificação que a descobriu) | Q5 R1 |
| Mudança de preço | **Mesmo Anúncio** (hash de identidade = link, não inclui preço) | Q1 R1 + glossário |
| Nome da aba | "Ofertas" | Q6 R1 |
| Colunas | título (clicável), preço, site, localização (UF), 1ª vez visto, último visto, ★ | Q1 R2 |
| Filtros | Próprios da aba (não herda da aba Buscar) | Q4 R2 |
| Paginação | Por páginas (número de página) | Q5 R2 |
| Deep-link | `?verificacao=X` → mostra as ofertas encontradas naquela verificação **e as marca como Vista** | Q3 R1 + Q6 R2 + Vista |
| Vista | Conceito de leitura por verificação; deep-link marca ao abrir; só novidades não vistas reaparecem | decisão do usuário 2026-10-21 |
| Clique na linha | Abre o anúncio no site de origem | Q2 R2 |

---

## 2. Modelo de dados (SQLite)

Arquivo: `Scraper/data/ofertas.db` (volume Docker já monta `./Scraper:/app`).

```sql
-- Uma linha por execução do scraper (manual ou cron)
CREATE TABLE verificacao (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    iniciada_em TEXT NOT NULL,             -- ISO 8601 com timezone local
    origem      TEXT NOT NULL DEFAULT 'manual',  -- 'manual' | 'cron'
    total_ofertas INTEGER NOT NULL DEFAULT 0,
    vista       INTEGER NOT NULL DEFAULT 0, -- novidades marcadas como lidas pelo usuario (conceito Vista)
    vista_em    TEXT                        -- quando marcou; deep-link so reabre verificacoes nao vistas
);

-- Um anúncio = identidade estável (link). Histórico de preços vive nas ofertas.
CREATE TABLE anuncio (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    link          TEXT NOT NULL UNIQUE,
    titulo        TEXT NOT NULL,
    site          TEXT NOT NULL,
    imagem        TEXT,
    favorito      INTEGER NOT NULL DEFAULT 0,   -- 0/1
    favorito_em   TEXT,                          -- ISO 8601 (para ordenar favoritos)
    primeira_vez  TEXT NOT NULL,                 -- ISO 8601 da 1ª verificação que o viu
    ultimo_visto  TEXT NOT NULL                  -- atualizado a cada verificação que o encontrar
);

CREATE TABLE oferta (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    anuncio_id     INTEGER NOT NULL REFERENCES anuncio(id),
    verificacao_id INTEGER NOT NULL REFERENCES verificacao(id),
    preco          REAL,
    localizacao    TEXT,          -- texto bruto da fonte
    uf             TEXT,          -- normalizado (ver backlog PLANNING.md §6)
    detalhes       TEXT,          -- JSON string (km, cor, etc.)
    data_leilao    TEXT,
    descobridora   INTEGER NOT NULL DEFAULT 0,  -- 1 se esta verificação descobriu o anúncio
    capturada_em   TEXT NOT NULL,
    UNIQUE (anuncio_id, verificacao_id)         -- mesma verificação não duplica oferta
);

CREATE INDEX idx_oferta_verificacao ON oferta(verificacao_id, descobridora);
CREATE INDEX idx_oferta_capturada  ON oferta(capturada_em DESC);
CREATE INDEX idx_anuncio_favorito  ON anuncio(favorito, ultimo_visto DESC);
```

**Invariantes**:
- Um anúncio novo → sua primeira oferta tem `descobridora = 1` (é a "novidade" daquela verificação).
- Ofertas seguintes do mesmo anúncio têm `descobridora = 0` (mudança de preço gera nova oferta do mesmo anúncio, **não** nova novidade).
- `ultimo_visto` do anúncio = `MAX(capturada_em)` das suas ofertas.
- Deleção de verificação nunca remove ofertas (retenção total).
- `vista` é estado de leitura do usuário (mutável); `descobridora` é histórico imutável. Marcar Vista nunca altera `descobridora` nem apaga dados.

---

## 3. Comportamentos

| ID | Entrada/trigger | Resultado observável | Erros/limites | Requisito |
|---|---|---|---|---|
| B-001 | Verificação termina (cron ou manual `POST /scrape`) | 1 linha em `verificacao`; cada oferta vira/Atualiza linha em `anuncio`+`oferta`; `descobridora=1` só na 1ª oferta de anúncio novo | Falha de DB não derruba a verificação (log + status) | Q5 R1 |
| B-002 | Verificação é a primeira do banco | Popula base inteira; **nenhuma** notificação enviada | — | Q4 R1 |
| B-003 | GET `/ofertas?page=1&size=50&sort=ultimo_visto&dir=desc&favorito=...&site=...&uf=...&q=...` | Página de anúncios com preço atual (= oferta mais recente), 1ª/última vez visto, favorito | 400 em `sort`/`dir` inválidos | Q1/Q4/Q5 R2 |
| B-004 | POST `/ofertas/{id}/favorito` `{favorito: true\|false}` | Toggle persistido; ordenação/filtro "favoritos" reflete | 404 se id inexistente | Q3 R2 |
| B-005 | GET `/ofertas/verificacoes/{id}` | Lista de ofertas com `descobridora=1` daquela verificação (para deep-link) | 404 se id inexistente | Q6 R2 |
| B-006 | Usuário clica notificação push | Browser abre `?tab=ofertas&verificacao=X`; aba carrega filtrada nas novidades da verificação X, com botão "limpar filtro"; **e marca a verificação X como Vista** (B-009, fire-and-forget) | Marcar Vista tolerante a falha: se POST falhar, filtro segue funcionando; verificação volta a aparecer em novidades não vistas | Q3 R1 + Vista |
| B-007 | Front monta aba Ofertas | Tabela paginada; estrela clicável inline; clique na linha abre link externo | — | Q1/Q2 R2 |
| B-008 | `GET /stats/differences` | Comportamento atual preservado (leitura pura), mas agora lê do SQLite sem consumir detecção | — | retrocompat |
| B-009 | POST `/verificacoes/{id}/vista` `{vista: true}` | Marca a verificação como Vista (lida pelo usuário); idempotente; atualiza `vista_em`; não altera `descobridora` nem apaga dados | 404 se id inexistente | conceito Vista |
| B-010 | GET `/ofertas/novidades` | Novidades **não vistas**: ofertas `descobridora=1` de verificações com `vista=0` (para "abri o app sem notificação") | paginação igual B-003 | conceito Vista |
| B-011 | Usuário acessa a aba Ofertas (montagem do componente, com ou sem deep-link) | **Todas** as verificações com novidades não vistas são marcadas como Vista (B-009 em lote, fire-and-forget); a listagem já renderiza com o estado atualizado | Marcação acontece DEPOIS da primeira carga de dados (não atrasa a renderização); se falhar, novidades reaparecem na próxima visita | decisão do usuário 2026-10-21 |

**Requisito cruzado**: a coluna `uf` (B-003 filtro de localização) depende da normalização — registrada
como backlog em `PLANNING.md §6`. Para o MVP da aba, `uf` pode ficar nula e o filtro de localização
usa o texto bruto; normalização é follow-up.

---

## 4. Árvore de arquivos

```
Scraper/
├── db.py                      [novo]  — conexão SQLite + criação de schema + migrations simples
├── offer_store.py             [novo]  — gravação de verificação/ofertas, queries paginadas, favoritos (B-001..B-003, B-005)
├── api.py                     [alterar] — endpoints /ofertas*, integração com _run_scrape_job (B-003..B-005, B-008)
├── main.py                    [alterar] — save_results mantém JSON p/ retrocompat; offer_store.grava_verificacao() junto (B-001)
├── notification_service.py    [alterar] — payload do push inclui verificacao_id (B-006)
└── data/
    └── ofertas.db             [novo, runtime] — no .gitignore

web-interface/src/
├── App.jsx                    [alterar] — 4ª aba "📋 Ofertas"; lê ?tab=ofertas&verificacao=X na carga
├── components/
│   └── OffersTable.jsx        [novo]  — tabela com colunas fixas, estrela, paginação, botão "limpar filtro" (B-007)
├── services/
│   └── offersService.js       [novo]  — fetch paginado, toggle favorito, deep-link (B-003, B-004, B-006)
└── App.css                    [alterar] — estilos da tabela

web-interface/public/sw.js     [alterar] — notificationclick abre ?tab=ofertas&verificacao=X (B-006)
```

---

## 5. Componentes e contratos

### `offer_store.py` (backend)

```
Componente: OfferStore
Responsabilidade: persistir verificações/ofertas/anúncios em SQLite e expor queries paginadas
Arquivo: Scraper/offer_store.py
Colaboradores: db.py (conexão), difference_detector (reaproveita? ver Riscos)
Interface:
  registrar_verificacao(ofertas: list[dict], origem: str) -> dict
      # retorna {"verificacao_id": int, "novidades": [...], "primeira_execucao": bool}
  listar_anuncios(page, size, sort, dir, filtros) -> {items, total, page, pages}
  alternar_favorito(anuncio_id: int, favorito: bool) -> bool
  ofertas_da_verificacao(verificacao_id: int) -> list[dict]
  marcar_vista(verificacao_id: int, vista: bool = True) -> bool
  marcar_todas_vistas() -> int   # B-011: marca todas as nao-vistas de uma vez; retorna quantas
  novidades_nao_vistas(page, size) -> {items, total}
Invariantes:
  - identidade do anúncio = link (normalizado: strip, sem query tracking se trivial)
  - nunca apagar dados (retenção total)
Comportamentos: B-001, B-002, B-003, B-004, B-005
```

### `db.py` (backend)

```
Componente: conexão e schema
Responsabilidade: abrir conexão (check_same_thread=False + lock), criar schema na 1ª execução
Arquivo: Scraper/db.py
Decisão: WAL mode para leitura concorrente com a API; caminho configurável via env SQLITE_PATH
```

### `api.py` (endpoints novos)

```
GET  /ofertas                     → B-003 (query params: page, size, sort, dir, favorito, site, uf, q)
POST /ofertas/{id}/favorito       → B-004
GET  /verificacoes/{id}/novidades → B-005
GET  /verificacoes                → lista de verificações (para auditoria/debug do deep-link)
POST /verificacoes/{id}/vista     → B-009 (marca Vista, idempotente)
POST /verificacoes/vista-todas    → B-011 (marca todas as não-vistas; chamado ao montar a aba)
```

### `OffersTable.jsx` (frontend)

```
Componente: OffersTable
Responsabilidade: renderizar tabela paginada de anúncios com estrela de favorito e filtro por verificação
Props: nenhuma (busca via offersService, state interno para página/filtros)
Colaboradores: offersService.js
Comportamentos: B-006 (botão limpar filtro), B-007, B-011 (marca Vista ao montar a aba)
```

### `sw.js` (deep-link)

```
Mudança: notificationclick usa event.notification.data.url quando existir; a página aberta, ao detectar `verificacao=X` na URL, dispara POST /verificacoes/X/vista (fire-and-forget)
  → notificações de novas ofertas apontam para /?tab=ofertas&verificacao=<id>
  → notificações sem data.url continuam abrindo "/" (retrocompat)
```

---

## 6. Test design

| Teste | Nível | Given/When/Then | Comportamento |
|---|---|---|---|
| test_primeira_verificacao_povoa_sem_novidade | unit | banco vazio / registrar 5 ofertas / 5 anúncios criados, novidades=[], primeira_execucao=True | B-002 |
| test_segunda_verificacao_marca_descobridora | unit | banco com 5 anúncios / registrar 5 antigas + 2 novas / 2 ofertas com descobridora=1, verificacao_id correto | B-001 |
| test_preco_mudado_nao_cria_novidade | unit | anúncio X visto em v1 com preço P / v2 traz X com preço P' / nova oferta de X com descobridora=0; anuncio_id igual | B-001 |
| test_dedup_link_ignora_query_tracking | unit | mesmo link com `?utm_source=x` / 1 anúncio só | B-001 |
| test_listagem_paginada_ordenada | unit | 120 anúncios / page=2 size=50 sort=preco dir=asc / 20 itens, offset correto | B-003 |
| test_filtro_favorito | unit | 3 favoritos de 100 / favorito=true / só 3 | B-003 |
| test_toggle_favorito_persiste | unit | POST favorito=true / reload do store / favorito ainda true | B-004 |
| test_ofertas_da_verificacao | unit | v42 com 2 descobridoras / endpoint / só as 2, com dados do anúncio | B-005 |
| test_marcar_vista_idempotente | unit | POST vista=true 2x / vista=1, vista_em atualizado uma vez; descobridora inalterada | B-009 |
| test_marcar_todas_vistas | unit | v41 e v42 nao-vistas / POST vista-todas / ambas vista=1; GET novidades retorna vazio | B-011 |
| test_novidades_nao_vistas_exclui_vistas | unit | v41 vista, v42 com 2 novidades / GET /ofertas/novidades / só as da v42 | B-010 |
| test_api_contratos | integration | FastAPI TestClient nos 4 endpoints / status + shape | B-003..B-005 |
| e2e: fluxo notificação → deep-link | E2E (manual/scripted) | push disparado / clique abre ?tab=ofertas&verificacao=X / tabela filtrada + limpar filtro | B-006 |

**Nota**: projeto não tem suíte de testes ainda — infra de testes (pytest no submódulo Scraper) é
parte do escopo deste desenho. Testes vivem em `Scraper/tests/`.

---

## 7. Sequenciamento (TDD)

```
S1. db.py + schema + teste de conexão/criação        → pytest → Green
S2. offer_store.registrar_verificacao (B-001, B-002) → Red → Green
S3. dedup por link + preco_mudado (testes acima)     → Red → Green
S4. listar_anuncios paginado + filtros (B-003)       → Red → Green
S5. alternar_favorito (B-004)                        → Red → Green
S6. ofertas_da_verificacao (B-005)                   → Red → Green
S7. api.py: endpoints (incl. vista/vista-todas) + integração _run_scrape_job → TestClient → Green
S8. main.py chama offer_store (dup-write JSON+SQLite temporário) → smoke manual via POST /scrape
S9. front: offersService + OffersTable + 4ª aba      → build + smoke visual
S10. sw.js deep-link + payload com verificacao_id    → teste de push real
S-final. regressão: POST /scrape, /results, /notifications/* seguem funcionando; lint/build
```

S2-S6 podem ser paralelizados entre si depois que S1 estiver verde. S9 e S10 podem ser paralelos
depois de S7. Nunca dois agentes escrevendo no mesmo arquivo simultaneamente.

---

## 8. Operabilidade

- **Rollout**: dup-write (JSON + SQLite) em S8 para retrocompatibilidade; `/results` continua servindo JSON até validação.
- **Rollback**: aba pode ser escondida (feature flag trivial: não registrar a 4ª aba); SQLite fica órfão mas inofensivo.
- **Observabilidade**: log de `verificacao_id` e contagem de novidades a cada run; endpoint `/verificacoes` para auditoria.
- **Poda**: não aplicável (decisão de retenção total).

---

## 9. Riscos e decisões abertas

1. **Localização suja sem UF** — filtro de localização MVP usa texto bruto; normalização é backlog (`PLANNING.md §6`). ⚠️ Decisão visível ao usuário: filtros de UF só fazem sentido pós-normalização.
2. **`difference_detector.py` vs OfferStore** — o detector atual (hash com preço) entra em conflito com a regra nova (preço ≠ novidade). Proposta: OfferStore **assume** a detecção (`descobridora`), detector fica só p/ stats de execução. Migração do `scrape_history.json`: seed inicial opcional (timestamps preservados; hashes descartáveis). ← decisão que precisa de ok no G-design.
3. **Links com query de tracking** — dedup precisa normalizar (ex.: OLX usa id no path; ML idem). Estratégia: strip de query params conhecidos de tracking (`utm_*`, `fbclid`); risco baixo.
4. **Concorrência** — cron e POST /scrape podem sobrepor; APScheduler já skipa (`is_scraping`), e SQLite WAL + transação única por verificação cobre o resto.
5. **Tamanho do payload do push** — hoje manda até 5 ofertas no `data`; com `verificacao_id` o payload pode ficar só com o id + contagem (front busca o resto via deep-link). Recomendado simplificar.

---

## 10. Veredito

**Aguardando G-design** — desenho completo (incluindo conceito **Vista**: deep-link marca verificação como lida, B-009/B-010), sem bloqueios; aguarda aprovação humana nos pontos:
(a) aceitar migração OfferStore assume detecção (Risco 2);
(b) aceitar UF nulo no MVP com normalização como backlog (Risco 1);
(c) aprovar schema e sequenciamento.

Após aprovação → `implementation-plan-execution` (S1..S-final).
