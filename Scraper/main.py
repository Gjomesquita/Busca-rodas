import asyncio
import json
import os
from typing import Dict, Any, List
from engines.adaptive_scraper import AdaptiveScraper
from engines.pattern_manager import PatternManager

async def main():
    os.makedirs('results', exist_ok=True)
    os.makedirs('config', exist_ok=True)
    os.makedirs('debug', exist_ok=True)

    params = load_parameters()
    
    scraper = AdaptiveScraper()

    sitesToSearch = PatternManager().get_all_sites()
    
    tasks = [scraper.scrape_site(site_name, params) for site_name in sitesToSearch]
    results_per_site = await asyncio.gather(*tasks, return_exceptions=True)

    all_results = []
    for site_name, site_results in zip(sitesToSearch, results_per_site):
        if isinstance(site_results, Exception):
            print(f"Erro ao processar {site_name}: {site_results}")
            continue
        all_results.extend(site_results)
    
    save_results(all_results)
    
    print(f"Buscas concluídas!")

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