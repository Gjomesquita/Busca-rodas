# Planejamento — Decisões Pendentes

Este documento registra questões abertas sobre a arquitetura futura do Buscador de Veículos, identificadas durante a sessão de domain modeling. Nada aqui é decisão final — são pontos para reflexão mais profunda e eventual transformação em ADRs.

---

## 1. 🗺️ Arquitetura Geral

### Cenário Atual (v0.1)

```
Frontend React (+ Service Worker PWA)
    ↕ HTTP REST
Backend Python + FastAPI (+ curl_cffi, APScheduler)
    ↓
JSON files (persistência)
```

### Visão Desejada (declarada pelo usuário)

> Ferramenta web e mobile, facilmente portável, executável em outras máquinas ou apenas com APK. Mínima infraestrutura de API, se possível.

### Perguntas em Aberto

- ❓ **Flutter vs React + Android nativo?** O usuário quer explorar antes de decidir. Pendente de uma definição mais clara do produto.
- ❓ **Backend como API mínima vs scraping no dispositivo?** Anti-bot robusto (curl_cffi) exige servidor. Scraping no dispositivo não consegue impersonar TLS fingerprint.
- ❓ **Persistência em JSON é suficiente?** O usuário aprecia a legibilidade do JSON. Alternativas: SQLite (embarcado), PostgreSQL (servidor), ou manter JSON.
  - _Nota 2026-10-21_: a aba Ofertas (histórico persistente) será implementada com **SQLite** — ver `docs/DESENHO_ABA_OFERTAS.md`. A questão ampla de persistência do restante do sistema segue em aberto.

---

## 2. 🎯 Stack de Frontend — Questões para Decidir

| Critério | Flutter | React + Kotlin |
|----------|---------|----------------|
| Web desktop | ✅ Sim | ✅ Excelente |
| Android | ✅ Sim | ✅ Kotlin nativo |
| iOS | ✅ Sim | ❌ Swift separado |
| Notificações nativas | ✅ Nativo | ✅ Nativo (Android) |
| Background processing | ✅ Isolates | ✅ WorkManager |
| Reuso de código | ✅ 1 codebase | ❌ 2 projetos |
| Bundle size web | ⚠️ ~3MB | ✅ Leve |
| Maturidade mobile | ✅ Excelente | ✅ Nativo |
| Portabilidade (APK só) | ✅ APK + web opcional | ❌ Precisa web separado |
| Anti-bot (scraping local) | ❌ Fraco | ❌ Fraco |

**Decisão**: Adiada. Depende de priorizar mobile-first vs web-first.

---

## 3. 🔄 Dinamismo de Sites — Questão de Segurança e Arquitetura

### Problema

> "Travar na API exposta dificulta inserir novos padrões de site ou correções."

### Cenários Propostos

#### Cenário A — Cliente envia padrões
```
POST /scrape
{
  "params": {...},
  "patterns": {
    "olx": { "search_url": "...", "selectors": {...} }
  }
}
```
- ✅ Backen vira "máquina de scraping genérica"
- ✅ Qualquer cliente pode buscar qualquer site
- ❌ **Risco de segurança**: cliente malicioso pode usar a API para scraping arbitrário
- ❌ Payload grande em cada requisição
- ❌ Versionamento de seletores complexo (cada cliente tem versão diferente)

#### Cenário B — Backend serve padrões, frontend escolhe
```
GET  /sites → lista de fontes disponíveis
POST /scrape → { "params": {...}, "sites": ["olx", "mercadolivre"] }
```
- ✅ Backend mantém a verdade centralizada
- ✅ Fácil versionar e corrigir padrões
- ❌ Ainda precisa de deploy no backend para adicionar fonte nova

#### Cenário C — Híbrido (built-in + override)
```
POST /scrape
{
  "params": {...},
  "sites": ["olx"],
  "custom_patterns": {
    "meusite": { "search_url": "...", "selectors": {...} }
  }
}
```
- ✅ Fontes conhecidas funcionam sem configuração extra
- ✅ Usuário avançado pode adicionar fontes customizadas
- ⚠️ Ataque: override malicioso de padrões built-in
- ⚠️ Ataque: injeção de CSS selectors que vazam dados

