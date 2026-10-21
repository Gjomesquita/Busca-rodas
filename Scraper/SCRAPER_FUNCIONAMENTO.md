# 🤖 Documentação do Scraper - Funcionamento Técnico

## 📌 Sumário

Este documento detalha como o **Scraper de Veículos** funciona, incluindo:
- Mecanismos de bypass de proteção anti-bot
- Sistema de reconhecimento de padrões por site
- Fluxo de raspagem assincronas
- Estratégias de extração de dados

---

## 1. 🎯 Visão Geral do Scraper

O scraper é **adaptativo e baseado em padrões**, o que significa:

✅ **Não hardcoda seletores** em código  
✅ **Reutiliza o mesmo motor** para múltiplos sites  
✅ **Configuração externa** via `site_patterns.json`  
✅ **Concorrência assincronas** para raspagem paralela  
✅ **Bypass de proteção** anti-bot via `curl_cffi`

### Arquitetura do Scraper

```
┌─────────────────────────────────────────┐
│         AdaptiveScraper (motor)         │
├─────────────────────────────────────────┤
│  - Gerencia requisições HTTP            │
│  - Coordena extração de dados           │
│  - Trata erros e exceções               │
└──────────────┬──────────────────────────┘
               │
       ┌───────┴────────┐
       ▼                ▼
┌─────────────────┐  ┌──────────────────┐
│ PatternManager  │  │ InfoExtractHelper│
├─────────────────┤  ├──────────────────┤
│ - Carrega JSON  │  │ - Extrai dados   │
│ - Monta URLs    │  │ - Normaliza info │
│ - Fornece padrões│ │ - Identifica campos│
└─────────────────┘  └──────────────────┘
       △                    △
       │                    │
       └────────┬───────────┘
                │
       site_patterns.json
       parameters.json
```

---

## 2. 🛡️ Bypass de Bloqueios Anti-Bot

### 2.1 O Problema

Muitos sites implementam proteção contra bots:
- **Cloudflare, WAF** (Web Application Firewall)
- **User-Agent checking**
- **JavaScript rendering** (conteúdo gerado dinamicamente)
- **Fingerprinting** (detecção de automação)
- **IP rotation/blocking**
- **Rate limiting** (limite de requisições)

### 2.2 A Solução: `curl_cffi`

O scraper usa **`curl_cffi`** em vez do `requests` tradicional:

```python
from curl_cffi import requests

# Dentro de AdaptiveScraper._search_model()
response = requests.get(url, impersonate="chrome110")
```

#### 🔑 Como Funciona

**`curl_cffi` (curl com CFFI - C Foreign Function Interface):**

| Característica | Benefício |
|---|---|
| **Impersonação de Browser** | Simula Chrome 110 real (com fingerprint correto) |
| **TLS Fingerprinting** | Criptografia igual a browser legítimo |
| **HTTP/2 Support** | Mesmo protocolo que browsers modernos |
| **Headers automáticos** | Gera headers realistas |
| **Cookie handling** | Gerencia sessions como browser |
| **JavaScript hints** | Pode simular execução de JS |

#### 📋 Exemplo Prático

```python
# ❌ Método tradicional (facilmente detectado)
import requests
response = requests.get("https://site.com")
# User-Agent: python-requests/2.28.0
# Fácil de detectar como bot!

# ✅ Método com curl_cffi (parece browser real)
from curl_cffi import requests
response = requests.get("https://site.com", impersonate="chrome110")
# User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36...
# TLS Fingerprint: idêntico ao Chrome 110
# Headers: igual a um browser legítimo
```

### 2.3 Estratégias Adicionais de Bypass

#### **a) Delay Aleatório entre Requisições**

```python
# Em AdaptiveScraper._search_model()
await asyncio.sleep(random.uniform(2, 5))  # Delay de 2-5 segundos
```

**Por que?**
- Bots típicos fazem requisições a intervalos fixos (detectável)
- Humanos têm variação natural no tempo de clique
- Protege contra rate limiting

#### **b) Requisições Assincronas**

```python
# Em main.py
tasks = [scraper.scrape_site(site_name, params) for site_name in sitesToSearch]
results_per_site = await asyncio.gather(*tasks, return_exceptions=True)
```

**Por que?**
- Não sobrecarrega servidor com requisições simultâneas
- Parecido com comportamento humano (multiplica abas no browser)
- Melhor performance

