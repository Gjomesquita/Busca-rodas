# Análise Técnica - Buscador de Veículos

## 📋 Sumário Executivo

O projeto **Buscador de Veículos** é uma aplicação full-stack para raspagem, comparação e exibição de anúncios de veículos de múltiplas plataformas. A arquitetura segue um padrão cliente-servidor containerizado, com separação clara entre camadas de back-end (Python) e front-end (React).

---

## 1. 🏗️ Levantamento da Estrutura e Tecnologias

### 1.1 Organização de Pastas e Arquivos

```
Buscador de Veiculos/
├── Scraper/                           # Back-end (Python/FastAPI)
│   ├── api.py                         # API REST (FastAPI)
│   ├── main.py                        # Orquestração da raspagem
│   ├── notification_service.py        # Serviço de notificações push
│   ├── difference_detector.py         # Detecção de diferenças
│   ├── Dockerfile.scraper             # Container do scraper
│   ├── requirements.txt               # Dependências Python
│   ├── config/
│   │   ├── parameters.json            # Parâmetros de busca
│   │   └── site_patterns.json         # Padrões de sites
│   ├── engines/                       # Núcleo de raspagem
│   │   ├── adaptive_scraper.py        # Motor de raspagem adaptativo
│   │   ├── pattern_manager.py         # Gerenciador de padrões
│   │   └── info_extract_helper.py     # Auxiliar de extração
│   ├── results/
│   │   ├── resultados.json            # Resultados brutos
│   │   └── scrape_history.json        # Histórico de raspagens
│   ├── debug/                         # HTMLs para debug
│   └── subscriptions.json             # Subscriptions de notificação
│
├── web-interface/                     # Front-end (React/Vite)
│   ├── src/
│   │   ├── App.jsx                    # Componente raiz
│   │   ├── App.css                    # Estilos globais
│   │   ├── index.js                   # Entry point
│   │   ├── components/                # Componentes reutilizáveis
│   │   │   ├── FilterBar.jsx
│   │   │   ├── ParametersForm.jsx
│   │   │   ├── ResultsGrid.jsx
│   │   │   ├── VehicleCard.jsx
│   │   │   └── NotificationSettings.jsx
│   │   ├── hooks/
│   │   │   └── UseFilters.jsx         # Hook customizado de filtros
│   │   ├── services/
│   │   │   ├── cronService.js         # Serviço de agendamento
│   │   │   └── notificationService.js # Serviço de notificações
│   │   ├── utils/
│   │   │   └── formatters.js          # Funções utilitárias
│   │   └── interfaces/                # Tipos/interfaces
│   ├── public/
│   │   └── sw.js                      # Service Worker
│   ├── package.json
│   ├── vite.config.js
│   ├── Dockerfile.web
│   └── index.html
│
├── android-app/                       # App nativo Android (Kotlin/Gradle)
│   ├── app/
│   ├── build.gradle
│   ├── gradle.properties
│   └── settings.gradle
│
├── docker-compose.yml                 # Orquestração de containers
├── package.json                       # Root package.json (web-push)
├── README.md                          # Documentação principal
├── NOTIFICATIONS_README.md            # Doc. de notificações
└── historico resultados/              # Histórico de buscas
```

### 1.2 Stack de Tecnologias

#### **Back-end (Scraper)**
| Tecnologia | Versão | Propósito |
|------------|--------|----------|
| Python | 3.9+ | Linguagem base |
| FastAPI | Latest | Framework REST |
| Uvicorn | Latest | ASGI Server |
| BeautifulSoup4 | Latest | Parsing HTML |
| curl_cffi | Latest | Requisições HTTP com anti-bot |
| aiohttp | Latest | Cliente HTTP async |
| APScheduler | Latest | Agendamento de tarefas |
| pywebpush | Latest | Push notifications |
| cryptography | Latest | Criptografia |

#### **Front-end (Web Interface)**
| Tecnologia | Versão | Propósito |
|------------|--------|----------|
| React | ^18.2.0 | Framework UI |
| Vite | ^4.4.5 | Build tool |
| Node.js | 18 | Runtime |
| web-push | ^3.6.7 | Cliente de notificações |

