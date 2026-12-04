"""Sessao logada do Mercado Livre (docs/ESTUDO_MERCADO_LIVRE.md).

O ML so mostra a listagem de veiculos para quem esta logado; anonimo recebe
desafio reCAPTCHA. Este modulo guarda a sessao de um login FEITO PELO
USUARIO, manualmente, e a entrega ao motor de scraping:

    python ml_sessao.py login    # abre o Chrome (perfil isolado); voce loga
    python ml_sessao.py testar   # confere se a sessao libera a listagem
    python ml_sessao.py status   # idade/estado do arquivo de sessao

- Nada digita senha nem resolve captcha: a janela e sua. O script so le os
  cookies (protocolo de depuracao do Chrome, via aiohttp) depois que a pagina
  deixa de pedir login, e fecha o navegador.
- A sessao fica em data/ml_sessao.json (fora do git: contem cookies de login
  da conta — trate como senha). No Docker o login e feito no PC e o arquivo
  chega pelo volume ./Scraper:/app.
- Sessao expira/e revogada pelo ML: o motor trata o desafio como falha da
  fonte (FonteBloqueadaError) e basta rodar `login` de novo.
"""
import asyncio
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

import aiohttp

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
SESSAO_PATH = os.environ.get('ML_SESSAO_PATH', os.path.join(DATA_DIR, 'ml_sessao.json'))
PERFIL_DIR = os.path.join(DATA_DIR, 'ml_chrome_profile')
CDP_PORT = int(os.environ.get('ML_CDP_PORT', '9223'))
URL_HOME = 'https://www.mercadolivre.com.br/'
URL_TESTE = ('https://lista.mercadolivre.com.br/veiculos/carros-caminhonetes/'
             'mercedes-benz/sprinter_PriceRange_10000-80000_NoIndex_True')
DOMINIOS_ML = ('mercadolivre.com.br', 'mercadolibre.com', 'mercadolivre.com')

_CHROME_CANDIDATOS = [
    os.environ.get('CHROME_PATH', ''),
    r'C:\Program Files\Google\Chrome\Application\chrome.exe',
    r'C:\Program Files (x86)\Google\Chrome\Application\chrome.exe',
    '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser',
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
]

# Pagina logada: sem link de login no cabecalho e fora das telas de auth.
_JS_LOGADO = """(() => {
  const u = location.href;
  if (!/^https:\\/\\/[^/]*mercadoli(vre|bre)\\.com/.test(u)) return false;
  if (/account-verification|\\/login|registration|lgz/.test(u)) return false;
  if (document.readyState !== 'complete') return false;
  return !document.querySelector("a[href*='lgz/login']");
})()"""


# ----------------------------------------------------------------------
# Leitura da sessao (usada pelo motor)
# ----------------------------------------------------------------------

def _cookie_do_ml(cookie: Dict[str, Any]) -> bool:
    dominio = (cookie.get('domain') or '').lstrip('.').lower()
    return any(dominio == d or dominio.endswith('.' + d) for d in DOMINIOS_ML)


def carregar_cookies(path: Optional[str] = None) -> Dict[str, str]:
    """{nome: valor} dos cookies do ML da sessao salva; {} se nao houver.

    Cookies expirados ficam de fora. Nunca levanta: sem sessao, o motor
    segue anonimo e o desafio vira FonteBloqueadaError como antes.
    """
    path = path or SESSAO_PATH
    try:
        with open(path, 'r', encoding='utf-8') as f:
            dados = json.load(f)
    except (OSError, ValueError):
        return {}
    agora = time.time()
    cookies: Dict[str, str] = {}
    for c in dados.get('cookies', []):
        if not _cookie_do_ml(c) or not c.get('name'):
            continue
        expira = c.get('expires', -1)
        if isinstance(expira, (int, float)) and 0 < expira < agora:
            continue
        cookies[c['name']] = c.get('value', '')
    return cookies


def status_sessao(path: Optional[str] = None) -> Dict[str, Any]:
    path = path or SESSAO_PATH
    if not os.path.exists(path):
        return {'existe': False, 'caminho': path}
    try:
        with open(path, 'r', encoding='utf-8') as f:
            dados = json.load(f)
    except (OSError, ValueError):
        return {'existe': True, 'valido': False, 'caminho': path}
    salvo_ts = dados.get('salvo_em_ts')
    if not isinstance(salvo_ts, (int, float)):
        try:
            salvo_ts = os.path.getmtime(path)
        except OSError:
            salvo_ts = None
    return {
        'existe': True, 'valido': True, 'caminho': path,
        'salvo_em': dados.get('salvo_em'),
        'salvo_em_ts': salvo_ts,
        'cookies': len(carregar_cookies(path)),
    }


def salvar_sessao(cookies: List[Dict[str, Any]], path: Optional[str] = None) -> str:
    path = path or SESSAO_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    ml = [c for c in cookies if _cookie_do_ml(c)]
    with open(path, 'w', encoding='utf-8') as f:
        # salvo_em_ts (epoch): comparavel entre o PC (que grava no login) e o
        # container (que le), sem depender de fuso do relogio local
        json.dump({'salvo_em': datetime.now().isoformat(), 'salvo_em_ts': time.time(),
                   'cookies': ml},
                  f, ensure_ascii=False, indent=1)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    return path


# ----------------------------------------------------------------------
# Login interativo via Chrome (perfil isolado)
# ----------------------------------------------------------------------

