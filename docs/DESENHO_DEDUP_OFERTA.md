# Desenho — Deduplicação de Oferta (schema v5): presença por Monitoramento + estados de oferta

**Status**: Implementado (lotes 0–7, 2026-11-30; revisão e ajustes em 2026-12-03, §15) e validado localmente; falta acompanhar uma semana em produção (`docs/PLANNING.md` §8). Decisões D1–D8 do usuário, 2026-11-30. Substitui a proposta
anterior ("v4 com `observado_ate`"), escrita antes dos Monitoramentos múltiplos.
**Base**: `docs/DESENHO_ABA_OFERTAS.md` (B-001..B-011), `docs/DESENHO_EXCLUSAO_OFERTAS.md`
(B-012..B-015), `docs/DESENHO_MONITORAMENTOS.md` (B-016..B-027), `docs/CONTEXT.md`.
**Código de referência**: `Scraper/` no `main` atual (`SCHEMA_VERSION = 4`). As
referências `arquivo:linha` abaixo apontam para essa versão.

---

## 1. Problema

`OfferStore._gravar_oferta` insere uma linha em `oferta` para **cada anúncio em cada
verificação**, mesmo quando nada mudou (`Scraper/offer_store.py:237-249`). A tabela
cresce de forma linear em verificações × anúncios × Monitoramentos.

### 1.1 Medição (cópia do banco, somente leitura, 2026-11-30)

Medido numa cópia de `Scraper/data/ofertas.db` feita com a API de backup do SQLite
(o arquivo original não foi aberto para escrita). Esse banco ainda está no schema **v3**:
o serviço não passou por um boot com o código v4. No próximo boot ele é arquivado
(`ofertas-v2.db`) e o banco v4 nasce vazio (Q10).

| Métrica | Valor |
|---|---|
| Período | 2026-10-29 → 2026-11-28 (311 verificações: 306 agendadas, 5 manuais) |
| Anúncios / ofertas | 594 / 45.730 |
| Tamanho do arquivo | 13,1 MB; `oferta` = 6,3 MB + índices de `oferta` = 6,4 MB (**97%** do arquivo) |
| Ofertas por verificação | 145 em média; ~3,3 mil linhas por dia nos dias com execução contínua |
| Estados distintos (comparação campo a campo) | 1.426 em 45.133 linhas com verificação → **96,8% redundantes** |
| Origem das 833 trocas de estado | 789 só localização · 30 só preço · 10 preço + localização · 3 localização + detalhes · 2 só detalhes |
| Estados após limpar a localização da OLX (§5.2) | ~638 → **~98,6% redundantes** |
| Mudanças de preço | 14 quedas e 26 altas em 30 dias |
| `uf` / `data_leilao` | sempre `NULL` hoje |
| `COUNT` da listagem (`listar_anuncios`) | 6,4 ms |

Achado da medição: 95% das trocas de estado são ruído. A OLX grava a data relativa
do anúncio colada na localização (`"Bauru, Jardim Terra BrancaHoje, 12:18"` →
`"...Ontem, 12:18"` → `"...12 de nov, 12:18"`), porque o seletor de localização pega o
bloco inteiro (`Scraper/config/site_patterns.json:10`). Esse texto também aparece
errado na coluna Localização e atrapalha o filtro. Sem essa limpeza, a deduplicação
criaria cerca de 2,5 estados falsos por anúncio da OLX.

Também foram encontradas 597 ofertas órfãs (verificações 4, 5 e 6 apagadas). Isso não
afeta este desenho, porque esse banco será arquivado. O backfill da v5 usa `JOIN` e
ignora órfãs de qualquer forma.

### 1.2 Custo atual e projeção

O banco v4 nasce vazio e cresce cerca de 3,3 mil linhas (~0,9 MB) por dia **por
Monitoramento** ativo de 30 min. Com a deduplicação, cada verificação grava só as
entradas novas (novidades) e as mudanças reais de estado, algo como 2 linhas por dia,
e faz `UPDATE` de datas nas linhas existentes. O tamanho deixa de crescer com o número
de verificações.

## 2. Revisão da proposta anterior (achados confirmados no código)