#### **Mobile (Android)**
| Tecnologia | Propósito |
|------------|----------|
| Kotlin | Linguagem |
| Gradle | Build system |
| Hilt | Injeção de dependências |

#### **Infraestrutura**
| Tecnologia | Propósito |
|------------|----------|
| Docker | Containerização |
| Docker Compose | Orquestração |

### 1.3 Dependências Principais

**Scraper (requirements.txt):**
```
aiohttp              # Requisições HTTP assincronas
beautifulsoup4       # Parsing e navegação de HTML
curl_cffi            # Contorno de proteção anti-bot
fastapi              # Framework REST
uvicorn              # ASGI Server
apscheduler          # Agendador de tarefas
pywebpush            # Notificações push
cryptography         # Criptografia para notificações
```

**Web Interface (package.json):**
```json
{
  "dependencies": {
    "react": "^18.2.0",
    "react-dom": "^18.2.0"
  },
  "devDependencies": {
    "@vitejs/plugin-react": "^4.0.3",
    "vite": "^4.4.5",
    "@types/react": "^18.2.15",
    "@types/react-dom": "^18.2.7"
  }
}
```

**Root (package.json):**
```json
{
  "dependencies": {
    "web-push": "^3.6.7"
  }
}
```

### 1.4 Arquivos de Configuração

| Arquivo | Localização | Propósito |
|---------|------------|----------|
| `docker-compose.yml` | Raiz | Orquestração de serviços |
| `Dockerfile.scraper` | `/Scraper` | Container do back-end |
| `Dockerfile.web` | `/web-interface` | Container do front-end |
| `parameters.json` | `/Scraper/config` | Modelos e critérios de busca |
| `site_patterns.json` | `/Scraper/config` | Padrões CSS/XPath dos sites |
| `vite.config.js` | `/web-interface` | Configuração do Vite |
| `package.json` | Múltiplos locais | Gerenciamento de dependências |
| `requirements.txt` | `/Scraper` | Dependências Python |

### 1.5 Separação de Responsabilidades

- **Monorepo** com pastas distintas:
  - `/Scraper` → Back-end independente
  - `/web-interface` → Front-end independente
  - `/android-app` → App nativo (em paralelo)
- Comunicação via **API REST** (FastAPI)
- Containerização de cada serviço

---

## 2. 🏛️ Arquitetura e Design

### 2.1 Arquitetura Geral

```
┌─────────────────────────────────────────────────────────────┐
│                     CLIENTE (Web/Mobile)                     │
└──────────────────────┬──────────────────────────────────────┘
                       │ HTTP/REST
                       ▼
┌─────────────────────────────────────────────────────────────┐
│                    CAMADA APRESENTAÇÃO                       │
│  React + Vite + Service Worker (PWA capabilities)           │
│  - FilterBar | ResultsGrid | VehicleCard | etc.             │
└──────────────────────┬──────────────────────────────────────┘
                       │ Fetch API / Axios
                       ▼
┌─────────────────────────────────────────────────────────────┐
│                    CAMADA API (FastAPI)                      │
│  - GET /results → Resultados em cache                       │
│  - POST /scrape → Dispara raspagem assincronas              │
│  - GET/POST /notifications → Gerencia subscriptions         │
│  - CORS habilitado para localhost                           │
└──────────────────────┬──────────────────────────────────────┘
                       │ Orquestração de tarefas
                       ▼
┌─────────────────────────────────────────────────────────────┐
│                   CAMADA DE NEGÓCIO                          │
│  - AdaptiveScraper (motor principal)                        │
│  - DifferenceDetector (detecção de novos itens)             │
│  - NotificationService (envia notificações)                 │
│  - APScheduler (tarefas agendadas)                          │
└──────────────────────┬──────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────┐
│               CAMADA DE DADOS & INTEGRAÇÕES                  │
│  - PatternManager (patterns.json)                           │
│  - InfoExtractHelper (extração de dados)                    │
│  - Sistema de Arquivos (resultados.json, history.json)      │
│  - Web Push (notificações externas)                         │
│  - Sites externos (OLX, Mercado Livre, etc.)                │
└─────────────────────────────────────────────────────────────┘
```

**Tipo de Arquitetura:** Cliente-Servidor com separação em camadas (Layered + Event-driven)

### 2.2 Front-end (React/Vite)