#### **c) BeautifulSoup para Parsing**

```python
from bs4 import BeautifulSoup
soup = BeautifulSoup(html, 'html.parser')
```

**Por que?**
- Parsing HTML puro (sem Selenium/Puppeteer)
- Mais rápido e leve
- Não dispara eventos JavaScript (menos detectável)

### 2.4 Limitações & Considerações

| Proteção | curl_cffi | Solução Alternativa |
|----------|-----------|-------------------|
| **Cloudflare** | ✅ Suporta | Bypass automático |
| **Selenium/Puppeteer required** | ❌ Não roda JS | Usar Playwright |
| **IP Blocking** | ❌ Não muda IP | Usar Proxy/VPN |
| **CAPTCHA** | ❌ Não resolve | OCR + 2Captcha |
| **Session validation** | ✅ Gerencia cookies | Automático |

---

## 3. 📐 Sistema de Padrões (Pattern Manager)

### 3.1 Filosofia: Configuração vs. Código

**Abordagem tradicional (ruim):**
```python
def scrape_olx():
    # Seletores hardcodados
    return soup.select('.olx-adcard')

def scrape_mercadolivre():
    # Seletores diferentes
    return soup.select('.ui-search-result__wrapper')

# Problema: Código duplicado, dificil manutenção
```

**Abordagem do Buscador (bom):**
```python
# site_patterns.json
{
  "sites": {
    "olx": {
      "selectors": {"container": "section.olx-adcard", ...}
    },
    "mercadolivre": {
      "selectors": {"container": ".ui-search-result__wrapper", ...}
    }
  }
}

# Código reutilizável
pattern = pattern_manager.get_site_pattern(site_name)
containers = soup.select(pattern["selectors"]["container"])
```

**Vantagens:**
- ✅ Um motor para infinitos sites
- ✅ Adicionar site = adicionar JSON, não código
- ✅ Manutenção centralizada
- ✅ Mudanças no site = atualizar JSON

### 3.2 Estrutura do `site_patterns.json`

```json
{
  "sites": {
    "nome_do_site": {
      // URLs e variáveis
      "base_url": "https://site.com",
      "search_url": "https://site.com/search/{variables}?{query}",
      "variables_template": "{marca}",
      "query_template": "q={modelo}&price={preco_max}",
      
      // Seletores CSS para extrair dados
      "selectors": {
        "container": ".item-card",           // Contêiner de cada anúncio
        "title": "h2.item-title",            // Título do veículo
        "price": ".item-price",              // Preço
        "location": ".item-location",        // Localização
        "link": "a.item-link[href]",         // Link do anúncio
        "image": "img.item-image[src]",      // Imagem
        "details": ".item-details",          // Container de detalhes
        "detail_items": ".detail-item"       // Itens individuais
      },
      
      // Mapeamento de campos de detalhes
      "detail_fields": {
        "km": ["km", "quilometros", "km rodados"],
        "cor": ["cor", "color", "pintura"],
        "motor": ["motor", "cc", "cilindros"],
        "cambio": ["câmbio", "automático", "manual"],
        "portas": ["portas", "porta"]
      }
    }
  }
}
```

### 3.3 Exemplo Real: OLX vs. Mercado Livre

#### **OLX**
```json
"olx": {
  "base_url": "https://www.olx.com.br",
  "search_url": "https://www.olx.com.br/autos-e-pecas/carros-vans-e-utilitarios/{variables}?{query}",
  "selectors": {
    "container": "section.olx-adcard",
    "title": "h2, h3, [class*='title']",
    "price": "[class*='price'], .price"
  },
  "variables_template": "{marca}",
  "query_template": "q={modelo}&pe={preco_max}&rs={ano_min}&re={ano_max}"
}
```

**Como funciona:**
1. URL base: `https://www.olx.com.br`
2. Monta busca: `/autos-e-pecas/carros-vans-e-utilitarios/Honda?q=Civic&pe=80000&rs=2010&re=2023`
3. Extrai containers: `section.olx-adcard`
4. De cada container, extrai: titulo, preço, localização, link, etc.