| # | Achado | Veredito | Evidência |
|---|---|---|---|
| A1 | A oferta é o elo anúncio ↔ Monitoramento (`oferta → verificacao → monitoramento`). Sem uma linha por verificação, quebram: novidade por Monitoramento, projeção da lista, contagens do painel. Q8a (mesmo anúncio novidade em dois Monitoramentos) fica impossível | **Confirmado** | `ja_visto_aqui` em `offer_store.py:186-193`; projeção `EXISTS` em `offer_store.py:363-371`; `n_ofertas`/`n_novidades` em `offer_store.py:1028-1037`; a proposta anterior mantinha `descobridora=1` só para anúncio "nunca visto" (global) |
| A1b | Banner, deep-link e badge dependem de linhas `descobridora=1` | **Confirmado; não quebram** se a linha de entrada continuar sendo gravada (§4) | `ofertas_da_verificacao` `offer_store.py:551-566`; `marcar_todas_vistas` `:624-631`; `novidades_nao_vistas` `:660-686`; `listar_verificacoes` `:708-709` |
| A2 | Subir `SCHEMA_VERSION` para 5 apaga o banco na prática | **Confirmado** | `_e_db_legada` considera legado qualquer versão `< SCHEMA_VERSION` (`db.py:220`) e `init_db` arquiva e recria vazio (`db.py:154-156`) |
| A2b | As migrações `_migrar_v2/v3/v4` carimbam `SCHEMA_VERSION`, não a própria versão | **Confirmado** | `db.py:320-323`, `db.py:336-339`, `db.py:352-355`. Com `SCHEMA_VERSION = 5`, `_migrar_v2` grava 5 antes de `_migrar_v5` rodar, e um teste `version < 5` dentro dela nunca dispararia |
| A2c | O sufixo do arquivo morto é fixo em `-v2` | **Achado novo** | `db.py:223-226`. Só faz sentido para bancos anteriores à v4 |
| A3 | Deletar um Monitoramento apagaria estados usados por outro | **Confirmado para a proposta anterior** | `deletar_monitoramento` apaga `oferta` das verificações do dono (`offer_store.py:974-978`). Se as linhas de estado fossem `oferta`, o estado corrente compartilhado sumiria |
| M1 | `observado_ate` guardava "quando o próximo estado começou", não "última vez visto" | **Confirmado** | Proposta anterior §3.1–3.2. Para responder "até X estava em A" é preciso a última observação; aqui são duas colunas (`visto_ate`, `substituido_em`) |
| M2 | Comparação sem normalização | **Confirmado** | `detalhes` gravado com `json.dumps` sem `sort_keys` (`offer_store.py:245`); `None` vs `''` sem tratamento; preço `float` (`offer_store.py:159-164`). E o ruído da localização da OLX (§1.1) |
| M3 | Concorrência: dois estados correntes | **Parcialmente confirmado (risco menor que o apontado)** | Dentro do processo, `registrar_verificacao` é serializado por `_lock` (`offer_store.py:81`). O serviço roda num único `uvicorn` (`docker-compose.yml`). Entre processos (CLI `main.py:42`), o `INSERT` da verificação (`offer_store.py:86-90`) já abre a transação de escrita antes das leituras de estado. Mesmo assim, nada no schema impede dois correntes, e o início implícito de transação do `sqlite3` muda entre versões do Python (3.9 no Docker, 3.11 local). Tratado em §8 |
| M4 | A flag de rollback misturava semânticas (linhas por verificação e linhas de estado na mesma tabela) | **Confirmado**; superado pela D6 (sem flag) e por tabelas separadas (§12) | Proposta anterior §5 |
| T1 | Numeração v3 → v4 | **Errada**: v3 é o índice de preço atual e v4 os Monitoramentos; a mudança é **v5** | `db.py:11-15`, `db.py:120` |
| T2 | Volume (41.265 linhas, "~500 estados") | **Desatualizado**: 45.730 linhas e 1.426 estados brutos (~638 após a limpeza da localização) | §1.1 |
| T3 | `novidades_da_verificacao` / `listar_excluidos` | `novidades_da_verificacao` existe só como handler HTTP (`api.py:322`), que chama `ofertas_da_verificacao`. `listar_excluidos` não existe; o equivalente é `listar_anuncios(excluido=True)` + `contar_excluidos` (`offer_store.py:537`) | — |
| T4 | Deep-link `?verificacao_id=` | **Errado**: o push usa `/?tab=monitoramentos&monitoramento=ID[&excluidos=1]` (`notification_service.py:151-157`, `web-interface/src/App.jsx:14`); o legado é `?tab=ofertas&verificacao=X` | — |
| T5 | "Novidade passa a ser anúncio novo **ou estado novo**" | **Errado** em relação ao comportamento atual: só anúncio novo no Monitoramento e reaparição notificam (`offer_store.py:251-260`, `scheduler.py:266-288`). A queda de preço entra neste desenho como comportamento **novo e separado** (D3, B-029) | — |

## 3. Decisões do usuário (2026-11-30)

| # | Questão | Decisão |
|---|---|---|
| D1 | Fazer agora ou adiar? | **Desenho e código agora** (lotes do §14) |
| D2 | Modelo | **Presença por Monitoramento** (`anuncio_monitoramento`) + **estados globais por anúncio** (`oferta_estado`); `oferta` mantém só a linha de entrada (descobridora) |
| D3 | Mudança de estado notifica? | **Queda de preço notifica** (B-029); demais mudanças não |
| D4 | Backfill do histórico | **Não**. A migração semeia só a presença e o estado **corrente**; linhas antigas de `oferta` ficam como estão |
| D5 | Estados ao deletar Monitoramento | **Manter** (globais, como o próprio anúncio) |
| D6 | Flag `DEDUP_OFERTA` | **Sem flag**: a deduplicação entra ligada; o rollback é feito pelo backup pré-v5 e pela compatibilidade do código v4 (§12) |
| D7 | Localização da OLX com data colada | **Limpar na gravação** (lote 0, independente) |
| D8 | Regra da queda | **Qualquer queda**, push **separado** por Monitoramento com notificação ligada |

## 4. Modelo de dados — `SCHEMA_VERSION` 4 → 5

