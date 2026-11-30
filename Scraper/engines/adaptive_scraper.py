from bs4 import BeautifulSoup
from curl_cffi import requests
import os
import asyncio
import random
from .pattern_manager import PatternManager
from typing import Dict, List, Any
from .info_extract_helper import InfoExtractHelper
from localizacao import enriquecer_localizacao


class AdaptiveScraper:
    def __init__(self):
        self.pattern_manager = PatternManager()
        self.infoExtractHelper = InfoExtractHelper()
       
    async def scrape_site(self, site_name: str, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        print(f"--------------------    {site_name.upper()}    --------------------")
        pattern = self.pattern_manager.get_site_pattern(site_name) # padrao pode ser uma classe
        if not pattern:
            return []
        
        all_offers = []

        for param in params:
            lista_ofertas = await self._search_model(param, site_name, pattern)
            all_offers.extend(lista_ofertas)

        return all_offers

    async def _search_model(self, params: str, site_name: str, pattern: Dict[str, Any]) -> List[Dict[str, Any]]:
        url = self.pattern_manager.build_search_url(site_name, params)
        if not url:
            return []

        print(f"Buscando modelo: {params['modelo']} na url: {url}")

        try:
            await asyncio.sleep(random.uniform(2, 5))  # delay

            response = requests.get(url, impersonate="chrome110")

            if response.status_code == 200:
                html = response.text

                self._save_debug_html(site_name, html)

                results = self._organize_results(html, pattern, site_name, params['modelo'])
                results = self._filter_price_range(results, params)
                print(f"🎯 Ofertas encontradas: {len(results)}\n")
                return results
            else:
                print(f"Erro HTTP {response.status_code} para {site_name}")
                return []

        except Exception as e:
            print(f"Erro ao acessar {site_name}: {str(e)}")
            return []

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

    def _save_debug_html(self, site_name: str, html: str):
        os.makedirs('debug', exist_ok=True)
        with open(f'debug/{site_name}_debug.html', 'w', encoding='utf-8') as f:
            f.write(html)