def _achar_chrome() -> str:
    for candidato in _CHROME_CANDIDATOS:
        if candidato and os.path.exists(candidato):
            return candidato
    achado = shutil.which('chrome') or shutil.which('google-chrome') or shutil.which('chromium')
    if achado:
        return achado
    raise FileNotFoundError('Chrome nao encontrado: defina CHROME_PATH')


class _Cdp:
    """Cliente minimo do Chrome DevTools Protocol por websocket."""

    def __init__(self, http: aiohttp.ClientSession, ws_url: str):
        self._http, self._ws_url, self._ws, self._id = http, ws_url, None, 0

    async def __aenter__(self):
        self._ws = await self._http.ws_connect(self._ws_url, max_msg_size=0)
        return self

    async def __aexit__(self, *exc):
        await self._ws.close()

    async def call(self, metodo: str, **params) -> Dict[str, Any]:
        self._id += 1
        mid = self._id
        await self._ws.send_json({'id': mid, 'method': metodo, 'params': params})
        while True:
            msg = await asyncio.wait_for(self._ws.receive_json(), timeout=15)
            if msg.get('id') == mid:
                if 'error' in msg:
                    raise RuntimeError(f"{metodo}: {msg['error']}")
                return msg.get('result', {})


async def _esperar_chrome(http: aiohttp.ClientSession, timeout: float = 25) -> Dict[str, Any]:
    fim = time.time() + timeout
    while time.time() < fim:
        try:
            async with http.get(f'http://127.0.0.1:{CDP_PORT}/json/version') as r:
                return await r.json()
        except (aiohttp.ClientError, OSError):
            await asyncio.sleep(0.5)
    raise TimeoutError('Chrome nao abriu a porta de depuracao')


async def _pagina_logada(http: aiohttp.ClientSession) -> Optional[str]:
    """ws_url de uma aba do ML que ja esta logada, se houver."""
    async with http.get(f'http://127.0.0.1:{CDP_PORT}/json') as r:
        alvos = await r.json()
    for alvo in alvos:
        if alvo.get('type') != 'page' or 'mercadoli' not in alvo.get('url', ''):
            continue
        try:
            async with _Cdp(http, alvo['webSocketDebuggerUrl']) as cdp:
                res = await cdp.call('Runtime.evaluate', expression=_JS_LOGADO,
                                     returnByValue=True)
            if res.get('result', {}).get('value') is True:
                return alvo['webSocketDebuggerUrl']
        except Exception:
            continue
    return None


async def login_interativo(espera_max: int = 600) -> str:
    """Abre o Chrome, espera VOCE logar e grava a sessao. Retorna o caminho."""
    os.makedirs(PERFIL_DIR, exist_ok=True)
    chrome = _achar_chrome()
    proc = subprocess.Popen([
        chrome, f'--remote-debugging-port={CDP_PORT}', f'--user-data-dir={PERFIL_DIR}',
        '--no-first-run', '--no-default-browser-check', URL_HOME,
    ])
    print('Chrome aberto. Faca login no Mercado Livre na janela '
          f'(ate {espera_max // 60} min)...', flush=True)
    try:
        async with aiohttp.ClientSession() as http:
            versao = await _esperar_chrome(http)
            fim = time.time() + espera_max
            confirmacoes, ws_url = 0, None
            while time.time() < fim:
                await asyncio.sleep(3)
                ws_url = await _pagina_logada(http)
                confirmacoes = confirmacoes + 1 if ws_url else 0
                if confirmacoes >= 2:   # logado em 2 leituras seguidas
                    break
            else:
                raise TimeoutError('login nao detectado a tempo')

            async with _Cdp(http, ws_url) as cdp:
                cookies = (await cdp.call('Network.getAllCookies')).get('cookies', [])
            caminho = salvar_sessao(cookies)
            try:
                async with _Cdp(http, versao['webSocketDebuggerUrl']) as nav:
                    await nav.call('Browser.close')
            except Exception:
                pass
    finally:
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.terminate()
    return caminho


# ----------------------------------------------------------------------
# Teste da sessao com o mesmo cliente HTTP do scraper
# ----------------------------------------------------------------------

def testar_sessao(url: str = URL_TESTE) -> Dict[str, Any]:
    from bs4 import BeautifulSoup
    from curl_cffi import requests

    cookies = carregar_cookies()
    resultado: Dict[str, Any] = {'cookies_enviados': len(cookies)}
    resp = requests.get(url, impersonate='chrome110', cookies=cookies or None)
    html = resp.text
    soup = BeautifulSoup(html, 'html.parser')
    cards = soup.select('.ui-search-result__wrapper')
    qty = soup.select_one('.ui-search-search-result__quantity-results')
    resultado.update({
        'status': resp.status_code,
        'url_final': getattr(resp, 'url', url),
        'cards': len(cards),
        'quantidade': qty.get_text(strip=True) if qty else None,
        'desafio': len(cards) == 0 and ('captcha' in html.lower()
                                        or 'account-verification' in str(getattr(resp, 'url', ''))),
    })
    return resultado


def _main(argv: List[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else 'status'
    if cmd == 'login':
        print('Sessao salva em', asyncio.run(login_interativo()))
        print(json.dumps(testar_sessao(), ensure_ascii=False, indent=1))
        return 0
    if cmd == 'testar':
        r = testar_sessao()
        print(json.dumps(r, ensure_ascii=False, indent=1))
        return 1 if r['desafio'] or r['cards'] == 0 else 0
    if cmd == 'status':
        print(json.dumps(status_sessao(), ensure_ascii=False, indent=1))
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(_main(sys.argv))