```sql
-- Presença: o anúncio já apareceu nas verificações DESTE Monitoramento.
-- Substitui o "existe oferta numa verificação do dono" (projeção, novidade, contagem).
CREATE TABLE IF NOT EXISTS anuncio_monitoramento (
    monitoramento_id INTEGER NOT NULL REFERENCES monitoramento(id) ON DELETE CASCADE,
    anuncio_id       INTEGER NOT NULL REFERENCES anuncio(id)       ON DELETE CASCADE,
    primeira_vez     TEXT NOT NULL,   -- 1ª verificação deste Monitoramento que viu o anúncio
    ultima_vez       TEXT NOT NULL,   -- última verificação deste Monitoramento que viu o anúncio
    ultimo_preco     REAL,            -- último preço não nulo visto POR ESTE Monitoramento (base do B-029)
    PRIMARY KEY (monitoramento_id, anuncio_id)
);
CREATE INDEX IF NOT EXISTS idx_presenca_anuncio ON anuncio_monitoramento(anuncio_id);

-- Estado da oferta: global por anúncio, uma linha por período em que o estado
-- (preço, localização, UF, detalhes, data do leilão) ficou igual.
-- Sem FK para verificacao: deletar um Monitoramento não toca em estados (D5).
CREATE TABLE IF NOT EXISTS oferta_estado (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    anuncio_id     INTEGER NOT NULL REFERENCES anuncio(id) ON DELETE CASCADE,
    preco          REAL,
    localizacao    TEXT,
    uf             TEXT,
    detalhes       TEXT,              -- JSON canônico (§5)
    data_leilao    TEXT,
    cidade         TEXT,              -- fora da chave de estado (§5.1); vem com a localização
    bairro         TEXT,              -- idem
    vigente_desde  TEXT NOT NULL,     -- 1ª verificação (de qualquer Monitoramento) que viu este estado
    visto_ate      TEXT NOT NULL,     -- última verificação que viu este estado
    substituido_em TEXT               -- NULL = estado corrente; senão, quando o próximo estado começou
);
-- No máximo UM estado corrente por anúncio (garantia no schema, §8)
CREATE UNIQUE INDEX IF NOT EXISTS ux_oferta_estado_corrente
    ON oferta_estado(anuncio_id) WHERE substituido_em IS NULL;
CREATE INDEX IF NOT EXISTS idx_oferta_estado_anuncio
    ON oferta_estado(anuncio_id, vigente_desde DESC);
```

**`oferta` (schema inalterado, semântica nova)**: passa a ser a **entrada do Anúncio
num Monitoramento**, ou seja, a fotografia do momento em que aquele Monitoramento viu o
anúncio pela primeira vez. Existe uma linha por par (Monitoramento, Anúncio), gravada na
verificação de entrada com `descobridora = 1` (ou `0` na primeira execução do sistema,
B-002). As consultas de novidade, Vista, deep-link e badge continuam iguais, sem mudar
uma linha.

O requisito "até a data X a oferta estava em A; na data Y passou a B" é atendido assim:
X = `visto_ate` de A e Y = `vigente_desde` de B. O intervalo entre os dois é o período
sem observação. `substituido_em` de A é igual a `vigente_desde` de B por construção.

## 5. Normalização do estado

### 5.1 Chave de estado (função pura `chave_estado(oferta) -> tuple`)

| Campo | Regra |
|---|---|
| `preco` | `float` → `round(x, 2)`; não numérico, `''` ou `None` → `None` |
| `localizacao` | `strip`, espaços internos colapsados; `''` → `None` (após a limpeza do §5.2) |
| `uf` | `normalizar_uf` (sigla válida em maiúsculas; qualquer outra coisa → `None`) |
| `cidade`, `bairro` | **fora da chave**: derivam da mesma fonte que `localizacao` e `uf` (§5.2) |
| `detalhes` | dict → `json.dumps(d, sort_keys=True, ensure_ascii=False, separators=(',', ':'))`; string JSON é reparseada e canonizada; dict vazio, `''` ou `None` → `None`; JSON inválido → string com `strip` |
| `data_leilao` | `strip`; `''` → `None` |

O valor normalizado é o que vai para `oferta_estado` **e** para a linha de entrada em
`oferta` (UF, cidade e bairro ausentes herdam do estado corrente quando a localização
é a mesma, como em `mesclar_observacao`). Assim, comparar no SQL e comparar em Python dão o mesmo resultado. Mudanças
reais em `detalhes` (por exemplo `"399 km"` → `"399.000 km"`) continuam sendo mudanças.

### 5.2 Localização estruturada na coleta (lote 0, implementado antes da deduplicação)

Decisões do usuário (2026-11-30): UF da OLX pelos dados internos da página; data da OLX
descartada; colunas `cidade` e `bairro`; escopo OLX + Mercado Livre.

- **Causa na OLX**: o seletor `[class*='location']` casava com o bloco
  `div.olx-adcard__location-date`, que junta `p.olx-adcard__location` ("Cidade, Bairro")
  e `p.olx-adcard__date` ("Hoje, 12:19"); `get_text(strip=True)` colava os dois.
  O seletor passa a ser `.olx-adcard__location` (o antigo fica por último, como fallback).
- **UF da OLX**: o card não traz UF. Ela vem do payload interno da página
  (`self.__next_f.push`, array `ads` com `locationDetails`: município, bairro, UF),
  casado pelo `listId` do link. Isso acerta também o Entorno do DF (o subdomínio
  `df.olx.com.br` inclui cidades de GO). Se o payload faltar ou mudar de formato, a
  coleta segue: cidade e bairro saem do texto do card e a UF fica vazia (sem chute).
- **Data da OLX**: é a do último "bump" do anúncio (muda a cada 1–3 dias), não a da
  publicação; é **descartada**. Uma regex ancorada no fim (`Hoje, HH:MM`, `Ontem, HH:MM`,
  `D de mmm, HH:MM`) continua na gravação como rede de segurança e é idempotente.