### Riscos de Segurança Identificados (Cenário A e C)

| Risco | Gravidade | Mitigação |
|-------|-----------|-----------|
| Uso da API para scraping arbitrário de qualquer URL | 🔴 Alta | Whitelist de domínios permitidos no backend |
| Injeção de seletores CSS maliciosos (ex: extrair dados de páginas internas) | 🟡 Média | Validar que selectors só operam no HTML retornado pela URL de busca |
| Override de padrões de fontes conhecidas para redirecionar a sites maliciosos | 🔴 Alta | Ignorar override para fontes built-in, só aceitar para fontes novas |
| Versionamento quebrado (site muda HTML, cliente antigo envia selectores quebrados) | 🟢 Baixa | Backend retorna warning se padrão cliente difere do built-in |
| Cliente envia URL de busca arbitrária para fazer SSRF | 🔴 Alta | Validar URL contra template esperado; não aceitar URL arbitrária |

### Decisão

Aguardando reflexão mais profunda do usuário. Recomendação inicial: **Cenário B** (backend centraliza padrões) como padrão, com possibilidade de evoluir para **Cenário C** (override) apenas para fontes novas, nunca para built-in.

---

## 4. 💰 Custo de Infraestrutura

### Modelos Possíveis

| Modelo | Custo/mês | Anti-bot | Portabilidade | Complexidade |
|--------|-----------|----------|---------------|--------------|
| Self-host VPS (API + app web) | R$ 20-50 | ✅ curl_cffi | Média (Docker) | Média |
| Serverless (Render/Railway free) | Grátis até limite | ✅ curl_cffi | Alta (git push) | Baixa |
| App-only (scraping no device) | Só dados | ❌ Fraco | Máxima (só APK) | Alta (desenvolvimento) |
| Híbrido (API gratuita + app local) | ~R$ 0-10 | ✅ no servidor | Alta | Média |

**Questão em aberto**: Qual modelo faz sentido para o público-alvo?

---

## 5. ⏰ Agendamento de Buscas

| Abordagem | Prós | Contras |
|-----------|------|---------|
| **APScheduler (backend)** | Robusto, roda 24/7 | O usuário disse que não conseguiu fazer funcionar |
| **WorkManager (Android nativo)** | Nativo, não depende de servidor | Só funciona no Android |
| **AlarmManager + foreground service** | Confiável | Consome bateria |
| **Cron no servidor (Linux)** | Simples, confiável | Precisa de VPS |
| **github-actions scheduler** | Grátis (GitHub) | Público, limite de execução |
| **cron-job.org (serviço externo)** | Grátis, chama webhook | Dependente de terceiro |

**Questão**: Onde o schedule deve rodar? No servidor (back-end) ou no dispositivo (app)?

---

## 6. 🧹 Normalização de Localização (backlog)

**Origem**: sessão de grill (design da aba Ofertas, 2026-10-21).

**Problema**: o scraper salva `localizacao` como texto sujo — ex. `"Vila Velha, ItapuãHoje, 19:48"` — com o texto do card ("Hoje, 19:48") colado ao local. Não há UF separado.

**Tarefa**: extrair/normalizar a localização no backend ao gravar a Oferta no SQLite:
- Colunas próprias `cidade` e `uf`
- Separar o lixo do card (ex. "Hoje, 19:48") do texto de localização real
- Usado pelo filtro de localização da tabela Ofertas (requisito: "localização (estado UF pelo menos)")
- Fontes de leilão/revenda têm formatos diferentes — tratar por fonte

**Questão em aberto**: derivar UF via tabela estática cidade→UF (cobertura limitada, mas zero dependência) ou extrair da fonte quando o campo existir?

---

## 7. 🔍 Detecção automática de anúncios fechados (backlog)

