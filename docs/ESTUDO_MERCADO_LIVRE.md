# Estudo: baixo resultado das ofertas do Mercado Livre

Data: 2026-11-30 · Escopo: fonte `mercadolivre` do Scraper (pacote Sprinter + Daily, R$ 10–80 mil)

## TL;DR

1. **Causa principal não é parâmetro: o ML está bloqueando o acesso anônimo.** Toda requisição sem
   login recebe uma página de verificação (reCAPTCHA Enterprise / `gz/account-verification`) com
   **HTTP 200**. O scraper não reconhece o desafio e grava "0 ofertas" sem erro. Desde 05/11 o ML
   não entrega nenhum anúncio.
2. **Mesmo desbloqueado, os parâmetros atuais perdem ofertas**, principalmente da Daily. A
   categoria fixa `carros-caminhonetes` exclui os anúncios cadastrados em `caminhoes` (Daily: 1
   resultado contra 8 somando as duas categorias).
3. **O teto de R$ 80 mil é o maior redutor de volume.** É o fundo do mercado: Sprinter tem 693
   anúncios sem filtro de preço e 22 até R$ 80 mil; Daily tem 234 e 1. Subir o teto é decisão de
   negócio, não correção.

## 1. Evidências do bloqueio

| Teste | Resultado |
|---|---|
| Banco (`ofertas.db`) | 5 anúncios ML em toda a história, todos Renault Master, capturados uma única vez em 05/11. Nenhum Sprinter ou Daily. No mesmo período o OLX trouxe 582. |
| `debug/mercadolivre_debug.html` | 17 KB, título "Daily \| Mercado Livre", corpo "This page requires JavaScript", script `recaptcha/enterprise.js`. 0 cards. |
| `curl_cffi` ao vivo (`chrome110` e `chrome`), URL atual e URL simples | HTTP 200, ~17 KB, desafio, 0 cards |
| API `api.mercadolibre.com/sites/MLB/search` | 403 `forbidden` |
| Navegador real **sem login** | Redireciona para `www.mercadolivre.com.br/gz/account-verification` ("Para continuar, acesse sua conta") |
| Navegador real **logado** | Listagem normal; os seletores do `site_patterns.json` encontram todos os cards |

Não ficou claro se o bloqueio é geral do ML para anônimos ou se o IP foi marcado pela frequência
do scheduler (2 requisições a cada 30 min). O fato de nem um navegador limpo passar sugere política
do site para este IP/tráfego.

### Falha de robustez no scraper

`AdaptiveScraper._search_model` considera sucesso qualquer `status_code == 200`. Uma página de
desafio vira "🎯 Ofertas encontradas: 0", que é indistinguível de "não há ofertas novas". Além
disso, `_save_debug_html` sobrescreve o arquivo a cada modelo, então só sobra o último (Daily).

## 2. Validação dos parâmetros (sessão logada, 30/11/2026)

URL gerada hoje:
`/veiculos/carros-caminhonetes/{marca}/{Modelo}/_PriceRange_{min}-{max}_NoIndex_True_VEHICLE*TYPE_398351`

### Contagens por variante (R$ 10–80 mil, salvo indicação)

| Variante | Sprinter | Daily |
|---|---:|---:|
| **Atual** (carros-caminhonetes + `VEHICLE*TYPE_398351`) | 22 | **1** |
| Sem `VEHICLE*TYPE_398351` | 22 | 1 |
| Categoria `caminhoes` | 3 | 7 |
| carros-caminhonetes + caminhoes | **25** | **8** |
| Todo `/veiculos/{modelo}` (palavra-chave, todas as categorias) | 40 | 14 |
| + `_YearRange_` (S 2005–2015 / D 2000–2015) em carros-caminhonetes | 12 | 1 |
| + ano + São Paulo (`{marca}-em-sao-paulo`) | 7 | — |
| Sem filtro de preço (carros-caminhonetes) | 693 | 234 |

### Sensibilidade ao teto de preço (`/veiculos/{modelo}`, mínimo R$ 10 mil)

| Teto | Sprinter | Daily |
|---|---:|---:|
| 80 mil | 40 | 14 |
| 100 mil | 68 | 23 |
| 120 mil | 111 | 46 |
| 150 mil | 206 | 117 |

### Achados por parâmetro

- **Categoria (`carros-caminhonetes` fixo): problema real.** A Daily é cadastrada majoritariamente
  em `caminhoes` (Daily chassi/baú/toco), e a Sprinter chassi às vezes também. Recomendo buscar
  nas duas categorias com marca no caminho.
- **`VEHICLE*TYPE_398351`: inócuo.** Não aparece nos filtros aplicados e não altera a contagem.
  Pode sair.