- **Mercado Livre**: `"Cidade - Estado"` (estado por extenso, com ou sem acento) vira
  cidade + UF; também aceita `Cidade/UF`, `Cidade - UF` e `Cidade (UF)`.
- **Daniel Garcia Leilões**: o seletor de localização era igual ao do título e gravava a
  descrição do lote; passa a gravar localização vazia até existir um seletor real.
- **Schema**: `oferta.cidade` e `oferta.bairro`, por `ALTER TABLE` aditivo e idempotente,
  **sem** subir `SCHEMA_VERSION` (subir hoje arquivaria bancos v4, achado A2). A listagem,
  as novidades e o deep-link devolvem os dois campos; o filtro `uf` passa a funcionar.
- **Código**: `Scraper/localizacao.py` (funções puras, só stdlib), chamado no fim de
  `AdaptiveScraper._organize_results` (`location_format` por site em
  `site_patterns.json`) e, de forma defensiva, em `OfferStore._gravar_oferta`.
  Testes em `Scraper/tests/test_localizacao.py`.
- **Validação**: HTML real salvo (100 de 100 anúncios com cidade, bairro e UF) e uma
  coleta ao vivo na OLX (45 de 45). O Mercado Livre devolveu captcha na coleta ao vivo;
  a conversão de estado para UF está coberta só pelos testes.

## 6. Escrita — novo `_gravar_oferta`

Para cada oferta da verificação **V** do Monitoramento **M** no instante **T**, dentro
da mesma transação da verificação:

1. Link normalizado; link vazio → ignora (como hoje). Antes do laço, `registrar_verificacao`
   deduplica as ofertas por link normalizado (a última ocorrência vence): o mesmo anúncio
   duas vezes na verificação é uma observação só. Sem isso, a entrada virava novidade **e**
   queda de preço, e deixava um estado de duração zero.
2. `estado = chave_estado(oferta)`.
3. **Anúncio**: upsert por link, B-014 e B-021 (auto-reaparição global e escopada)
   **exatamente como hoje** (`_upsert_anuncio`). No código, `_gravar_oferta` só orquestra
   `_upsert_anuncio`, `_registrar_presenca` e `estado_oferta.aplicar_observacao`.
4. **Presença (M, A)**:
   - Não existe → `INSERT` presença (`primeira_vez = ultima_vez = T`,
     `ultimo_preco = estado.preco`). Grava a **linha de entrada** em `oferta` (com UF, cidade
     e bairro mesclados ao estado corrente, §5.1) com
     `descobridora = 0 if primeira_execucao else 1` (mesma regra de hoje). Se
     `descobridora`, devolve como **novidade**.
   - Existe → calcula a **queda** (B-029, §7) comparando `estado.preco` com
     `ultimo_preco`; depois faz `UPDATE ultima_vez = T` e
     `ultimo_preco = COALESCE(estado.preco, ultimo_preco)`. **Não grava** linha em
     `oferta`.
5. **Estado global de A**: lê o corrente (`substituido_em IS NULL`).
   - Não existe → `INSERT` (`vigente_desde = visto_ate = T`).
   - Igual → `UPDATE visto_ate = T`.
   - Diferente → `UPDATE` do corrente com `substituido_em = T` e **depois** `INSERT` do
     novo (`vigente_desde = visto_ate = T`). A ordem importa por causa do índice único
     parcial.
6. `anuncio.ultimo_visto = T` (como hoje).

O resumo de `registrar_verificacao` ganha `quedas_preco: [...]` ao lado de `novidades`
e `reaparecidos`. Os campos atuais continuam iguais.

## 7. Queda de preço (B-029)

- **Base por Monitoramento**: compara o preço recebido com `ultimo_preco` da presença
  (M, A), não com o estado global. Se M1 vê a queda às 10:00 e M2 só às 10:30, cada um
  recebe a sua, porque a lista de cada Monitoramento é própria (Q2/Q8a).
- **Dispara quando**: `ultimo_preco` e o preço novo não são nulos, o preço novo é menor
  que o anterior (após `round(x, 2)`) e a mesma oferta **não** foi reportada como
  **reaparecida** nesta verificação. A reaparição tem precedência e evita dois pushes do
  mesmo anúncio. Como B-014/B-021 desfazem a exclusão sempre que o link volta, "anúncio
  excluído com preço menor" sempre cai no caso de reaparição.
- **Não dispara**: entrada no Monitoramento (é novidade, sem preço anterior), primeira
  execução do sistema (B-002, não há presença), alta de preço, preço ausente.
- **Push**: separado, uma vez por execução de M, só se `notificar` estiver ligado
  (B-018). Copy `📉 N queda(s) de preço em '<título>'`; corpo com até 3 linhas
  `• <título> — R$ <antes> → R$ <depois>`; `data.type = 'price_drop'`; `data.url` =
  `/?tab=monitoramentos&monitoramento=ID` (a lista do dono, onde o preço atual já
  aparece). Implementação: `send_new_offers_notification(..., tipo='queda_preco')`
  (`notification_service.py:108`) e chamada nova em `_notificar_novidades`
  (`scheduler.py:266-288`).
- **Volume esperado**: 14 quedas em 30 dias no banco medido, cerca de um push a cada
  dois dias por Monitoramento.

## 8. Concorrência

- `registrar_verificacao` passa a abrir a transação com **`BEGIN IMMEDIATE`** antes de
  qualquer leitura (inclusive `_e_primeira_execucao` e `_resolver_monitoramento`).
  Assim, a trava de escrita é tomada antes de ler presença e estado, sem depender do
  início implícito de transação do módulo `sqlite3`, que muda de comportamento entre
  Python 3.9 e 3.12.
