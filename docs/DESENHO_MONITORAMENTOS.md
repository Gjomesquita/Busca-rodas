# Desenho — Monitoramentos Múltiplos (grill aprovado 2026-11-06)

**Status**: Aprovado (grill completo, decisões Q1–Q20 do usuário 2026-11-05/06)
**Origem**: pedido do usuário 2026-11-05 ("organização por Agendamento de busca")
**Base**: `docs/CONTEXT.md` (glossário atualizado nesta sessão), `docs/DESENHO_ABA_OFERTAS.md` (comportamentos B-001..B-015 vigentes), `docs/DESENHO_EXCLUSAO_OFERTAS.md`
**Método**: skill `grill-with-docs` + `domain-modeling` (glossário cristalizado inline)

---

## 1. Problema

Hoje o sistema tem **um pacote único de parâmetros** (`config/parameters.json`, hoje com
2 modelos após correção) e **um cron único** (`*/30` em `cron_config.json`) para tudo,
com notificação **sempre ligada**. O usuário quer criar **N Monitoramentos independentes**,
cada um com título, parâmetros próprios, frequência própria e notificação própria.

## 2. Modelo mental (decisões do grill)

```
Monitoramento "Vans e utilitários para motorhome"   [Ativo, 30min, 🔔]
  ├── Parâmetro: Sprinter  2005-2015, 10-80k, SP
  └── Parâmetro: Iveco Daily 2000-2015, 10-80k, SP
        │ execução → Verificação própria (B-019)
        ▼
Lista de Ofertas PRÓPRIA (não compartilhada)
  ├── Favorito/Exclusão com escopo deste Monitoramento (Q9)
  └── Banner de novidades próprio

Monitoramento "SUV novo"   [Pausado]   ← criado depois, independente
```

| Decisão | Resultado |
|---|---|
| Q1 | Termo canônico **Monitoramento** (glossário) |
| Q2 | Cada Monitoramento com **lista própria** de ofertas |
| Q3 | Push **por execução de Monitoramento** (a) |
| Q4 | Presets 30min/1h/2h/6h/12h/dia+hora (cron avançado opcional) — presets de intervalo seguem a **agenda humanizada** (jitter + janela diurna, ver abaixo) |
| Q5/Q11 | 1º Monitoramento "Vans e utilitários para motorhome" = Sprinter + Daily (**Master sai** — Q19: sem ele por enquanto) |
| Q6/Q12 | Busca Avulsa (aba Buscar): parâmetros próprios, **não grava nada** |
| Q7/Q14 | Estados **Ativo/Pausado/Arquivado** + Deletar destrutivo |
| Q8a | Mesmo anúncio pode estar em **ambas as listas** |
| Q9 | Favorito/Exclusão com **escopo por Monitoramento** |
| Q10 | Histórico **começa do zero** |
| Q13 | Falha de execução **registrada** (painel; sem push) |
| Q15 | <5 Monitoramentos; presets valem para o **pacote inteiro**; execução roda todos os parâmetros **juntos** na hora (Q17) |
| Q16 | **Visão viva só dentro de cada Monitoramento** (aba Ofertas global sai) |
| Q18 | Badge 🆕 de não vistas por Monitoramento no painel |
| Q20 | Botão "salvar Busca Avulsa como Monitoramento" → **backlog**; Busca Avulsa é visualização na hora |

## 3. Modelo de dados — `SCHEMA_VERSION` 2 → 3

```sql
CREATE TABLE monitoramento (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    titulo         TEXT NOT NULL,
    estado         TEXT NOT NULL DEFAULT 'ativo',   -- ativo|pausado|arquivado
    frequencia     TEXT NOT NULL,                   -- preset: 30m|1h|2h|6h|12h|diario
    hora_diario    TEXT,                            -- 'HH:MM' quando frequencia=diario
    cron           TEXT,                            -- derivado (avançado opcional)
    notificar      INTEGER NOT NULL DEFAULT 1,
    ultima_execucao TEXT,
    ultima_falha   TEXT,                            -- Q13: registro de falha
    criado_em      TEXT NOT NULL
);

CREATE TABLE monitoramento_parametro (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    monitoramento_id INTEGER NOT NULL REFERENCES monitoramento(id) ON DELETE CASCADE,
    marca TEXT, modelo TEXT NOT NULL,
    ano_min INTEGER, ano_max INTEGER,
    preco_min REAL, preco_max REAL,
    localizacao TEXT
);

-- Marcações com escopo (Q9) — substitui colunas da tabela anuncio
CREATE TABLE marca_anuncio (
    monitoramento_id INTEGER NOT NULL REFERENCES monitoramento(id) ON DELETE CASCADE,
    anuncio_id       INTEGER NOT NULL REFERENCES anuncio(id)    ON DELETE CASCADE,
    favorito   INTEGER NOT NULL DEFAULT 0,
    favorito_em TEXT,
    excluido   INTEGER NOT NULL DEFAULT 0,
    excluido_em TEXT,
    PRIMARY KEY (monitoramento_id, anuncio_id)
);

-- Verificação pertence a um Monitoramento (Q10: histórico zerado, sem NULL)
ALTER TABLE verificacao ADD COLUMN monitoramento_id INTEGER NOT NULL;
```