- **Ano: não é enviado ao ML** (o OLX envia `rs`/`re`). Sintaxe do ML: `_YearRange_{ano_min}-{ano_max}`.
  Aplicar reduz volume (Sprinter 22→12), mas alinha com o OLX e com o que o monitoramento pede.
  Hoje entram Sprinter 1997, 1998 e 2017 fora da faixa 2005–2015.
- **Localização: não é enviada** (o OLX também não envia). Sintaxe do ML: `{marca}-em-sao-paulo`
  no caminho, ou `em-sao-paulo` sem marca. Dos 22 Sprinter, 13 são de SP. Manter igual ao OLX
  (sem filtro) ou aplicar nos dois; o essencial é ser consistente.
- **Modelo com maiúscula e barra (`Sprinter/`)**: o ML redireciona para `sprinter_PriceRange…`.
  Funciona, mas custa um redirect. Usar minúsculas, sem a barra antes do `_PriceRange`.
- **O modelo funciona como palavra-chave, não como filtro de modelo.** Os filtros de modelo do ML
  são granulares (Sprinter Van / Furgão / Chasis / Chassi), então a palavra-chave é a escolha
  certa aqui.
- **`/veiculos/{modelo}` sem marca traz lixo**: sucata, plataforma elevatória, peças, Fiat Mobi,
  Honda City, Triumph Sprint. Se for usado, precisa de lista de exclusão no título.
- **Paginação**: 1 página = 48 cards. Com os volumes atuais não faz falta, mas passa a fazer se o
  teto subir (Sprinter até R$ 150 mil = 206). Sintaxe do ML: `_Desde_49`, `_Desde_97`…
- **Parsing de preço/título/link/imagem**: ok, os seletores atuais casam com o HTML logado.

## 3. Recomendações

### A. Obrigatório (independe do bloqueio)

1. **Detectar o desafio** em `_search_model`: URL final contendo `account-verification`, ou corpo
   com `captcha` e 0 cards. Tratar como erro da fonte (log, status no histórico e, idealmente,
   aviso na UI "ML bloqueado"), nunca como "0 ofertas".
2. Salvar o debug HTML por modelo (`{site}_{modelo}_debug.html`).

### B. Parâmetros (quando houver acesso)

```json
"search_url": "https://lista.mercadolivre.com.br/veiculos/{categoria}/{marca}/{modelo_path}_YearRange_{ano_min}-{ano_max}_PriceRange_{preco_min}-{preco_max}_NoIndex_True"
```

- Rodar para `categoria ∈ {carros-caminhonetes, caminhoes}` e deduplicar por link. Isso exige
  suporte a múltiplas URLs por site no `PatternManager`.
- Remover `VEHICLE*TYPE_398351`; `modelo_path` em minúsculas (slot que já existe para o OLX).
- Se não houver `ano_min`/`ano_max`, omitir o segmento `_YearRange_`.
- Rever com o usuário o teto de R$ 80 mil (tabela de sensibilidade acima).

### C. Acesso (decisão do dono do projeto)

Nenhum ajuste de parâmetro resolve o bloqueio. Opções:

| Opção | Prós | Contras |
|---|---|---|
| **API oficial com app OAuth** (developers.mercadolivre.com.br) | Caminho sancionado, estável | A busca pública devolve 403. É preciso verificar se `/sites/MLB/search` responde com token de app/usuário (o ML restringiu a busca em 2025). |
| **Navegador real com sessão do usuário** (Playwright + perfil persistente, login manual) | Logado, a listagem funciona (comprovado neste estudo) | Viola o espírito dos termos de uso; risco de bloqueio da **conta** do usuário; mais pesado (browser headful). Frequência deve cair muito (ex.: 1×/dia). |
| **Desativar o ML** no pacote até haver acesso, com aviso na UI | Honesto e sem risco | Perde a fonte |

### Implementado (Scraper, branch `fix/ml-bloqueio-parametros`)

- **A.1** `FonteBloqueadaError` em `engines/adaptive_scraper.py`. `block_markers` no padrão do ML:
  redirect para `account-verification`, ou `captcha`/"requires JavaScript" numa página sem cards.
  O scraper para na primeira URL bloqueada.
- **A.2** Debug por site+modelo(+variante): `debug/mercadolivre_sprinter_debug.html`.
- **Falha parcial visível**: o scheduler grava `ultima_falha = "parcial — mercadolivre: …"` quando
  uma fonte falha e as outras respondem. Antes isso só ia para o log.
- **B** `PatternManager.build_search_urls`: `url_variants` (uma URL por categoria, dedup por link),
  `optional_segments` (ano/preço/marca entram só se informados; limite ausente = `0`, que o ML
  trata como faixa aberta, verificado ao vivo) e slot `{modelo_slug}`.