- O `_lock` do processo continua igual (`offer_store.py:23`).
- O **índice único parcial** `ux_oferta_estado_corrente` garante no schema que exista
  no máximo um estado corrente por anúncio. Se um caminho escapar da serialização, a
  transação falha com `IntegrityError` e o scheduler registra a falha (B-026), em vez
  de gravar um estado duplicado.
- O `busy_timeout` padrão (5 s do `sqlite3.connect`) cobre a espera entre o CLI
  (`main.py:42`) e o serviço.

## 9. Leituras afetadas

| Consulta | Hoje | v5 |
|---|---|---|
| `ja_visto_aqui` (`offer_store.py:186-193`) | `EXISTS` em `oferta ⨝ verificacao` | busca pela chave primária de `anuncio_monitoramento` |
| Projeção da lista (`offer_store.py:363-371`) | `EXISTS` em `oferta ⨝ verificacao` | `EXISTS (SELECT 1 FROM anuncio_monitoramento WHERE anuncio_id = a.id AND monitoramento_id = ?)` |
| `preco_atual`, `localizacao`, `uf`, `data_leilao` da listagem (`offer_store.py:380-388`) e filtros/sort `of.*` | oferta mais recente | `LEFT JOIN oferta_estado of ON of.anuncio_id = a.id AND of.substituido_em IS NULL` (o alias `of` é mantido, e filtros e sort não mudam) |
| `n_ofertas` do painel (`offer_store.py:1028-1032`) | `COUNT` com `EXISTS` | `COUNT(*)` em `anuncio_monitoramento` do dono |
| `n_novidades`, `novidades_nao_vistas`, `ofertas_da_verificacao`, `marcar_todas_vistas`, `listar_verificacoes.novidades` | `descobridora = 1` | **sem mudança** (a linha de entrada continua com `descobridora`) |
| Exclusão, favorito, Vista, monitoramentos, Busca Avulsa | — | **sem mudança** |

`idx_oferta_capturada` **fica**: mesmo com `oferta` guardando só as linhas de entrada, ele
serve a paginação do banner (`novidades_nao_vistas`: `ORDER BY capturada_em DESC LIMIT`,
que sem o índice passa a ordenar numa `TEMP B-TREE`) e o `MAX(capturada_em)` da checagem
de reconciliação do boot (conferido com `EXPLAIN QUERY PLAN` em 2026-12-03).

A novidade continua mostrando o preço **do momento da descoberta** (linha de entrada).
A listagem mostra o preço **corrente** (estado). É a mesma diferença que existe hoje
entre o banner e a tabela.

## 10. Migração v5 segura

1. **Legado só abaixo da v4**: `_e_db_legada` passa a comparar com a constante
   `_VERSAO_MONITORAMENTOS = 4` (`versão < 4` → arquiva como hoje, Q10). Bancos v4 em
   diante **migram no lugar**, sem arquivar.
2. **Versões fixas**: `_migrar_v2`, `_migrar_v3` e `_migrar_v4` carimbam **a própria
   versão** (`SET version = 2 WHERE version < 2`, e assim por diante), nunca
   `SCHEMA_VERSION`. `migrar_v5` carimba 5 **só depois** do backfill, na mesma
   transação.
3. **Backup não destrutivo**: antes de migrar um banco v4 que já tem verificações,
   `VACUUM INTO '<raiz>-pre-v5.db'` (nunca sobrescreve; se o backup já existe, ele é
   reaproveitado, para que uma migração que falha a cada boot não acumule uma cópia por
   boot). O original continua no lugar. Banco v4 sem verificações não gera backup.
4. **`_SCHEMA`** passa a incluir as tabelas e índices do §4. Banco novo nasce v5 direto;
   banco v4 recebe as tabelas via `CREATE ... IF NOT EXISTS` do `executescript`.
5. **`migrar_v5`** roda em todo boot, depois das migrações anteriores, numa transação
   `BEGIN IMMEDIATE` própria (falha = `rollback`: versão e tabelas novas ficam como
   estavam e o boot seguinte tenta de novo). Quando `versão < 5`:
   - presença = upsert de `SELECT v.monitoramento_id, o.anuncio_id, MIN(o.capturada_em),
     MAX(o.capturada_em)` de `oferta ⨝ verificacao`, agrupado por par;
     `ultimo_preco` = preço **não nulo** mais recente do par;
   - estado corrente por anúncio = sequência final de ofertas iguais (comparação pela
     chave do §5.1 com a regra de "UF não observada"), com `vigente_desde` = a mais
     antiga da sequência e `visto_ate` = a mais recente. É **só** o estado corrente, sem
     converter o histórico (D4);
   - carimba `version = 5`.
6. **Reconciliação a cada boot**: se `MAX(oferta.capturada_em) >
   MAX(anuncio_monitoramento.ultima_vez)` (checagem barata), roda o mesmo upsert de
   presença e, para cada anúncio com oferta mais nova que o `visto_ate` do estado
   corrente, aplica essas ofertas em ordem com a mesma regra de escrita (§6:
   igual → avança `visto_ate`; diferente → fecha e abre). Cobre o retorno de um rollback
   para o código v4 (§12) e o período entre o lote 2 e o lote 4, em que a gravação ainda
   é uma linha de `oferta` por verificação.
