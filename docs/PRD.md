# 📄 PRD — Buscador de Veículos

**Versão:** 1.0  
**Data:** 2026-07-07  
**Autor:** Product Visionary Agent  
**Status:** Aprovado

---

## 1. 🌟 Visão do Produto

### 1.1 Problema

Comprar um veículo seminovo no Brasil exige consultar **múltiplos sites** (OLX, Mercado Livre, WebMotors, iCarros, leilões) um por um, com buscas repetitivas e sem nenhuma ferramenta que agregue e compare ofertas em tempo real. O comprador perde horas alternando entre abas, refletindo filtros e pode perder oportunidades.

### 1.2 Solução

O **Buscador de Veículos** é uma plataforma **cross-plataform** (Web + Android) que:

- **Centraliza** anúncios de veículos de múltiplos sites em um só lugar
- **Automatiza** a busca com parâmetros configuráveis (marca, modelo, ano, preço, localização)
- **Notifica** o usuário em tempo real quando novas ofertas aparecem
- **Funciona offline** (dados salvos localmente)
- **É gratuito** e open-source

### 1.3 Diferenciais Competitivos

| Diferencial | Descrição |
|-------------|-----------|
| **Multi-plataforma** | Busca em OLX + Mercado Livre + Leilões simultaneamente |
| **Notificações Push** | Alerta automático de novas ofertas sem precisar abrir o app |
| **Agendamento automático** | Busca recorrente configurável (30min a 24h) |
| **Self-service** | Usuário define exatamente o que procurar |
| **Open Source** | Código aberto, sem risco de lock-in |
| **PWA + Nativo** | Web (instalável como app) + Android nativo |
| **Leilões inclusos** | Cobertura de Superbid e VIP Leilões |

---

## 2. 👥 Personas

### Persona 1: Comprador Ofertista (João, 32 anos)

- **Perfil:** Profissional CLT, procura carro seminovo há semanas
- **Dores:** Cansado de abrir 4 sites por dia, já perdeu oferta boa
- **Desejo:** Um lugar só com todos os anúncios + alerta de novas ofertas
- **Uso:** Web no PC durante o dia + notificações no celular
- **Frequência:** 3-4 buscas/dia no início, 1-2x/semana depois

### Persona 2: Caçador de Leilões (Maria, 45 anos)

- **Perfil:** Revendedora de veículos, foco em leilões
- **Dores:** Leilões são pulverizados em 5+ sites, difícil rastrear
- **Desejo:** Monitoramento automático de leilões com alerta
- **Uso:** App Android o dia todo
- **Frequência:** Buscas contínuas com agendamento a cada 30min

### Persona 3: Entusiasta de Projetos (Lucas, 28 anos)

- **Perfil:** Desenvolvedor, gosta de customizar e contribuir
- **Dores:** Nenhuma ferramenta open-source de scraping de veículos
- **Desejo:** Um projeto bem arquitetado para estudar e estender
- **Uso:** Self-host via Docker + contribuições no GitHub
- **Frequência:** Sazonal, conforme interesse

---

## 3. 🧭 Jornada do Usuário

### Fase 1: Primeiro Acesso

```
1. Abre http://localhost:5173 (ou app Android)
2. Vê tela "Buscar" com formulário de parâmetros vazio
3. Clica em "Configurações" → preenche:
   - Marca: Honda
   - Modelo: Civic
   - Ano: 2015-2023
   - Preço: R$ 40.000 - R$ 80.000
   - Localização: São Paulo
4. Salva parâmetros
5. Volta em "Buscar" → clica "Buscar Agora"
6. Vê spinner de carregamento
7. Resultados aparecem em cards com foto, título, preço, local
8. Clica "Ver Oferta" → abre site original em nova aba
```

### Fase 2: Descoberta das Notificações

```
1. Clica aba "Notificações"
2. Ativa notificações do navegador
3. Configura agendamento: "A cada 2 horas"
4. Fecha o navegador
5. 2h depois → recebe notificação push: "🚗 3 nova(s) oferta(s)!"
6. Clica na notificação → abre o app
```