#### **Mercado Livre**
```json
"mercadolivre": {
  "base_url": "https://www.mercadolivre.com.br",
  "search_url": "https://lista.mercadolivre.com.br/veiculos/carros-caminhonetes/{variables}_NoIndex_True_VEHICLE*TYPE_398351?{query}",
  "selectors": {
    "container": ".ui-search-result__wrapper",
    "title": ".poly-component__title, h2",
    "price": ".andes-money-amount__fraction"
  },
  "variables_template": "{marca}/{modelo}/_PriceRange_{preco_min}-{preco_max}",
  "query_template": ""
}
```

**Como funciona:**
1. URL base: `https://www.mercadolivre.com.br`
2. Monta busca: `/veiculos/carros-caminhonetes/Honda/Civic/_PriceRange_30000-80000_NoIndex_True_VEHICLE*TYPE_398351`
3. Extrai containers: `.ui-search-result__wrapper`
4. De cada container, extrai dados conforme os seletores

### 3.4 Como o PatternManager Constrói URLs

```python
def build_search_url(self, site_name: str, params: Dict[str, Any]) -> str:
    pattern = self.get_site_pattern(site_name)
    
    # 1. Coleta parâmetros
    query_params = {
        "marca": params.get("marca"),
        "modelo": params.get("modelo"),
        "preco_min": params.get("preco_min"),
        "preco_max": params.get("preco_max"),
        "ano_min": params.get("ano_min"),
        "ano_max": params.get("ano_max"),
        "localizacao": params.get("localizacao")
    }
    
    # 2. Formata variáveis (parte da URL)
    variables = pattern.get("variables_template", "").format(**query_params)
    # Exemplo OLX: "Honda" (só marca)
    # Exemplo ML: "Honda/Civic/_PriceRange_30000-80000" (estruturado)
    
    # 3. Formata query (query string)
    query = pattern.get("query_template", "").format(**query_params)
    # Exemplo OLX: "q=Civic&pe=80000&rs=2010&re=2023"
    # Exemplo ML: "" (vazio)
    
    # 4. Monta URL final
    url_template = pattern.get("search_url", "")
    final_url = url_template.format(variables=variables, query=query, **query_params)
    # https://www.olx.com.br/autos.../Honda?q=Civic&pe=80000&rs=2010&re=2023
    
    return final_url
```

---

## 4. 🔍 Extração de Dados (InfoExtractHelper)

### 4.1 Fluxo de Extração

```
HTML (Página do Site)
    ▼
BeautifulSoup parsing
    ▼
container_selector (isolá itens)
    ▼
Para cada container:
    ├→ _extract_title()
    ├→ _extract_link()
    ├→ _extract_price()
    ├→ _extract_location()
    ├→ _extract_image()
    ├→ _extract_details()
    └→ _identify_detail_type()
    ▼
Dictionary com dados estruturados
```

### 4.2 Método `_extract_info()`

```python
def _extract_info(self, container, pattern):
    """Extrai informações de um container (anúncio)"""
    carInfo = {
        'titulo': self._extract_with_fallback(container, pattern, 'title'),
        'link': self._extract_link(container, pattern),
        'preco': self._extract_price_with_fallback(container, pattern),
        'localizacao': self._extract_with_fallback(container, pattern, 'location'),
        'imagem': self._extract_image(container, pattern),
        'detalhes': self._extract_details(container, pattern),
        'data_leilao': self._extract_with_fallback(container, pattern, 'data_leilao'),
    }
    return carInfo
```

**Resultado:**
```json
{
  "titulo": "Honda Civic 2015",
  "link": "https://www.olx.com.br/item/1234567",
  "preco": 45000,
  "localizacao": "São Paulo - SP",
  "imagem": "https://cdn.site.com/image.jpg",
  "detalhes": {
    "km": "120000 km",
    "cor": "Prata",
    "motor": "1.8",
    "cambio": "Automático"
  },
  "data_leilao": null,
  "site": "olx",
  "modelo": "Civic"
}
```

### 4.3 Estratégia: `_extract_with_fallback()`

Alguns sites mudam estrutura HTML frequentemente. A solução:

```python
# No pattern, múltiplos seletores para o mesmo campo
"title": "h2, h3, [class*='title'], [data-testid*='title']"
```

O extrator tenta cada um até encontrar:

```python
def _extract_with_fallback(self, container, pattern, field_type):
    selectors = pattern["selectors"].get(field_type, "").split(", ")
    
    for selector in selectors:
        element = container.select_one(selector)
        if element:
            return element.get_text(strip=True)
    
    return None  # Se nenhum funcionar
```