7. Bancos v1–v3 (como o banco do ar hoje) continuam sendo arquivados e nascem **v5**
   direto, sem passar pela v4.
8. **Código**: `Scraper/migracao_v5.py` (`precisa_backup_pre_v5`, `backup_pre_v5`,
   `migrar_v5`, `precisa_reconciliar`, `_sincronizar_presenca`, `_sincronizar_estados`,
   `_semear_estado_corrente`), `Scraper/sqlite_util.py` (versão do schema e `VACUUM INTO`
   com o caminho escapado) e `Scraper/estado_oferta.py` (normalização, comparação e
   `aplicar_observacao`, que o lote 4 reutiliza na gravação). O `db.py` só chama
   `migracao_v5` em `init_db`.
9. **Medição** (banco v4 montado com os dados reais copiados: 45.133 ofertas, 593
   anúncios): migração em ~1,9 s; segundo boot em 24 ms; 593 presenças e 593 estados
   correntes; preço do estado corrente igual ao da oferta mais recente em 593 de 593;
   nenhuma localização com data colada. Ofertas órfãs (verificação apagada) ficam fora
   da presença, por não terem Monitoramento.

## 11. Exclusão de Monitoramento (B-023)

- `anuncio_monitoramento` cai pelo `ON DELETE CASCADE` de `monitoramento`.
- `oferta` e `verificacao` do dono continuam sendo apagadas explicitamente, como hoje
  (`offer_store.py:974-982`).
- `oferta_estado` **não é tocado** (D5): não referencia verificação nem Monitoramento.
  O anúncio global também sobrevive, como já acontece
  (`test_b023_deletar_e_destrutivo_mantem_anuncio_global`).
- Resultado: a lista e a presença de M2 ficam intactas, e o preço corrente de um anúncio
  compartilhado não muda.

## 12. Rollback (sem flag, D6)

- **Plano A**: subir de novo o código v4 sobre o banco v5. Ele funciona: `_e_db_legada`
  do v4 não arquiva a versão 5 (`5 < 4` é falso), os carimbos `WHERE version < 4` não
  fazem nada e as tabelas novas são ignoradas. A projeção e o `ja_visto_aqui` do v4
  continuam corretos, porque a linha de entrada existe para todo par. A diferença
  aparece no `preco_atual`, que passa a mostrar o preço da entrada (desatualizado) até
  o v4 voltar a gravar uma linha por verificação. Ao voltar para a v5, a reconciliação
  (§10.6) absorve o que o v4 gravou.
- **Plano B**: restaurar `ofertas-pre-v5.db`, perdendo o que foi gravado depois da
  migração.

## 13. Comportamentos

### 13.1 Preservados (B-001 a B-027)

| ID | Efeito da v5 |
|---|---|
| B-001 | Mesmo resumo (`verificacao_id`, `novidades`, `reaparecidos`, `primeira_execucao`) + `quedas_preco`; `descobridora=1` só na entrada do anúncio no Monitoramento (igual hoje) |
| B-002 | Igual: primeira execução do sistema povoa sem novidade e sem queda |
| B-003 | Igual no contrato; `preco_atual`/`localizacao`/`uf`/`data_leilao` vêm do estado corrente; a localização da OLX sai limpa (lote 0) |
| B-004, B-009, B-011, B-012, B-013, B-015 | Sem mudança |
| B-005, B-006, B-010 | Sem mudança (linha de entrada com `descobridora`) |
| B-007 | Sem mudança no front |
| B-008 | Sem mudança (lê `resultados.json`, `api.py:612-623`) |
| B-014, B-021 | Sem mudança; reaparição tem precedência sobre a queda (§7) |
| B-016, B-017, B-022, B-025, B-026, B-027 | Sem mudança |
| B-018 | Ganha o push de queda (B-029), com o mesmo toggle `notificar` |
| B-019 | Igual; a transação passa a abrir com `BEGIN IMMEDIATE` |
| B-020, B-024 | Mesma semântica; a projeção e `n_ofertas` leem a presença |
| B-023 | Presença cai na cascata; estados mantidos (§11) |

### 13.2 Novos

| ID | Comportamento | Regra |
|---|---|---|
| **B-028** | Estado da oferta | Uma linha em `oferta_estado` por período de estado igual (chave do §5); `visto_ate` atualizado a cada verificação; no máximo um estado corrente por anúncio |
| **B-029** | Queda de preço | Preço menor que o último visto **pelo Monitoramento** → push separado por execução, respeitando `notificar`; sem push na entrada, na primeira execução, na alta, sem preço ou quando o anúncio reapareceu |

## 14. Impacto no front

- **Nenhuma mudança obrigatória**: os campos da listagem (`preco_atual`, `primeira_vez`,
  `ultimo_visto`, `localizacao`) continuam com os mesmos nomes
  (`web-interface/src/components/OffersTable.jsx:455-456`).
- O push de queda usa `data.url`, que o service worker já segue
  (`web-interface/public/sw.js:61`). O `data.type = 'price_drop'` é novo, mas o front
  não depende de `type`.
- **Backlog** (fora deste desenho): histórico de preço na linha do anúncio, que
  `oferta_estado` já permite (`GET /ofertas/{id}/historico`), e "última vez visto **neste**
  Monitoramento" a partir de `anuncio_monitoramento.ultima_vez`.

## 15. Plano de implementação (lotes pequenos, um tema por commit, pt-BR)

Cada lote termina com `pytest` inteiro verde (suíte atual + testes novos do lote).

