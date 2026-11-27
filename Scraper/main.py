import asyncio
import json
import os
from typing import Dict, Any, List
from engines.adaptive_scraper import AdaptiveScraper
from offer_store import OfferStore
from engines.pattern_manager import PatternManager
from scheduler import FONTES

async def main(origem: str = 'manual'):
    os.makedirs('results', exist_ok=True)
    os.makedirs('config', exist_ok=True)
    os.makedirs('debug', exist_ok=True)

    params = load_parameters()

    scraper = AdaptiveScraper()

    sitesToSearch = PatternManager().get_all_sites()

    # B-027: o fluxo manual/CLI tambem respeita o lock por Fonte — nao bate
    # junto com execucoes agendadas de Monitoramentos no mesmo site.
    tasks = [_scrape_com_lock(scraper, site_name, params)
             for site_name in sitesToSearch]
    results_per_site = await asyncio.gather(*tasks, return_exceptions=True)

    all_results = []
    for site_name, site_results in zip(sitesToSearch, results_per_site):
        if isinstance(site_results, Exception):
            print(f"Erro ao processar {site_name}: {site_results}")
            continue
        all_results.extend(site_results)

    save_results(all_results)

    # Dup-write (S8): SQLite e a fonte da aba Ofertas; JSON mantido por
    # retrocompatibilidade ate validacao completa.
    # Grava somente quando executado como CLI — via API, api.py grava
    # (evita dupla gravacao da mesma verificacao).
    if os.getenv('SCRAPER_CLI_RUN') == '1':
        try:
            resumo = OfferStore().registrar_verificacao(all_results, origem=origem)
            print(f"Verificacao {resumo['verificacao_id']} persistida:"
                  f" {len(resumo['novidades'])} novidade(s),"
                  f" primeira_execucao={resumo['primeira_execucao']}")
        except Exception as store_error:
            # Falha de DB nao derruba a verificacao (B-001)
            print(f"Erro ao persistir verificacao no SQLite: {store_error}")

    print(f"Buscas concluídas!")

async def _scrape_com_lock(scraper: AdaptiveScraper, site_name: str, params):
    """Uma fonte sob o lock dela (B-027) — serializa contra o scheduler."""
    async with FONTES.get(site_name):
        return await scraper.scrape_site(site_name, params)

def load_parameters() -> Dict[str, Any]:
    config_path = os.path.join(os.path.dirname(__file__), 'config', 'parameters.json')
    with open(config_path, 'r', encoding='utf-8') as f:
        models = json.load(f)
    return models

def save_results(results: List[Dict[str, Any]]):
    results_path = os.path.join(os.path.dirname(__file__), 'results', 'resultados.json')
    with open(results_path, 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    asyncio.run(main())