- **Bug latente corrigido**: preços vindos do banco (`REAL`) geravam `10000.0` na URL de todas as
  fontes. Agora são normalizados para inteiro.
- URLs dos outros sites inalteradas (diff conferido). Testes: `tests/test_mercadolivre.py`.

### Sessão logada (testado em 2026-12-03) — funciona

Login feito **manualmente** pelo usuário numa janela do Chrome com perfil isolado
(`python ml_sessao.py login`); o script só lê os cookies depois que a página deixa de pedir
login e grava `Scraper/data/ml_sessao.json` (fora do git: equivale a uma senha).

- Com esses cookies o **`curl_cffi` recebe a listagem real** (HTTP 200, ~570 KB). Nenhum
  cabeçalho extra foi necessário; `chrome110` serve.
- **Mas o HTML mudou:** logado, os anúncios não vêm como cards `.ui-search-result__wrapper`, e sim
  como JSON embutido (`_n.ctx.s["nr"].q("…")` → objetos `{"id":"POLYCARD", …}`). O extrator novo
  (`engines/ml_polycard.py`) lê título, preço, local, ano/km, link e foto desse JSON, sem depender
  de classes CSS. Rodada real: **12 ofertas** (8 Sprinter + 4 Daily), com cidade/UF.
- Sessão ausente ou expirada: o motor segue anônimo, o ML devolve o desafio e a fonte falha com
  `FonteBloqueadaError` ("rode `python ml_sessao.py login` no PC").
- No Docker o login é feito no PC; o arquivo chega ao container pelo volume `./Scraper:/app`.

**Riscos que continuam valendo:** o uso automatizado da conta contraria os termos do ML e pode
levar a bloqueio da **conta** — por isso a frequência da fonte deve ser baixa (preferir `diario`
ou `6h`; cada execução faz 1 requisição por categoria e por modelo). A sessão expira e precisa de
novo login manual de tempos em tempos.

### Aviso de sessão expirada e pausa das tentativas

A validade real da sessão é decidida pelo servidor do ML: os cookies de login (`ssid`, `dsid`,
`orguserid`…) carregam datas de ~400 dias, então **não dá para avisar antes** pelas datas. A
detecção é reativa — quando o ML devolve o desafio:

1. **Episódio de bloqueio** (`fonte_estado.py`, `data/estado_fontes.json`): abre uma vez e **pausa**
   as tentativas daquela fonte (nenhuma requisição ao ML enquanto durar).
2. **Push do sistema**, persistente (`requireInteraction`, tag própria `sessao-mercado-livre`):
   um aviso na abertura do episódio e **um lembrete** a cada 6 h sem renovar
   (`FONTE_LEMBRETE_HORAS`). O lembrete aproveita as execuções agendadas, que seguem disparando.
3. **Aviso dentro do app**: faixa fixa no topo (sem botão de fechar) com o comando de renovação e
   `(!)` no título da aba, via `GET /fontes/estado` (atualiza a cada 30 s e ao voltar para a aba).
4. **Retomada automática**: ao salvar uma sessão nova (`ml_sessao.py login`) a coleta seguinte
   fecha o episódio e valida. Se o ML ainda barrar, abre outro episódio e o aviso sai de novo.
   Sem nenhuma sessão salva a fonte fica pausada em silêncio (sem push), só com a faixa.

Estados: `ativa`, `ausente` (nunca configurada), `expirada`, `renovada` (aguarda validar).

**Botão "Renovar sessão" (um clique no app).** O navegador não executa programas locais e o
backend roda no Docker, então o clique passa pelo Windows: o botão é um link `mlsessao://login`, e
um protocolo registrado na conta do usuário chama `Scraper/ml_sessao_handler.py`, que abre o login
no Chrome e salva a sessão. Instalação, uma vez por PC (só `HKEY_CURRENT_USER`, sem administrador):
`Scraper/instalar-protocolo-ml.bat` (`--remover` desfaz). Na primeira vez o Chrome pergunta se pode
abrir o link — marque "sempre permitir". Se a pasta do projeto mudar de lugar, rode o instalador de
novo. Segurança: qualquer página pode disparar um link `mlsessao://`, por isso o handler aceita só a
ação exata `login`, ignora o resto da URL e usa uma trava para não abrir várias janelas; o pior que
um link de terceiros consegue é abrir a tela de login do ML. Log em `data/ml_sessao_handler.log`.
O botão só funciona no PC onde o protocolo foi instalado (no celular, sem efeito).

Recomendação: aplicar **A** agora, testar a **API oficial** com um app registrado e, se não houver
busca disponível, **desativar o ML com aviso** em vez de manter uma fonte que sempre devolve zero.
Não recomendo tentar contornar o reCAPTCHA.