### Fase 3: Uso Recorrente

```
1. Recebe notificação push de novas ofertas
2. Abre app → resultados já atualizados
3. Filtra por site (só OLX) e ordena por menor preço
4. Vê ofertas de leilão destacadas com badge
5. Clica em uma e fecha negócio
```

---

## 4. ⚙️ Funcionalidades

### 🟢 Entregues (v1.0)

| Funcionalidade | Descrição | Plataforma |
|---------------|-----------|-----------|
| Scraping OLX | Busca anúncios no OLX Carros | Backend |
| Scraping Mercado Livre | Busca anúncios no Mercado Livre | Backend |
| Scraping Superbid | Busca anúncios em leilão Superbid | Backend |
| Scraping VIP Leilões | Busca anúncios em leilão VIP Leilões | Backend |
| Bypass Anti-Bot | Impersonação Chrome 110 via curl_cffi | Backend |
| Agendamento Automático | APScheduler com expressão cron | Backend |
| Notificações Push | Web Push via pywebpush + VAPID | Backend |
| Detecção de Novidades | Diff por hash MD5 entre scrapings | Backend |
| Painel Web (React) | Interface com abas, filtros e cards | Frontend Web |
| Parâmetros Editáveis | CRUD de parâmetros de busca via UI | Frontend Web |
| Filtros | Por texto, site, localização, preço | Frontend Web |
| Ordenação | Por preço (asc/desc) | Frontend Web |
| Service Worker | PWA offline + push notifications | Frontend Web |
| Docker Compose | Orquestração completa | Infra |
| App Android (esqueleto) | Clean Arch + Room + Hilt + Compose ~90% | Mobile |

### 🟡 Em Progresso / Pendente

| Funcionalidade | Status | Esforço |
|---------------|--------|---------|
| ResultsViewModel.kt | ❗ Faltando (referenciado) | ~30 min |
| SaveParametersUseCase.kt | ❗ Faltando (referenciado) | ~15 min |
| Configuração de notificações no Android | 📝 Não implementado | ~4h |
| Filtros no Android | 📝 Parcial (DAO pronto, UI não) | ~3h |

### 🔵 Desejadas (Roadmap)

| Funcionalidade | Prioridade | Justificativa |
|---------------|-----------|---------------|
| Cadastro de múltiplas buscas | 🔥 Alta | Usuário quer monitorar vários modelos |
| Histórico de preços | 🔥 Alta | Saber se oferta está cara ou barata |
| Gráfico de tendências | 🔥 Alta | Visualizar evolução de preços |
| Compartilhar oferta | ⚡ Média | WhatsApp/email |
| Favoritar ofertas | ⚡ Média | Salvar para comparar depois |
| Scraping de mais sites (WebMotors, iCarros) | ⚡ Média | Aumentar cobertura |
| Modo escuro | 📋 Baixa | Melhoria de UX |
| Push notification no Android | 📋 Baixa | Feature nativa |
| Suporte a motos/caminhões | 📋 Baixa | Expandir vertical |
| Preço FIPE como referência | 🔥 Alta | Saber se está acima/abaixo |

---

## 5. 📊 Métricas de Sucesso

### Métricas de Negócio

| Métrica | Como Medir | Meta (3 meses) |
|---------|-----------|----------------|
| Usuários ativos semanais | Contagem de scrape requests | 100+ |
| Ofertas agregadas por busca | Média de resultados/execução | 50+ ofertas |
| Taxa de cliques em ofertas | Cliques em "Ver Oferta" / total | > 30% |
| Notificações abertas | Cliques em notification push | > 15% |
| Usuários recorrentes | Visitas após 7 dias | > 40% |

### Métricas Técnicas

| Métrica | Meta | Ferramenta |
|---------|------|-----------|
| Tempo médio de scraping | < 30s por execução | Logging |
| Taxa de sucesso de scraping | > 95% das requisições | Logging |
| Uptime da API | > 99% | Health check |
| Tamanho do APK | < 15MB | Build output |

### Métricas de Qualidade