#### **Estrutura de Componentes**

```
App (Estado Global)
├── FilterBar
│   └── Filtros de busca (texto, site, preço)
├── ParametersForm
│   └── Configuração de parâmetros de busca
├── ResultsGrid
│   └── VehicleCard (componente iterado)
│       └── Card individual de veículo
├── NotificationSettings
│   └── Gerenciamento de notificações push
└── Tabs
    ├── Search (busca e resultados)
    ├── Parameters (configuração)
    └── Notifications (preferências)
```

#### **Gerenciamento de Estado**

- **React Hooks:**
  - `useState`: Controla estado local de componentes
  - `useMemo`: Otimiza filtragem/ordenação de resultados
  - `useEffect`: Carrega resultados iniciais

- **Estado Global no App:**
  ```javascript
  const [loading, setLoading] = useState(false);
  const [results, setResults] = useState([]);
  const [activeTab, setActiveTab] = useState('search');
  const [filters, setFilters] = useState({...});
  ```

- **Hook Customizado:**
  - `UseFilters.jsx`: Lógica reutilizável de filtragem

#### **Roteamento**
- Não usa React Router (single-page com abas)
- Navegação por estado (`activeTab`)

#### **Comunicação com API**
```javascript
const API_BASE = import.meta.env.VITE_SCRAPER_API || 'http://localhost:8000';

// Buscar resultados
await fetch(`${API_BASE}/results`);

// Disparar raspagem
await fetch(`${API_BASE}/scrape`, { method: 'POST' });
```

#### **Recursos PWA**
- Service Worker (`/public/sw.js`)
- Notificações push
- `web-push` para gestão de subscriptions

### 2.3 Back-end (FastAPI/Python)

#### **Arquitetura em Camadas**

**Camada 1: API (api.py)**
```python
# Endpoints REST
@app.get("/health")                  # Health check
@app.get("/results")                 # Retorna últimos resultados
@app.post("/scrape")                 # Dispara raspagem
@app.post("/notifications/subscribe") # Registra notificação
@app.get("/notifications/subscriptions") # Lista subscriptions

# Middleware CORS
# Agendador de tarefas (APScheduler)
```

**Camada 2: Orquestração (main.py)**
```python
async def main():
    # 1. Carrega parâmetros de busca
    params = load_parameters()
    
    # 2. Inicializa scraper
    scraper = AdaptiveScraper()
    
    # 3. Obtém lista de sites
    sitesToSearch = PatternManager().get_all_sites()
    
    # 4. Executa raspagem assincronas em paralelo
    tasks = [scraper.scrape_site(site_name, params) for site_name in sitesToSearch]
    results_per_site = await asyncio.gather(*tasks)
    
    # 5. Agrega e salva resultados
    save_results(all_results)
```

**Camada 3: Serviços (Engines)**

1. **AdaptiveScraper** (`engines/adaptive_scraper.py`)
   - Motor principal de raspagem
   - Responsabilidades:
     - Construir URLs de busca
     - Fazer requisições HTTP (curl_cffi)
     - Parsear HTML (BeautifulSoup)
     - Extrair dados estruturados

2. **PatternManager** (`engines/pattern_manager.py`)
   - Gerencia padrões de sites
   - Carrega `site_patterns.json`
   - Constrói URLs dinamicamente com templates
   - Fornece seletores CSS/XPath por site

3. **InfoExtractHelper** (`engines/info_extract_helper.py`)
   - Auxiliar de extração de informações
   - Normaliza dados extraídos
   - Valida campos obrigatórios

**Camada 4: Serviços Complementares**

1. **NotificationService** (`notification_service.py`)
   - Gerencia subscriptions Web Push
   - Envia notificações para clientes
   - Persiste subscriptions em `subscriptions.json`
   - Integra com `pywebpush`

2. **DifferenceDetector** (`difference_detector.py`)
   - Compara resultados com histórico
   - Detecta novos itens
   - Armazena hashes de ofertas
   - Mantém `scrape_history.json`

**Camada 5: Persistência**
```
/results
├── resultados.json        # Últimos resultados
└── scrape_history.json    # Histórico com hashes

/config
├── parameters.json        # Modelos, anos, localizações
└── site_patterns.json     # Padrões CSS/XPath dos sites

subscriptions.json         # Web Push subscriptions
```

