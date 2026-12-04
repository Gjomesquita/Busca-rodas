from bs4 import BeautifulSoup
from curl_cffi import requests
import os
import re
import asyncio
import random
import time
from .pattern_manager import PatternManager
from typing import Dict, List, Any
from .info_extract_helper import InfoExtractHelper
from .ml_polycard import extrair_polycards
from localizacao import enriquecer_localizacao
from ml_sessao import carregar_cookies as _cookies_ml, status_sessao as _status_ml
from fonte_estado import ESTADOS_FONTES

# `session` do padrao do site -> cookies da sessao logada guardada em disco
_SESSOES = {'ml': _cookies_ml}
# ...e quando essa sessao foi salva (epoch): detecta renovacao apos um bloqueio
_SESSAO_SALVA_TS = {'ml': lambda: _status_ml().get('salvo_em_ts')}


class FonteBloqueadaError(RuntimeError):
    """O site devolveu pagina de verificacao/anti-bot no lugar da listagem.

    Levantada (e NAO engolida em `_search_model`) para que o chamador
    trate como falha da Fonte — antes o desafio do ML chegava com HTTP 200
    e virava "0 ofertas", indistinguivel de "nada novo".
    """


class FontePausadaError(FonteBloqueadaError):
    """Fonte com sessao ausente/expirada: nem tenta (nao bate no desafio).

    Sai sem nenhuma requisicao. Volta sozinha quando uma sessao nova e salva.
    """


def _alerta_padrao(tipo: str, rotulo: str, motivo: str = None, horas: float = None) -> None:
    """Push do sistema (persistente) avisando que a sessao da fonte expirou."""
    try:
        from notification_service import NotificationService
        NotificationService().send_fonte_alert(tipo, rotulo, motivo, horas)
    except Exception as erro:  # aviso nunca derruba a coleta
        print(f"Falha ao enviar alerta de sessao ({tipo}): {erro}")