| Métrica | Meta |
|---------|------|
| Precisão dos dados extraídos | > 90% (título, preço corretos) |
| Falsos positivos em notificações | < 5% |
| Tempo de resposta da API (GET /results) | < 200ms |

---

## 6. 🗺️ Roadmap Priorizado

### 🚀 Curto Prazo (Sprint 1-2) — *Agora*

```
[1] Corrigir build do Android (criar 2 arquivos faltantes)
[2] Adicionar banco de dados (SQLite via SQLAlchemy no backend)
[3] Substituir persistência JSON por DB
[4] Autenticação básica (JWT)
```

### ⚡ Médio Prazo (Sprint 3-6) — *Próximo trimestre*

```
[5] Scraping de WebMotors + iCarros
[6] Android app completo (notificações nativas)
[7] Múltiplas buscas simultâneas (salvar N parâmetros)
[8] Histórico de preços com gráfico
[9] Precificação FIPE como referência
[10] Deploy cloud (Railway / Render / Fly.io)
```

### 📋 Longo Prazo (Sprint 7+) — *Próximo semestre*

```
[11] App iOS (SwiftUI)
[12] ML para detecção de anomalias de preço
[13] Alertas customizados (ex: "avise se Civic EXL por < R$ 50k")
[14] Comunidade: plugins para novos sites
[15] Monetização: plano gratuito vs. premium (mais sites, maior frequência)
```

---

## 7. 🔍 Análise de Concorrência

### Concorrentes Diretos

| Concorrente | Positivo | Negativo |
|-------------|----------|----------|
| **WebMotors** | Marca forte, curadoria, fotos profissionais | Só carros de lojistas, sem leilões, sem notificações cross-site |
| **OLX** | Maior volume de anúncios (PF + PJ) | Sem filtros avançados, sem alertas inteligentes, UX pesada |
| **iCarros** | Histórico de preços, tabela FIPE | Catálogo limitado, sem leilões |
| **Mercado Livre** | Entrega integrada, confiança | Sem foco em veículos, busca genérica |
| **Superbid / VIP Leilões** | Preços baixos em leilão | UX ruim, cada um no seu site, sem agregação |

### 🏆 Vantagem Competitiva do Buscador

```
Buscador de Veículos    VS    Concorrentes
─────────────────────────────────────────────────
Multi-plataforma        │    Cada um no seu site
Leilões + PF + PJ      │    Separados
Notificações push      │    Só email (quando tem)
Open source            │    Fechado / proprietário
Self-host / Docker     │    Só SaaS
100% gratuito          │    Comissões ou anúncios
```

### Ameaças

- Sites bloquearem scraping (Cloudflare, CAPTCHA)
- Mudanças frequentes no HTML dos sites (manutenção de seletores)
- Concorrentes criarem APIs pagas para dados
- Legislação sobre scraping de dados públicos

---

## 8. ⚠️ Riscos e Mitigações

| Risco | Probabilidade | Impacto | Mitigação |
|-------|--------------|---------|-----------|
| Bloqueio por Cloudflare | Alta | Alto | curl_cffi + fallback para Playwright |
| Mudança de seletores HTML | Média | Médio | Sistema de fallback + debug HTML salvo |
| Vazamento de dados | Baixa | Alto | Sem cadastro de usuário (v1) + dados só locais |
| Dependência de sites externos | Alta | Alto | Monitoramento de health dos sites + fallback |
| Concorrente lança agregador | Média | Médio | Foco em open-source + comunidade |
| Violação de ToS dos sites | Média | Alto | Delay respeitoso (2-5s), sem sobrecarga |
| App Android não finalizado | Média | Médio | Priorizar correção no curto prazo |

---

## 9. 💡 Recomendações Estratégicas

### Imediatas (ação em 1 semana)

1. **🔧 Completar Android** — Os 2 arquivos faltantes (SaveParametersUseCase, ResultsViewModel) são o menor esforço para maior impacto. O app está 90% pronto.

2. **📦 Banco de dados no backend** — Trocar JSON files por SQLite (SQLAlchemy). JSON escala até ~1000 ofertas, depois fica lento e propenso a corrupção.