#### **Fluxo de Dados**

```
Cliente (Clica "Buscar")
    ↓
POST /scrape
    ↓
api.py (_run_scrape_job)
    ↓
main.py (main())
    ├→ load_parameters() → config/parameters.json
    ├→ AdaptiveScraper.scrape_site() × N sites
    │   ├→ PatternManager.build_search_url()
    │   ├→ curl_cffi.requests.get()
    │   ├→ BeautifulSoup parsing
    │   ├→ InfoExtractHelper.extract()
    │   └→ _organize_results()
    ├→ DifferenceDetector.detect_changes()
    ├→ save_results() → results/resultados.json
    └→ NotificationService.notify_subscribers()
         ↓
    Web Push → Clientes
    ↓
GET /results
    ↓
React atualiza estado
    ↓
Re-render UI
```

#### **Padrão de Concorrência**

- **Async/Await** com `asyncio`
- Raspagem paralela de múltiplos sites
- `asyncio.gather()` com `return_exceptions=True`
- Não bloqueia API durante raspagem

```python
tasks = [scraper.scrape_site(site_name, params) for site_name in sitesToSearch]
results_per_site = await asyncio.gather(*tasks, return_exceptions=True)
```

#### **APScheduler (Tarefas Agendadas)**

```python
scheduler = AsyncIOScheduler()

# Dispara raspagem periodicamente
scheduler.add_job(
    _run_scrape_job,
    CronTrigger(hour=..., minute=...),  # Configurável
    id='scrape_job'
)
```

### 2.4 Integração Front-end ↔ Back-end

```
HTTP REST API (JSON)
├── GET  /health                      → {"status": "ok"}
├── GET  /results                     → [{...vehicle}, ...]
├── POST /scrape                      → Dispara background job
├── GET  /notifications/subscriptions → [subscription, ...]
├── POST /notifications/subscribe     → Registra novo subscription
└── POST /notifications/unsubscribe   → Remove subscription
```

**CORS Habilitado para:**
- http://localhost:3000
- http://localhost:5173
- 127.0.0.1 (ambas as portas)
- * (wildcard - considerar remover em produção)

### 2.5 Integração com Sites Externos

**Modelo de Padrões (site_patterns.json):**

```json
{
  "sites": {
    "olx": {
      "search_url": "https://www.olx.com.br/autos/{query}",
      "query_template": "{marca}+{modelo}",
      "selectors": {
        "container": ".OLXad-list li",
        "title": ".OLXad-list__title",
        "price": ".OLXad-list__price",
        "link": ".OLXad-list__link"
      }
    },
    ...
  }
}
```

**Adaptabilidade:**
- Novos sites adicionados apenas editando `site_patterns.json`
- Scraper reutilizável via padrões
- Anti-bot: `curl_cffi` em vez de `requests` puro

---

## 3. 📦 Docker & Orquestração

### 3.1 docker-compose.yml

```yaml
version: '3.8'  # ⚠️ OBSOLETO - remover em versões futuras

services:
  scraper:
    build:
      context: ./Scraper
      dockerfile: Dockerfile.scraper
    volumes:
      - ./Scraper:/app           # Hot reload
    ports:
      - "8000:8000"
    command: uvicorn api:app --host 0.0.0.0 --port 8000
    # environment: pode adicionar vars

  web:
    build:
      context: ./web-interface
      dockerfile: Dockerfile.web
    environment:
      - VITE_SCRAPER_API=http://localhost:8000
      - CHOKIDAR_USEPOLLING=true  # Hot reload em volumes
      - WATCHPACK_POLLING=true
    volumes:
      - ./web-interface:/usr/src/app
      - /usr/src/app/node_modules # Evita sobrescrita
    ports:
      - "5173:5173"
    command: npm run dev
    depends_on:
      - scraper

networks:
  default:
    driver: bridge
```

### 3.2 Dockerfiles

**Dockerfile.scraper:**
```dockerfile
FROM python:3.9-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8000
CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8000"]
```

**Dockerfile.web:**
```dockerfile
FROM node:18
WORKDIR /usr/src/app
COPY package.json package-lock.json ./
RUN npm ci
EXPOSE 5173
CMD ["npm", "run", "dev"]
```