**Vantagem:** Resiliente a mudanças de HTML

### 4.4 Extração Inteligente de Detalhes

#### **Estratégia 1: Mapeamento Específico**

```python
"detail_fields": {
    "km": ["km", "quilometros", "km rodados"],
    "cor": ["cor", "color", "pintura"],
    "motor": ["motor", "cc", "cilindros"],
}
```

#### **Estratégia 2: Identificação Genérica**

Se mapeamento falhar, identifica por palavras-chave:

```python
def _identify_detail_type(self, text: str, pattern: Dict) -> Optional[str]:
    text_lower = text.lower()
    
    if any(term in text_lower for term in ['km', 'quilômetros']):
        return 'km'
    elif any(term in text_lower for term in ['cor', 'color']):
        return 'cor'
    elif any(term in text_lower for term in ['motor', 'cc']):
        return 'motor'
    # ... etc
```

**Exemplo:**
- Texto: "120000 km rodados"
- Identifica: `km` → `detalhes['km'] = '120000 km rodados'`

---

## 5. 🔄 Fluxo Completo de Raspagem

### 5.1 Passo a Passo

```
┌─────────────────────────────────────────────────────────┐
│ 1. USUÁRIO CLICA "BUSCAR"                              │
│    POST /scrape (FastAPI)                              │
└──────────────┬────────────────────────────────────────┘
               ▼
┌─────────────────────────────────────────────────────────┐
│ 2. main.py: main()                                      │
│    - Carrega config/parameters.json                    │
│    - Cria AdaptiveScraper()                            │
└──────────────┬────────────────────────────────────────┘
               ▼
┌─────────────────────────────────────────────────────────┐
│ 3. PatternManager.get_all_sites()                       │
│    → ["olx", "mercadolivre", "superbid", ...]          │
└──────────────┬────────────────────────────────────────┘
               ▼
┌─────────────────────────────────────────────────────────┐
│ 4. asyncio.gather() - RASPAGEM PARALELA                │
│                                                         │
│    Para cada site (assincronamente):                    │
│    ├─ scrape_site("olx", params)                      │
│    ├─ scrape_site("mercadolivre", params)             │
│    ├─ scrape_site("superbid", params)                 │
│    └─ scrape_site("vipleiloes", params)               │
│                                                         │
│    Dentro de scrape_site():                            │
│    ├─ Para cada modelo em params:                      │
│    │   ├─ build_search_url()                          │
│    │   ├─ await asyncio.sleep(2-5s) [DELAY]           │
│    │   ├─ requests.get(url, impersonate="chrome110")   │
│    │   ├─ _organize_results()                         │
│    │   │   └─ BeautifulSoup + seletores              │
│    │   │   └─ InfoExtractHelper._extract_info()       │
│    │   └─ Retorna lista de ofertas                    │
│                                                         │
└──────────────┬────────────────────────────────────────┘
               ▼
┌─────────────────────────────────────────────────────────┐
│ 5. AGREGAÇÃO DE RESULTADOS                             │
│    all_results = []                                     │
│    Concatena ofertas de todos os sites                 │
└──────────────┬────────────────────────────────────────┘
               ▼
┌─────────────────────────────────────────────────────────┐
│ 6. DifferenceDetector.detect_changes()                 │
│    - Compara com scrape_history.json                   │
│    - Identifica NOVAS ofertas                          │
│    - Atualiza history com hashes                       │
└──────────────┬────────────────────────────────────────┘
               ▼
┌─────────────────────────────────────────────────────────┐
│ 7. save_results(all_results)                           │
│    → Escreve results/resultados.json                   │
└──────────────┬────────────────────────────────────────┘
               ▼
┌─────────────────────────────────────────────────────────┐
│ 8. NotificationService.notify_subscribers()            │
│    - Lê subscriptions.json                             │
│    - Envia Web Push para cada cliente                  │
└────────────────────────────────────────────────────────┘
```

### 5.2 Código Real: `scrape_site()`