**Anúncio continua global por link** (identidade estável) — a lista de cada
Monitoramento é a projeção das suas Verificações (`oferta → verificacao →
monitoramento`). O mesmo link descoberto em M1 e M2 é **Novidade em ambos**
(coerente com Q8a) e recebe marcações independentes (tabela `marca_anuncio`).

**Migração (Q10 — histórico zerado)**: banco atual é **arquivado** (cópia
`ofertas-v2.db` fora do ar) e o novo nasce vazio; seed via `parameters.json`:
1 Monitoramento com Sprinter + Daily (30 min, notificação ligada). `cron_config.json`
é aposentado — frequência passa a viver no Monitoramento.

## 4. Comportamentos (continuação da numeração)

| ID | Comportamento | Regra |
|----|---------------|-------|
| **B-016** | Criar Monitoramento | Título + N Parâmetros + frequência (preset) + notificação on/off → nasce **Ativo** e já agenda |
| **B-017** | Frequência | Preset aplica ao **pacote inteiro**; `diario` roda todos os parâmetros juntos na hora escolhida (Q17). Edição re-agenda na hora |
| **B-018** | Notificação por Monitoramento | Execução com novidades → push **daquele Monitoramento** (copy "N novidades em `<título>`"), respeitando `notificar`. Deep-link aponta para a lista do Monitoramento |
| **B-019** | Execução independente | Cada execução de Monitoramento = 1 **Verificação própria** (`monitoramento_id`). Jobs independentes no APScheduler; falha de um não atrasa os outros |
| **B-020** | Lista do Monitoramento | Tabela completa da aba Ofertas (hoje) migrada para dentro do Monitoramento: banner de novidades, filtros, sort, paginação, deep-link — tudo com escopo do dono |
| **B-021** | Marcações escopadas | Favorito/Exclusão por `(monitoramento, anuncio)`; reaparição (B-014) des-exclui **naquele Monitoramento** |
| **B-022** | Estados | Ativo executa; **Pausado** interrompe (retomável); **Arquivado** mantém lista/histórico visível e separado, sem agendar |
| **B-023** | Deletar | **Destrutivo** (histórico junto), com confirmação |
| **B-024** | Badge 🆕 | Painel mostra não-vistas por Monitoramento (badge) + próxima execução + contagem |
| **B-025** | Busca Avulsa | Aba Buscar: parâmetros digitados na hora, **não grava nada**, resultados só na sessão |
| **B-026** | Falha de execução | Registra em `ultima_falha` (painel mostra); **sem push** (Q13) |
| **B-027** | Anti-bot | Delay 2–5s por request mantido + **lock assíncrono por Fonte** (dois Monitoramentos simultâneos não batem juntos no mesmo site) |

**Backlog semeado por este grill**: "salvar Busca Avulsa como Monitoramento" (Q20);
coleta paginada e detecção automática de fechamento (já em `PLANNING.md` §6–7).

## 5. API (esboço)

```
GET    /monitoramentos                      — lista (estado, proxima_execucao, badge, contagens)
POST   /monitoramentos                      — B-016
PATCH  /monitoramentos/{id}                 — editar titulo/parametros/frequencia/notificar (B-017)
POST   /monitoramentos/{id}/estado          — ativo|pausado|arquivado (B-022)
DELETE /monitoramentos/{id}                 — B-023 (destrutivo)
GET    /monitoramentos/{id}/ofertas         — B-020 (mesmos params da /ofertas atual, escopo do dono)
GET    /monitoramentos/{id}/novidades       — B-010 no escopo
POST   /monitoramentos/{id}/vista-todas     — B-011 no escopo
POST   /monitoramentos/{id}/favorito|exclusao — B-021 (corpo: anuncio_id + estado)
POST   /scrape                              — B-025 Busca Avulsa (SEM gravar; retorna resultados)
```

## 6. Frontend

- **Navegação**: abas viram **Buscar** (Busca Avulsa) e **Monitoramentos** (painel).
  A aba "Ofertas" global sai — sua tabela migra para dentro de cada Monitoramento (B-020).
- **Painel**: card por Monitoramento — título, estado, frequência, próxima execução,
  badge 🆕, contagem de ofertas; ações: editar, pausar/ativar, arquivar, deletar.
- **Dentro do Monitoramento**: a tabela completa atual (com banner de novidades,
  filtros de preço/site/localização, favorito, exclusão) operando com escopo do dono.
- **Deep-link do push**: `/monitoramentos/{id}` (substitui `?verificacao=X`).

## 7. Fases (cada uma mergeável)