### 3.3 Networking

- **Bridge network** padrão
- Comunicação entre containers:
  - `http://scraper:8000` (dentro da rede)
  - `http://localhost:8000` (host local)

---

## 4. 🔄 Fluxo de Dados Completo

```
┌─────────────────────────────────────────────────────┐
│ 1. USUÁRIO ABRE A APLICAÇÃO                        │
└──────────────┬──────────────────────────────────────┘
               ▼
┌─────────────────────────────────────────────────────┐
│ 2. React carrega (index.js → App.jsx)              │
│    - Inicializa estado com useState                │
│    - useEffect carrega resultados do /results      │
└──────────────┬──────────────────────────────────────┘
               ▼
┌─────────────────────────────────────────────────────┐
│ 3. GET /results (FastAPI)                          │
│    - Retorna resultados.json se existir            │
│    - Valida e serializa JSON                       │
└──────────────┬──────────────────────────────────────┘
               ▼
┌─────────────────────────────────────────────────────┐
│ 4. React renderiza ResultsGrid com dados          │
│    - Mapeia resultados → VehicleCard components    │
│    - Aplicar filtros via useMemo                   │
└──────────────┬──────────────────────────────────────┘
               ▼
┌─────────────────────────────────────────────────────┐
│ 5. USUÁRIO PREENCHE PARÂMETROS E CLICA "BUSCAR"   │
└──────────────┬──────────────────────────────────────┘
               ▼
┌─────────────────────────────────────────────────────┐
│ 6. POST /scrape (FastAPI - Background Job)         │
│    - Dispara _run_scrape_job() assincronamente     │
│    - Retorna imediatamente (não bloqueia)         │
└──────────────┬──────────────────────────────────────┘
               ▼
┌─────────────────────────────────────────────────────┐
│ 7. main.py: Orquestração de Raspagem              │
│    a) load_parameters() → config/parameters.json   │
│    b) PatternManager().get_all_sites() → lista     │
│    c) Para cada site: AdaptiveScraper.scrape_site()│
│       ├─ Constrói URL com PatternManager          │
│       ├─ curl_cffi.requests.get(url)              │
│       ├─ BeautifulSoup parsing                    │
│       ├─ Extrai dados com InfoExtractHelper       │
│       └─ Retorna lista de ofertas                 │
│    d) asyncio.gather() aguarda todos em paralelo  │
│    e) all_results = concatena todos os resultados │
└──────────────┬──────────────────────────────────────┘
               ▼
┌─────────────────────────────────────────────────────┐
│ 8. DifferenceDetector.detect_changes()             │
│    - Compara com scrape_history.json               │
│    - Identifica NOVAS ofertas                      │
│    - Atualiza history com hashes                   │
└──────────────┬──────────────────────────────────────┘
               ▼
┌─────────────────────────────────────────────────────┐
│ 9. save_results(all_results)                       │
│    - Escreve resultados.json com todos os dados    │
└──────────────┬──────────────────────────────────────┘
               ▼
┌─────────────────────────────────────────────────────┐
│ 10. NotificationService.notify_subscribers()       │
│     - Lê subscriptions.json                        │
│     - pywebpush envia notificações para cada um    │
│     - Clientes recebem SW message event            │
└──────────────┬──────────────────────────────────────┘
               ▼
┌─────────────────────────────────────────────────────┐
│ 11. React (opcional: Polling)                      │
│     - GET /results novamente                       │
│     - Atualiza estado com novos resultados         │
│     - Re-render automático                         │
└─────────────────────────────────────────────────────┘
```

---

## 5. 🔐 Padrões de Design & Best Practices

### 5.1 Back-end

| Padrão | Implementação | Arquivo |
|--------|--------------|---------|
| **Separation of Concerns** | Camadas distintas (API, Orquestração, Engines, Serviços) | `api.py`, `main.py`, `engines/` |
| **Adapter Pattern** | PatternManager adapta sites distintos | `engines/pattern_manager.py` |
| **Strategy Pattern** | AdaptiveScraper escolhe estratégia por site | `engines/adaptive_scraper.py` |
| **Observer Pattern** | NotificationService notifica subscribers | `notification_service.py` |
| **Factory Pattern** | DifferenceDetector cria hashes de ofertas | `difference_detector.py` |
| **Async/Await** | Concorrência não-bloqueante | `main.py` (asyncio) |
| **Dependency Injection** | Services inicializados com dependências | `api.py` |