| Lote | Commit | Conteúdo | Testes pytest |
|---|---|---|---|
| 0 | `fix(coleta): localizacao estruturada (cidade, bairro, UF) e sem data da OLX` | §5.2 — **implementado** | `Scraper/tests/test_localizacao.py` (75 casos: data relativa, UF/estado, payload da OLX, extração OLX/ML, gravação, filtro `uf`, colunas em banco v4) |
| 1 | `refactor(db): migracoes com versao fixa e legado so abaixo da v4` | §10.1–2 — **implementado** | `Scraper/tests/test_db.py`: banco v4 com dados não é arquivado diante do código v5; migrações antigas carimbam 2/3/4; versão maior nunca é rebaixada; bancos v1–v3 seguem arquivados |
| 2 | `feat(db): schema v5 com presenca por monitoramento e estados de oferta` | §4 e §10 — **implementado** (absorveu o lote 3, que o backfill usa) | `Scraper/tests/test_migracao_v5.py` (13): migração v4→v5 sem arquivar e com backup; presença (pares, datas, último preço não nulo); um estado corrente por anúncio com `vigente_desde` da sequência final; idempotência; falha atômica com nova tentativa; falha a cada boot não acumula backups; banco novo e v4 vazio sem backup; pré-v4 arquiva e nasce v5; índice único parcial; reconciliação de ofertas novas e de UF ausente |
| 3 | `feat(ofertas): normalizacao da chave de estado` | §5.1 — **implementado junto com o lote 2** (`Scraper/estado_oferta.py`) | `Scraper/tests/test_estado_oferta.py` (32): ordem de chaves, `None` vs vazio, preço float/string/arredondamento, espaços e UF, data relativa, JSON inválido, cidade/bairro fora da chave, UF ausente não é mudança (e só herda a UF na mesma localização) |
| 4 | `feat(ofertas): escrita deduplicada com presenca e estado` | §6, §8 e §9 — **implementado** (`registrar_verificacao` abre com `BEGIN IMMEDIATE`; entrada em `oferta` só na 1ª vez do anúncio no Monitoramento; projeção, `n_ofertas` e preço atual pela presença e pelo estado corrente). Ensaio com os dados reais: 10 verificações × 593 anúncios → 0 linhas novas em `oferta` (antes 5.930), ~71 ms por verificação, listagem escopada ~10 ms, painel ~4 ms | `Scraper/tests/test_dedup_gravacao.py` (15): verificações iguais → 1 estado e 1 entrada; mudança de preço fecha e abre estado; mesmo anúncio em dois Monitoramentos (Q8a); link repetido na mesma verificação, inclusive na de entrada (não vira queda) e com parâmetro de tracking; mudança de cidade sem UF não herda a UF antiga; entrada em outro Monitoramento herda a UF do estado; UF ausente e data colada não abrem estado; escrita deduplicada não dispara reconciliação; preço atual do estado corrente; novidade com preço da descoberta; painel pela presença; **dois processos** gravando o mesmo link → 1 estado corrente e cadeia coerente. Suíte antiga sem nenhum assert alterado |
| 5 | `test(ofertas): cascata de exclusao com presenca e estados preservados` | §11 — **implementado** (o comportamento já vinha do schema v5: presença com `ON DELETE CASCADE` e estado sem FK para verificação; o lote fixa as garantias em testes e documenta a deleção) | `Scraper/tests/test_dedup_cascata.py` (6): lista, painel, novidades e presença de M2 idênticas após deletar M1; presença e entradas do dono removidas sem deixar órfãs; estados mantidos, inclusive do anúncio que só M1 via (D5); preço atual e histórico do anúncio compartilhado intactos; M2 continua gravando e o boot seguinte não reconcilia nada. Validados por mutação: apagar estados, desligar a cascata ou apagar a presença de outro Monitoramento fazem os testes falharem |
| 6 | `feat(notificacoes): push de queda de preco por monitoramento` | §7 — **implementado** (`quedas_preco` no resumo de `registrar_verificacao`, base `anuncio_monitoramento.ultimo_preco`; `tipo='queda_preco'` em `send_new_offers_notification`, push próprio no scheduler). Ensaio com os dados reais: 3 quedas simuladas detectadas na verificação certa e nenhuma na volta ao preço anterior | `Scraper/tests/test_queda_preco.py` (11): queda no Monitoramento que viu; M2 recebe a sua na própria execução, uma vez só; alta não notifica e vira a nova base; entrada e 1ª execução não são queda; reaparecido tem precedência; preço ausente não notifica nem zera a base; arredondamento de centavos não é queda; link repetido gera uma queda; push separado do de novidades; toggle `notificar`; copy, corpo e deep-link do push |
| 7 | `docs: glossario e planning da deduplicacao de oferta` + QA | §16 no `CONTEXT.md` (Oferta redefinida; Estado da Oferta, Presença e Queda de preço novos; Novidade e Verificação ajustadas) e `PLANNING.md` §8 (o que observar depois do deploy) — **implementado** | QA ao vivo: API real (`uvicorn`, porta separada, `SQLITE_PATH` numa cópia v4 com os dados reais migrada para v5, Monitoramento pausado, nenhum push real): painel com 593 pela presença; lista com 439 (presentes menos excluídos, B-013) e preço do estado corrente; filtros de preço/UF/região; execução simulada com 2 quedas → um push de queda separado com copy e deep-link certos, nenhum push de novidade, nenhuma linha nova em `oferta`; a API (outro processo) mostra o preço novo; excluídos que voltaram reaparecem (B-014). **Pendente**: uma semana em produção observando estados/dia e quedas/dia |
| Rev. | `fix(ofertas): UF nao e herdada quando a localizacao muda`; `fix: preco ausente nao derruba o push de novidades; escapa caminho no VACUUM INTO`; `fix(ofertas): link repetido na verificacao nao vira queda; separa _gravar_oferta`; `refactor(db): migracao v5 em modulo proprio; backup reaproveitado; payload enxuto` | Revisão do PR (2026-12-03): `_gravar_oferta` dividido em `_upsert_anuncio`, `_registrar_presenca` e estado; migração v5 em `migracao_v5.py` e helpers em `sqlite_util.py`; backup `-pre-v5` reaproveitado; linha de entrada com estado mesclado; `data.offers` do push enxuto; `idx_oferta_capturada` mantido (§9) | `Scraper/tests/test_regressao_revisao.py` (5): novidade sem preço não derruba o push; `VACUUM INTO` com aspas no caminho; backup reaproveitado; payload do push (novidades e quedas). Os demais casos novos estão nos arquivos dos lotes 2, 3 e 4. Mutação: sem as correções, os testes de entrada, UF e payload falham |