class AdaptiveScraper:
    def __init__(self, estados=None, alerta=None):
        self.pattern_manager = PatternManager()
        self.infoExtractHelper = InfoExtractHelper()
        # injetaveis para teste; padrao = estado persistido + push do sistema
        self.estados = estados or ESTADOS_FONTES
        self.alerta = alerta or _alerta_padrao

    def _checar_sessao(self, site_name: str, pattern: Dict[str, Any]) -> None:
        """Fonte com sessao: pausa enquanto ausente/expirada; retoma na renovacao.

        Ausente: levanta sem push (nunca configurada). Expirada: nao faz
        requisicao e, uma vez por intervalo, reenvia o lembrete.
        """
        dica = f" — {pattern['block_hint']}" if pattern.get("block_hint") else ""
        if not self._cookies_da_sessao(pattern):
            raise FontePausadaError(f"{site_name} pausada: nenhuma sessao salva{dica}")

        salva_ts = _SESSAO_SALVA_TS.get(pattern.get("session") or "", lambda: None)()
        if self.estados.renovada(site_name, salva_ts):
            print(f"{site_name}: sessao renovada — retomando as buscas")
            self.estados.limpar(site_name)

        if self.estados.bloqueada(site_name):
            episodio = self.estados.obter(site_name)
            if self.estados.deve_lembrar(site_name):
                horas = (time.time() - episodio.get('desde_ts', time.time())) / 3600
                self.alerta('lembrete', pattern.get('label') or site_name,
                            episodio.get('motivo'), horas)
            raise FontePausadaError(f"{site_name} pausada: sessao expirada{dica}")

    def _abrir_episodio(self, site_name: str, pattern: Dict[str, Any], erro: Exception) -> None:
        """Fonte com sessao bloqueada: pausa as proximas tentativas e avisa UMA vez."""
        if self.estados.registrar_bloqueio(site_name, str(erro)):
            self.alerta('expirada', pattern.get('label') or site_name, str(erro), None)

    async def scrape_site(self, site_name: str, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        print(f"--------------------    {site_name.upper()}    --------------------")
        pattern = self.pattern_manager.get_site_pattern(site_name) # padrao pode ser uma classe
        if not pattern:
            return []

        if pattern.get("session"):
            self._checar_sessao(site_name, pattern)

        all_offers = []

        for param in params:
            lista_ofertas = await self._search_model(param, site_name, pattern)
            all_offers.extend(lista_ofertas)

        return all_offers

    async def _search_model(self, params: str, site_name: str, pattern: Dict[str, Any]) -> List[Dict[str, Any]]:
        urls = self.pattern_manager.build_search_urls(site_name, params)
        if not urls:
            return []

        results: List[Dict[str, Any]] = []
        links_vistos = set()
        for indice, url in enumerate(urls):
            print(f"Buscando modelo: {params['modelo']} na url: {url}")
            for info in await self._fetch_url(url, site_name, pattern, params, indice):
                link = info.get('link')
                if link and link != '#':
                    if link in links_vistos:
                        continue
                    links_vistos.add(link)
                results.append(info)

        results = self._filter_price_range(results, params)
        print(f"🎯 Ofertas encontradas: {len(results)}\n")
        return results

    async def _fetch_url(self, url: str, site_name: str, pattern: Dict[str, Any],
                         params: Dict[str, Any], indice: int) -> List[Dict[str, Any]]:
        try:
            await asyncio.sleep(random.uniform(2, 5))  # delay

            cookies = self._cookies_da_sessao(pattern)
            response = requests.get(url, impersonate="chrome110",
                                    **({'cookies': cookies} if cookies else {}))

            if response.status_code == 200:
                html = response.text

                self._save_debug_html(site_name, html, params.get('modelo'), indice)

                results = self._organize_results(html, pattern, site_name, params['modelo'])
                self._checar_bloqueio(site_name, pattern, getattr(response, 'url', url) or url,
                                      html, len(results))
                return results
            else:
                print(f"Erro HTTP {response.status_code} para {site_name}")
                return []

        except FonteBloqueadaError as erro:
            if pattern.get("session"):
                self._abrir_episodio(site_name, pattern, erro)
            raise
        except Exception as e:
            print(f"Erro ao acessar {site_name}: {str(e)}")
            return []

    @staticmethod
    def _cookies_da_sessao(pattern: Dict[str, Any]) -> Dict[str, str]:
        """Cookies da sessao logada, se o padrao pede (`"session": "ml"`)."""
        carregar = _SESSOES.get(pattern.get("session") or "")
        return carregar() if carregar else {}

    @staticmethod
    def _checar_bloqueio(site_name: str, pattern: Dict[str, Any], final_url: str,
                         html: str, n_resultados: int) -> None:
        """Levanta FonteBloqueadaError se a resposta e pagina de desafio.

        `block_markers.url`: trecho na URL final (redirect p/ verificacao).
        `block_markers.body_when_empty`: trecho no HTML, so conta quando a
        pagina nao trouxe nenhum card (listagem real pode citar 'captcha').
        """
        markers = pattern.get("block_markers") or {}
        dica = (f" — {pattern['block_hint']}" if pattern.get("block_hint") else "")
        url_lower = (final_url or "").lower()
        for marker in markers.get("url", []):
            if marker.lower() in url_lower:
                raise FonteBloqueadaError(
                    f"{site_name} bloqueou o acesso (redirect para '{marker}'){dica}")
        if n_resultados == 0:
            html_lower = (html or "").lower()
            for marker in markers.get("body_when_empty", []):
                if marker.lower() in html_lower:
                    raise FonteBloqueadaError(
                        f"{site_name} devolveu pagina de verificacao ('{marker}') "
                        f"no lugar da listagem{dica}")

    def _filter_price_range(self, results: List[Dict[str, Any]], params: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Recorta ofertas fora da faixa de preco do bloco de busca.

        OLX aceita anuncios em destaque/patrocinados fora de pe/ps, e sites
        de leilao devolvem lotes abaixo do preco_min — chegam na tabela como
        out-of-range mesmo com a URL filtrada. Sem preco parseavel nao ha
        como julgar faixa, entao o item passa (mantem o comportamento atual).
        """
        preco_min = params.get('preco_min')
        preco_max = params.get('preco_max')
        if preco_min is None and preco_max is None:
            return results

        filtradas = []
        for info in results:
            preco = info.get('preco')
            if preco is None:
                filtradas.append(info)
                continue
            if preco_min is not None and preco < preco_min:
                continue
            if preco_max is not None and preco > preco_max:
                continue
            filtradas.append(info)
        return filtradas

    def _organize_results(self, html: str, pattern: Dict[str, Any], site_name: str, model: str) -> List[Dict[str, Any]]:
        soup = BeautifulSoup(html, 'html.parser')
        results = []
        container_selector = pattern["selectors"].get("container", "")
        
        if not container_selector:
            return results
        
        containers = soup.select(container_selector)

        # Logado, o ML entrega os anuncios como JSON embutido (polycards) e
        # nao como cards HTML: sem container, tenta o stream.
        if not containers and pattern.get("embedded_json") == "polycard":
            for info in extrair_polycards(html):
                info['site'] = site_name
                info['modelo'] = model
                results.append(info)
            enriquecer_localizacao(results, html, pattern.get("location_format"))
            return results

        for i, container in enumerate(containers):
            info = self.infoExtractHelper._extract_info(container, pattern)
            # _extract_info devolve None quando um card quebra a extracao:
            # descarta so o card, nao o site inteiro
            if not info:
                continue
            info['site'] = site_name
            info['modelo'] = model
            results.append(info)

        # Localizacao limpa + cidade/bairro/UF (OLX: payload interno da
        # pagina; ML: estado por extenso). Nunca derruba a coleta.
        enriquecer_localizacao(results, html, pattern.get("location_format"))
        return results

    def _save_debug_html(self, site_name: str, html: str, modelo: Any = None, indice: int = 0):
        """Um arquivo por site+modelo(+variante): antes cada modelo
        sobrescrevia o anterior e so sobrava o ultimo."""
        os.makedirs('debug', exist_ok=True)
        nome = site_name
        if modelo:
            nome += '_' + re.sub(r'[^\w-]+', '-', str(modelo).strip().lower())
        if indice:
            nome += f'_{indice}'
        with open(f'debug/{nome}_debug.html', 'w', encoding='utf-8') as f:
            f.write(html)