### 5.2 Front-end

| Padrão | Implementação | Arquivo |
|--------|--------------|---------|
| **Component-based** | Reutilização de componentes | `/components` |
| **Container/Presentational** | App como container, componentes apresentacionais | `App.jsx` + `components/` |
| **Custom Hooks** | Lógica reutilizável | `hooks/UseFilters.jsx` |
| **Props Drilling** | Passa estado via props | Componentes iterados |
| **Memoization** | Otimização de re-renders | `useMemo` em App.jsx |
| **Service Layer** | Lógica de negócio separada | `services/` |

### 5.3 Outros Padrões

| Padrão | Uso |
|--------|-----|
| **MVC-like** | API (Controller) → Services (Model) → Data Layer |
| **Layered Architecture** | Separação de responsabilidades em camadas |
| **Event-Driven** | Notificações push como eventos |
| **Repository Pattern** | Abstração de persistência (JSON files) |

---

## 6. 🗄️ Gerenciamento de Dados

### 6.1 Estrutura de Dados

**resultados.json:**
```json
[
  {
    "id": "unique-hash",
    "titulo": "Honda Civic 2015",
    "preco": 45000,
    "site": "olx",
    "link": "https://...",
    "localizacao": "São Paulo - SP",
    "imagem": "https://...",
    "ano": 2015,
    "km": 120000,
    "combustivel": "Gasolina"
  }
]
```

**scrape_history.json:**
```json
{
  "last_scrape": "2025-03-27T10:30:00",
  "last_hash": "abc123def456",
  "last_count": 234,
  "scrape_timestamps": [
    "2025-03-27T10:30:00",
    "2025-03-27T09:00:00"
  ]
}
```

**parameters.json:**
```json
[
  {
    "marca": "Honda",
    "modelo": "Civic",
    "ano_min": 2010,
    "ano_max": 2023,
    "preco_min": 30000,
    "preco_max": 80000,
    "localizacao": "São Paulo"
  }
]
```

**site_patterns.json:**
```json
{
  "sites": {
    "olx": {
      "search_url": "https://www.olx.com.br/...",
      "query_template": "{marca}+{modelo}",
      "selectors": {...}
    }
  }
}
```

### 6.2 Persistência

- **File-based storage** (JSON)
- Sem banco de dados (simplicidade)
- Histórico mantido em `scrape_history.json`
- Hashes para deduplicação

---

## 7. 🚀 Fluxo de Implantação

### 7.1 Desenvolvimento Local

```bash
# Terminal 1: Back-end
cd Scraper
python -m venv venv
source venv/bin/activate  # ou venv\Scripts\activate no Windows
pip install -r requirements.txt
uvicorn api:app --reload

# Terminal 2: Front-end
cd web-interface
npm install
npm run dev

# Terminal 3: Android (opcional)
cd android-app
./gradlew build
```

### 7.2 Docker Compose

```bash
# Na raiz do projeto
docker-compose build
docker-compose up

# Acesso:
# - Front-end: http://localhost:5173
# - Back-end API: http://localhost:8000
```

### 7.3 Produção (Melhorias Necessárias)

1. **Remover `version: '3.8'`** do docker-compose.yml
2. **Remover CORS wildcard** (`*`)
3. **Adicionar variáveis de ambiente**
4. **Implementar logging estruturado**
5. **Usar reverse proxy** (Nginx)
6. **SSL/TLS certificates**
7. **Database** (SQLite, PostgreSQL) para histórico
8. **API authentication** (JWT)
9. **Rate limiting** e throttling
10. **Health checks** mais robustos

---

## 8. 📊 Matriz de Responsabilidades