Os lotes 0 e 3 são independentes e podem ir antes. Os lotes 1 → 2 → 4 → 5 → 6 são
sequenciais.

## 16. Glossário (proposta para `docs/CONTEXT.md`)

- **Oferta**: passa de "fotografia de cada verificação" para **entrada do Anúncio num
  Monitoramento**, a fotografia do momento em que aquele Monitoramento o descobriu.
- **Estado da Oferta**: preço, localização, UF, detalhes e data do leilão de um Anúncio
  durante um período em que nada mudou (`vigente_desde` → `visto_ate`). É global por
  Anúncio. _Evitar_: versão, snapshot.
- **Presença**: o Anúncio já apareceu nas verificações de um Monitoramento (primeira e
  última vez **naquele** Monitoramento). Define a lista e a novidade de cada Monitoramento.
- **Queda de preço**: preço menor que o último visto pelo Monitoramento; gera push
  próprio (B-029). Não é Novidade.

## 17. Riscos que restam

1. **Estado oscilando entre Monitoramentos**: se buscas diferentes devolverem o mesmo
   link com textos diferentes (por exemplo, localização formatada de outro jeito), o
   estado global alterna e gera linhas. *Mitigação*: normalização (§5) e QA com contagem
   de estados por dia; se acontecer, comparar por fonte ou excluir o campo ruidoso da
   chave.
2. **Mudança no formato da OLX**: um formato de data novo volta a criar estados falsos.
   *Mitigação*: seletor próprio da localização, testes do lote 0 e a mesma métrica de
   estados por dia.
2b. **UF oscilando quando o payload da OLX falta**: numa verificação sem os dados
   internos da página a UF vem vazia, e na seguinte volta. Na chave de estado isso
   alternaria `SP` → `None` → `SP`. *Mitigação no lote 4*: UF ausente na verificação
   não substitui uma UF já conhecida do estado corrente (é tratada como "não
   observada", não como mudança), desde que a localização seja a mesma: com outra
   localização a UF antiga não vale e fica vazia.
3. **Queda falsa por erro de extração**: um preço lido errado gera push de queda (e de
   alta silenciosa depois). *Mitigação*: volume baixo (~1 a cada 2 dias); se incomodar,
   aplicar um piso percentual (já avaliado na D8).
4. **Sem flag**: um defeito na escrita exige deploy de correção ou o rollback do §12.
   *Mitigação*: backup `-pre-v5`, compatibilidade com o código v4, reconciliação no boot
   e QA com banco separado antes do deploy.
5. **Mais `UPDATE`s por verificação** (presença, estado e anúncio, contra 1 `INSERT` + 1
   `UPDATE` hoje): o arquivo não cresce, mas o WAL sim. É desprezível no volume atual
   (~145 anúncios por verificação).
6. **Corrigido na revisão (2026-12-03)**: o push de novidades quebrava quando alguma
   novidade vinha sem preço (`price > 0` com `None` lançava `TypeError`, e o push inteiro da
   execução era perdido, erro capturado em `scheduler.py`). Agora mostra "Preço não
   informado" (`_formatar_preco_oferta`). Não afetava o B-029, que só usa preços não nulos.

## 18. Critérios de sucesso

- [x] Banco v4 com dados migra para v5 **sem ser arquivado**, com backup `-pre-v5`
- [x] Verificações sem mudança não criam linhas em `oferta` nem em `oferta_estado`
- [x] Mesmo anúncio em dois Monitoramentos: novidade em ambos, um único estado corrente
- [x] Lista, painel, banner, deep-link e exclusão com os mesmos resultados de hoje (suíte atual verde)
- [x] Localização da OLX sem data relativa na tela e no estado
- [x] Queda de preço gera push separado no Monitoramento certo, respeitando o toggle
- [x] Deletar um Monitoramento não altera a lista nem os preços de outro
- [x] QA com banco separado (2026-11-30)
- [x] Revisão do PR (2026-12-03): link repetido na verificação, UF ao mudar de cidade, push com preço ausente e backup em loop de falha cobertos por teste; migração conferida também com um banco v4 anterior à localização estruturada (sem `cidade`/`bairro` em `oferta`)
- [ ] Uma semana em produção observando estados/dia e quedas/dia (`PLANNING.md` §8)