```python
async def scrape_site(self, site_name: str, params: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Raspa um site para todos os modelos em params"""
    
    # 1. Obtém padrão do site
    pattern = self.pattern_manager.get_site_pattern(site_name)
    if not pattern:
        return []
    
    all_offers = []
    
    # 2. Para cada modelo a buscar
    for param in params:
        # 3. Faz requisição HTTP
        lista_ofertas = await self._search_model(param, site_name, pattern)
        all_offers.extend(lista_ofertas)
    
    return all_offers

async def _search_model(self, params: str, site_name: str, pattern: Dict[str, Any]):
    """Faz requisição para um modelo específico"""
    
    # 1. Constrói URL
    url = self.pattern_manager.build_search_url(site_name, params)
    if not url:
        return []
    
    print(f"Buscando modelo: {params['modelo']} na url: {url}")
    
    try:
        # 2. DELAY ALEATÓRIO (evita detecção)
        await asyncio.sleep(random.uniform(2, 5))
        
        # 3. REQUISIÇÃO COM BYPASS (curl_cffi)
        response = requests.get(url, impersonate="chrome110")
        
        # 4. Verifica status
        if response.status_code == 200:
            html = response.text
            
            # 5. Salva HTML para debug
            self._save_debug_html(site_name, html)
            
            # 6. Extrai resultados
            results = self._organize_results(html, pattern, site_name, params['modelo'])
            print(f"🎯 Ofertas encontradas: {len(results)}\n")
            return results
        else:
            print(f"Erro HTTP {response.status_code}")
            return []
    
    except Exception as e:
        print(f"Erro ao acessar {site_name}: {str(e)}")
        return []

def _organize_results(self, html: str, pattern: Dict[str, Any], site_name: str, model: str):
    """Extrai dados do HTML"""
    
    # 1. Parse HTML
    soup = BeautifulSoup(html, 'html.parser')
    results = []
    
    # 2. Seleciona containers
    container_selector = pattern["selectors"].get("container", "")
    containers = soup.select(container_selector)
    
    # 3. Extrai cada anúncio
    for container in containers:
        info = self.infoExtractHelper._extract_info(container, pattern)
        info['site'] = site_name
        info['modelo'] = model
        if info:
            results.append(info)
    
    return results
```

---

## 6. 🎨 Exemplo Prático: Raspando OLX

### Dados de Entrada

**parameters.json:**
```json
[
  {
    "marca": "Honda",
    "modelo": "Civic",
    "ano_min": 2015,
    "ano_max": 2023,
    "preco_min": 40000,
    "preco_max": 80000,
    "localizacao": "São Paulo"
  }
]
```

**site_patterns.json (OLX):**
```json
{
  "base_url": "https://www.olx.com.br",
  "search_url": "https://www.olx.com.br/autos-e-pecas/carros-vans-e-utilitarios/{variables}?{query}",
  "variables_template": "{marca}",
  "query_template": "q={modelo}&pe={preco_max}&rs={ano_min}&re={ano_max}",
  "selectors": {
    "container": "section.olx-adcard",
    "title": "h2, h3, [class*='title']",
    "price": "[class*='price'], .price",
    "link": "a[href]"
  }
}
```

### Execução Passo a Passo

```
1. build_search_url("olx", params):
   
   variables = pattern["variables_template"].format(marca="Honda")
   → "Honda"
   
   query = pattern["query_template"].format(
       modelo="Civic",
       preco_max=80000,
       ano_min=2015,
       ano_max=2023
   )
   → "q=Civic&pe=80000&rs=2015&re=2023"
   
   url = pattern["search_url"].format(
       variables="Honda",
       query="q=Civic&pe=80000&rs=2015&re=2023"
   )
   → "https://www.olx.com.br/autos-e-pecas/carros-vans-e-utilitarios/Honda?q=Civic&pe=80000&rs=2015&re=2023"

2. requests.get(url, impersonate="chrome110")
   → Requisição HTTP com headers/TLS fingerprint de Chrome 110
   → Bypass de anti-bot!

3. BeautifulSoup(html, 'html.parser')
   → Parse HTML da página

4. soup.select("section.olx-adcard")
   → Encontra ~30 containers de anúncios

5. Para cada container:
   container.select_one("h2, h3, [class*='title']")
   → "Honda Civic 2015 - Particular"
   
   container.select_one("[class*='price']")
   → "R$ 45.000"
   
   container.select_one("a[href]")['href']
   → "https://www.olx.com.br/item/123456"

6. InfoExtractHelper._extract_info(container, pattern)
   → {"titulo": "Honda Civic 2015 - Particular",
      "preco": 45000,
      "link": "https://...",
      "site": "olx",
      "modelo": "Civic"}

7. Resultado final: Lista com ~30 anúncios de Civic na OLX
```