**Progresso (2026-11-27)**: Fases 1–4 ✅ (schema, scheduler, API, frontend 4a+4b).
**Fase 5 parcial**: pytest 101 verde; smoke HTTP ao vivo (backend real, banco novo) OK
para B-016, B-017, B-020, B-021 (erro 404), B-022, B-023, B-025 (validação); B-018/B-026/B-027
cobertos só por pytest (`test_scheduler.py`). **Pendente (manual, no navegador do usuário)**:
push real com subscription ativa + deep-link ao clicar; busca avulsa com resultados reais
(`POST /scrape` não foi exercitado ao vivo); favorito/exclusão com ofertas reais na UI.
Notas de implementação: o schema nasceu como **v4** (não v3 — v3 já era usado pelo
módulo de exclusão); o deep-link do push ficou como query-string
`/?tab=monitoramentos&monitoramento={id}[&excluidos=1]` (não há router no frontend);
a aba "Configurações" e o cron global saíram (parâmetros e frequência vivem no
Monitoramento).

1. **Schema v3 + store**: `monitoramento`, `monitoramento_parametro`, `marca_anuncio`,
   `verificacao.monitoramento_id`; migração/zerado + seed; testes pytest. *Risco: Médio
   (reescreve marcações; mitigado por teste de escopo duplo).*
2. **Scheduler multi-monitoramento**: jobs independentes por Monitoramento, lock por
   Fonte (B-027), persistência/restore (padrão `cron_config` atual por Monitoramento).
   *Risco: Médio.*
3. **API**: endpoints do §5 + Busca Avulsa sem gravação (B-025). *Risco: Baixo.*
4. **Frontend**: navegação nova, painel, visão interna (migração da OffersTable).
   *Risco: Médio (maior superfície; mitigar por fases 4a painel / 4b visão interna).*
5. **Validação**: pytest + curl ao vivo (B-016..B-027) + teste manual do push.
   Commits em 2 etapas (submódulo → pai) por fase.

### Agenda humanizada (jitter + janela diurna, global)

Vale para **todos** os Monitoramentos e Fontes, só nos presets de intervalo
(`30m`, `1h`, `2h`, `6h`, `12h`); `diario` (hora escolhida) e `cron` avançado ficam
como estão, sem janela nem jitter. Lida no momento de montar o trigger (agendar,
reagendar e restore pós-restart usam a configuração vigente).

| Variável | Padrão | Efeito |
|---|---|---|
| `SCRAPER_JITTER_SEGUNDOS` | `300` | Atraso aleatório de 0..N s somado a cada disparo (parâmetro `jitter` do APScheduler; só adia, nunca antecipa). `0` desliga; valor inválido volta ao padrão com aviso no log |
| `SCRAPER_JANELA_DIURNA` | `07:00-23:00` | Janela `HH:MM-HH:MM` em `America/Sao_Paulo`, intervalo semiaberto (início dispara, fim não). `off`/vazio desliga; formato inválido ou início >= fim desliga com aviso no log |

Com a janela ativa os presets ancoram no **início da janela** (horas = início,
início+passo, ... enquanto < fim; minuto = minuto do início): `30m` 07:00-22:30
a cada 30 min; `1h` 07..22h; `2h` 07, 09 ... 21h; `6h` 07, 13, 19h; `12h` 07, 19h.
Janela desligada = comportamento anterior (24h, alinhado ao relógio de parede).
O jitter independe da janela. Janelas que cruzam a meia-noite não são suportadas
(início >= fim desliga a janela).

**Rótulos do front dinâmicos.** `GET /agenda` devolve a janela, o jitter e os
disparos diários de cada preset (`scheduler.agenda_info()`); o front monta as frases
a partir disso (`web-interface/src/utils/agenda.js`, hook `useAgenda`) — ex.: "A cada 30
minutos, das 07:00 às 22:30", "A cada 6 horas, às 07:00, 13:00 e 19:00". Nenhum horário
fica fixo no código: mudar `SCRAPER_JANELA_DIURNA` (e reiniciar a API) atualiza as frases.
Janela desligada → rótulos base, sem horários. Testes: `npm run test:agenda`.

## 8. Riscos

- **Superfície grande**: estende_offer_store/API/JSX já consolidados — mitigação: fases
  independentes e reuso do que está provado (filtros, exclusão, banner).
- **Zeramento do histórico**: decisão do usuário (Q10) — o DB v2 é arquivado em arquivo,
  não destruído; recuperação possível.
- **Push por execução (Q3a)** pode multiplicar notificações conforme N cresce — monitorar;
  agrupamento (§ Q3b/c) é evolução natural se incomodar.
- **Job sobrecarregado no mesmo minuto** (vários Monitoramentos 30min) — lock por Fonte
  serializa e evita ban.

## 9. Critérios de sucesso

- [ ] Criar/renomear/editar N Monitoramentos com parâmetros próprios (pacote)
- [ ] Frequência por preset aplicada ao Monitoramento inteiro; `diario` roda tudo junto
- [ ] Push por Monitoramento respeita o toggle e deep-linka para a lista dele
- [ ] Listas independentes: mesmo anúncio em dois Monitoramentos, marcações independentes
- [ ] Pausar/Ativar/Arquivar/Deletar com os semânticos do glossário
- [ ] Busca Avulsa não grava nada
- [ ] Falha de execução aparece no painel
- [ ] pytest verde (novo + regressão) e smoke ao vivo em todas as fases