**Origem**: desenho da exclusão de ofertas (`docs/DESENHO_EXCLUSAO_OFERTAS.md` §8, 2026-11-05).

**Problema**: anúncios fechados continuam na aba Ofertas; e há anúncios ativos cujo `ultimo_visto` não atualiza (o scraper coleta só a página 1 de cada busca, sem paginação; site inteiro pode falhar silenciosamente). Ausência na verificação é evidência fraca de fechamento.

**Tarefa** (abordagem híbrida recomendada):
- Marcar "suspeitos": anúncios não vistos em N verificações consecutivas **com o site OK** (verificação saudável = HTTP 200 + ≥1 resultado)
- Botão "Verificar links" sonda os suspeitos diretamente (GET no link; 404/página "removido" = fechado)
- Usuário confirma com 1 clique (ou auto-exclusão dos 404 inequívocos)

**Dependências**: contagem de verificações consecutivas por anúncio/site; padrões de página "removido" por site; orçamento de requests anti-bot (sonda só suspeitos).

**Questão em aberto**: auto-excluir 404 inequívocos ou sempre pedir confirmação?

**Pré-requisito (decisão do usuário 2026-11-05)**: **coleta paginada** — o scraper hoje coleta só a página 1 de cada busca (`_search_model`, um request sem loop), o que gera falsos "desaparecimentos" (anúncio cai para a página 2 e não é visto). Melhorar para coleta paginada (loop com limit de segurança e detectar fim de paginação por site) diminui a taxa de suspeitos falsos e é pré-requisito para N confiável de "verificações consecutivas sem aparecer".

---

## 8. 🗜️ Deduplicação de oferta (implementada — acompanhar em produção)

**Origem**: `docs/DESENHO_DEDUP_OFERTA.md` (decisões D1–D8 do usuário, 2026-11-30).

**Estado**: lotes 0–7 implementados e revisados (2026-12-03) no branch `feat/dedup-oferta` (schema v5, presença por Monitoramento, estado da oferta, gravação deduplicada, cascata, push de queda de preço). No banco medido, ~97% das linhas de `oferta` repetiam o estado anterior; com a deduplicação, uma verificação sem mudanças não grava nenhuma linha nova em `oferta`.

**Ao subir para produção**:
- O banco do ar hoje ainda é v3: no primeiro boot ele é **arquivado** (`ofertas-v2.db`) e nasce v5 vazio (Q10). Bancos v4 com dados migram no lugar, com backup `ofertas-pre-v5.db` (reaproveitado se já existir, para não acumular cópias se a migração falhar a cada boot).
- Acompanhar por ~1 semana: estados novos por dia (alto = campo ruidoso na chave de estado, risco 1/2 do desenho) e quedas de preço por dia (alto = erro de extração de preço, risco 3).
- Rollback: código anterior roda sobre o banco v5 (preço atual fica o da descoberta até voltar); ou restaurar o backup `-pre-v5`.

**Questão em aberto**: se as quedas falsas incomodarem, aplicar um piso percentual (avaliado e adiado na D8).

---

## Histórico

| Data | Notas |
|------|-------|
| 2026-07-07 | Sessão de domain modeling inicial — perguntas abertas registradas |
| 2026-10-21 | Sessão de grill (aba Ofertas): backlog de normalização de localização/UF (seção 6); SQLite decidido para o histórico de ofertas |
| 2026-11-05 | Exclusão de ofertas aprovada (`DESENHO_EXCLUSAO_OFERTAS.md`); detecção automática de fechamento virou backlog (seção 7) |
| 2026-11-30 | Deduplicação de oferta (`DESENHO_DEDUP_OFERTA.md`): schema v5, presença por Monitoramento, estado da oferta e push de queda de preço implementados; acompanhamento pós-deploy na seção 8 |
| 2026-12-03 | Revisão do PR de deduplicação: link repetido na verificação, UF ao mudar de cidade, push sem preço, migração v5 em `migracao_v5.py`, backup reaproveitado, payload do push enxuto; detalhes em `DESENHO_DEDUP_OFERTA.md` §15 |