3. **🌐 Deploy cloud** — Colocar no Railway ou Fly.io. Docker já está pronto. Um link público permite compartilhar com amigos e conseguir feedback real.

### Curto Prazo (1-3 meses)

4. **📱 Android para produção** — Completar notificações nativas, filtros e publicar na Play Store (ou ao menos um APK assinado para sideload).

5. **📈 Histórico + FIPE** — Essas duas features diferenciam o produto de qualquer concorrente. "Este carro está R$ 5.000 abaixo da FIPE 📉" é um call-to-action poderoso.

6. **👥 Multi-busca** — Deixar o usuário cadastrar N parâmetros (ex: "Civic" + "Corolla" + "Cruze") e monitorar todos de uma vez.

### Médio Prazo (3-6 meses)

7. **🎯 Nicho: Leilões** — O scraping de leilões (Superbid, VIP) é o maior diferencial. Focar em expandir essa vertical: mais casas de leilão, alerta de data de leilão, lances.

8. **🌱 Comunidade open-source** — Publicar em GitHub com CONTRIBUTING.md, issues bem descritas. A comunidade pode adicionar novos sites (só JSON) sem precisar de código.

9. **🤖 ML de precificação** — Com ~6 meses de dados históricos, é possível treinar um modelo simples que alerta: "Preço anormalmente baixo" ou "Preço acima da média do mercado".

### Riscos a Monitorar

- **Legislação de scraping** no Brasil (PL 2630/2020 e similares)
- **Mudanças no OLX/Mercado Livre** que quebrem o scraping
- **Custo de hosting** se popularizar (cache + banco otimizado mitigam)

---

## 10. 📐 Estrutura de Dados (Atual vs. Recomendada)

### Atual (JSON files)

```json
// results/resultados.json — lista simples, sem índices
[{ "titulo": "...", "preco": 45000, "site": "olx" }]
```

### Recomendado (SQLite → PostgreSQL)

```sql
-- Tabela de ofertas (índices por site, preco, data)
CREATE TABLE offers (
  id TEXT PRIMARY KEY,          -- hash único
  titulo TEXT NOT NULL,
  preco REAL NOT NULL,
  localizacao TEXT,
  site TEXT NOT NULL,
  modelo TEXT NOT NULL,
  link TEXT NOT NULL,
  imagem TEXT,
  detalhes TEXT,                -- JSON
  data_leilao TEXT,
  scraped_at TIMESTAMP DEFAULT NOW(),
  fipe_price REAL,
  fipe_diff REAL,
  INDEX idx_site (site),
  INDEX idx_preco (preco),
  INDEX idx_modelo (modelo)
);

-- Tabela de histórico de preços (para gráficos)
CREATE TABLE price_history (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  offer_id TEXT NOT NULL,
  preco REAL NOT NULL,
  scraped_at TIMESTAMP DEFAULT NOW(),
  FOREIGN KEY (offer_id) REFERENCES offers(id)
);

-- Tabela de parâmetros de busca do usuário
CREATE TABLE search_parameters (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  marca TEXT NOT NULL,
  modelo TEXT NOT NULL,
  ano_min INTEGER,
  ano_max INTEGER,
  preco_min REAL,
  preco_max REAL,
  localizacao TEXT,
  active BOOLEAN DEFAULT TRUE
);
```

---

## 11. 📝 Resumo Executivo

```
Produto     : Buscador de Veículos
Tipo        : Scraper Multi-plataforma + Agregador + Notificador
Stack       : Python/FastAPI + React/Vite + Android/Kotlin
Estágio     : v0.1 funcional (backend + frontend web) + Android ~90%
Diferencial : Open source, multi-site, leilões, notificações push
Concorrência: WebMotors, OLX, iCarros (sites isolados, sem agregação)
Roadmap     : DB → Deploy → Android completo → Histórico/FIPE → ML
Time estimado p/ v1.0: 2-3 meses (1 dev full-stack)
```

---

**PRD registrado em:** 2026-07-07  
**Próxima revisão:** 2026-08-07  
**Responsável:** Product Visionary Agent