| Componente | Responsabilidade | Tecnologia |
|-----------|-----------------|-----------|
| **api.py** | Expor endpoints REST | FastAPI |
| **main.py** | Orquestrar raspagem | asyncio |
| **AdaptiveScraper** | Raspar dados | BeautifulSoup + curl_cffi |
| **PatternManager** | Gerenciar padrões de sites | JSON |
| **NotificationService** | Enviar notificações | pywebpush |
| **DifferenceDetector** | Detectar novidades | Hashes MD5 |
| **App.jsx** | Estado global e layout | React |
| **Components/** | UI reutilizável | React JSX |
| **Services/** | Lógica de integração | JavaScript |
| **Dockerfile** | Containerização | Docker |
| **docker-compose.yml** | Orquestração | Docker Compose |

---

## 9. 📈 Escalabilidade & Considerações

### 9.1 Gargalos Identificados

1. **Armazenamento em arquivo** → Trocar por DB
2. **Concorrência limitada** → Pool de conexões maior
3. **Sem cache** → Implementar Redis
4. **Sem autenticação** → Adicionar JWT
5. **Sem métricas** → Adicionar Prometheus/DataDog
6. **CORS permissivo** → Restricionar em produção

### 9.2 Oportunidades de Melhoria

1. **Implementar fila de tarefas** (Celery + Redis)
2. **Banco de dados** (PostgreSQL para histórico)
3. **Cache distribuído** (Redis)
4. **Monitoring** (Prometheus, Grafana)
5. **Logging centralizado** (ELK Stack)
6. **CI/CD pipeline** (GitHub Actions)
7. **Containerização de mobile** (Flutter)
8. **GraphQL** (em vez de REST)
9. **WebSockets** (para atualizações em tempo real)
10. **Machine Learning** (detecção de anomalias, previsão de preços)

---

## 10. 🔧 Configuração & Variáveis de Ambiente

### 10.1 Variáveis Necessárias

**Back-end (.env):**
```bash
PYTHON_ENV=development
API_PORT=8000
CORS_ORIGINS=http://localhost:5173
SCRAPE_SCHEDULE=0 */6 * * *  # Cron format
WEBPUSH_PRIVATE_KEY=...
WEBPUSH_PUBLIC_KEY=...
```

**Front-end (.env):**
```bash
VITE_SCRAPER_API=http://localhost:8000
VITE_ENV=development
```

**Docker (.env):**
```bash
NODE_ENV=development
PYTHON_ENV=development
```

---

## 11. 📝 Documentação Adicional

- **NOTIFICATIONS_README.md** → Como implementar notificações push
- **Scraper/README.txt** → Instruções específicas do scraper
- **web-interface/README.md** → Setup do front-end
- **android-app/README.md** → Build do app Android

---

## 12. 🎯 Checklist para Reconstrução

### Essencial
- [ ] Python 3.9+ instalado
- [ ] Node.js 18+ instalado
- [ ] Docker e Docker Compose instalados
- [ ] Estrutura de pastas criada
- [ ] `requirements.txt` no `/Scraper`
- [ ] `package.json` nos diretórios Node.js
- [ ] `docker-compose.yml` configurado

### Back-end
- [ ] FastAPI app criado
- [ ] Engines (Scraper, PatternManager, Helper)
- [ ] Services (Notification, DifferenceDetector)
- [ ] API endpoints implementados
- [ ] Dockerfile.scraper pronto

### Front-end
- [ ] Vite + React scaffolding
- [ ] Componentes criados
- [ ] Hooks customizados
- [ ] Services de integração
- [ ] Dockerfile.web pronto

### Integração
- [ ] docker-compose build funcional
- [ ] Endpoints API testados
- [ ] CORS configurado
- [ ] Volumes de desenvolvimento funcionando

---

## 🔗 Conclusão

O **Buscador de Veículos** é uma arquitetura modular e escalável com:

✅ **Separação clara** de responsabilidades  
✅ **Padrões de design** consolidados  
✅ **Containerização** completa  
✅ **Concorrência assincronas** eficiente  
✅ **Extensibilidade** via padrões (novos sites sem código novo)  
✅ **Notificações em tempo real** (Web Push)  
✅ **PWA-ready** (Service Workers)  

📌 **Próximos passos recomendados:**
1. Implementar banco de dados (PostgreSQL)
2. Adicionar autenticação (JWT)
3. Configurar CI/CD (GitHub Actions)
4. Implementar cache distribuído (Redis)
5. Adicionar testes automatizados (pytest, Jest)

---

**Versão:** 1.0  
**Data:** 27 de Março de 2025  
**Status:** Análise Completa
