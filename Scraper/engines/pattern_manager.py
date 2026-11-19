import json
import os
from typing import Dict, Any

class PatternManager:
    def __init__(self, patterns_file: str = 'config/site_patterns.json'):
        self.patterns = self._load_patterns(patterns_file)
    
    def _load_patterns(self, file_path: str) -> Dict[str, Any]:
        try:
            config_path = os.path.join(os.path.dirname(__file__), '..', file_path)
            config_path = os.path.normpath(config_path)
            with open(config_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except FileNotFoundError:
            return {"sites": {}}
    
    def get_site_pattern(self, site_name: str) -> Dict[str, Any]:
        return self.patterns["sites"].get(site_name, {})
    
    def get_all_sites(self) -> list:
        return list(self.patterns["sites"].keys())
    
    def build_search_url(self, site_name: str, params: Dict[str, Any]) -> str:
        pattern = self.get_site_pattern(site_name)
        if not pattern:
            return ""
        
        query_params = {}
        variables = ""

        if params.get("marca"):
            query_params["marca"] = params["marca"]
        
        if params.get("modelo"):
            query_params["modelo"] = params["modelo"]

        optional_params = ["ano_min", "ano_max", "preco_min", "preco_max", "localizacao"]
        for param in optional_params:
            if params.get(param):
                query_params[param] = params[param]

        # Slots opcionais referenciados pelo template: preenche so quando o
        # padrao usa o placeholder (evita KeyError sem mudar os outros sites).
        # OLX 2026-11: o path {marca}/{modelo} so resolve o modelo em
        # minusculas e aceita ps=0/vazio como no-op; com q={modelo} a OLX caia
        # em busca generica de palavra-chave e IGNORAVA preco/ano silenciosamente.
        template_slots = (
            pattern.get("variables_template", "") + "?" + pattern.get("query_template", "")
        )
        if "{modelo_path}" in template_slots:
            query_params["modelo_path"] = str(params.get("modelo") or "").lower()
        if "{preco_min}" in template_slots and "preco_min" not in query_params:
            query_params["preco_min"] = 0
        
        # Constrói a query string
        variables = pattern.get("variables_template", "").format(**query_params)
        query = pattern.get("query_template", "").format(**query_params)
        
        # Preenche a URL base
        url_template = pattern.get("search_url", "")
        return url_template.format(variables=variables, query=query, **query_params)