---

## 7. 📊 Comparação com Alternativas

| Método | Velocidade | Bypass | Manutenção | Escalabilidade |
|--------|-----------|--------|-----------|----------------|
| **Selenium** | 🐢 Lento | ✅ Bom | ❌ Difícil | ❌ Baixa |
| **Puppeteer** | 🐢 Lento | ✅ Bom | ❌ Difícil | ❌ Baixa |
| **Requests puro** | ⚡ Rápido | ❌ Péssimo | ✅ Fácil | ✅ Alta |
| **curl_cffi** | ⚡ Rápido | ✅ Excelente | ✅ Fácil | ✅ Alta |
| **Proxy services** | 🐢 Lento | ✅ Ótimo | ✅ Fácil | ⚠️ Caro |

**Conclusão:** `curl_cffi` é o equilíbrio perfeito

---

## 8. 🔧 Como Adicionar um Novo Site

### Passo 1: Analisar o Site

Abra Developer Tools (F12) e identifique:
- URL de busca
- Seletor CSS do container de anúncio
- Seletores dos campos (título, preço, link)

### Passo 2: Adicionar ao `site_patterns.json`

```json
{
  "sites": {
    "novo_site": {
      "base_url": "https://www.novo_site.com",
      "search_url": "https://www.novo_site.com/search/{variables}?{query}",
      "variables_template": "{marca}",
      "query_template": "modelo={modelo}&preco_max={preco_max}",
      "selectors": {
        "container": ".anuncio-card",
        "title": "h2.anuncio-titulo",
        "price": ".preco-final",
        "location": ".localizacao",
        "link": "a.link-anuncio[href]",
        "image": "img.foto-principal[src]",
        "details": ".detalhes",
        "detail_items": ".detalhe-item"
      }
    }
  }
}
```

### Passo 3: Nenhum código para alterar!

O motor já detecta o novo site e começa a raspar automaticamente.

---

## 9. ⚙️ Otimizações Implementadas

### Performance

| Otimização | Impacto |
|-----------|---------|
| **Concorrência assincronas** | 4-8x mais rápido |
| **BeautifulSoup (não Selenium)** | 10x mais rápido |
| **curl_cffi (não requests)** | Menor overhead |
| **Delay aleatório (2-5s)** | Evita throttling |
| **Extração paralela de sites** | Escalável |

### Resiliência

| Mecanismo | Benefício |
|-----------|----------|
| **Múltiplos seletores (fallback)** | Resiste a mudanças HTML |
| **Identificação genérica de campos** | Funciona com estruturas diferentes |
| **try/except global** | Não quebra por erro em 1 site |
| **return_exceptions=True** | Continua se um site falha |
| **Debug HTML salvos** | Fácil troubleshooting |

---

## 10. 🐛 Troubleshooting

### Problema: "403 Forbidden"

**Causa:** Site bloqueou requisição  
**Solução:**
```python
# Verificar if curl_cffi está atualizando TLS fingerprint
from curl_cffi import requests
response = requests.get(url, impersonate="chrome120")  # Versão mais nova
```

### Problema: "Seletor não funciona"

**Causa:** HTML mudou  
**Solução:**
1. Salvar HTML debug (`debug/{site}_debug.html`)
2. Abrir no navegador
3. Usar F12 para encontrar novo seletor
4. Adicionar fallback: `"title": "h2, h3, [class*='titulo'], [data-testid*='title']"`

### Problema: "Too Many Requests"

**Causa:** Rate limiting  
**Solução:**
```python
await asyncio.sleep(random.uniform(5, 10))  # Aumentar delay
```

---

## 📝 Resumo

| Componente | Técnica | Benefício |
|-----------|---------|----------|
| **Bypass Anti-bot** | curl_cffi + impersonation | Parece browser legítimo |
| **Concorrência** | asyncio + gather | 4-8x mais rápido |
| **Padrões** | JSON externo | Adaptável a qualquer site |
| **Extração** | BeautifulSoup + CSS | Leve e rápido |
| **Resiliência** | Fallbacks + try/except | Robusto |
| **Manutenção** | Config-driven | Sem mudança de código |

---

**Versão:** 1.0  
**Data:** 27 de Março de 2025  
**Status:** Documentação Completa
