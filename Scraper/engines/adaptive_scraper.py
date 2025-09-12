from bs4 import BeautifulSoup
from curl_cffi import requests
import os
import asyncio
import random
from .pattern_manager import PatternManager
from typing import Dict, List, Any
from .info_extract_helper import InfoExtractHelper


class AdaptiveScraper:
    def __init__(self):
        self.pattern_manager = PatternManager()
        self.infoExtractHelper = InfoExtractHelper()
       
    async def scrape_site(self, site_name: str, params: Dict[str, Any]) -> List[Dict[str, Any]]:
        print(f"--------------------    {site_name.upper()}    --------------------")
        pattern = self.pattern_manager.get_site_pattern(site_name) # padrao pode ser uma classe
        if not pattern:
            return []
        
        results_by_model = {}

        for model in params:
            results_by_model[str(model)] = await self._search_model(model, site_name, pattern)

        return results_by_model

    async def _search_model(self, model: str, site_name: str, pattern: Dict[str, Any]) -> List[Dict[str, Any]]:
        url = self.pattern_manager.build_search_url(site_name, model)
        if not url:
            return []

        print(f"Buscando modelo: {model} na url: {url}")

        try:
            await asyncio.sleep(random.uniform(2, 5))  # delay

            response = requests.get(url, impersonate="chrome110")

            if response.status_code == 200:
                html = response.text
                print(f"✅ Página carregada com sucesso")

                self._save_debug_html(site_name, html)

                results = self._organize_results(html, pattern, site_name)
                print(f"🎯 Ofertas encontradas: {len(results)}\n")
                return results
            else:
                print(f"Erro HTTP {response.status_code} para {site_name}")
                return []

        except Exception as e:
            print(f"Erro ao acessar {site_name}: {str(e)}")
            return []

    def _organize_results(self, html: str, pattern: Dict[str, Any], site_name: str) -> List[Dict[str, Any]]:
        soup = BeautifulSoup(html, 'html.parser')
        results = []
        container_selector = pattern["selectors"].get("container", "")
        
        if not container_selector:
            return results
        
        containers = soup.select(container_selector)
        
        for i, container in enumerate(containers):
            info = self.infoExtractHelper._extract_info(container, pattern)
            if info:
                results.append(info)

        return results

    def _save_debug_html(self, site_name: str, html: str):
        os.makedirs('debug', exist_ok=True)
        with open(f'debug/{site_name}_debug.html', 'w', encoding='utf-8') as f:
            f.write(html)